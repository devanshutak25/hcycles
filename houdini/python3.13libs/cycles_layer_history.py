"""Preview-only, fixed-view history study. No renderer or reservoir integration."""

from dataclasses import dataclass
from math import isfinite
from struct import Struct
from typing import NamedTuple

from cycles_preview_revision import HistoryRevision


class Hit(NamedTuple):
    """Nearest visible surface point and independently sampled scalar radiance."""
    surface: int
    depth: float
    value: float


@dataclass(slots=True)
class Metrics:
    visible: int = 0
    front_hits: int = 0
    layer_hits: int = 0
    reveals: int = 0
    resets: int = 0

    @property
    def reuse_rate(self):
        return (self.front_hits + self.layer_hits) / self.visible if self.visible else 0.0


# Frame zero marks an empty record. No per-pixel Python objects are retained.
_RECORD = Struct("<QQdd")


class LayerHistory:
    """Store one front and, if the budget fits, one hidden record per pixel.

    The cap covers packed history payload only. Advance camera_revision on cuts
    or changes to pixel correspondence. Depth tolerance is absolute in scene units.
    """

    def __init__(self, pixels, byte_cap, *, max_age=4, tolerance=1e-5):
        if pixels <= 0 or max_age < 1 or not isfinite(tolerance) or tolerance < 0:
            raise ValueError("invalid history dimensions, age or tolerance")
        stride = pixels * _RECORD.size
        if byte_cap < stride:
            raise ValueError("budget cannot fit front layer")
        self.layers = 2 if byte_cap >= 2 * stride else 1
        self._stride = stride
        self._data = bytearray(stride * self.layers)
        self._pixels = pixels
        self._max_age = max_age
        self._tol = tolerance
        self._frame = 0
        self._revision = None
        self._first_valid = 1
        self.metrics = Metrics()

    @property
    def history_bytes(self):
        return len(self._data)

    def advance(self, visible, *, material_revision, light_revision, camera_revision=0):
        """Return prior values or None per pixel, then retain fresh samples.

        Supply a flat sequence of Hit or None (no reliable visibility).
        Revisions are global integer generation numbers. Never feed reused
        values back as fresh samples.
        """
        if len(visible) != self._pixels:
            raise ValueError("frame size changed")
        for hit in visible:
            if hit is not None and not (
                isinstance(hit.surface, int) and 0 <= hit.surface < 2**64
                and isfinite(hit.depth) and hit.depth > 0 and isfinite(hit.value)
            ):
                raise ValueError("invalid visible sample")

        revision = HistoryRevision(material_revision, light_revision, camera_revision)
        self._frame += 1
        if self._revision != revision:
            if self._revision is not None:
                self.metrics.resets += 1
            self._revision = revision
            self._first_valid = self._frame
        oldest = max(self._first_valid, self._frame - self._max_age)
        result = [None] * self._pixels
        for i, hit in enumerate(visible):
            offset = i * _RECORD.size
            if hit is None:
                for layer in range(self.layers):
                    _RECORD.pack_into(self._data, offset + layer * self._stride, 0, 0, 0, 0)
                continue

            self.metrics.visible += 1
            front = _RECORD.unpack_from(self._data, offset)
            if front[0] >= oldest:
                if front[1] == hit.surface and abs(front[2] - hit.depth) <= self._tol:
                    result[i] = front[3]
                    self.metrics.front_hits += 1
                elif hit.depth > front[2] + self._tol:
                    self.metrics.reveals += 1

            if self.layers == 2:
                back_offset = offset + self._stride
                back = _RECORD.unpack_from(self._data, back_offset)
                if (result[i] is None and back[0] >= oldest and back[1] == hit.surface
                        and abs(back[2] - hit.depth) <= self._tol):
                    result[i] = back[3]
                    self.metrics.layer_hits += 1

                # Keep the nearest previously observed point strictly behind
                # this hit. Never refresh its age while it is occluded.
                hidden = (0, 0, 0, 0)
                for record in (front, back):
                    if (record[0] >= oldest and record[1] != hit.surface
                            and record[2] > hit.depth + self._tol
                            and (not hidden[0] or record[2] < hidden[2])):
                        hidden = record
                _RECORD.pack_into(self._data, back_offset, *hidden)
            _RECORD.pack_into(self._data, offset, self._frame, *hit)
        return result
