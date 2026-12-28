"""Opt-in opaque mesh inspector. Call cycles_raster.show() in Solaris.

No hou, Qt or GL imports until the UI is opened. Matrices act on column vectors.
"""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Mesh:
    vertices: np.ndarray  # xyz1, normal0
    faces: np.ndarray
    bounds: np.ndarray


def snapshot(points, faces, normals=None):
    p = np.asarray(points, dtype=np.float32)
    f = np.asarray(faces)
    if p.ndim != 2 or p.shape[1] != 3 or not np.isfinite(p).all():
        raise ValueError("Expected finite Nx3 points")
    if (f.ndim != 2 or f.shape[1] != 3 or not f.size or f.dtype.kind not in "iu"
            or f.min() < 0 or f.max() >= len(p)):
        raise ValueError("Expected nonempty Mx3 triangle indices in range")
    f = np.array(f, dtype=np.uint32, order="C", copy=True)
    v = np.zeros((len(p), 8), np.float32)
    v[:, :3], v[:, 3] = p, 1
    if normals is None:
        # Area-weighted normals. Bound scratch space on large meshes.
        for i in range(0, len(f), 131072):
            part = f[i:i + 131072]
            a, b, c = p[part.T]
            n = np.cross(b - a, c - a)
            for idx in part.T:
                np.add.at(v[:, 4:7], idx, n)
    else:
        n = np.asarray(normals, np.float32)
        if n.shape != p.shape or not np.isfinite(n).all():
            raise ValueError("Expected a finite normal per point")
        v[:, 4:7] = n
    v[:, 4:7] /= np.maximum(np.linalg.norm(v[:, 4:7], axis=1, keepdims=True), 1e-20)
    bounds = np.stack((p.min(0), p.max(0)))
    for a in (v, f, bounds):
        a.flags.writeable = False
    return Mesh(v, f, bounds)


def instances(transforms=None):
    a = np.array([np.eye(4)] if transforms is None else transforms, np.float32, copy=True)
    if (a.ndim != 3 or not len(a) or a.shape[1:] != (4, 4) or not np.isfinite(a).all()
            or not (a[:, 3] == [0, 0, 0, 1]).all()
            or (np.linalg.det(a[:, :3, :3]) == 0).any()):
        raise ValueError("Expected invertible affine transforms with shape (N,4,4)")
    a.flags.writeable = False
    return a


def world_boxes(mesh, models):
    lo, hi = mesh.bounds
    linear = models[:, :3, :3]
    return (linear @ ((hi + lo) * .5) + models[:, :3, 3],
            np.abs(linear) @ ((hi - lo) * .5))


def visible(boxes, vp):
    """Conservative world AABB vs all six homogeneous clip planes."""
    center, extent = boxes
    planes = np.vstack((vp[3] + vp[:3], vp[3] - vp[:3]))
    d = center @ planes[:, :3].T + planes[:, 3]
    radius = extent @ np.abs(planes[:, :3]).T
    eps = 1e-6 * (1 + np.abs(center) @ np.abs(planes[:, :3]).T +
                  np.abs(planes[:, 3]) + radius)
    return np.flatnonzero((d + radius >= -eps).all(axis=1)).astype(np.uint32)


def model_span(previous, current):
    """Choose one compact buffer edit or replace the entire transform store."""
    if previous is None or previous.shape != current.shape:
        return 0, len(current)
    changed = np.any(previous != current, axis=(1, 2))
    if not changed.any():
        return 0, 0
    start = int(changed.argmax())
    stop = len(current) - int(changed[::-1].argmax())
    return _upload_span(start, stop, len(current))


def _upload_span(start, stop, count):
    # Bound driver calls and avoid in-place writes for widespread edits.
    return (start, stop) if 4 * (stop-start) <= count else (0, count)


