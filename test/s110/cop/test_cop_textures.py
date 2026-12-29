# SPDX-License-Identifier: Apache-2.0
"""Small fake HOM fixtures. No Houdini process or renderer required."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_classic import cop_textures, materials


class Legacy:
    pixels = b"first"

    def saveImage(self, path, frames):
        self.frames = frames
        Path(path).write_bytes(self.pixels)


class CopTests(unittest.TestCase):
    def setUp(self):
        self.node = Legacy()
        self.hou = SimpleNamespace(
            Cop2Node=Legacy, CopNode=type("Cop", (), {}), Error=RuntimeError,
            node=lambda path: self.node if path == "/img/out" else None,
            text=SimpleNamespace(expandStringAtFrame=lambda value, frame: value),
        )
        self.enterContext(patch.dict(sys.modules, hou=self.hou))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_repeated_cook_and_detached_reader(self):
        with cop_textures.job_directory(self.root):
            first = cop_textures.resolve("op:/img/out", 7)
            self.assertEqual(self.node.frames, (7, 7))
            self.assertEqual(first, cop_textures.resolve("op:/img/out", 7))
            self.node.pixels = b"edited"
            second = cop_textures.resolve("op:/img/out", 7)
        self.assertTrue(Path(first).is_relative_to(self.root.resolve()))
        self.assertEqual(Path(first).read_bytes(), b"first")
        self.assertEqual(Path(second).read_bytes(), b"edited")

    def test_legacy_hom_integer_frame_range(self):
        with cop_textures.job_directory(self.root):
            cop_textures.resolve("op:/img/out", 2.0)
            self.assertTrue(all(type(f) is int for f in self.node.frames))
            with self.assertRaisesRegex(ValueError, "whole frame"):
                cop_textures.resolve("op:/img/out", 2.5)

    def test_material_plan_and_xml(self):
        plan = materials.Plan()
        key = plan.add("image_texture", "map", filename="op:/img/out")
        with (cop_textures.job_directory(self.root),
              patch.object(materials.discovery, "sources", return_value=[("", None)]),
              patch.object(materials, "_plan", return_value=plan)):
            result = materials._assigned("/mat/test", 12)
        self.assertEqual(self.node.frames, (12, 12))
        filename = result.nodes[key].parms["filename"]
        self.assertTrue(Path(filename).is_file())
        self.assertNotIn("op:", materials._xml(result, "test"))

    def test_copernicus_frame_and_constant(self):
        from unittest.mock import MagicMock
        node = self.hou.CopNode()
        layer = MagicMock()
        layer.isConstant.return_value = True
        node.layerAtFrame = MagicMock(return_value=layer)
        self.node = node
        def write(hou, image, path, directory):
            path.write_bytes(b"cop")
            return directory / "test.exr"

        with (cop_textures.job_directory(self.root),
              patch.object(cop_textures, "_write_layer", side_effect=write)):
            cop_textures.resolve("op:/img/out", 3.5)
        node.layerAtFrame.assert_called_once_with(3.5)
        layer.freeze.return_value.__enter__.return_value.expandConstant.assert_called_once()

    def test_invalid_and_empty(self):
        self.assertEqual(cop_textures.resolve("map.<UDIM>.exr", 1), "map.<UDIM>.exr")
        self.node.pixels = b""
        with cop_textures.job_directory(self.root):
            for path in ("op:relative", "op:/img/missing", "op:/img/out"):
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, "frame 4"):
                    cop_textures.resolve(path, 4)
        self.assertFalse(list(self.root.rglob("*.exr")))
