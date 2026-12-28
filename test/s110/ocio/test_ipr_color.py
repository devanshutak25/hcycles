# SPDX-License-Identifier: Apache-2.0
"""Static fixture set for the color pipeline. No Houdini, OpenGL or OCIO dependency."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_classic.ipr_color import display_pixels


class Color(unittest.TestCase):
    def test_highlights_and_alpha(self):
        source = np.array([[[2., .25, -.25, .3]]], dtype=np.float32)
        original = source.copy()

        class CPU:
            def applyRGBA(self, packed):
                np.testing.assert_allclose(packed, [.5, .0625, -.0625, .3])
                packed[:] = [.5, .25, 2., .9]

        pixels = display_pixels(source, -2., CPU())
        np.testing.assert_array_equal(pixels[0, 0], [128, 64, 255, 76])
        np.testing.assert_array_equal(source, original)

    def test_data_bypasses_exposure_and_ocio(self):
        source = np.array([[[.25, .5, .75, 1.]]])
        pixels = display_pixels(source, 2., object(), raw=True)
        np.testing.assert_array_equal(pixels[0, 0], [64, 128, 191, 255])

    def test_flipped_readback_and_finite_fallback(self):
        source = np.array([[[np.nan, np.inf, -np.inf, 1.]], [[.5 ** 2.2, 1., 0., 0.]]])
        pixels = display_pixels(source[::-1], 0.)
        self.assertAlmostEqual(int(pixels[0, 0, 0]), 128, delta=1)
        np.testing.assert_array_equal(pixels[1, 0], [0, 255, 0, 255])
        self.assertEqual(pixels[0, 0, 3], 0)


if __name__ == "__main__":
    unittest.main()
