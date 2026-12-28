# SPDX-License-Identifier: Apache-2.0
"""In-memory USD fixtures. Requires pxr, no Houdini session."""
from pathlib import Path
import sys
import unittest

from pxr import Gf, Usd, UsdGeom

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_classic.usd_motion import author


def scene(t):
    stage = Usd.Stage.CreateInMemory()
    cam = UsdGeom.Camera.Define(stage, "/Camera")
    cam.CreateFocalLengthAttr(40 + t)
    mesh = UsdGeom.Mesh.Define(stage, "/Mesh")
    mesh.CreateFaceVertexCountsAttr([3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2])
    mesh.CreatePointsAttr([(0, 0, 0), (1, 0, 0), (0, t, 0)])
    curves = UsdGeom.BasisCurves.Define(stage, "/Hair")
    curves.CreateTypeAttr("linear")
    curves.CreateCurveVertexCountsAttr([2, 2])
    curves.CreatePointsAttr([(0, 0, 0), (0, t, 0), (1, 0, 0), (1, t, 0)])
    curves.CreateWidthsAttr([t])
    curves.SetWidthsInterpolation("constant")
    cloud = UsdGeom.Points.Define(stage, "/Cloud")
    cloud.CreatePointsAttr([(t, 0, 0), (0, 1, 0)])
    cloud.CreateIdsAttr([1, 2])
    for obj in (cam, mesh):
        obj.AddTransformOp().Set(Gf.Matrix4d().SetTranslate(Gf.Vec3d(t, 0, 0)))
    return stage


class Motion(unittest.TestCase):
    def test_center_and_endpoints(self):
        stage, calls, warnings = scene(10), [], []

        def sample(t):
            calls.append(t)
            return scene(t)

        author(stage, 10, .5, 3, sample, warnings)
        self.assertEqual(calls, [9.75, 10.25])
        self.assertEqual(warnings, [])
        camera = UsdGeom.Camera.Get(stage, "/Camera")
        self.assertEqual(camera.GetShutterOpenAttr().Get(), -.25)
        self.assertEqual(camera.GetShutterCloseAttr().Get(), .25)
        for path in ("/Camera.focalLength", "/Camera.xformOp:transform",
                     "/Mesh.xformOp:transform", "/Mesh.points", "/Hair.points",
                     "/Hair.widths", "/Cloud.points"):
            attr = stage.GetAttributeAtPath(path)
            self.assertEqual(attr.GetTimeSamples(), [9.75, 10, 10.25])
            self.assertEqual(attr.Get(10), attr.Get())
        self.assertEqual(camera.GetFocalLengthAttr().Get(9.75), 49.75)

    def test_late_topology_change(self):
        stage, warnings = scene(10), []

        def sample(t):
            result = scene(t)
            if t > 10:
                result.GetAttributeAtPath("/Mesh.faceVertexIndices").Set([2, 1, 0])
                result.GetAttributeAtPath("/Hair.curveVertexCounts").Set([4])
                result.GetAttributeAtPath("/Cloud.ids").Set([2, 1])
            return result

        author(stage, 10, 1, 5, sample, warnings)
        self.assertEqual(len(warnings), 3)
        for path in ("/Mesh.points", "/Hair.points", "/Hair.widths", "/Cloud.points"):
            self.assertEqual(stage.GetAttributeAtPath(path).GetTimeSamples(), [])
        self.assertEqual(stage.GetAttributeAtPath("/Mesh.xformOp:transform").GetNumTimeSamples(), 5)

    def test_zero_shutter_and_failed_cook(self):
        stage = scene(10)
        before = stage.GetRootLayer().ExportToString()
        author(stage, 10, 0, 3, self.fail, [])

        def sample(t):
            if t > 10:
                raise RuntimeError("cook failed")
            return scene(t)

        with self.assertRaisesRegex(RuntimeError, "cook failed"):
            author(stage, 10, .5, 3, sample, [])
        self.assertEqual(stage.GetRootLayer().ExportToString(), before)
