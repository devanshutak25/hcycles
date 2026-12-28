"""Generation counters for preview reuse. Compare for equality, never ordering."""

from dataclasses import dataclass


def validate_generations(*values):
    # True and 1.0 compare equal to 1 but are not generation numbers.
    if any(type(value) is not int or value < 0 for value in values):
        raise ValueError("Every revision must be a nonnegative integer")


@dataclass(frozen=True, slots=True)
class HistoryRevision:
    """Global changes that invalidate correspondence even for the same hit.

    Advance camera on cuts or loss of pixel correspondence, light_layout on
    lighting changes. Geometry correspondence is checked per surface.
    """
    material: int
    light_layout: int
    camera: int = 0

    def __post_init__(self):
        validate_generations(self.material, self.light_layout, self.camera)
