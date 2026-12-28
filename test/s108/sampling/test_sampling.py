"""Tiny synchronous preview fakes. No renderer or host."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))

import numpy as np
from cycles_sparse_guides import sample_frame
from cycles_tile_priority import TileScheduler


class Sampling(unittest.TestCase):
    def frame(self, budget=1, **options):
        calls = []

        def sample(batch):
            calls.extend(batch)
            return [(1., 2., 3.)] * len(batch)

        result = sample_frame(TileScheduler(3, 1, 1), sample, [[1, 1, 1]],
                              [[1, 1, 1]], [[0, 0, 9]], ray_budget=budget,
                              time_budget_ms=1, radius=0, clock=lambda: 0., **options)
        self.assertEqual(result.counts.sum(), len(calls))
        return calls

    def test_default_and_history(self):
        self.assertEqual(self.frame(4), [0, 1, 2, 0])
        self.assertEqual(self.frame(reprojected_depth=[[1, 2, 1]],
                                    motion=np.zeros((1, 3, 2))), [1])

    def test_independent_signals(self):
        for options in (dict(perceptual=True), dict(tile_variance=[1, 1, 9]),
                        dict(ray_cost=[9, 9, 1]), dict(focus_weights=[0, 1, 2])):
            with self.subTest(options=options):
                self.assertEqual(self.frame(**options), [2])
                self.assertEqual(sorted(self.frame(3, **options)), [0, 1, 2])
                calls = self.frame(12, **options)
                self.assertEqual(len(calls), 12)
                self.assertGreater(calls.count(2), calls.count(0))

    def test_combination_and_fallback(self):
        self.assertEqual(self.frame(tile_variance=[1, 4, 9], ray_cost=[1, 1, 9]), [1])
        self.assertEqual(self.frame(focus_weights=[0, 0, 0]), [0])
        for flag in ("camera_cut", "lighting_changed"):
            self.assertEqual(self.frame(perceptual=True, ray_cost=[], **{flag: True}), [0])
        self.assertEqual(self.frame(upstream_ms=1, focus_weights=[]), [])

    def test_reject_bad_inputs(self):
        for options in (dict(tile_variance=[1, -1, 2]), dict(ray_cost=[1, 0, 2]),
                        dict(focus_weights=[1, np.nan, 1]), dict(focus_weights=[1])):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.frame(**options)


if __name__ == "__main__":
    unittest.main()
