"""Native-resolution sparse preview experiment. Never use fills as measured AOVs.

Use sample_frame with one persistent TileScheduler per viewport. Only dispatch
fairness survives between frames. Supply buffer acquisition time as upstream_ms.
"""

from dataclasses import dataclass
from operator import index
from time import perf_counter

import numpy as np


def validity_mask(width, height, indices):
    """Mark completed local row-major indices, independent of radiance."""
    width, height = index(width), index(height)
    if min(width, height) <= 0:
        raise ValueError("Expected positive dimensions")
    mask = np.zeros((height, width), dtype=bool)
    for i in indices:
        i = index(i)
        if not 0 <= i < mask.size:
            raise IndexError(i)
        mask.flat[i] = True
    return mask


def _neighbors():
    for axis in (0, 1):
        a, b = [slice(None)] * 2, [slice(None)] * 2
        a[axis], b[axis] = slice(None, -1), slice(1, None)
        yield tuple(a), tuple(b)


class Guides:
    """Prepare HxW linear depth, shadow visibility and glossy intensity maps.

    Optional integer surface IDs enforce hard boundaries. Depth must be finite
    and nonnegative. Give sky a distinct surface ID when using a depth sentinel.
    """

    def __init__(self, depth, shadow, glossy, surface=None):
        start = perf_counter()
        depth, shadow, glossy = (np.asarray(v, dtype=float) for v in (depth, shadow, glossy))
        self.shape = depth.shape
        if depth.ndim != 2 or not depth.size:
            raise ValueError("Expected nonempty HxW guides")
        for v in (depth, shadow, glossy):
            if v.shape != self.shape or not np.isfinite(v).all() or (v < 0).any():
                raise ValueError("Expected matching finite nonnegative guides")
        if (shadow > 1).any():
            raise ValueError("Shadow visibility must be in [0, 1]")
        if surface is not None:
            surface = np.asarray(surface)
            if surface.shape != self.shape or surface.dtype.kind not in 'iu':
                raise ValueError("Expected matching integer surface IDs")

        # Compress HDR highlights so one hot pixel cannot dominate every edge.
        highlight = glossy / (1 + glossy)
        edge = np.zeros(self.shape)
        self._weights = []
        for a, b in _neighbors():
            contrast = np.abs(shadow[a] - shadow[b])
            np.maximum(edge[a], contrast, out=edge[a])
            np.maximum(edge[b], contrast, out=edge[b])

            # Provisional cutoffs per adjacent pair. Zero weight stops propagation.
            dz = np.abs(depth[a] - depth[b]) / np.maximum(1e-8, np.maximum(depth[a], depth[b]))
            dh = np.abs(highlight[a] - highlight[b])
            weight = np.maximum(0, 1 - np.maximum.reduce((dz / .05, contrast / .25, dh / .25)))
            if surface is not None:
                weight[surface[a] != surface[b]] = 0
            self._weights.append(weight)
        self._priority = edge + highlight
        self.guide_seconds = perf_counter() - start

    def tile_importance(self, tiles):
        """Blend peak and mean shadow-edge/highlight response, scaled to [0, 1]."""
        scores = []
        for x, y, w, h in tiles:
            tile = self._priority[y:y + h, x:x + w]
            scores.append((tile.max() + tile.mean()) / 4)
        return scores

    def pixel_order(self, x=0, y=0, width=None, height=None):
        """Return a complete local permutation, breaking ties in scan order."""
        h, w = self.shape
        x, y = index(x), index(y)
        width = w - x if width is None else index(width)
        height = h - y if height is None else index(height)
        if min(x, y) < 0 or min(width, height) <= 0 or x + width > w or y + height > h:
            raise ValueError("Tile outside guide bounds")
        tile = self._priority[y:y + height, x:x + width]
        return tuple(np.argsort(-tile, axis=None, kind="stable").tolist())

    def reconstruct(self, rgb, valid, radius=2, *, deadline=None, clock=perf_counter):
        """Return preview RGB and resolved mask. Keep valid for scheduling.

        Each synchronous step travels one four-connected pixel. Unsupported
        pixels remain zero with resolved=False. Missing RGB may contain NaNs.
        """
        rgb, valid = np.asarray(rgb, dtype=float), np.asarray(valid)
        radius = index(radius)
        if rgb.shape != self.shape + (3,) or valid.shape != self.shape or valid.dtype != bool:
            raise ValueError("Expected HxWx3 RGB and HxW boolean validity")
        if radius < 0 or not np.isfinite(rgb[valid]).all():
            raise ValueError("Expected nonnegative radius and finite measured RGB")
        resolved = valid.copy()
        out = np.where(valid[..., None], rgb, 0.)
        for _ in range(radius):
            if (deadline is not None and clock() >= deadline) or resolved.all():
                break
            total = np.zeros(self.shape)
            accum = np.zeros_like(out)
            for (a, b), weight in zip(_neighbors(), self._weights):
                for dst, src in ((a, b), (b, a)):
                    contribution = weight * (resolved[src] & ~resolved[dst])
                    total[dst] += contribution
                    accum[dst] += contribution[..., None] * out[src]
            fill = total > 0
            if not fill.any():
                break
            out[fill] = accum[fill] / total[fill, None]
            resolved |= fill
        return out, resolved


