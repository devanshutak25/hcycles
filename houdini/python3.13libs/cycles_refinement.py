"""UI-thread streaming for a coarse-to-full raster preview."""

from dataclasses import dataclass
from operator import index
from typing import NamedTuple


@dataclass(frozen=True)
class RefinementPolicy:
    """Opt in to a sampled first draw and bounded full-resolution transfers."""

    min_faces: int = 131072
    coarse_faces: int = 16384
    max_bytes: int = 4 << 20
    max_rows: int = 131072

    def __post_init__(self):
        for name in ("min_faces", "coarse_faces", "max_bytes", "max_rows"):
            value = index(getattr(self, name))
            if value < (32 if name == "max_bytes" else 1):
                raise ValueError(f"Invalid refinement budget: {name}")
            object.__setattr__(self, name, value)

    def select_coarse(self, mesh):
        """Sample equal intervals in face order. Scratch scales with the cap."""
        count = len(mesh.faces)
        if count < self.min_faces:
            return None
        import numpy as np
        from cycles_raster import Mesh

        # Even disconnected triangles must fit within half the full upload.
        vertex_bytes = mesh.vertices[0].nbytes
        triangle_bytes = 3 * vertex_bytes + mesh.faces[0].nbytes
        total = mesh.vertices.nbytes + mesh.faces.nbytes
        limit = min(self.coarse_faces, total // (2 * triangle_bytes), count // 2)
        if not limit:
            return None
        rows = (np.arange(limit, dtype=np.int64) * count + count // 2) // limit
        ids, inverse = np.unique(mesh.faces[rows].ravel(), return_inverse=True)
        vertices = mesh.vertices[ids]
        faces = inverse.reshape(-1, 3).astype(np.uint32)
        bounds = np.stack((vertices[:, :3].min(0), vertices[:, :3].max(0)))
        for array in (vertices, faces, bounds):
            array.flags.writeable = False
        return Mesh(vertices, faces, bounds)


class RefinementQueue:
    """Stage a single immutable snapshot in a separate pair of GL buffers.

    Draw the coarse mesh until advance returns True. Both meshes use the
    inspector's existing instance rows. Only vertex and face data are staged.
    Recreate the queue on a new context or mesh. A camera edit invalidates
    outstanding requests but leaves already staged geometry usable.

    The queue holds views of the source with constant bookkeeping space.
    Budget GPU storage for both complete meshes while streaming. The per-frame
    limits cover transfer bytes and rows submitted, not driver or draw time.
    """

    def __init__(self, mesh, *, max_bytes=4 << 20, max_rows=131072):
        self._arrays = (mesh.vertices, mesh.faces)
        self._max_bytes = index(max_bytes)
        self._max_rows = index(max_rows)
        for data in self._arrays:
            if (data.ndim != 2 or not data.size or data.flags.writeable
                    or not data.flags.c_contiguous):
                raise ValueError("Expected a contiguous, read-only raster snapshot")
            if self._max_bytes < data[0].nbytes or self._max_rows < 1:
                raise ValueError("Frame budget must fit at least one row of each array")
        self._generation = -1
        self._binding = 0
        self._row = 0
        self.remaining_bytes = sum(data.nbytes for data in self._arrays)

    def begin(self, generation):
        """Accept work for the latest camera. Older callbacks cannot rewind it."""
        self._generation = max(self._generation, index(generation))

    def current(self, generation):
        return self._generation >= 0 and generation == self._generation

    def advance(self, generation, upload):
        """Call once per paint with synchronous upload(binding, byte_offset, view).

        Submit at most two contiguous spans. An exception leaves the failing
        span pending for retry. Never expose a partial or stale result.
        """
        if not self.current(generation):
            return False
        available, rows = self._max_bytes, self._max_rows
        while self._binding < len(self._arrays):
            data = self._arrays[self._binding]
            stride = data[0].nbytes
            count = min(len(data) - self._row, rows, available // stride)
            if not count:
                return False
            chunk = data[self._row:self._row + count]
            upload(self._binding, self._row * stride, chunk)
            self.remaining_bytes -= chunk.nbytes
            available -= chunk.nbytes
            rows -= count
            self._row += count
            if self._row == len(data):
                self._binding += 1
                self._row = 0
            if generation != self._generation:
                return False
        return True


class DrawGeometry(NamedTuple):
    mesh: object
    buffers: tuple  # vertices, faces, instance transforms, visible rows


class MeshBuffers:
    """Own the preview's buffer names for one current GL context at a time.

    Call initialize on context creation, paint only for raster frames, and
    release before destruction. A replacement context always starts fresh.
    GL is supplied by the caller so importing this module needs no driver.
    """

    def __init__(self, gl, mesh, coarse=None, *, max_bytes=4 << 20, max_rows=131072,
                 policy=None):
        self._gl = gl
        self._mesh = mesh
        if policy is not None:
            if not isinstance(policy, RefinementPolicy):
                raise TypeError("Expected a RefinementPolicy")
            if coarse is None:
                coarse = policy.select_coarse(mesh)
            max_bytes, max_rows = policy.max_bytes, policy.max_rows
        self._coarse = coarse
        self._budget = dict(max_bytes=max_bytes, max_rows=max_rows)
        self._reset()

    def _reset(self):
        self.active = None
        self._pending = ()
        self._queue = None

    def initialize(self, generation):
        """Discard any lost context's names without deleting them in the new one."""
        self._reset()
        initial = self._mesh
        if self._coarse is not None:
            initial = self._coarse
            self._queue = RefinementQueue(self._mesh, **self._budget)
            self.begin(generation)
            self._first_paint = True
        gl = self._gl
        target = gl.GL_SHADER_STORAGE_BUFFER
        buffers = tuple(gl.glGenBuffers(4))
        try:
            for name, data in zip(buffers, (initial.vertices, initial.faces)):
                gl.glBindBuffer(target, name)
                gl.glBufferData(target, data.nbytes, data, gl.GL_STATIC_DRAW)
        except Exception:
            gl.glDeleteBuffers(4, list(buffers))
            raise
        self.active = DrawGeometry(initial, buffers)

    def begin(self, generation):
        if self._queue is not None:
            self._queue.begin(generation)

    def _stage(self, binding, offset, chunk):
        gl = self._gl
        if not self._pending:
            self._pending = tuple(gl.glGenBuffers(2))
        target = gl.GL_SHADER_STORAGE_BUFFER
        gl.glBindBuffer(target, self._pending[binding])
        if offset == 0:
            data = (self._mesh.vertices, self._mesh.faces)[binding]
            gl.glBufferData(target, data.nbytes, None, gl.GL_STATIC_DRAW)
        gl.glBufferSubData(target, offset, chunk.nbytes, chunk)

    def paint(self, generation):
        """Prepare active geometry for this draw. Return whether to repaint."""
        if self.active is None or self._queue is None or not self._queue.current(generation):
            return False
        if self._first_paint:
            self._first_paint = False
            return True
        if not self._queue.advance(generation, self._stage):
            return True

        old = self.active.buffers
        self.active = DrawGeometry(self._mesh, self._pending + old[2:])
        self._queue = None
        self._pending = old[:2]
        self._gl.glDeleteBuffers(2, list(self._pending))
        self._pending = ()
        return False

    def release(self):
        buffers = self._pending
        if self.active is not None:
            buffers += self.active.buffers
        if buffers:
            self._gl.glDeleteBuffers(len(buffers), list(buffers))
        self._reset()
