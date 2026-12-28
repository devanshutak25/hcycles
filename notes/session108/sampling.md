# S108 #12 preview sampling

The existing sample_frame call and FrameResult stay unchanged for callers that
omit the new keyword arguments. The acquire callback can pass any subset.

- perceptual=True uses the fresh shadow visibility edges and compressed glossy
  response. Tile importance is the average of peak and mean response after
  scaling the combined signal to [0, 1].
- tile_variance supplies nonnegative estimated radiance variance per tile.
- ray_cost supplies positive estimated time per primary sample in common units.
- focus_weights supplies nonnegative multipliers for #13. Use 1 for neutral,
  values above 1 for emphasis and 0 for minimum priority service.

Pass finite flat sequences in scheduler.tiles order, left to right then top to
bottom, including clipped tiles. For three tiles, focus_weights=[1, 2, 1]
emphasizes the middle tile. The caller supplies estimates and refreshes them
after invalidation. No measurements or radiance persist in the scheduler.

Priority weight is (1 + 3 * history) * (1 + 3 * importance) * focus *
sqrt(variance / cost), with missing factors equal to one. Priority service
is relative to the largest weight with a quarter-peak floor. All zero weights
give uniform dispatch. This is a heuristic for tile visits. Clipped tiles,
partial batches, alternating coverage and reserved sweeps affect actual counts.
Cost affects ranking only. The ray cap and cooperative deadline still apply.
Cuts and lighting edits bypass all tile scores while retaining pixel ordering.

Four single-thread fake tests passed on a three-pixel frame. No host, renderer,
performance or image-quality validation was attempted under the pause.
