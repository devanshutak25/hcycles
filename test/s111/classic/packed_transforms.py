# SPDX-License-Identifier: Apache-2.0
"""Check packed transform batches through the USD author in fresh hython."""
from pathlib import Path
import sys
import unittest

import numpy as np
from pxr import Usd, UsdGeom

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "s110/instances"))
import test_instances as fixtures


class PackedTransforms(unittest.TestCase):
    def test_mixed_transforms_round_trip_in_copy_order(self):
        scene = fixtures.Instances()
        scene.setUp()
        scene.packs = [fixtures.Pack(i) for i in range(7)]
        rotated = [[0, 2, 0], [-3, 0, 0], [0, 0, 4]]
        mirrored = [[0, 2, 0], [3, 0, 0], [0, 0, 4]]
        for i, axes in enumerate((rotated, rotated, mirrored, mirrored, np.eye(3),
                                  rotated, np.diag([1., -2., 3.]))):
            scene.packs[i].matrix[:3, :3] = axes
            scene.packs[i].matrix[3, :3] = (i, -i, i * .25)

        self.assertTrue(scene.export(), scene.notes)
        pi = UsdGeom.PointInstancer.Get(scene.stage, "/obj/test/instances")
        time = Usd.TimeCode.Default()
        actual = pi.ComputeInstanceTransformsAtTime(time, time)
        np.testing.assert_allclose(np.array([np.array(m) for m in actual]),
                                   np.stack([p.matrix for p in scene.packs]), atol=.003)

    def test_late_batch_failure_leaves_no_partial_export(self):
        scene = fixtures.Instances()
        scene.setUp()
        scene.packs = [fixtures.Pack(i) for i in range(1025)]
        scene.packs[-1].matrix[3, 1] = np.nan
        self.assertFalse(scene.export())
        self.assertIn("invalid affine transform", scene.notes[0])
        self.assertFalse(scene.stage.GetPrimAtPath("/obj/test/instances"))
        scene.bind.assert_not_called()

    def test_invalid_last_transform_rejects_entire_batch(self):
        for row, col, value in ((3, 0, np.nan), (3, 1, np.inf), (3, 2, 1e40),
                                (0, 3, .1), (3, 3, 2.), (0, 0, 0.), (1, 0, .25),
                                (1, 1, np.inf), (2, 2, 1e40)):
            with self.subTest(row=row, col=col, value=value):
                scene = fixtures.Instances()
                scene.setUp()
                scene.packs[-1].matrix[row, col] = value
                self.assertFalse(scene.export())
                self.assertTrue(scene.notes)
                self.assertFalse(scene.stage.GetPrimAtPath("/obj/test/instances"))
                scene.bind.assert_not_called()


if __name__ == "__main__":
    unittest.main()
