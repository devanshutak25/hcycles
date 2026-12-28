"""Optional two-frame preview blend. Only raw observations enter history."""
from dataclasses import dataclass
from math import isfinite

from cycles_surface_history import Hit, lookup


@dataclass(frozen=True, slots=True)
class Observation:
    """One raw linear RGB sample. None means unmeasured, including spatial fills."""
    hit: Hit | None
    measured_rgb: tuple[float, float, float] | None

    def __post_init__(self):
        rgb = self.measured_rgb
        if rgb is not None and (not isinstance(rgb, tuple) or len(rgb) != 3
                                or not all(isfinite(c) for c in rgb)):
            raise ValueError("expected a finite RGB tuple or None")


@dataclass(frozen=True, slots=True)
class Preview:
    current: Observation
    display_rgb: tuple[float, float, float] | None
    history_weight: float


def blend(current, previous=None, *, enabled=False, confidence=1.0,
          cut=False, weights=None, chart=None):
    """Blend two measured observations at a candidate correspondence.

    Confidence describes trust in the prior. Pass the previous raw observation,
    never a Preview. Retain result.current for the next frame, even on a miss.
    """
    rgb = current.measured_rgb
    fresh = Preview(current, rgb, 0.0)
    if not enabled or cut or rgb is None or previous is None:
        return fresh
    if type(confidence) not in (float, int) or not 0 <= confidence <= 1:
        raise ValueError("expected confidence in [0, 1]")
    old = previous.measured_rgb
    if not confidence or old is None:
        return fresh
    # Legacy pairs without stamps can match in lookup, but cannot establish
    # that history is safe for accumulation.
    for hit in (current.hit, previous.hit):
        if hit is None or hit.revision is None or hit.temporal is None:
            return fresh
    if lookup(current.hit, previous.hit, weights, chart) is None:
        return fresh

    # Check channels separately so a bright channel cannot hide a color shift.
    # The absolute floor limits sensitivity to noise near black.
    error = max(abs(a - b) / max(0.04, abs(a), abs(b)) for a, b in zip(rgb, old))
    if error >= 0.25:
        return fresh
    weight = 0.5 * confidence * (1 - error / 0.25)
    display = tuple(a + weight * (b - a) for a, b in zip(rgb, old))
    return Preview(current, display, weight)
