"""Per-view interactive preview sizing. No renderer or UI dependencies."""

from math import isfinite, isqrt
from operator import index


def _positive(value):
    value = index(value)
    if value <= 0:
        raise ValueError("Expected a positive integer")
    return value


class PreviewResolution:
    """Feed one completed preview time per request on the owning thread."""

    def __init__(self, *, enabled=False, target_ms=33., max_pixels=None, alignment=8):
        if not isfinite(target_ms) or target_ms <= 0:
            raise ValueError("Expected a finite positive latency target")
        self.enabled = enabled
        self.target_ms = target_ms
        self.max_pixels = None if max_pixels is None else _positive(max_pixels)
        self.alignment = _positive(alignment)
        self._reset(None)

    def _reset(self, viewport):
        self._viewport = viewport
        self._quarters = 2
        self._vote = 0

    def _observe(self, elapsed_ms):
        if elapsed_ms is None:
            return
        if not isfinite(elapsed_ms) or elapsed_ms < 0:
            raise ValueError("Expected a finite nonnegative preview time")
        ratio = elapsed_ms / self.target_ms
        vote = -1 if ratio > 1.1 else 1 if ratio < .8 else 0
        if vote and vote == self._vote:
            self._quarters = min(4, max(1, self._quarters + vote))
            self._vote = 0
        else:
            self._vote = vote

    def size(self, width, height, *, elapsed_ms=None, final=False):
        """Return preview dimensions, or exact output size for a final request.

        Resize discards the previous viewport's measurement. Alignment yields
        to a hard pixel limit when even a single aligned block cannot fit.
        """
        viewport = _positive(width), _positive(height)
        if final or not self.enabled:
            self._reset(None)
            return viewport
        if viewport != self._viewport:
            self._reset(viewport)
        else:
            self._observe(elapsed_ms)

        w, h = viewport
        cap = min(self.max_pixels or w * h, w * h)
        block = self.alignment
        if block * block > cap:
            block = 1

        def axis(length, other):
            # Clamp long, narrow previews to leave room for one short block.
            limit = min(isqrt(cap * length // other), cap // min(block, other))
            step = block if length >= block else 1
            return max(1, limit * self._quarters // (4 * step)) * step

        return axis(w, h), axis(h, w)
