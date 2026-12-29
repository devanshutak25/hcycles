# SPDX-License-Identifier: Apache-2.0
"""Exercise the panel's real callbacks without Houdini, Qt or a renderer."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_classic import viewer


class NoLayout(type):
    def __call__(cls):
        return object.__new__(cls)


class Widget(metaclass=NoLayout):
    pass


class PanelCancellation(unittest.TestCase):
    def setUp(self):
        widgets = SimpleNamespace(QWidget=Widget, QLabel=object, QComboBox=object,
                                  QLineEdit=Widget)
        with patch.dict(sys.modules, {"hou": Mock(), "PySide6": Mock(QtWidgets=widgets)}):
            self.panel = p = viewer.createInterface()
        for name in ("source controller sender isVisible live first_preview poll auto "
                     "warning status reload start_button stop_button color_controls aov").split():
            setattr(p, name, Mock())
        p.rop = p.history = None
        p.fast_scan = False
        p.source.currentIndex.return_value = 0
        p.isVisible.return_value = True
        self.old = p.controller
        self.new = Mock()

    def replace_controller(self):
        p = self.panel
        p.stop()
        p.controller = self.new
        p.status.reset_mock()
        p.live.reset_mock()

    def restart_then_fail(self, *args, **kwargs):
        self.replace_controller()
        raise RuntimeError("old session failed")

    def assert_replacement_untouched(self):
        self.assertIs(self.panel.controller, self.new)
        self.new.close.assert_not_called()
        self.panel.status.setText.assert_not_called()
        self.panel.live.start.assert_not_called()

    def test_restart_during_draw(self):
        self.old.pump.side_effect = self.restart_then_fail
        self.panel.pump()
        self.assert_replacement_untouched()

    def test_restart_during_export(self):
        self.old.update.side_effect = self.restart_then_fail
        self.panel.refresh()
        self.assert_replacement_untouched()

    def test_restart_during_rop_sync_skips_replacement_update(self):
        def sync():
            self.replace_controller()
            return True, False

        self.panel.rop = Mock()
        self.panel.sync_rop = sync
        self.panel.refresh()
        self.new.update.assert_not_called()
        self.assert_replacement_untouched()

    def test_replaced_export_cannot_report_rendering(self):
        def export(**kwargs):
            self.replace_controller()
            return True

        self.panel.frame = 1
        self.old.update.side_effect = export
        self.panel.refresh()
        self.assert_replacement_untouched()

    def test_restart_during_pass_switch(self):
        self.old.set_aov.side_effect = self.restart_then_fail
        self.panel.change_pass()
        self.assert_replacement_untouched()

    def test_stop_during_export_preserves_stopped_status(self):
        def cancel(**kwargs):
            self.panel.stop()
            raise RuntimeError("cancelled")
        self.old.update.side_effect = cancel
        self.panel.refresh()
        self.panel.status.setText.assert_called_once_with("Stopped")
        self.old.close.assert_called_once()

    def test_current_draw_failure_still_stops(self):
        self.old.pump.side_effect = RuntimeError("draw failed")
        self.panel.pump()
        self.old.close.assert_called_once()
        self.assertIsNone(self.panel.controller)
        self.assertIn("draw failed", self.panel.status.setText.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
