"""Opt-in preview priorities in scheduler pixel coordinates, independent of UI."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class FocusBox:
    """Pixel edges of a nonempty rectangle, with full priority inside."""
    left: float
    top: float
    right: float
    bottom: float

    def __post_init__(self):
        if not (all(map(isfinite, (self.left, self.top, self.right, self.bottom)))
                and self.left < self.right and self.top < self.bottom):
            raise ValueError("Expected finite, ordered box edges")


def _axis_weight(start, size, low, high, feather):
    """Mean of a trapezoid over one tile axis, integrating each linear ramp."""
    end = start + size
    area = max(0, min(end, high) - max(start, low))
    if feather:
        for near, far in ((low - end, low - start), (start - high, end - high)):
            a, b = max(0, near), min(feather, far)
            if a < b:
                area += (b - a) * (1 - (a / feather + b / feather) / 2)
    return min(1.0, max(0.0, area / size))


class FocusRegion:
    """One movable box per viewport. Replace on resize, like TileScheduler."""

    def __init__(self, scheduler, *, enabled=False, feather=0.0, box=None):
        if not isfinite(feather) or feather < 0:
            raise ValueError("Expected finite nonnegative feather in pixels")
        if box is not None and not (0 <= box.left < box.right <= scheduler.width
                                    and 0 <= box.top < box.bottom <= scheduler.height):
            raise ValueError("Box must fit the viewport")
        self._scheduler = scheduler
        self._feather = feather
        self._box = box
        self._drag = None
        self._enabled = enabled

    @property
    def box(self):
        return self._box

    def set_enabled(self, enabled):
        if not enabled:
            self.cancel()
        self._enabled = enabled

    def clear(self):
        self._drag = self._box = None

    def cancel(self):
        """Restore the pre-press box on Escape or lost pointer capture."""
        if self._drag is not None:
            self._box = self._drag[2]
            self._drag = None

    def pointer(self, event, x, y):
        """Return whether a primary press, move or release was consumed."""
        if event not in ("press", "move", "release"):
            raise ValueError("Unknown pointer event")
        if not self._enabled or not (isfinite(x) and isfinite(y)):
            return False
        width, height = self._scheduler.width, self._scheduler.height
        if event == "press":
            if self._drag or not (0 <= x <= width and 0 <= y <= height):
                return False
            box = self._box
            moving = (box is not None and box.left <= x <= box.right
                      and box.top <= y <= box.bottom)
            self._drag = (x, y, box, moving)
            return True
        if self._drag is None:
            return False
        ox, oy, box, moving = self._drag
        if moving:
            dx = max(-box.left, min(width - box.right, x - ox))
            dy = max(-box.top, min(height - box.bottom, y - oy))
            self._box = FocusBox(box.left + dx, box.top + dy,
                                 box.right + dx, box.bottom + dy)
        else:
            x, y = min(width, max(0, x)), min(height, max(0, y))
            self._box = (FocusBox(min(ox, x), min(oy, y), max(ox, x), max(oy, y))
                         if ox != x and oy != y else box)
        if event == "release":
            self._drag = None
        return True

    def weights(self):
        """Return additive priority hints in tiles order. Zero means no boost."""
        tiles = self._scheduler.tiles
        box = self._box
        if not self._enabled or box is None:
            return [0.0] * len(tiles)
        return [_axis_weight(x, w, box.left, box.right, self._feather)
                * _axis_weight(y, h, box.top, box.bottom, self._feather)
                for x, y, w, h in tiles]

    def multipliers(self, boost=3.):
        """Use as sample_frame focus_weights with perceptual=True."""
        if not isfinite(boost) or boost < 0:
            raise ValueError("Expected a finite nonnegative focus boost")
        return [1. + boost * weight for weight in self.weights()]
