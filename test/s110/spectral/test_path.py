# SPDX-License-Identifier: Apache-2.0
"""Small analytical fixtures, no host or device runtime required."""
from math import exp
from pathlib import Path
from random import Random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_spectral_library import GLASSES
from cycles_spectral_path import BLACK, Scene, Sphere, _dielectric
from cycles_spectral_sampling import D65, NM


class Fixed:
    def __init__(self, u):
        self.u = u

    def random(self):
        return self.u


O = (0., 0., -3.)
Z = (0., 0., 1.)
C = (0., 0., 0.)
ONES = (1.,) * len(NM)


class SpectralPathTests(unittest.TestCase):
    def test_tinted_lambertian(self):
        rho = tuple(.2 if nm < 500 else .7 for nm in NM)
        world = Scene([Sphere(C, 1, reflectance=rho)])
        for nm in (430, 650):
            i = NM.index(nm)
            path = world.trace(O, Z, nm, rng=Random(73))
            self.assertEqual(path.bounces, 1)
            self.assertAlmostEqual(path.radiance, rho[i]*D65[i])

    def test_lossless_and_absorbing_chord(self):
        world = Scene([Sphere(C, 1, glass="N-BK7", absorption=(.5,) * len(NM))], sky=ONES)
        through = world.trace(O, Z, 550, rng=Fixed(.99))
        self.assertEqual(through.bounces, 2)
        self.assertAlmostEqual(through.radiance, exp(-1))
        self.assertAlmostEqual(world.trace(O, Z, 550, rng=Fixed(0)).radiance, 1.)
        self.assertTrue(world.trace(O, Z, 550, rng=Fixed(.99), max_bounces=1).truncated)

    def test_fresnel_and_total_internal_reflection(self):
        n = GLASSES["N-BK7"].ior(550)
        threshold = ((1-n)/(1+n))**2
        for offset in (-1e-6, 1e-6):
            _, transmit = _dielectric(Z, (0, 0, -1), 1/n, Fixed(threshold + offset))
            self.assertEqual(transmit, offset > 0)
        reflected, transmit = _dielectric((.8, 0, .6), (0, 0, -1), n, Fixed(.99))
        self.assertFalse(transmit)
        self.assertEqual(reflected, (.8, 0., -.6))

    def test_dispersive_light_selection(self):
        # Propagate an off-axis ray to a target 10 m behind the glass.
        # Geometry is set by the analytical spherical deviation, 2(i-r).
        from math import asin, cos, sin
        glass = Sphere(C, 1, glass="N-SF11")
        i = asin(.5)
        r = asin(.5 / GLASSES["N-SF11"].ior(450))
        deviation = 2*(i-r)
        target = (sin(2*r-i) - 10*sin(deviation), 0, cos(2*r-i) + 10*cos(deviation))
        world = Scene([glass, Sphere(target, .02, emission=ONES)], sky=BLACK)
        for nm, expected in ((450, 1.), (650, 0.)):
            path = world.trace((.5, 0, -3), Z, nm, rng=Fixed(.99))
            self.assertEqual(path.bounces, 2)
            self.assertAlmostEqual(path.radiance, expected)

    def test_spectral_estimator_scales_linearly(self):
        first = Scene().estimate(O, Z, packets=2)
        second = Scene(sky=[2*v for v in D65]).estimate(O, Z, packets=2)
        self.assertEqual(first.paths, 8)
        self.assertEqual(first.truncated, 0)
        for x, y in zip(first.xyz + first.acescg, second.xyz + second.acescg):
            self.assertAlmostEqual(2*x, y)

    def test_invalid_media(self):
        with self.assertRaises(ValueError):
            Scene([Sphere(C, 1), Sphere(C, 2, glass="N-SF11")])
        with self.assertRaises(ValueError):
            Sphere(C, 1, absorption=ONES)
        with self.assertRaises(ValueError):
            Scene([Sphere(C, 1)]).trace(C, Z, 550, rng=Fixed(.9))
