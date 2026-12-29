# Glass caustics and path state

Run `python -I -B bounce.py /path/to/cycles` from this directory with a C++17 compiler.
The harness compiles the actual contribution function with scalar geometry and
stubbed renderer calls. It checks what the interface shader sees and what the
caller gets back on every exit. The original cebe7692b leaked bounce counts on
a singular transfer, a wrong object at either interface and an early hit on the
second segment. These controls do not validate the solver or GPU execution.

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
