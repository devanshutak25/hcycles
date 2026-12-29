# SPDX-License-Identifier: Apache-2.0
"""Run with USD Python and houdini/python3.13libs on PYTHONPATH. No render required."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

from pxr import Sdf, Usd, UsdRender

from cycles_classic.hydra_output import _settings
with patch.dict(sys.modules, {"hou": Mock()}):
    from cycles_rendervars import author


FORMAT = "driver:parameters:aov:format"
HUSK = "driver:parameters:aov:husk:format"


class BeautyTest(unittest.TestCase):
    def setUp(self):
        self.stage = Usd.Stage.CreateInMemory()
        var = UsdRender.Var.Define(self.stage, "/Vars/beauty")
        var.CreateSourceTypeAttr("raw")
        var.CreateSourceNameAttr("color")
        var.CreateDataTypeAttr("color4f")
        self.prim = var.GetPrim()
        self.prim.CreateAttribute(HUSK, Sdf.ValueTypeNames.String).Set("color4f")
        product = UsdRender.Product.Define(self.stage, "/Products/renderproduct")
        product.CreateOrderedVarsRel().SetTargets([var.GetPath()])
        self.node = Mock()
        self.node.editableStage.return_value = self.stage
        top = self.node.parent.return_value
        parms = dict(rendervarsparentprimpath="/Vars", renderproductsparentprimpath="/Products",
                     imagefilters="", camera="")
        top.evalParm.side_effect = lambda name: parms.get(name, 0)
        top.parm.return_value.evalAsString.return_value = "none"

    def check_float(self, prim):
        self.assertEqual(prim.GetAttribute(FORMAT).GetTypeName(), Sdf.ValueTypeNames.Token)
        for name in ("dataType", FORMAT, HUSK):
            self.assertEqual(prim.GetAttribute(name).Get(), "color4f")

    def test_solaris(self):
        author(self.node)
        author(self.node)
        self.check_float(self.prim)

    def test_preserve_driver(self):
        attr = self.prim.CreateAttribute(FORMAT, Sdf.ValueTypeNames.Token)
        attr.Set("color4h")
        author(self.node)
        self.assertEqual(attr.Get(), "color4h")
        attr.Block()
        author(self.node)
        self.assertIsNone(attr.Get())

    def test_custom_var(self):
        for key, value in ((HUSK, "color4h"), ("sourceName", "depth"), ("sourceType", "lpe"),
                           ("dataType", "color3f")):
            with self.subTest(key=key):
                attr = self.prim.GetAttribute(key)
                original = attr.Get()
                attr.Set(value)
                author(self.node)
                self.assertFalse(self.prim.HasProperty(FORMAT))
                self.assertEqual(attr.Get(), value)
                attr.Set(original)

    def test_animated_husk_format(self):
        attr = self.prim.GetAttribute(HUSK)
        attr.Set("color4h", 2)
        author(self.node)
        self.assertFalse(self.prim.HasProperty(FORMAT))
        self.assertEqual(attr.Get(2), "color4h")

    def test_classic(self):
        _settings(self.stage, "/Cam", Path("sun.exr"),
                  dict(width=64, height=64, samples=1, device="CPU", denoise=False,
                       adaptive=False, passes=["color", "depth"]))
        self.check_float(self.stage.GetPrimAtPath("/Render/Vars/color"))
        self.assertFalse(self.stage.GetPrimAtPath("/Render/Vars/depth").HasProperty(FORMAT))


if __name__ == "__main__":
    unittest.main()
