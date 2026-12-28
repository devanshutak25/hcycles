"""Scalar indirect preview for unit diffuse receivers with a common normal.

The caller places probes and supplies first-hit samples and exact segment
visibility. No host dependencies, tracing, or persistent scene references.
"""
from math import dist, isfinite


def _point(xyz):
    x, y, z = xyz
    point = float(x), float(y), float(z)
    if not all(map(isfinite, point)):
        raise ValueError("expected a finite position")
    return point


class BandedProbes:
    """One fixed slot array. The first near_slots entries cover [0, split).

    Far entries cover [split, infinity], including environment misses.
    Use a coarser placement for far slots if desired. Call reset on cuts
    and geometry, material or lighting edits, before accepting new samples.
    """

    def __init__(self, capacity, near_slots, split, max_reach):
        if not isinstance(near_slots, int) or not 0 < near_slots < capacity:
            raise ValueError("each band needs at least one slot")
        if not all(isfinite(v) and v > 0 for v in (split, max_reach)):
            raise ValueError("expected positive finite distances")
        self._slots = [None] * capacity
        self._near = near_slots
        self._split = split
        self._reach = max_reach
        self.generation = 0

    def reset(self):
        """Invalidate both bands and return the new update token."""
        self.generation += 1
        for i in range(len(self._slots)):
            self._slots[i] = None
        return self.generation

    def update(self, generation, slot, position, samples):
        """Replace one slot from (hit distance, cosine-weighted estimator) pairs.

        For cosine-sampled directions the estimator is incident radiance.
        Include all directions, even zero contributions. False means stale.
        """
        if generation != self.generation:
            return False
        if not 0 <= slot < len(self._slots):
            raise IndexError(slot)
        point = _point(position)
        near = slot < self._near
        count = 0
        mean = 0.0
        for distance, value in samples:
            if not distance >= 0 or not isfinite(value) or value < 0:
                raise ValueError("invalid diffuse sample")
            count += 1
            # Normalize by all samples so adding the bands preserves energy.
            contribution = value if (distance < self._split) == near else 0.0
            mean += (contribution - mean) / count
        if not count:
            raise ValueError("empty sample batch")
        if generation != self.generation:
            return False
        self._slots[slot] = point, mean
        return True

    def lookup(self, position, visible):
        """Sum nearest visible values per band, or None for incomplete support.

        visible(probe, receiver) must test the current unobstructed segment.
        max_reach limits spatial reuse independently of ray hit distance.
        """
        receiver = _point(position)
        best = [float("inf")] * 2
        values = [None, None]
        for i, entry in enumerate(self._slots):
            if entry is None:
                continue
            point, value = entry
            band = int(i >= self._near)
            d = dist(point, receiver)
            if d <= self._reach and d < best[band] and visible(point, receiver):
                best[band] = d
                values[band] = value
        return None if None in values else sum(values)
