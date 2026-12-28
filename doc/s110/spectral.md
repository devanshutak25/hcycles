# Spectral camera paths

This optional, scalar Python reference lives in
[cycles_spectral_path.py](../../houdini/python3.13libs/cycles_spectral_path.py).
It traces individual rays in a small analytic scene. The installed Cycles kernels
and production output remain RGB. Importing this module starts no render.

## Single camera ray

With the plugin Python folder on the module search path, a caller can use

```python
from random import Random
from cycles_spectral_path import Scene, Sphere
from cycles_spectral_sampling import D65, NM

lens = Sphere((0, 0, 0), 1., glass="N-SF11",
              absorption=tuple(.1 if nm < 480 else .02 for nm in NM))
lamp = Sphere((-2., 0., 4.), .65, emission=tuple(4*x for x in D65))
world = Scene([lens, lamp], sky=tuple(.03*x for x in D65))
ray = ((.5, 0., -3.), (0., 0., 1.))
blue = world.trace(*ray, 450, rng=Random(13))
estimate = world.estimate(*ray, packets=64, lanes=4, seed=13)
print(blue.radiance, blue.direction, estimate.xyz, estimate.acescg, estimate.truncated)
```

All spectral inputs are 81 values in ascending order from 380 to 780 nm in
5 nm steps. Use the samples member of a measured spectrum returned by
[load_spectrum](../../houdini/python3.13libs/cycles_spectral_library.py).
Reflectance ranges from zero to one. Emission and the uniform sky use the
same relative spectral radiance units. Absorption is a nonnegative Napierian
coefficient in inverse metres. Use nonintersecting spheres with gaps above
10 nanometres, at ordinary scene scales, and start the camera in air.

## Transport and comparison

- Each packet rotates a stratified set of CIE importance samples. Each lane
  follows its own intersections, including different transmitted directions
  through N-BK7 or N-SF11. The wavelength stays fixed along a path.
- Diffuse surfaces emit and reflect with cosine-weighted sampling. Smooth glass
  uses the two unpolarized Fresnel terms, stochastic reflection or transmission,
  total internal reflection, Snell refraction and Beer attenuation of the
  actual internal segment. Each transmission multiplies camera throughput by
  the squared incident-to-transmitted index ratio.
- Divide each lane's radiance by its wavelength probability and weight by
  the observer. The fixed D65 white luminance denominator keeps source
  intensity differences visible. The shared 5 nm bin width cancels.
  Convert accumulated XYZ to unclipped ACEScg with D65 white adaptation.
- Check the truncated count. The finite bounce cap omits later contributions.
  Small emitters can have high variance because a path must reach them directly.
  There is no direct-light sampling, MIS, nested media, scattering, fluorescence,
  motion, texture filtering or general mesh acceleration.

[Analytic fixtures](../../test/s110/spectral/test_path.py) cover Lambertian
reflectance, a two-interface attenuating chord, Fresnel thresholds, total internal
reflection, dispersive selection of an emitter, exposure scaling and invalid
media. These fixtures await permission to run.

## Toward production

1. Compare CPU wavelength sampling against full-grid quadrature, then compare the
   glass paths with analytic deviation and attenuation across the visible range.
   Record variance and truncation separately.
2. Define an opt-in scene spectral data model for measured reflectance, emission
   and extinction. Document any RGB reconstruction and its metameric uncertainty.
3. Carry wavelength and probability through native path state, BSDFs, lights,
   volumes, MIS and film accumulation. Split directions at dispersive events or
   retain one correctly reweighted lane. Avoid reusing a single refracted RGB ray.
4. Compare CPU and GPU spectral results, memory pressure, convergence time and
   interactive latency. Keep RGB defaults unchanged until parity and cost are
   understood. Expose render controls only when a native backend supports them.
