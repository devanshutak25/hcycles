"""Unrun hython fixtures using in-memory SOP geometry and anonymous stages."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import hou
from pxr import Usd, UsdGeom

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_classic import usd_curves


class Curves(unittest.TestCase):
    def setUp(self):
        self.geo = hou.Geometry()
        self.stage = Usd.Stage.CreateInMemory()
        self.warnings = []
        self.bound = []
        sop = SimpleNamespace(path=lambda: "/obj/g/out", geometryAtFrame=lambda f: self.geo)
        self.obj = SimpleNamespace(renderNode=lambda: sop, path=lambda: "/obj/g",
                                   parm=lambda name: None,
                                   worldTransformAtTime=lambda t: hou.hmath.buildTranslate((1, 2, 3)))

    def export(self):
        count = usd_curves.author(self.stage, self.obj, 1, "/G",
                                  lambda p, s: self.bound.append((p, s)), self.warnings)
        self.assertEqual(count, len(self.bound))
        return [UsdGeom.BasisCurves(p) for p, _ in self.bound]

    def line(self):
        line = self.geo.createPolygon()
        line.setIsClosed(False)
        for i in range(4):
            point = self.geo.createPoint()
            point.setPosition((i, 0, 0))
            line.addVertex(point)
        return line

    def test_cubic_and_rational(self):
        for weight in (1., 2.):
            curve = self.geo.createBezierCurve(4)
            for i, v in enumerate(curve.vertices()):
                v.point().setPosition((i, i % 2, 0))
            curve.vertices()[1].point().setWeight(weight)
        native, fallback = self.export()
        self.assertEqual(native.GetTypeAttr().Get(), "cubic")
        self.assertEqual(native.GetBasisAttr().Get(), "bezier")
        self.assertEqual(list(native.GetCurveVertexCountsAttr().Get()), [4])
        self.assertEqual(fallback.GetTypeAttr().Get(), "linear")
        self.assertEqual(len(fallback.GetPointsAttr().Get()), 17)
        self.assertEqual(fallback.GetWidthsInterpolation(), "constant")
        self.assertAlmostEqual(fallback.GetWidthsAttr().Get()[0], .01)
        self.assertTrue(any("sampled" in w for w in self.warnings))

    def test_oriented_taper_and_closed_mesh_exclusion(self):
        self.geo.addAttrib(hou.attribType.Point, "pscale", 1.)
        self.geo.addAttrib(hou.attribType.Point, "N", (0., 0., 2.))
        width = self.geo.addAttrib(hou.attribType.Vertex, "width", 0.)
        for i, v in enumerate(self.line().vertices()):
            v.setAttribValue(width, (3-i)*.25)
        self.line().setIsClosed(True)
        curve, = self.export()
        self.assertEqual(curve.GetWidthsInterpolation(), "vertex")
        self.assertEqual(list(curve.GetWidthsAttr().Get()), [.75, .5, .25, 0.])
        self.assertEqual(len(curve.GetNormalsAttr().Get()), 4)
        self.assertEqual(tuple(curve.GetNormalsAttr().Get()[0]), (0., 0., 1.))
        self.assertEqual(curve.GetPrim().GetAttribute("primvars:cycles:object:curve_shape").Get(),
                         "oriented")

    def test_uniform_pscale_and_basis_groups(self):
        basis = self.geo.addAttrib(hou.attribType.Prim, "usd_basis", "")
        radius = self.geo.addAttrib(hou.attribType.Prim, "pscale", .5)
        for name, size in (("bspline", .25), ("bspline", .5), ("catmullRom", .125)):
            line = self.line()
            line.setAttribValue(basis, name)
            line.setAttribValue(radius, size)
        spline, catmull = self.export()
        self.assertEqual(spline.GetWidthsInterpolation(), "uniform")
        self.assertEqual(list(spline.GetWidthsAttr().Get()), [.5, 1.])
        self.assertEqual(catmull.GetBasisAttr().Get(), "catmullRom")


if __name__ == "__main__":
    unittest.main()
