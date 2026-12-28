# SPDX-License-Identifier: Apache-2.0
"""Cook the small Python SOP variants and inspect the exact Classic USD output."""
from pathlib import Path
import sys
import unittest

import hou
import numpy as np
from pxr import Usd, UsdGeom

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_classic import usd_scene


class ClassicSplats(unittest.TestCase):
    def test_baked_cases(self):
        obj = hou.node("/obj").createNode("geo")
        self.addCleanup(obj.destroy)
        obj.parm("tx").set(1.)
        sop = obj.createNode("python")
        sop.setRenderFlag(True)
        sop.setDisplayFlag(True)
        code = Path(__file__).with_name("baked.py").read_text(encoding="utf8")
        path = "/Objects" + obj.path()
        for case in ("sh", "color", "partial", "points", "missing_orient"):
            with self.subTest(case=case):
                sop.parm("python").set(code.replace('CASE = "sh"', f'CASE = "{case}"'))
                sop.cook(force=True)
                self.assertFalse(sop.errors())
                stage, notes = Usd.Stage.CreateInMemory(), []
                usd_scene._geometry(stage, obj, None, 1, notes)
                splat = stage.GetPrimAtPath(path + "/splats")
                points = UsdGeom.Points.Get(stage, path + "/points")
                self.assertEqual(bool(splat), case in ("sh", "partial", "color"), notes)
                self.assertEqual(bool(points), case in ("points", "missing_orient"))
                self.assertEqual(bool(notes), case in ("partial", "missing_orient"), notes)
                if not splat:
                    continue
                self.assertEqual(splat.GetAttribute("xformOp:transform").Get()[3][0], 1.)
                self.assertEqual(splat.GetAttribute("orientations").Get()[0].GetReal(), 1.)
                np.testing.assert_allclose(splat.GetAttribute("opacities").Get(), [.25, .8])
                np.testing.assert_allclose(splat.GetAttribute("primvars:displayColor").Get(),
                                           [[1., 0., 0.], [0., 1., 0.]])
                sh = splat.GetAttribute("radiance:sphericalHarmonicsCoefficients")
                if case == "sh":
                    self.assertEqual(splat.GetAttribute("radiance:sphericalHarmonicsDegree").Get(), 1)
                    values = np.asarray(sh.Get())
                    self.assertEqual(values.shape, (8, 3))
                    np.testing.assert_allclose(values[[0, 4]], [[.1, .2, .3], [.5, .6, .7]])
                else:
                    self.assertFalse(sh and sh.HasAuthoredValueOpinion())


if __name__ == "__main__":
    unittest.main()
