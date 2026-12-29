# SPDX-License-Identifier: Apache-2.0
from contextlib import nullcontext
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_convert import api, bindings, discovery, ui


class ConverterMenuTests(unittest.TestCase):
    def setUp(self):
        self.hou = Mock()
        self.hou.selectedNodes.return_value = ()
        self.hou.ui.selectFromList.return_value = (4,)  # Cycles, update assignments
        self.hou.node.return_value = "/"
        self.enterContext(patch.dict(sys.modules, hou=self.hou))
        self.scan = self.enterContext(patch.object(discovery, "sources", return_value=["batch"]))
        self.convert = self.enterContext(patch.object(api, "convert_sources"))
        self.convert.return_value = [api.Result("/mat/wood", graph=object(), report={"status": "partial"})]

    def test_cancel_only_analyzes(self):
        self.hou.ui.displayMessage.return_value = 1
        self.assertEqual(ui.run("/mat", scene=True), [])
        self.convert.assert_called_once_with(["batch"], target="cycles", analyze=True)
        args, kwargs = self.hou.ui.displayMessage.call_args
        for phrase in ("1 of 1", "Cycles", "Update material assignments", "compatibility warnings"):
            self.assertIn(phrase, args[0])
        self.assertIn("/mat/wood", kwargs["details"])
        self.assertIn("USD prim bindings stay unchanged", args[0])
        self.assertEqual(kwargs["buttons"][kwargs["close_choice"]], "Cancel")

    def test_confirm_writes_once(self):
        self.hou.ui.displayMessage.return_value = 0
        ui.run("/mat", scene=True)
        self.scan.assert_called_once_with(["/"])
        self.assertEqual(self.convert.call_args_list, [
            call(["batch"], target="cycles", analyze=True),
            call(["batch"], target="cycles", assign=True, analyze=False),
        ])

    def test_empty_scene_has_no_write_prompt(self):
        self.convert.return_value = []
        ui.run("/mat", scene=True)
        self.convert.assert_called_once_with(["batch"], target="cycles", analyze=True)
        self.assertIn("No materials found in the scene", self.hou.ui.displayMessage.call_args.args[0])

    def test_empty_selection_guidance(self):
        self.convert.return_value = []
        ui.run("/mat/unused")
        self.assertIn("Select a material", self.hou.ui.displayMessage.call_args.args[0])

    def test_explicit_batch_ignores_selections_in_other_networks(self):
        batch = ("/mat/wood", "/mat/stone")
        self.hou.selectedNodes.return_value = ("/obj/stale", *batch)
        with patch.object(api, "convert_nodes", return_value=[]) as convert:
            ui.run(batch[-1], selection=batch)
            convert.assert_called_once_with(batch, target="both", assign=False, analyze=False)
            self.hou.selectedNodes.assert_not_called()


class ConversionDiagnosticsTests(unittest.TestCase):
    def test_success_with_partial_coverage_is_visible_without_opening_details(self):
        material = Mock()
        material.path.return_value = "/mat/new"
        result = api.Result("/mat/src", materials={"cycles": material}, report={"status": "partial"})
        text, _ = ui._summary([result], "cycles", False)
        self.assertIn("Converted 1 of 1", text)
        self.assertIn("compatibility warnings", text)

    def test_assignment_warnings_stay_separate_from_material_compatibility(self):
        hou = Mock()
        hou.undos.group.return_value = nullcontext()
        hou.Vector2.return_value = 1
        anchor, writer = Mock(), Mock()
        anchor.path.return_value = "/mat/src"
        anchor.position.return_value = 0
        material = writer.build.return_value
        material.path.return_value = "/mat/new"
        warning = "/obj/geo/shop_materialpath: assignment is locked"
        with patch.dict(sys.modules, hou=hou), patch.object(api, "canonicalize"), \
                patch.object(api, "_writer", return_value=writer), \
                patch.object(api.diagnostics, "report", return_value={"status": "compatible"}), \
                patch.object(api.diagnostics, "format_report", return_value="Compatible"), \
                patch.object(bindings, "reassign", return_value=[warning]) as reassign:
            results = api.convert_sources([(anchor, object())], target="cycles", assign=True)
        reassign.assert_called_once_with({"/mat/src": "/mat/new"})
        material.setComment.assert_called_once_with("Compatible")
        text, details = ui._summary(results, "cycles", False)
        self.assertIn("1 scene assignment warning", text)
        self.assertNotIn("compatibility warnings", text)
        self.assertIn(warning, details)


if __name__ == "__main__":
    unittest.main()
