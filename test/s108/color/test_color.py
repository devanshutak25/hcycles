# SPDX-License-Identifier: Apache-2.0
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
import cycles_spectral_color as color
import cycles_spectral_sampling as sampling


class ColorTests(unittest.TestCase):
    def close(self, actual, expected, tolerance=5e-10):
        for a, b in zip(actual, expected, strict=True):
            self.assertAlmostEqual(a, b, delta=tolerance)

    def test_white_chromaticities(self):
        for name, xy in (("D65", (.3127, .3290)), ("A", (.44758, .40745)), ("E", (1/3, 1/3))):
            white = color.white_xyz(name)
            self.close([v / sum(white) for v in white[:2]], xy, 5e-5)
            self.assertAlmostEqual(white[1], 1)
            for value in (0, .18, 1):
                self.close(color.spectral_to_acescg([value]*81, name), [value]*3)
        self.close((color.A[0], color.A[36], color.A[-1]), (9.7951, 100, 241.6754), 5e-5)

    def test_icc_chad_columns(self):
        # ICC Technical Note 02-2003, unquantized D65 to D50 matrix.
        for basis, column in (
            ((1, 0, 0), (1.04790738171, .02960595942, -.00924679433)),
            ((0, 1, 0), (.02293338455, .99045603991, .01506268014)),
            ((0, 0, 1), (-.05020163480, -.01707552920, .75179123261)),
        ):
            self.close(color.adapt_xyz(basis, (95.04, 100, 108.89), (.9642, 1, .8249)), column)

    def test_ap1_primaries(self):
        for xyz, rgb in (
            ((.6624541811, .2722287168, -.0055746495), (1, 0, 0)),
            ((.1340042065, .6740817658, .0040607335), (0, 1, 0)),
            ((.1561876870, .0536895174, 1.0103391003), (0, 0, 1)),
        ):
            self.close(color.xyz_to_acescg(xyz), rgb)
        self.close(color.xyz_to_acescg((1, 0, 0)), (1.6410233797, -.6636628587, .0117218943))

    def test_s107_and_custom_spd(self):
        paint = [float(nm >= 600) for nm in sampling.NM]
        xyz = sampling.swatch(paint, color.A)["xyz"]
        raw = color.spectral_to_acescg(paint, "A", adapt=False)
        self.close(raw, color.xyz_to_acescg(xyz))
        balanced = color.spectral_to_acescg(paint, (v/100 for v in color.A))
        self.close(balanced, color.xyz_to_acescg(xyz, color.white_xyz("A")))
        self.assertGreater(abs(raw[0] - balanced[0]), .1)

    def test_invalid_inputs(self):
        for lamp in ("unknown", [1]*80, [0]*81, [-1]*81, [float("nan")]*81):
            with self.assertRaises(ValueError):
                color.white_xyz(lamp)
        for white in ((1, 0, 1), (1, 2), (1, 1, float("inf")), (4, 1, .1)):
            with self.assertRaises(ValueError):
                color.adapt_xyz((1, 1, 1), white)
        with self.assertRaises(ValueError):
            color.spectral_to_acescg([1.01]*81)


if __name__ == "__main__":
    unittest.main()
