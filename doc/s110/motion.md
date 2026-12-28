# Classic USD motion blur

Call `usd_motion.author(stage, frame, shutter, steps, snapshot, warnings)` once on
a fresh Classic stage with default values at the render frame. The caller must
evaluate each snapshot at the supplied absolute fractional frame, return only
the stage with motion disabled, and restore the Houdini playhead in a
`finally` block. Render at the same numeric frame in husk or Hydra.

A shutter of 0.5 frames writes camera offsets of -0.25 and +0.25. Zero skips
sampling. Steps is the actual count, including both endpoints. An odd count
reuses the center stage. Even counts interpolate between the inner samples
at the frame, so prefer 3, 5, 9, 17, 33, 65 or 129.

Set `cycles:integrator:motion_blur` to true and leave `disableMotionBlur` and
`instantaneousShutter` false. Set integer `cycles:motion_steps` to the exponent
1 through 7 corresponding to the counts above. For other counts use
`ceil(log2(steps - 1))` clamped to 1 through 7. Cycles resamples USD at
its own times. Keep object motion enabled and leave per-object sample
overrides at zero. See [Motion blur](../../motion-blur.md).

Only changing channels receive time samples. Classic transform operations,
camera optics and clipping, points, normals, widths and extents are sampled
where authored. A change in connectivity, curve layout, point count, available
IDs, binding or attribute layout freezes deformation for the whole shutter
and warns. Compatible transforms still blur. Missing prims retain frame values.
Only prims present at the render frame are included. Identical topology cannot
detect reordered elements without persistent IDs. Classic point clouds without
IDs therefore require stable point order. Materials, UVs, visibility and VDB
contents stay at the render frame.

The in-memory fixtures in `test/s110/motion` require Python USD bindings.
They have not been run during the pause.
