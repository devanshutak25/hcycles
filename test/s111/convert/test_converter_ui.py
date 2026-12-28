# SPDX-License-Identifier: Apache-2.0
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_convert import api, discovery, ui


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


if __name__ == "__main__":
    unittest.main()
