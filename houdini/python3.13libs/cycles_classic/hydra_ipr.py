# SPDX-License-Identifier: Apache-2.0
"""Main-thread, panel-owned Hydra session. No application-wide GL state."""
from contextlib import contextmanager

from PySide6 import QtGui, QtOpenGL
from pxr import Gf, Usd, UsdGeom, UsdImagingGL

from .events import SceneEvents

_GL_COLOR_BUFFER_BIT = 0x4000
_GL_DEPTH_BUFFER_BIT = 0x0100


def solaris_stage(node, camera):
    """Detach from the shared LOP stage before releasing the cook lock."""
    if node is None or node.type().category().name() != "Lop":
        raise ValueError("Choose a Solaris LOP to preview.")
    source = node.stage()
    if source is None:
        raise ValueError("The selected LOP has no cooked stage.")
    stage = Usd.Stage.Open(source.Flatten())
    # Prefer the stage-selected render product over traversal order.
    path = stage.GetMetadata("renderSettingsPrimPath")
    settings = stage.GetPrimAtPath(path) if path else None
    if not settings:
        settings = next((p for p in stage.Traverse() if p.GetTypeName() == "RenderSettings"), None)
    width, height = 1280, 720
    if settings:
        size = settings.GetAttribute("resolution").Get()
        if size and min(size) > 0:
            width, height = size
        cameras = settings.GetRelationship("camera").GetForwardedTargets()
        if not camera and cameras:
            camera = str(cameras[0])
    if not camera:
        camera = next((str(p.GetPath()) for p in stage.Traverse() if p.IsA(UsdGeom.Camera)), "")
    if not camera or not UsdGeom.Camera.Get(stage, camera):
        raise ValueError("Enter a USD camera path on this stage.")
    import hou
    from .cop_textures import bake_preview_inputs
    bake_preview_inputs(stage, hou.frame())
    return stage, camera, width, height


