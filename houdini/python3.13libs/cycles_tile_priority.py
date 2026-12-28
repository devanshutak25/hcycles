"""Preview-only primary sample scheduling. No renderer or host dependencies.

Keep one scheduler per viewport, replacing it on resize. Consume schedule()
synchronously and finish each yielded batch before requesting the next one.
For an end-to-end preview use cycles_sparse_guides.sample_frame. Low-level
schedule() covers scheduling and caller work between yields only.
"""
from collections import deque
from dataclasses import dataclass
import heapq
import math
from time import monotonic


@dataclass(frozen=True)
class TileWork:
    x: int
    y: int
    width: int
    height: int
    offset: int  # first pixel in row-major order within the clipped tile
    count: int   # one primary sample per consecutive pixel


class TileScheduler:
    def __init__(self, width, height, tile_size=16):
        if any(type(n) is not int or n <= 0 for n in (width, height, tile_size)):
            raise ValueError("Expected positive integer dimensions and tile size")
        self.width, self.height, self.tile_size = width, height, tile_size
        self.tiles = [(x, y, min(tile_size, width - x), min(tile_size, height - y))
                      for y in range(0, height, tile_size)
                      for x in range(0, width, tile_size)]
        self._coverage = deque(range(len(self.tiles)))
        self._offset = [0] * len(self.tiles)
        self._priority_turn = True

    def priorities(self, depth, reprojected_depth, motion):
        """Score flat row-major guides in [0, 1], one score per tile.

        Both depths must be linear and in the current camera's coordinates.
        Use +inf for sky, NaN for missing history and (dx, dy) in pixels for
        motion. A peak term keeps thin silhouettes visible in the ranking.
        """
        if any(len(a) != self.width * self.height
               for a in (depth, reprojected_depth, motion)):
            raise ValueError("Expected one guide value per viewport pixel")
        scores = []
        for x, y, w, h in self.tiles:
            total = peak = 0.0
            for row in range(y, y + h):
                start = row * self.width + x
                for i in range(start, start + w):
                    z, old = depth[i], reprojected_depth[i]
                    dx, dy = motion[i]
                    if z == old == math.inf:
                        change = 0.0
                    elif z > 0 and old > 0 and math.isfinite(max(z, old)):
                        # Saturate at 5% relative depth disagreement.
                        change = min(1.0, 20 * abs(z - old) / max(z, old))
                    else:
                        change = 1.0
                    speed = min(1.0, math.hypot(dx, dy) / self.tile_size)
                    value = change + (1 - change) * 0.5 * speed
                    peak = max(peak, value)
                    total += value
            scores.append((peak + total / (w * h)) / 2)
        return scores

    def allocation_scores(self, history=None, *, importance=None, tile_variance=None,
                          ray_cost=None, focus_weights=None):
        """Combine optional flat tile arrays in self.tiles order.

        Weight priority service by history, visual importance, focus and
        sqrt(variance / cost). Coverage remains independent of all weights.
        """
        n = len(self.tiles)
        weights = [0.] * n
        for name, values, exponent in (
                ("history", history, 1.), ("importance", importance, 1.),
                ("tile_variance", tile_variance, .5), ("ray_cost", ray_cost, -.5),
                ("focus_weights", focus_weights, 1.)):
            if values is None:
                continue
            if len(values) != n:
                raise ValueError(f"Expected one {name} value per tile")
            for i, value in enumerate(values):
                value = float(value)
                if not math.isfinite(value) or value < 0 or (name == "ray_cost" and not value):
                    raise ValueError(f"Invalid {name} value")
                if name in ("history", "importance"):
                    if value > 1:
                        raise ValueError(f"Expected {name} in [0, 1]")
                    value = 1 + 3 * value
                # Log space keeps extreme finite ratios from overflowing.
                weights[i] += exponent * math.log(value) if value else -math.inf
        peak = max(weights)
        if peak == -math.inf:
            return [0.] * n
        # Map relative service to the dispatcher's existing 1x..4x range.
        return [max(0., (4 * math.exp(w - peak) - 1) / 3) for w in weights]

    def schedule(self, scores, ray_budget, time_budget_ms, camera_cut=False,
                 lighting_changed=False, *, clock=monotonic):
        """Yield at most one tile per dispatch. Clock returns seconds.

        Cuts and lighting edits ignore all scores (None is allowed). Keep
        coverage order and pixel cursors even across repeated invalidations.
        These track dispatch fairness only, never accumulated radiance.
        """
        deadline = self._deadline(ray_budget, time_budget_ms, 0, clock())
        yield from self._dispatch(scores, ray_budget, deadline,
                                  camera_cut or lighting_changed, clock, None)

    @staticmethod
    def _deadline(ray_budget, time_budget_ms, upstream_ms, start):
        if type(ray_budget) is not int or ray_budget < 0:
            raise ValueError("Expected a nonnegative integer ray budget")
        if any(not math.isfinite(ms) or ms < 0 for ms in (time_budget_ms, upstream_ms)):
            raise ValueError("Expected finite nonnegative times")
        return start + max(0., time_budget_ms - upstream_ms) / 1000

    def _dispatch(self, scores, ray_budget, deadline, uniform, clock, guides):
        if not ray_budget or clock() >= deadline:
            return
        queue = []
        if not uniform:
            if len(scores) != len(self.tiles) or any(not 0 <= s <= 1 for s in scores):
                raise ValueError("Expected one score in [0, 1] per tile")
            # Higher scores receive up to four times the priority service.
            # Coverage dispatches are independent of this virtual time.
            if max(scores) != min(scores):
                for rank, i in enumerate(self._coverage):
                    cost = 1 / (1 + 3 * scores[i])
                    queue.append((cost, rank, i, cost))
                heapq.heapify(queue)
        # Reserve one sweep if the ray budget permits. Preserve per-tile
        # cursors so interrupted work wraps around without duplicating pixels.
        reserve = self.width * self.height if ray_budget >= self.width * self.height else 0
        remaining = [w * h for _, _, w, h in self.tiles] if reserve else []
        while ray_budget and clock() < deadline:
            skip = 0
            if reserve and ray_budget == reserve:
                # Exhausted the discretionary budget. Drop fully served tiles
                # from the priority queue until this sweep is complete.
                while queue and not remaining[queue[0][2]]:
                    heapq.heappop(queue)
                for skip, candidate in enumerate(self._coverage):
                    if remaining[candidate]:
                        break
                if clock() >= deadline:
                    return
            priority = bool(queue) and self._priority_turn
            if priority:
                finish, rank, i, cost = queue[0]
                heapq.heapreplace(queue, (finish + cost, rank, i, cost))
            else:
                i = self._coverage[skip]
            x, y, w, h = self.tiles[i]
            offset = self._offset[i]
            count = min(ray_budget, w * h - offset)
            if reserve:
                count = min(count, remaining[i] + ray_budget - reserve)
                covered = min(count, remaining[i])
                remaining[i] -= covered
                reserve -= covered
            batch = TileWork(x, y, w, h, offset, count)
            if guides is not None:
                order = guides.pixel_order(x, y, w, h)
                batch = tuple((y + k // w) * self.width + x + k % w
                              for k in order[offset:offset + count])
            # Only local sweep state may change before this point. An expired
            # ordering pass must leave the next frame's turn and cursor intact.
            if clock() >= deadline:
                return
            self._coverage.rotate(-skip if priority else -skip - 1)
            self._priority_turn = not self._priority_turn if queue else True
            self._offset[i] = (offset + count) % (w * h)
            ray_budget -= count
            yield batch

    def guided_batches(self, guides, scores, ray_budget, time_budget_ms, *,
                       upstream_ms=0.0, camera_cut=False, lighting_changed=False,
                       clock=monotonic):
        """Yield tuples of global pixel indices for a cycles_sparse_guides.Guides frame.

        upstream_ms includes acquiring buffers and scoring tiles. Preparation of
        Guides is charged here. A cut or lighting revision needs fresh guides.
        Pass each batch to the sampler before asking for more work. A pixel
        can receive multiple samples when priority tiles get extra service.
        """
        if guides.shape != (self.height, self.width):
            raise ValueError("Guide and scheduler resolution differ")
        deadline = self._deadline(ray_budget, time_budget_ms, upstream_ms, clock())
        yield from self._dispatch(scores, ray_budget, deadline - guides.guide_seconds,
                                  camera_cut or lighting_changed, clock, guides)
