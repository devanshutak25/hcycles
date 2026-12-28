# SPDX-License-Identifier: Apache-2.0
"""In-memory USD fixtures with fake packed primitives. No scene or renderer."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import numpy as np
from pxr import Usd, UsdGeom

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_classic import usd_instances as exporter

IDENTITY = "1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"
TRIANGLE = (f'<transform matrix="{IDENTITY}"><state><mesh P="0 0 0 1 0 0 0 1 0" '
            'verts="0 1 2" nverts="3" UV="0 0 1 0 0 1"/></state></transform>')


def attr(name, kind, size=1):
    return NS(name=lambda: name, size=lambda: size, isArrayType=lambda: False,
              dataType=lambda: NS(name=lambda: kind))


class Pack:
    def __init__(self, index, material=""):
        self.matrix = np.eye(4)
        self.matrix[3, 0] = index
        self.index = index
        self.material = material

    def fullTransform(self):
        return NS(asTuple=lambda: tuple(self.matrix.flat))

    def vertex(self, i):
        return NS(point=lambda: NS(attribValue=lambda a: (self.index * .25, 0., 1.)))

    def stringAttribValue(self, a):
        return self.material

    def attribValue(self, a):
        return self.index

    def intrinsicNames(self):
        return ("geometryid",)

    def intrinsicValue(self, name):
        return 42


class Instances(unittest.TestCase):
    def setUp(self):
        self.stage = Usd.Stage.CreateInMemory()
        self.packs = [Pack(1), Pack(2), Pack(3, "/mat/red")]
        self.bind = Mock()
        self.notes = []

    def export(self):
        geo = NS(iterPrims=lambda: iter(self.packs),
                 findPrimAttrib=lambda n: attr(n, "String"), findPointAttrib=lambda n: None,
                 primAttribs=lambda: [attr("id", "Int")],
                 pointAttribs=lambda: [attr("Cd", "Float", 3)])
        obj = NS(path=lambda: "/obj/test", parm=lambda n: None)
        hou = NS(PackedPrim=Pack, PackedGeometry=Pack, Error=RuntimeError)

        def groups(hou, prim, base, default, override):
            return tuple((override or source, TRIANGLE, ()) for source in ("/mat/a", "/mat/b"))

        with patch.dict(sys.modules, hou=hou), patch.object(
                exporter.special, "_geometry", return_value=(obj, geo)), patch.object(
                exporter.lights, "_transform", return_value=Pack(10).fullTransform()), patch.object(
                exporter, "_prototype", side_effect=groups):
            return exporter.author(self.stage, obj, 1, "/obj/test", self.bind, self.notes)

    def test_reuse_and_override(self):
        self.packs[1].matrix[:3, :3] = [[0, 2, 0], [3, 0, 0], [0, 0, 4]]
        self.assertTrue(self.export(), self.notes)
        pi = UsdGeom.PointInstancer.Get(self.stage, "/obj/test/instances")
        self.assertEqual(list(pi.GetProtoIndicesAttr().Get()), [0, 0, 1])
        self.assertEqual(len(pi.GetPrototypesRel().GetTargets()), 2)
        self.assertEqual(list(pi.GetIdsAttr().Get()), [1, 2, 3])
        pv = UsdGeom.PrimvarsAPI(pi).GetPrimvar("displayColor")
        self.assertEqual(pv.GetInterpolation(), "vertex")
        self.assertEqual(tuple(pv.Get()[1]), (.5, 0., 1.))
        self.assertEqual([call.args[1] for call in self.bind.call_args_list],
                         ["/mat/a", "/mat/b", "/mat/red", "/mat/red"])
        time = Usd.TimeCode.Default()
        matrices = pi.ComputeInstanceTransformsAtTime(time, time)
        np.testing.assert_allclose(np.array(matrices[1]), self.packs[1].matrix, atol=.003)
        self.assertEqual(pi.GetLocalTransformation()[3][0], 10)

    def test_shear_rejects_all(self):
        self.packs[-1].matrix[0, 1] = .5
        self.assertFalse(self.export())
        self.assertFalse(self.stage.GetPrimAtPath("/obj/test/instances"))
        self.bind.assert_not_called()

    def test_unique_bindings_use_fallback(self):
        self.packs.pop(0)
        self.assertFalse(self.export())
        self.assertFalse(self.stage.GetPrimAtPath("/obj/test/instances"))

    def test_failed_binding_removes_instancer_and_children(self):
        self.bind.side_effect = RuntimeError("fixture")
        self.assertFalse(self.export())
        self.assertFalse(self.stage.GetPrimAtPath("/obj/test/instances"))
        self.assertIn("fixture", self.notes[-1])


class HoudiniInstances(unittest.TestCase):
    def test_packed_copy_to_points(self):
        try:
            import hou
        except ImportError:
            self.skipTest("Requires hython")
        from cycles_classic import usd_scene

        obj = hou.node("/obj").createNode("geo")
        self.addCleanup(obj.destroy)
        pack = obj.createNode("pack")
        pack.setInput(0, obj.createNode("box"))
        line = obj.createNode("line")
        line.parm("points").set(3)
        line.parmTuple("dir").set((0., 1., 0.))
        line.parm("dist").set(1.)
        copy = obj.createNode("copytopoints")
        copy.setInput(0, pack)
        copy.setInput(1, line)
        copy.setRenderFlag(True)
        copy.setDisplayFlag(True)
        stage = Usd.Stage.CreateInMemory()
        notes = []
        usd_scene._geometry(stage, obj, None, 1, notes)
        self.assertEqual(notes, [])
        pi = UsdGeom.PointInstancer.Get(stage, "/Objects" + obj.path() + "/instances")
        self.assertTrue(pi)
        self.assertEqual(len(pi.GetPrototypesRel().GetTargets()), 1)
        self.assertEqual(list(pi.GetProtoIndicesAttr().Get()), [0, 0, 0])
        np.testing.assert_allclose(np.asarray(pi.GetPositionsAttr().Get()),
                                   [[0., 0., 0.], [0., .5, 0.], [0., 1., 0.]])
        self.assertEqual(sum(p.IsA(UsdGeom.Mesh) for p in stage.Traverse()), 1)


if __name__ == "__main__":
    unittest.main()