class Session:
    def __init__(self, hou, roots, snapshot, publish, settings, aov):
        fmt = QtGui.QSurfaceFormat()
        fmt.setVersion(4, 5)
        fmt.setProfile(QtGui.QSurfaceFormat.OpenGLContextProfile.CompatibilityProfile)
        self.ctx = QtGui.QOpenGLContext()
        self.ctx.setFormat(fmt)
        if not self.ctx.create():
            raise RuntimeError("OpenGL context creation failed")
        self.surface = QtGui.QOffscreenSurface()
        self.surface.setFormat(self.ctx.format())
        self.surface.create()
        if not self.surface.isValid():
            raise RuntimeError("Cannot create an offscreen IPR surface")
        self.engine = self.fbo = self.stage = None
        self.snapshot, self.publish = snapshot, publish
        self.hou = hou
        self.active = False
        self.closed = self.busy = False
        self.linear = False
        self.readback_warning = ""
        self.last = None
        self.events = SceneEvents(hou, roots, lambda: (), complete=True)
        self.frame = None
        self.submitting = False
        self.has_preview = False
        try:
            with self.current():
                self.engine = UsdImagingGL.Engine()
                if not self.engine.SetRendererPlugin("HdCyclesPlugin"):
                    raise RuntimeError("Cycles Hydra delegate unavailable")
                self.engine.SetRendererSetting("houdini:viewport", 1)
                for key, value in settings.items():
                    self.engine.SetRendererSetting(key, value)
                if aov != "color" and not self.engine.SetRendererAov(aov):
                    raise ValueError(f"Unsupported Cycles pass {aov}")
                self.params = UsdImagingGL.RenderParams()
                try:
                    import numpy as np
                    from OpenGL import GL
                    self.gl, self.np = GL, np
                    self.params.colorCorrectionMode = "disabled"
                    self.linear = True
                except (ImportError, AttributeError, TypeError, RuntimeError) as error:
                    self.readback_warning = str(error)
                self.params.clearColor = Gf.Vec4f(0, 0, 0, 1)
        except Exception:
            self.close()
            raise

    @contextmanager
    def current(self):
        previous = QtGui.QOpenGLContext.currentContext()
        surface = previous.surface() if previous else None
        if not self.ctx.makeCurrent(self.surface):
            raise RuntimeError("Cannot activate the Cycles IPR context")
        try:
            yield
        finally:
            self.ctx.doneCurrent()
            if previous and surface:
                previous.makeCurrent(surface)

    @contextmanager
    def _operation(self):
        # Houdini cooks and renderer calls can service nested Qt events.
        self.busy = True
        try:
            yield
        finally:
            self.busy = False
            if self.closed:
                self._dispose()

    def update(self, *, force=False):
        if self.closed or self.busy:
            return False
        with self._operation():
            return self._update(force)

    def _update(self, force):
        revision = self.events.revision()
        frame = self.hou.frame()
        if self.closed:
            return False
        if not force and self.stage is not None:
            if revision is not None and revision == self.last:
                return False
            if revision is None and frame == self.frame:
                return False
        stage, camera, width, height = self.snapshot()
        # A cook can service Qt events and close the panel.
        if self.closed:
            return False
        with self.current():
            if self.stage is None:
                self.stage = stage
            else:
                self.stage.GetRootLayer().TransferContent(stage.GetRootLayer())
            if not self.fbo or (self.fbo.width(), self.fbo.height()) != (width, height):
                self.fbo = self.make_buffer(width, height)
                self.engine.SetRenderBufferSize(Gf.Vec2i(width, height))
                self.engine.SetRenderViewport(Gf.Vec4d(0, 0, width, height))
            self.engine.SetCameraPath(camera)
            self.frame = frame
            self.params.frame = Usd.TimeCode(self.frame)
        if self.closed:
            return False
        self.last = revision
        self.submitting = True
        self.active = True
        return True

    def make_buffer(self, width, height):
        fmt = QtOpenGL.QOpenGLFramebufferObjectFormat()
        fmt.setAttachment(QtOpenGL.QOpenGLFramebufferObject.Attachment.CombinedDepthStencil)
        if self.linear:
            try:
                fmt.setInternalTextureFormat(int(self.gl.GL_RGBA16F))
                fbo = QtOpenGL.QOpenGLFramebufferObject(width, height, fmt)
                if fbo.isValid():
                    return fbo
                self.readback_warning = "Floating-point framebuffer unavailable."
                del fbo
            except (RuntimeError, TypeError, AttributeError) as error:
                self.readback_warning = str(error)
            self.linear = False
            fmt.setInternalTextureFormat(int(self.gl.GL_RGBA8))
        fbo = QtOpenGL.QOpenGLFramebufferObject(width, height, fmt)
        if not fbo.isValid():
            raise RuntimeError("Invalid IPR framebuffer. Reduce preview size.")
        return fbo

    def readback(self):
        if self.linear:
            try:
                gl = self.gl
                width, height = self.fbo.width(), self.fbo.height()
                rgba = self.np.empty((height, width, 4), dtype=self.np.float32)
                # Hydra may change the read target and pixel pack state. This
                # context belongs exclusively to this session.
                if not self.fbo.bind():
                    raise RuntimeError("Cannot rebind the preview framebuffer.")
                gl.glBindBuffer(gl.GL_PIXEL_PACK_BUFFER, 0)
                gl.glReadBuffer(gl.GL_COLOR_ATTACHMENT0)
                gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 4)
                gl.glPixelStorei(gl.GL_PACK_ROW_LENGTH, 0)
                gl.glPixelStorei(gl.GL_PACK_SKIP_PIXELS, 0)
                gl.glPixelStorei(gl.GL_PACK_SKIP_ROWS, 0)
                gl.glReadPixels(0, 0, width, height, gl.GL_RGBA, gl.GL_FLOAT, rgba)
                return rgba[::-1]
            except Exception as error:
                self.readback_warning = str(error)
                self.linear = False
        return self.fbo.toImage().convertToFormat(QtGui.QImage.Format.Format_RGBA8888)

    def set_aov(self, token):
        """Let the existing delegate switch outputs without rebuilding the stage."""
        if self.closed or self.busy:
            raise RuntimeError("Cannot change the pass while the session is busy")
        with self._operation(), self.current():
            if not self.engine.SetRendererAov(token):
                raise ValueError(f"Unsupported Cycles pass {token}")
        self.active = self.stage is not None
        self.submitting = self.active
        self.has_preview = False

    def _superseded(self, live):
        if self.closed:
            return True
        if not live:
            return False
        if self.last is None:
            return self.frame != self.hou.frame() or self.closed
        return self.events.revision() != self.last or self.closed

    def pump(self, *, live=True, converged_only=False):
        # The panel draws more often than it snapshots. Never submit, read
        # back or display an obsolete live frame between scene scans.
        if not self.active or self.busy:
            return
        with self._operation():
            if self._superseded(live):
                return
            with self.current():
                if not self.fbo.bind():
                    raise RuntimeError("Cannot bind IPR framebuffer")
                try:
                    # Hydra composites against the destination depth. An
                    # uninitialized or previous depth can reject all geometry.
                    # Qt provides GL functions even in the 8-bit fallback.
                    gl = self.ctx.functions()
                    gl.glViewport(0, 0, self.fbo.width(), self.fbo.height())
                    gl.glClearColor(0., 0., 0., 0.)
                    gl.glClear(_GL_COLOR_BUFFER_BIT | _GL_DEPTH_BUFFER_BIT)
                    self.engine.Render(self.stage.GetPseudoRoot(), self.params)
                    if self._superseded(live):
                        return
                    done = self.engine.IsConverged()
                    if self.closed or (converged_only and not done):
                        return
                    if self.submitting:
                        self.submitting = False
                        # The first asynchronous submission can still contain
                        # an empty buffer or the previous pass.
                        if not done:
                            return
                    image = self.readback()
                finally:
                    self.fbo.release()
            if not self._superseded(live):
                # During device startup Hydra can return the cleared FBO for
                # several ticks. Always deliver a genuinely transparent final.
                if not self.has_preview and not done and self.linear and not image.any():
                    return
                self.active = not done
                self.has_preview = True
                self.publish(image, done)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.active = False
        try:
            self.events.close()
        finally:
            if not self.busy:
                self._dispose()

    def _dispose(self):
        # Release GL resources only after an in-flight render unbinds its FBO.
        try:
            with self.current():
                self.engine = self.fbo = self.stage = None
        finally:
            self.surface.destroy()