class InstanceStore:
    """UI-thread transforms, bounds and last successful buffer contents."""
    def __init__(self, mesh, transforms=None):
        self.mesh = mesh
        self.models = instances(transforms)
        self.boxes = world_boxes(mesh, self.models)
        self.reset_upload()

    def reset_upload(self):
        self._uploaded = None
        self._pending = None  # Full comparison required, including after resize.

    def replace(self, matrices):
        updated = instances(matrices)
        if updated.shape != self.models.shape:
            self.boxes = world_boxes(self.mesh, updated)
        else:
            rows = np.flatnonzero(np.any(updated != self.models, axis=(1, 2)))
            if not rows.size:
                return False
            self.boxes[0][rows], self.boxes[1][rows] = world_boxes(self.mesh, updated[rows])
        self.models = updated
        self._pending = None
        return True

    def update(self, rows, matrices):
        rows = np.asarray(rows)
        if (rows.ndim != 1 or rows.dtype.kind not in "iu" or not rows.size
                or rows.min() < 0 or rows.max() >= len(self.models)
                or np.unique(rows).size != rows.size):
            raise ValueError("Expected distinct instance indices in range")
        if matrices is None or np.shape(matrices) != (len(rows), 4, 4):
            raise ValueError("Expected one transform per index")
        updated = instances(matrices)
        changed = np.any(self.models[rows] != updated, axis=(1, 2))
        if not changed.any():
            return False
        rows, updated = rows[changed], updated[changed]
        centers, extents = world_boxes(self.mesh, updated)
        self.models.flags.writeable = True
        try:
            self.models[rows] = updated
        finally:
            self.models.flags.writeable = False
        self.boxes[0][rows], self.boxes[1][rows] = centers, extents
        if 4 * len(rows) > len(self.models):
            self._pending = None
        elif self._pending is not None:
            self._pending.update(rows.tolist())
            if 4 * len(self._pending) > len(self.models):
                self._pending = None
        return True

    def sync(self, write):
        if self._pending is None:
            start, stop = model_span(self._uploaded, self.models)
        elif self._pending:
            rows = np.fromiter(self._pending, dtype=np.intp)
            rows = rows[np.any(self._uploaded[rows] != self.models[rows], axis=(1, 2))]
            if not rows.size:
                self._pending.clear()
                return
            start, stop = _upload_span(int(rows.min()), int(rows.max()) + 1, len(self.models))
        else:
            return
        if start != stop:
            chunk = self.models[start:stop]
            write(start, np.ascontiguousarray(chunk.transpose(0, 2, 1)))
            if len(chunk) == len(self.models):
                self._uploaded = chunk.copy()
            else:
                self._uploaded[start:stop] = chunk
        self._pending = set()


class VisibleRows:
    """Remember the last nonempty instance index buffer for one GL context."""
    def __init__(self):
        self.uploaded = None

    def sync(self, rows, upload):
        # A zero-instance draw leaves the previous buffer intact.
        if rows.size and (self.uploaded is None or not np.array_equal(rows, self.uploaded)):
            rows.flags.writeable = False
            upload(3, rows)
            self.uploaded = rows


def orbit(target, distance, yaw, pitch, aspect):
    """45 degree vertical field of view. Y up."""
    right = np.array([np.cos(yaw), 0, -np.sin(yaw)])
    back = np.cos(pitch) * np.cross(right, [0, 1, 0]) + [0, np.sin(pitch), 0]
    view = np.eye(4)
    view[:3, :3] = [right, np.cross(back, right), back]
    view[:3, 3] = -view[:3, :3] @ target - [0, 0, distance]
    scale = 1 / np.tan(np.pi / 8)
    near, far = distance * .001, distance * 1000
    projection = np.array([[scale / aspect, 0, 0, 0], [0, scale, 0, 0],
                           [0, 0, (far + near)/(near - far), 2*far*near/(near - far)],
                           [0, 0, -1, 0]])
    return np.asarray(projection @ view, np.float32), target + distance * back


class Handoff:
    """UI-thread ownership. A Cycles frame supersedes previews until the next edit."""
    def __init__(self):
        self.generation = 0
        self.cycles = False
        self.frame = None
        self._pending_preview = None

    def cancel_preview(self):
        if self._pending_preview is not None:
            self._pending_preview.set()
            self._pending_preview = None

    def track_preview(self, cancellation):
        """Register the worker's stop event on the UI thread."""
        self.cancel_preview()
        self._pending_preview = cancellation

    def edit(self):
        self.cancel_preview()
        self.generation += 1
        self.cycles = False
        self.frame = None
        return self.generation

    def accept(self, generation, cycles=False):
        if generation != self.generation or (self.cycles and not cycles):
            return False
        if cycles:
            self.cancel_preview()
        self.cycles = cycles
        return True

    def present(self, generation, prepare):
        """Prepare an owned frame only for a current request. None cancels it."""
        if generation != self.generation:
            return False
        frame = prepare()
        # Preparation can re-enter the UI. Commit only after it succeeds.
        if frame is None or not self.accept(generation, cycles=True):
            return False
        self.frame = frame
        return True


