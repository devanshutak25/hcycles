# S108 #18 Cycles render presets

Pass the Cycles Render Settings LOP to the standalone chooser or call a preset directly.

```python
import cycles_render_presets
cycles_render_presets.choose(node)
# For scripted use
cycles_render_presets.apply(node, "production")
```

The existing Python module directory install includes the chooser. No shelf or HDA default changes.
The chooser returns the selected key or None on cancel. Both entry points group writes into one
undo step and reject missing, locked or keyed target parameters before writing.

| Key | Max samples | Final minimum | Final threshold | Viewport threshold | Total / diffuse / transmission bounces |
| --- | ---: | ---: | ---: | ---: | --- |
| lookdev | 64 | 8 | 0.05 | 0.08 | 8 / 3 / 6 |
| interactive | 16 | 4 | 0.1 | 0.15 | 4 / 2 / 4 |
| production | 1024 | 32 | 0.01 | 0.05 | 12 / 4 / 12 |
| animation | 512 | 64 | 0.015 | 0.05 | 12 / 4 / 12 |
| archviz | 2048 | 64 | 0.005 | 0.04 | 16 / 8 / 16 |

All enable final and viewport adaptive sampling with four minimum viewport samples.
Animation raises the final sampling floor while limiting the per-frame budget. Archviz allows
more diffuse and transmission bounces for interiors and glass. Device, seed, motion blur,
denoising and unrelated parameters stay as authored. These are starting values without render tuning.

Passed two single-thread fake tests via `python -B -S test/s108/presets/test_presets.py`.
Parameter names checked against houdini/src/rendersettings2ds.py. No host or render validation.
