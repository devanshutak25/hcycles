"""Fixed-shot, scene-linear Light Mixer preview. No training or host imports.

Capture unweighted beauty and additive group passes while the producer holds
them stable. Stamp each pass at production, including a new snapshot number
for every accumulation update within a sampling generation. Advance layout
for membership, emission or light transform changes. Only the preview weights
may vary without a new capture. Use on one thread, never for final output.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
import math

import numpy as np

from cycles_preview_revision import HistoryRevision, validate_generations

from cycles_lightmix_weights import preview_weights as _weights, valid_group as _valid_group


@dataclass(frozen=True)
class Revision:
    camera: int
    geometry: int
    material: int
    light_layout: int
    sampling_generation: int
    snapshot: int

    def __post_init__(self):
        validate_generations(self.camera, self.geometry, self.material,
                             self.light_layout, self.sampling_generation, self.snapshot)

    @property
    def history(self):
        """Sampling updates change the pass snapshot without moving a surface."""
        return HistoryRevision(self.material, self.light_layout, self.camera)


@dataclass(frozen=True, eq=False)
class Pass:
    revision: Revision
    pixels: np.ndarray


def _copy_pass(source, revision):
    if not isinstance(source, Pass) or source.revision != revision:
        raise ValueError("Pass does not belong to this snapshot")
    pixels = np.asarray(source.pixels)
    if (pixels.ndim != 3 or pixels.shape[2] not in (3, 4) or not pixels.size
            or pixels.dtype.kind != "f"):
        raise ValueError("Expected a nonempty floating-point H x W x RGB(A) pass")
    with np.errstate(over="raise"):
        result = pixels.astype(np.float32, copy=True)
    if not np.isfinite(result).all():
        raise ValueError("Nonfinite pass")
    result.flags.writeable = False
    return result


class PreviewCache:
    """One owned float32 snapshot. Failed preparation leaves the cache empty."""

    def __init__(self):
        self.clear()

    def clear(self):
        self._snapshot = None

    def prepare(self, revision, beauty, groups):
        """Supply a beauty Pass and a mapping from mixer names to Pass objects."""
        self.clear()
        if not isinstance(revision, Revision) or not isinstance(groups, Mapping) or not groups:
            raise ValueError("Expected a revision and named light groups")
        base = _copy_pass(beauty, revision)
        layers = {}
        for name, source in groups.items():
            if not _valid_group(name):
                raise ValueError("Invalid Light Mixer group")
            layer = _copy_pass(source, revision)
            if layer.shape[:2] != base.shape[:2]:
                raise ValueError("Pass dimensions differ")
            layers[name] = layer
        self._snapshot = revision, base, layers

    def preview(self, revision, weights=""):
        """Return a fresh image, or None on miss. Invalid edits raise an error."""
        if self._snapshot is None or revision != self._snapshot[0]:
            return None
        _, base, layers = self._snapshot
        edits = _weights(weights)
        unknown = edits.keys() - layers.keys()
        if unknown:
            raise ValueError(f"Missing light groups: {sorted(unknown)}")
        image = base.copy()
        rgb = image[..., :3]
        delta = None
        with np.errstate(over="raise", invalid="raise"):
            for name, weight in edits.items():
                if weight != 1:
                    if delta is None:
                        delta = np.empty_like(rgb)
                    np.multiply(weight - 1, layers[name][..., :3], out=delta)
                    rgb += delta
        return image


def break_even_edits(preparation, rerender, mix):
    """First positive n with preparation + n * mix <= n * rerender, else None.

    Use one time unit. Include incremental group capture and cache preparation
    up front, and comparable end-to-end per-edit costs for both paths.
    """
    if any(not math.isfinite(t) or t < 0 for t in (preparation, rerender, mix)):
        raise ValueError("Costs must be finite and nonnegative")
    # Avoid a spurious extra edit at decimal boundaries.
    setup, full, preview = (Fraction(str(t)) for t in (preparation, rerender, mix))
    if full <= preview:
        return 1 if full == preview and setup == 0 else None
    return max(1, math.ceil(setup / (full - preview)))