@dataclass(frozen=True)
class FrameResult:
    """Only counts > 0 identify measurements. Resolved also includes fills."""

    rgb: np.ndarray
    counts: np.ndarray
    resolved: np.ndarray
    elapsed_ms: float

    @property
    def valid(self):
        return self.counts > 0


def sample_frame(scheduler, sample, depth, shadow, glossy, *, ray_budget,
                 time_budget_ms, surface=None, reprojected_depth=None, motion=None,
                 camera_cut=False, lighting_changed=False, upstream_ms=0.,
                 reconstruction_ms=0., radius=2, clock=perf_counter,
                 perceptual=False, tile_variance=None, ray_cost=None, focus_weights=None):
    """Sample fresh HxW guides and return a reconstructed FrameResult.

    sample(tuple_of_global_indices) returns one finite RGB triple per index,
    in order. Calls are synchronous and all-or-error. Repeated hits are averaged.
    Optional history is HxW linear depth and HxWx2 pixel motion. Omit both
    for uniform tile service by default. Set perceptual=True to prioritize
    shadow edges and highlights. Optional flat arrays in scheduler.tiles order
    give nonnegative variance, positive cost per ray and nonnegative focus
    multipliers. Cuts and lighting changes bypass all tile prioritization.

    One clock (seconds) covers preparation through reconstruction. Reserve
    reconstruction_ms at the end of the budget for filling. Running operations
    cannot be preempted. Late batches are retained, late fills are skipped.
    """
    start = clock()
    deadline = scheduler._deadline(ray_budget, time_budget_ms, upstream_ms, start)
    radius = index(radius)
    if radius < 0 or not np.isfinite(reconstruction_ms) or reconstruction_ms < 0:
        raise ValueError("Expected nonnegative radius and finite nonnegative reserve")
    stop = deadline - reconstruction_ms / 1000
    shape = scheduler.height, scheduler.width
    rgb = np.zeros(shape + (3,))
    counts = np.zeros(shape, dtype=np.int64)
    guides = None
    if ray_budget and clock() < stop:
        depth = np.asarray(depth, dtype=float)
        guides = Guides(depth, shadow, glossy, surface)
        if guides.shape != shape:
            raise ValueError("Guide and scheduler resolution differ")
        scores = None
        uniform = camera_cut or lighting_changed or (reprojected_depth is None and motion is None)
        if not uniform and clock() < stop:
            old = np.asarray(reprojected_depth, dtype=float)
            flow = np.asarray(motion, dtype=float)
            if old.shape != shape or flow.shape != shape + (2,):
                raise ValueError("Expected HxW history and HxWx2 motion")
            scores = scheduler.priorities(depth.ravel(), old.ravel(), flow.reshape(-1, 2))
        adaptive = perceptual or any(v is not None for v in (tile_variance, ray_cost, focus_weights))
        if adaptive and not (camera_cut or lighting_changed) and clock() < stop:
            scores = scheduler.allocation_scores(
                scores, importance=guides.tile_importance(scheduler.tiles) if perceptual else None,
                tile_variance=tile_variance, ray_cost=ray_cost, focus_weights=focus_weights)
            uniform = False
        pixels = rgb.reshape(-1, 3)
        hits = counts.ravel()
        for batch in scheduler._dispatch(scores, ray_budget, stop, uniform, clock, guides):
            values = np.asarray(sample(batch), dtype=float)
            if values.shape != (len(batch), 3) or not np.isfinite(values).all():
                raise ValueError("Expected one finite RGB triple per dispatched pixel")
            # Each batch is a slice of a permutation, unique within this call.
            ids = list(batch)
            hits[ids] += 1
            pixels[ids] += (values - pixels[ids]) / hits[ids, None]

    resolved = counts > 0
    if guides is not None and radius and clock() < deadline and resolved.any():
        rgb, resolved = guides.reconstruct(rgb, resolved, radius, deadline=deadline, clock=clock)
    return FrameResult(rgb, counts, resolved, upstream_ms + (clock() - start) * 1000)
