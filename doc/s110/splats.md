# Classic Gaussian splats

Classic recognizes a pure point cloud with the Bake GSplats marker `GS_Alpha`.
Use Bake GSplats upstream for raw PLY parameters. Supply finite float tuples
for `P` (3), `orient` (4, xyzw), `scale` (3) and `GS_Alpha` (1). Scales and
opacity are already linear. Invalid required data warns and returns control
to the ordinary points exporter.

The object child `splats` has type `ParticleField3DGaussianSplat`. It carries
`positions`, `orientations`, `scales`, `opacities`, the frame's object transform
and the object material binding. An unbound field uses the delegate's splat
shader. This translation authors one frame, without shutter samples.

Following `HdCyclesPoints::PopulateGaussianSplats` in `src/hydra/pointcloud.cpp`,
`GS_SPH_R`, `GS_SPH_G` and `GS_SPH_B` become RGB triples in
`radiance:sphericalHarmonicsCoefficients`, DC first for each point.
Matching tuple sizes 1, 4, 9 and 16 set `radiance:sphericalHarmonicsDegree`
to 0, 1, 2 and 3 respectively. Incomplete or malformed channels warn and
fall back to linear `Cd` as `primvars:displayColor`, or delegate grey if absent.
Optional vertex primvars include `restorient` (float4 xyzw for rotated scans),
`age` and `life`.

## Manual fixtures (unrun)

Paste [baked.py](../../test/s110/splats/baked.py) into a Python SOP and
inspect the Classic USD snapshot for each CASE. Translate the object to
check that the transform is applied once. Leave the material empty for color checks.

| CASE | Expected result |
| --- | --- |
| sh | Degree 1, eight RGB triples. Elements 0 and 4 are (0.1, 0.2, 0.3) and (0.5, 0.6, 0.7). Both rest orientations are identity. |
| color | No SH attributes authored. Red horizontal and green vertical splats with opacities 0.25 and 0.8. |
| partial | Missing blue channel warns and produces the color case. |
| points | No marker. Ordinary Points, no splat warning. |
| missing_orient | Warning and ordinary Points, no splats child. |