def from_geometry(geo):
    import hou
    divide = hou.sopNodeTypeCategory().nodeVerb("divide")
    divide.setParms({"convex": 1, "usemaxsides": 1, "numsides": 3})
    triangles = hou.Geometry()
    divide.execute(triangles, [geo])
    # Restrict the topology before flattening the vertex stream. Open 3-point
    # polylines have the same vertex count as triangles and must be excluded.
    keep = hou.sopNodeTypeCategory().nodeVerb("blast")
    keep.setParms({"grouptype": 4, "negate": 1, "group":
                   "@intrinsic:typename=Poly ^@intrinsic:closed=0 ^@intrinsic:vertexcount!=3"})
    surface = hou.Geometry()
    keep.execute(surface, [triangles])
    count = surface.intrinsicValue("primitivecount")
    if not count:
        raise ValueError("No closed polygon triangles found")

    # Promote point numbers to vertices in bulk instead of allocating Python
    # wrappers for every primitive and point. Only modify the temporary geometry.
    name = "__cycles_preview_index"
    while surface.findPointAttrib(name) or surface.findVertexAttrib(name):
        name += "_"
    surface.addAttrib(hou.attribType.Point, name, 0)
    ids = np.arange(surface.intrinsicValue("pointcount"), dtype=np.int32)
    surface.setPointIntAttribValuesFromString(name, ids)
    promote = hou.sopNodeTypeCategory().nodeVerb("attribpromote")
    promote.setParms({"inclass": 2, "outclass": 3, "inname": name})
    indexed = hou.Geometry()
    promote.execute(indexed, [surface])
    faces = np.frombuffer(indexed.vertexIntAttribValuesAsString(name), np.int32)
    points = np.frombuffer(indexed.pointFloatAttribValuesAsString("P"), np.float32)
    return snapshot(points.reshape(-1, 3), faces.reshape(count, 3))


_DATA = """#version 430 core
struct Vertex { vec4 p; vec4 n; };
layout(std430,binding=0) readonly buffer Vertices { Vertex v[]; };
layout(std430,binding=1) readonly buffer Faces { uint f[]; };
layout(std430,binding=2) readonly buffer Models { mat4 model[]; };
layout(std430,binding=3) readonly buffer Visible { uint row[]; };
uniform mat4 vp;
"""
_INDEXED = _DATA + """
flat out uint instance;
void main() {
    instance = row[gl_InstanceID];
    gl_Position = vp * model[instance] * v[gl_VertexID].p;
}
"""
_IDS = """#version 430 core
flat in uint instance;
layout(location=0) out uvec2 ids;
void main() { ids = uvec2(instance, uint(gl_PrimitiveID)); }
"""
_FULLSCREEN = """#version 430 core
void main() {
    gl_Position = vec4(gl_VertexID == 1 ? 3 : -1, gl_VertexID == 2 ? 3 : -1, 0, 1);
}
"""
_RESOLVE = _DATA + """
layout(binding=0) uniform usampler2D visibility;
uniform vec3 eye;
out vec4 color;
void main() {
    uvec2 id = texelFetch(visibility, ivec2(gl_FragCoord.xy), 0).rg;
    color = vec4(.11,.13,.16,1);
    if (id.x == 0xffffffffu) return;
    uint i = id.y * 3u;
    Vertex a = v[f[i]], b = v[f[i+1u]], c = v[f[i+2u]];
    mat4 m = model[id.x], t = vp*m;
    vec4 p = t*a.p, q = t*b.p, r = t*c.p;
    // Solve sum(b_i * (clip.xy_i - ndc * clip.w_i)) = 0 even at the near plane.
    vec2 ndc = gl_FragCoord.xy * 2.0 / vec2(textureSize(visibility, 0)) - 1.0;
    vec3 w = vec3(p.w,q.w,r.w);
    vec3 h = cross(vec3(p.x,q.x,r.x)-ndc.x*w, vec3(p.y,q.y,r.y)-ndc.y*w);
    float denom = dot(h, vec3(1));
    if (denom == 0.) return;
    h /= denom;
    vec3 pos = (m * (a.p*h.x + b.p*h.y + c.p*h.z)).xyz;
    vec3 n = (a.n*h.x + b.n*h.y + c.n*h.z).xyz;
    if (dot(n,n) < 1e-10) n = cross((b.p-a.p).xyz,(c.p-a.p).xyz);
    n = normalize(transpose(inverse(mat3(m))) * n);
    float light = .16 + .84*abs(dot(n,normalize(eye-pos)));
    color = vec4(vec3(.82,.86,.92)*sqrt(light),1);
}
"""


