"""Tiny fake viewport, no host or sampling."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_focus_region import FocusBox, FocusRegion


class View:
    width, height = 5, 4
    # Deliberately permuted, with two clipped tiles.
    tiles = [(4, 2, 1, 2), (2, 0, 2, 2), (0, 0, 2, 2),
             (4, 0, 1, 2), (0, 2, 2, 2), (2, 2, 2, 2)]


class Regions(unittest.TestCase):
    def test_opt_in_and_clear(self):
        region = FocusRegion(View(), box=FocusBox(4, 2, 5, 4))
        self.assertFalse(region.pointer("press", 4, 3))
        self.assertEqual(region.weights(), [0] * 6)
        region.set_enabled(True)
        self.assertEqual(region.weights(), [1, 0, 0, 0, 0, 0])
        region.clear()
        self.assertEqual(region.weights(), [0] * 6)

    def test_feather_and_corners(self):
        region = FocusRegion(View(), enabled=True, feather=2, box=FocusBox(2, 0, 4, 2))
        self.assertEqual(region.weights(), [.375, 1, .5, .75, .25, .5])

    def test_reverse_draw_live_move_and_release_outside(self):
        region = FocusRegion(View(), enabled=True)
        self.assertFalse(region.pointer("move", 1, 1))
        self.assertTrue(region.pointer("press", 2, 2))
        region.pointer("move", 1, 1)
        self.assertEqual(region.weights(), [0, 0, .25, 0, 0, 0])
        region.pointer("release", -1, -1)
        self.assertEqual(region.box, FocusBox(0, 0, 2, 2))
        region.pointer("press", 1, 1)
        region.pointer("move", 3, 2)
        self.assertEqual(region.box, FocusBox(2, 1, 4, 3))
        region.pointer("release", 8, 9)
        self.assertEqual(region.box, FocusBox(3, 2, 5, 4))
        self.assertFalse(region.pointer("release", 0, 0))

    def test_rollback_and_degenerate_drag(self):
        box = FocusBox(0, 0, 2, 2)
        region = FocusRegion(View(), enabled=True, box=box)
        region.pointer("press", 3, 3)
        region.pointer("release", 4, 3)
        self.assertEqual(region.box, box)
        region.pointer("press", 4, 4)
        region.pointer("move", 3, 3)
        region.cancel()
        self.assertEqual(region.box, box)
        region.pointer("press", 1, 1)
        region.pointer("move", 3, 2)
        region.set_enabled(False)
        region.set_enabled(True)
        self.assertFalse(region.pointer("release", 3, 2))
        self.assertEqual(region.box, box)

    def test_invalid_geometry(self):
        for f in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                FocusRegion(View(), feather=f)
        with self.assertRaises(ValueError):
            FocusRegion(View(), box=FocusBox(0, 0, 6, 2))
        with self.assertRaises(ValueError):
            FocusBox(1, 1, 1, 2)
