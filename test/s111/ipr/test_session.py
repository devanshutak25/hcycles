"""Host-free scheduling and lifetime tests. No worker, viewport or GL calls."""
from contextlib import nullcontext
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

LIB = Path(__file__).resolve().parents[3] / "houdini/python3.13libs"
sys.path.insert(0, str(LIB))
from cycles_classic import viewport


def session_type():
    spec = spec_from_file_location("cycles_classic._session_fixture",
                                   LIB / "cycles_classic/hydra_ipr.py")
    module = module_from_spec(spec)
    with patch.dict(sys.modules, {"PySide6": Mock(), "pxr": Mock()}):
        spec.loader.exec_module(module)
    return module.Session


Session = session_type()


class SessionTests(unittest.TestCase):
    def setUp(self):
        s = self.session = Session.__new__(Session)
        s.current = nullcontext
        s.events, s.engine, s.fbo = Mock(), Mock(), Mock()
        s.surface, s.stage, s.params = Mock(), Mock(), Mock()
        s.readback, s.publish = Mock(), Mock()
        s.closed = s.drawing = False
        s.ctx, s.submitting = Mock(), False
        s.active = True
        s.last = s.events.revision.return_value = object()
        s.engine.IsConverged.return_value = True
        s.frame, s.hou = 1, SimpleNamespace(frame=lambda: 2)

    def change(self, *_):
        self.session.events.revision.return_value = object()

    def test_skip_old_draw(self):
        s = self.session
        self.change()
        s.pump()
        s.engine.Render.assert_not_called()
        s.publish.assert_not_called()

    def test_each_draw_clears_color_and_depth_before_compositing(self):
        s = self.session
        gl = s.ctx.functions.return_value
        calls = []
        gl.glClear.side_effect = lambda mask: calls.append(mask)
        s.engine.Render.side_effect = lambda *_: calls.append("render")
        s.engine.IsConverged.side_effect = [False, True]
        s.submitting = True
        s.pump()
        s.readback.assert_not_called()
        s.publish.assert_not_called()
        s.pump()
        self.assertEqual(calls, [0x4100, "render", 0x4100, "render"])
        s.publish.assert_called_once_with(s.readback.return_value, True)

    def test_immediate_convergence_keeps_first_image(self):
        s = self.session
        s.submitting = True
        s.pump()
        s.publish.assert_called_once_with(s.readback.return_value, True)

    def test_edit_during_draw_skips_readback_and_releases_fbo(self):
        s = self.session
        s.engine.Render.side_effect = self.change
        s.pump()
        s.fbo.release.assert_called_once()
        s.readback.assert_not_called()
        s.publish.assert_not_called()

    def test_edit_during_readback_skips_publish(self):
        s = self.session
        s.readback.side_effect = self.change
        s.pump()
        s.readback.assert_called_once()
        s.publish.assert_not_called()

    def test_manual_mode_finishes_captured_frame(self):
        s = self.session
        self.change()
        s.pump(live=False)
        s.publish.assert_called_once_with(s.readback.return_value, True)
        self.assertFalse(s.active)

    def test_frame_fallback_without_callbacks(self):
        s = self.session
        s.last = None
        s.pump()
        s.engine.Render.assert_not_called()

    def test_close_during_draw_releases_then_disposes_once(self):
        s = self.session
        order = []
        s.fbo.release.side_effect = lambda: order.append("release")
        s.surface.destroy.side_effect = lambda: order.append("destroy")
        s.engine.Render.side_effect = lambda *_: s.close()
        s.pump()
        s.close()
        self.assertEqual(order, ["release", "destroy"])
        s.events.close.assert_called_once()
        s.publish.assert_not_called()
        self.assertIsNone(s.engine)
        self.assertFalse(s.update(force=True))

    def test_close_during_snapshot(self):
        s = self.session

        def snapshot():
            s.close()
            return object(), "/Camera", 10, 10

        s.snapshot = snapshot
        self.assertFalse(s.update(force=True))
        self.assertIsNone(s.stage)

    def test_nested_timer_cannot_double_submit(self):
        s = self.session
        s.engine.Render.side_effect = lambda *_: s.pump()
        s.pump()
        s.engine.Render.assert_called_once()
        s.publish.assert_called_once()

    def test_desktop_lookup_uses_only_visible_scene_viewers(self):
        class Viewer:
            def __init__(self, active):
                self.isCurrentTab = lambda: active
                self.name = lambda: "fixture"

        tabs = (object(), Viewer(False), Viewer(True))
        desktop = SimpleNamespace(paneTabs=lambda: tabs)
        hou = SimpleNamespace(SceneViewer=Viewer, ui=SimpleNamespace(curDesktop=lambda: desktop))
        old = Mock()
        with patch.dict(sys.modules, {"hou": hou}), patch.dict(viewport._overlays, fixture=old):
            self.assertFalse(viewport.toggle())
            old.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
