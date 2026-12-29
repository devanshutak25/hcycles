# S114 · Smooth glass and finite area lights

In S113 a diffuse receiver followed by two glass transmissions lost every
forward hit on a marked area light. The direct estimator starts with a
straight line from receiver to light. That line can miss the caster, lead
Newton to a different solution, or fail to converge. All three cases can
occur even when a valid refracted path reaches the light.

## How the estimators share a path

For a diffuse reflection and two smooth, singular transmissions through
the same mesh and shader, the integrator records the receiver, glass entry
and IOR. A forward light hit supplies the exit and emitter positions. The
intersection kernel replays the deterministic solve to **that emitter
point**. The independent light sample taken earlier at the receiver says
nothing about coverage of this hit.

* A failed walk, missed or incompatible interface count, or distinct root
  leaves the forward contribution intact.
* If both estimators found the same root, the direct estimator owns the
  fraction `min(1, 8π pA / G)`, where `pA` is the receiver's conditional
  density per unit light area and `G` is the unclipped transfer. This is
  the fraction retained by the existing S113 guard. The forward hit supplies
  the remainder. Light selection cancels in this ratio.
* The usual emitter visibility, light linking, BSDF and path throughput
  still apply. There is no new random draw or shadow slot. Lamps have no
  triangle coordinates, so the hit's unused `u` stores the covered fraction
  through the light shader and cache retries. Other lamp hits start at zero.

The eight additional fields total 48 bytes per active MNEE path on GPU.
The CPU's fixed state includes the fields even with caustics off.

## Scope and limits

The replay assumes a homogeneous dielectric. It checks matching object,
shader and reciprocal IOR at the forward interfaces. It does not re-evaluate
textured materials or the final shadow segment. If the seed encounters a
different caster or material, the previous culling rule remains in effect.
Rough, bumped, dispersive and longer chains, fixed-direction lights and
dedicated shadow-link rays do not use this correction.

In particular, S113 suppresses **both** forward hits and transmission
next-event estimates on a marked rough chain. Sampling a different
microfacet normal at the light hit would test an unrelated path. Restoring
rough paths needs a corresponding treatment of the normal density and the
transmission next-event estimator. Even a tiny nonzero sampled roughness
that Cycles classifies as singular is excluded from replay.

Replay requires a hittable, MIS-enabled area light with nonzero spread.
An ideal point or delta sun has zero probability of a forward hit. A
zero-spread area light uses a fixed-direction solve and a different
transfer measure. Finite-radius point and spot lights, sun disks and
environment emitters also keep their existing rules. Glass reflections,
including total internal reflection, continue to break the marked chain.

Root identity is numerical. The test compares both interface positions
with the angular solver tolerance projected to the glass entry distance,
plus twice each remaining Newton displacement. This allows uncertainty
near a fold and across adjacent triangles. Very close solutions may still
be confused. The packed receiver normal and triangle ray offsets also
introduce finite precision. These checks do not prove unbiasedness for
arbitrary scenes.

## Reproduce

Run the following from this directory with a C++17 compiler and Python.
The optional source root defaults to the plugin's Cycles submodule.

```
python -I -B replay.py /path/to/cycles
```

The host harness extracts the path classifier, replay, lamp culling,
dispatch and emission logic from the native sources. It stubs geometry,
Newton outcomes and transfer values. It checks both successful and failed
paths, disjoint solutions, guard compensation across light densities and
selection probabilities, and exclusion of unsupported events.

For image measurements use the [S111 fixtures](../../s111/caustics/README.md).
Save each scene and beauty as `NAME/NAME.usda` and `NAME/NAME.0001.exr`.
The four names are `e_rect_on`, `e_rect_ref`, `e_cylinder_on` and
`e_cylinder_ref`. With NumPy and OpenImageIO available, run

```
python -B compare.py /path/to/device --previous /path/to/previous/device --check
```

The reader validates the scene files, rejects identical or nonfinite
images and reports linear RGB error in the original receiver, its two
halves and the full frame. `--previous` is optional. Use `--spp 256` for
short trials. Pass `--seed 77` if each scene has an additional
`int cycles:integrator:seed = 77` in its RenderSettings. Comparisons
require the same sample count and seed. For these 1,024-sample scenes,
`--check` requires the receiver, each half and full-frame means to lie
within 3% of the corresponding unflagged mean. This regression bound
allows for sampling variation and catches the old deficit on both sides
of each fixture. It does not imply pixel equality or a general error bound.

## CPU measurements

Houdini 22.0.508, four CPU threads, 1,024 samples, default seed. Both
unmarked reference images match S113 exactly in linear RGB. Ratios divide
the marked mean by its unmarked reference. The receiver spans rows 36–75
and columns 60–109 inclusive. The near side ends at column 79.

| Shape | S113 receiver | S114 receiver | S114 near / far | S114 full | Receiver MAE before / after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sphere | 0.819957 | 0.997930 | 0.996935 / 0.999333 | 0.999458 | 0.037166 / 0.015348 |
| Cylinder | 0.695624 | 0.998600 | 0.999447 / 0.997309 | 0.999730 | 0.026512 / 0.009173 |

At 256 samples the S114 receiver ratios were 0.993384 and 0.992101.
At 1,024 samples the peak absolute RGB differences inside the receiver
were 0.095703 and 0.045898 respectively.

## RTX 4090 measurements

| Device | Samples | Seed | Sphere receiver | Cylinder receiver |
| --- | ---: | --- | ---: | ---: |
| OptiX | 1,024 | Default | 0.997860 | 0.999056 |
| OptiX | 1,024 | 77 | 0.996656 | 0.991445 |
| CUDA | 256 | Default | 0.991839 | 0.991492 |

Compared with S113, the unmarked default OptiX references changed at five
sphere pixels and eight cylinder pixels. The largest RGB difference was
0.00012207. Both OptiX runs and the CPU run passed the 1,024-sample
regression check. The S113 CPU pair failed every region as expected.