def show(mesh=None, transforms=None, on_idle=None, *, coarse=None, on_edits=None, refinement_policy=None):
    """Orbit a Mesh, a hou.Geometry or the current Solaris display (default).

    A coarse Mesh within the exact bounds can display while full buffers stream in.
    Pass a RefinementPolicy to sample a temporary proxy if coarse is omitted.
    Sampled geometry may have holes. Exact geometry replaces it after staging.
    on_idle(window, generation, vp, eye, width, height) may schedule external
    rendering. Return display-ready top-down RGBA8 via window.present on the UI thread.
    Alternatively on_edits(window, generation, edits, vp, eye, width, height)
    batches changes after 32 ms quiet or 180 ms total. Call window.queue_edit(
    "material" or "lighting", target_string, immutable_snapshot) on the UI thread.
    Apply every delivered batch to external state before scheduling work. The
    edits dict maps (kind, target) to the latest replacement for each target.
    ("camera", None) and ("instances", None) flag changes to widget state.
    Use window.update_instances(rows, matrices) for distinct zero-based indices
    on the UI thread. Copy window.models before retaining it across edits.
    """
    if on_edits is not None and on_idle is not None:
        raise ValueError("Choose one preview callback")
    import hou
    from PySide6 import QtCore, QtGui, QtOpenGLWidgets
    from OpenGL import GL as gl
    from OpenGL.GL.shaders import compileProgram, compileShader
    from cycles_refinement import MeshBuffers

    if mesh is None:
        import cycles_wire_overlay as wire
        lop = wire._scene_viewer(None, lops=True).pwd().displayNode()
        if lop is None:
            raise ValueError("Display a LOP first")
        mesh = wire.stage_wire_geometry(lop)
    if not isinstance(mesh, Mesh):
        mesh = from_geometry(mesh)
    if coarse is not None:
        if (not isinstance(coarse, Mesh) or (coarse.bounds[0] < mesh.bounds[0]).any()
                or (coarse.bounds[1] > mesh.bounds[1]).any()):
            raise ValueError("The coarse snapshot must fit within the full mesh bounds")
    store = InstanceStore(mesh, transforms)

    class Preview(QtOpenGLWidgets.QOpenGLWidget):
        def __init__(self):
            super().__init__(hou.qt.mainWindow(), QtCore.Qt.Window)
            fmt = QtGui.QSurfaceFormat()
            fmt.setVersion(4, 3)
            fmt.setProfile(QtGui.QSurfaceFormat.CoreProfile)
            fmt.setSamples(0)
            self.setFormat(fmt)
            self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
            self.setFocusPolicy(QtCore.Qt.StrongFocus)
            self.resize(900, 600)
            self.mesh = mesh
            self.state = Handoff()
            self.refinement = MeshBuffers(gl, mesh, coarse, policy=refinement_policy)
            self.idle = QtCore.QTimer(self)
            self.idle.setSingleShot(True)
            self.idle.timeout.connect(self.request)
            self.edits = None
            if on_edits is not None:
                from cycles_edit_queue import EditQueue
                self.edits = EditQueue(self.state, self.idle)
            self.cull = True
            self.ready = False
            self.error = None
            self.home()

        def home(self):
            centers, radii = self.boxes
            lo, hi = (centers-radii).min(0), (centers+radii).max(0)
            self.target = (lo + hi) * .5
            self.radius = max(float(np.linalg.norm(hi-lo)) * .5, 1e-5)
            self.distance = 2.8 * self.radius * max(1., self.height()/max(self.width(), 1))
            self.yaw, self.pitch = .45, .24
            self.changed()

        def queue_edit(self, kind, target, snapshot):
            if self.edits is None:
                raise RuntimeError("Supply on_edits to enable edit batching")
            self.changed(kind, target, snapshot)

        def changed(self, kind="camera", target=None, snapshot=None):
            if self.edits is None:
                self.state.edit()
            else:
                self.edits.push(kind, target, snapshot)
            self.refinement.begin(self.state.generation)
            if on_idle:
                self.idle.start(180)
            self.update()

        @property
        def models(self):
            return store.models

        @property
        def boxes(self):
            return store.boxes

        def set_instances(self, matrices):
            if store.replace(matrices):
                self.changed("instances")

        def update_instances(self, rows, matrices):
            if store.update(rows, matrices):
                self.changed("instances")

        def camera(self):
            ratio = self.devicePixelRatioF()
            w, h = [max(1, round(n * ratio)) for n in (self.width(), self.height())]
            return (*orbit(self.target, self.distance, self.yaw, self.pitch, w/h), w, h)

        def request(self):
            if on_idle and self.isVisible():
                on_idle(self, self.state.generation, *self.camera())
            elif self.edits is not None and self.isVisible():
                batch = self.edits.take()
                if batch is not None:
                    on_edits(self, *batch, *self.camera())

        def showEvent(self, event):
            super().showEvent(event)
            if self.edits is not None:
                self.edits.arm()

        @property
        def frame(self):
            return self.state.frame

        def copy_frame(self, rgba):
            if not self.isVisible():
                return None
            _, _, w, h = self.camera()
            data = np.ascontiguousarray(rgba)
            if data.dtype != np.uint8 or data.shape != (h, w, 4):
                raise ValueError("Expected physical viewport size H x W x 4 uint8")
            return QtGui.QImage(data.data, w, h, 4*w, QtGui.QImage.Format_RGBA8888).copy()

        def present(self, generation, rgba):
            if not self.state.present(generation, lambda: self.copy_frame(rgba)):
                return False
            self.setWindowTitle("Cycles | drag to orbit")
            self.update()
            return True

        def mousePressEvent(self, event):
            self.last = event.position()

        def mouseMoveEvent(self, event):
            if not event.buttons() or not hasattr(self, "last"):
                return
            delta = event.position() - self.last
            self.last = event.position()
            if event.buttons() & QtCore.Qt.LeftButton:
                self.yaw -= delta.x() * .01
                self.pitch = np.clip(self.pitch + delta.y() * .01, -1.56, 1.56)
            else:
                vp, _, _, _ = self.camera()
                axes = vp[:2, :3] / np.linalg.norm(vp[:2, :3], axis=1)[:, None]
                self.target += (axes[1]*delta.y() - axes[0]*delta.x()) * (
                    .828427 * self.distance / max(1, self.height()))
            self.changed()

        def wheelEvent(self, event):
            self.distance = np.clip(self.distance * np.exp(-event.angleDelta().y()*.001),
                                    .0001*self.radius, 1000*self.radius)
            self.changed()

        def keyPressEvent(self, event):
            if event.key() == QtCore.Qt.Key_F:
                self.home()
            elif event.key() == QtCore.Qt.Key_C:
                self.cull = not self.cull
                self.changed()
            else:
                super().keyPressEvent(event)

        def resizeGL(self, w, h):
            self.changed()

        def initializeGL(self):
            self.ready = False
            self.error = None
            self.size_px = None
            store.reset_upload()
            self.context().aboutToBeDestroyed.connect(self.release)
            self.programs, self.textures = [], []
            self.vao = self.fbo = 0
            try:
                self.refinement.initialize(self.state.generation)
                for vert, frag in ((_INDEXED, _IDS), (_FULLSCREEN, _RESOLVE)):
                    self.programs.append(compileProgram(
                        compileShader(vert, gl.GL_VERTEX_SHADER),
                        compileShader(frag, gl.GL_FRAGMENT_SHADER), validate=False))
                first, second = self.programs
                self.vp_first = gl.glGetUniformLocation(first, "vp")
                self.vp_second = gl.glGetUniformLocation(second, "vp")
                self.eye_location = gl.glGetUniformLocation(second, "eye")
                self.rows = VisibleRows()
                self.vao = gl.glGenVertexArrays(1)
                self.fbo = gl.glGenFramebuffers(1)
                self.textures = gl.glGenTextures(2)
                self.ready = True
            except Exception as exc:
                self.failed(exc)

        def failed(self, exc):
            self.error = str(exc)
            self.ready = False
            self.setWindowTitle("Raster unavailable | check Python console")
            print("Cycles raster requires desktop GL 4.3:", exc)

        def release(self):
            self.makeCurrent()
            for p in self.programs:
                gl.glDeleteProgram(p)
            self.programs = []
            self.refinement.release()
            if len(self.textures):
                gl.glDeleteTextures(len(self.textures), self.textures)
                self.textures = []
            if self.fbo:
                gl.glDeleteFramebuffers(1, [self.fbo])
                self.fbo = 0
            if self.vao:
                gl.glDeleteVertexArrays(1, [self.vao])
                self.vao = 0
            self.ready = False
            self.doneCurrent()

        def closeEvent(self, event):
            self.idle.stop()
            if self.edits is not None:
                self.edits.clear()
            self.state.edit()
            if self.context() and self.isValid():
                self.release()
            super().closeEvent(event)

        def upload(self, binding, data):
            target = gl.GL_SHADER_STORAGE_BUFFER
            gl.glBindBuffer(target, self.refinement.active.buffers[binding])
            usage = gl.GL_STREAM_DRAW if binding == 3 else gl.GL_STATIC_DRAW
            gl.glBufferData(target, data.nbytes, data, usage)

        def targets(self, w, h):
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.fbo)
            if self.size_px == (w, h):
                return
            for tex, attachment, internal, fmt, dtype in (
                (self.textures[0], gl.GL_COLOR_ATTACHMENT0, gl.GL_RG32UI,
                 gl.GL_RG_INTEGER, gl.GL_UNSIGNED_INT),
                (self.textures[1], gl.GL_DEPTH_ATTACHMENT, gl.GL_DEPTH_COMPONENT32F,
                 gl.GL_DEPTH_COMPONENT, gl.GL_FLOAT)):
                gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
                gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, internal, w, h, 0, fmt, dtype, None)
                for mode in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
                    gl.glTexParameteri(gl.GL_TEXTURE_2D, mode, gl.GL_NEAREST)
                gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, attachment, gl.GL_TEXTURE_2D, tex, 0)
            if gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER) != gl.GL_FRAMEBUFFER_COMPLETE:
                raise RuntimeError("Incomplete visibility framebuffer")
            self.size_px = (w, h)

        def paintGL(self):
            frame = self.state.frame
            if frame is not None:
                painter = QtGui.QPainter(self)
                painter.drawImage(self.rect(), frame)
                painter.end()
            elif self.ready and self.state.accept(self.state.generation):
                try:
                    self.draw()
                except Exception as exc:
                    self.failed(exc)
                finally:
                    gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.defaultFramebufferObject())
                    gl.glUseProgram(0)
                    gl.glBindVertexArray(0)
                    gl.glDisable(gl.GL_DEPTH_TEST)

        def write_models(self, start, chunk):
            if len(chunk) == len(self.models):
                self.upload(2, chunk)
            else:
                target = gl.GL_SHADER_STORAGE_BUFFER
                gl.glBindBuffer(target, self.refinement.active.buffers[2])
                gl.glBufferSubData(target, start * chunk[0].nbytes, chunk.nbytes, chunk)

        def draw(self):
            if self.refinement.paint(self.state.generation):
                self.update()
            geometry = self.refinement.active
            vp, eye, w, h = self.camera()
            rows = (visible(self.boxes, vp) if self.cull else
                    np.arange(len(self.models), dtype=np.uint32))
            store.sync(self.write_models)
            self.rows.sync(rows, self.upload)
            for i, buf in enumerate(geometry.buffers):
                gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, i, buf)
            gl.glBindVertexArray(self.vao)
            gl.glBindBuffer(gl.GL_ELEMENT_ARRAY_BUFFER, geometry.buffers[1])
            gl.glViewport(0, 0, w, h)
            gl.glDisable(gl.GL_BLEND)
            gl.glDisable(gl.GL_CULL_FACE)
            gl.glDisable(gl.GL_SCISSOR_TEST)
            gl.glActiveTexture(gl.GL_TEXTURE0)
            self.targets(w, h)
            gl.glEnable(gl.GL_DEPTH_TEST)
            gl.glDepthMask(True)
            gl.glDepthFunc(gl.GL_LESS)
            gl.glClearBufferuiv(gl.GL_COLOR, 0, np.full(4, 0xffffffff, np.uint32))
            gl.glClearBufferfv(gl.GL_DEPTH, 0, np.ones(1, np.float32))
            first, second = self.programs
            gl.glUseProgram(first)
            gl.glUniformMatrix4fv(self.vp_first, 1, True, vp)
            if rows.size:
                gl.glDrawElementsInstanced(gl.GL_TRIANGLES, geometry.mesh.faces.size,
                                           gl.GL_UNSIGNED_INT, None, len(rows))
            gl.glDisable(gl.GL_DEPTH_TEST)
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.defaultFramebufferObject())
            gl.glBindTexture(gl.GL_TEXTURE_2D, self.textures[0])
            gl.glUseProgram(second)
            gl.glUniformMatrix4fv(self.vp_second, 1, True, vp)
            gl.glUniform3f(self.eye_location, *eye)
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
            self.setWindowTitle(f"Raster | {len(rows)}/{len(self.models)} instances | "
                                "Drag orbit • Right pan • Wheel zoom • F fit • C cull")

    window = Preview()
    window.show()
    return window
