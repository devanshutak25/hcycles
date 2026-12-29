# Glass caustics and path state

Run `python -I -B bounce.py /path/to/cycles` from this directory with a C++17 compiler.
The harness compiles the actual contribution function with scalar geometry and
stubbed renderer calls. It checks what the interface shader sees and what the
caller gets back on every exit. The original cebe7692b leaked bounce counts on
a singular transfer, a wrong object at either interface and an early hit on the
second segment. The two projection controls also run the actual Newton loop
with stubbed constraints and intersections. Both failed at 8ebb3e005. After
skipping a temporary obstruction two units from the ray origin, the next
projection must still find a surface 0.51 units from a new origin or a
1.95-unit hit on a damped retry. Resetting the minimum ray distance for each
projection fixes both cases. Final visibility checks are unchanged. These
controls do not validate optical convergence or GPU execution.

The area-light checks exercise the actual receiver, light update and spread
functions with stubbed position sampling and a simulated cache miss. For a
receiver density of 2 per steradian (already including 0.25 light selection),
a distance of 5 and a cosine of 0.8, the expected area density is 0.064 at
both tested final vertices. The emitted radiance still responds to the new
direction. The test also checks that retrying after a cache miss starts from a
fresh light sample and only writes the shadow slot once. The host harness does
not run the device cache or the rectangle position sampler.

## Reproduce the energy measurement

In a private Houdini environment with the Cycles delegate, render each fixture
twice. For the reference, remove the two constant caustics primvars (including
their interpolation metadata) and the light's use_caustics line. Keep all
geometry, lighting, settings and sampling identical. For example, with the
sphere reference saved as reference.usda, run

```
husk -R Cycles --threads 4 --headlight none -o marked.exr sphere.usda
husk -R Cycles --threads 4 --headlight none -o reference.exr reference.usda
python energy.py marked.exr reference.exr
```

The reader needs NumPy and OpenImageIO. It compares linear RGB means in
rows 36–75 and columns 60–109, plus the whole frame. The fixed 128 × 112
camera and receiver window come from the S89 energy scene. At 1,024 samples
with denoising, adaptive sampling, glossy filtering and sample clamps off,
these are diagnostics from one seed. The ratio is relative to unflagged path
tracing. It is neither an absolute transmission coefficient nor a pass threshold.

The older S89 global `cycles:shadow_caustics = "on"` control alone gave
pixel-identical marked and reference images at 256 samples on the S111 CPU
candidate. The reader rejects identical inputs so that an inactive comparison
cannot be mistaken for energy agreement.

## S111 results for #313

Houdini 22.0.508, four CPU threads or RTX 4090 OptiX. Each CPU pair shares
the original unflagged reference. OptiX uses its own reference.

| Geometry | Original CPU receiver | Fixed CPU receiver | Fixed OptiX receiver | Fixed CPU full frame |
| --- | ---: | ---: | ---: | ---: |
| Sphere | 0.651932 | 0.651933 | 0.651982 | 0.887647 |
| Cylinder | 0.374233 | 0.374233 | 0.374253 | 0.773333 |

Only one sphere pixel changed on CPU (maximum absolute difference 0.0000916).
The cylinder was identical. The path-depth fix leaves the curved-glass energy
deficit open. It keeps the geometry factor cap and segment visibility checks
unchanged. Test missing solutions and clipping independently before changing
either. In the separate two-interface slab control on the original CPU build,
the beam ratio was 0.94286–0.94466 across tilts of 0, 0.25, 1 and 5 degrees
with both a delta sun and a 0.1 degree sun (16 × 16, 32 samples, float EXR).

### Localizing the deficit

The line through the light and caster centers hits the floor at x = 2.5.
Splitting the receiver there shows that a uniform multiplier would overcorrect
the far side. These measurements reuse the S111 fixed CPU and OptiX images
above, before the projection interval fix.

| Geometry | Columns 60–79 CPU / OptiX | Columns 80–109 CPU / OptiX |
| --- | --- | --- |
| Sphere | 0.57425 / 0.57433 | 0.76155 / 0.76155 |
| Cylinder | 0.21005 / 0.21004 | 0.62435 / 0.62441 |

The interval bug requires another object in a tentative projection. The two
isolated fixtures have no intervening mesh between the floor and the glass.
The interval fix alone is not expected to resolve #313.

## S113 CPU controls for #313

Run `python -I -B chain.py /path/to/cycles` and `python -I -B retry.py /path/to/cycles`
from [the S113 glass directory](../../s113/glass). The host tests cover the
sampled path class, direct-light suppression, retry eligibility, a single
fallback after a failed solve, and the angular guard across different world
scales and light-selection probabilities. They use deterministic intersections
and solver results. The render comparison below checks actual convergence.

Houdini 22.0.508, CPU AVX2, same 1,024-sample fixtures and receiver region
as above. Each ratio uses the unflagged reference. MAE is mean absolute
error in the receiver region, averaged in linear RGB.

| Shape | S112 ratio | Path culling fix | With retry and guard | MAE before / after retry and guard |
| --- | ---: | ---: | ---: | ---: |
| Sphere | 0.7577 | 0.7590 | 0.8200 | 0.04528 / 0.03717 |
| Cylinder | 0.4432 | 0.5226 | 0.6956 | 0.03932 / 0.02651 |

A glass reflection breaks the refractive chain, so path tracing can contribute
after internal reflection. A failed straight seed through a curved side and
flat end can retry once across the side. The receiver and emitter sample stay
fixed, and only one solution can contribute. The finite-area guard limits
the solid-angle weight at 8π before selection weighting. Existing Newton
tolerances still depend on world scale. The cylinder took 42.7 s with both
changes versus 27.1 s with the culling fix alone in this single run. Both
fixtures still lose energy. These are diagnostics, not new pass thresholds.

## Strict visibility comparison

Houdini 22.0.508, four CPU threads, S96 vs pre-fix S111, two 560 × 140
frames of visibility_edit at 16 samples. The two runs of each control frame
matched exactly within each build. Across builds alpha matched everywhere.

| Scene | Changed pixels | Maximum absolute RGB difference | Pixels above 0.01 |
| --- | ---: | ---: | ---: |
| Original | 652 | 0.044434 | 40 |
| Hide all 28 panes | 413 | 0.082520 | 32 |
| Hide fog | 19 | 0.002441 | 0 |
| Hide fog and panes | 18 | 0.002441 | 0 |
| Keep fog cube, set density to zero | 12 | 0.090820 | 1 |
| Replace scatter with absorption at density 0.12 | 15 | 0.081055 | 1 |

The two final controls peak at the same first-frame pixel (x 405, y 115,
zero-based EXR array indices). Scattering accounts for most of the sensitivity
in this comparison. Removing it does not restore strict equality. No golden
images or tolerances changed. This scene is separate from the glass tests.
