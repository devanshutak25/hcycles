# S108 #13 — Focus region priorities

Create one controller per viewport and replace it with the scheduler on resize.

```python
from cycles_focus_region import FocusRegion

region = FocusRegion(scheduler, enabled=True, feather=16)
# On each scoring pass, with existing guide scores in scheduler.tiles order
weights = region.weights()
scores = [max(score, weight) for score, weight in zip(guide_scores, weights, strict=True)]
```

The default is disabled. Disabled and empty regions return zero weights so the
maximum preserves guide scores. With no guides, use weights directly as scores.
Keep the usual scheduler budgets and invalidation flags. This prioritizes work
and leaves coverage outside the box intact.

Map primary pointer coordinates to scheduler pixel edges first, including any
viewport scaling or origin conversion. Forward region.pointer(event, x, y)
with "press", "move" and "release". Capture on a consumed press and forward
through release outside the viewport. A press inside moves the box, preserving
size and grab offset. A press outside the box starts a replacement in either
direction. Zero-area draws preserve the previous box. Redraw from region.box
and refresh weights during motion. Use region.cancel() on Escape or capture
loss, region.clear() to remove the box, and region.set_enabled(False) to
cancel a drag and retain the last committed box for later use.

The box has unit priority inside. Each axis falls linearly to zero over the
outward feather distance in pixels. The product gives softer corners. Weights
are exact area means over the supplied tile rectangles, including partial edge
tiles. A zero feather gives the fraction covered by the box.

This is a host-independent controller. No UI callbacks are registered.
Five tiny single-thread fake tests passed with
`python -B -m unittest discover -s test/s108/regions`.
