"""Host-free fixtures for viewport math. No Qt, GL or Houdini imports."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_classic.viewport import _Overlay, _projection, _rectangle


class Viewport(unittest.TestCase):
    def test_close_during_cook_skips_camera_and_draw(self):
        overlay = _Overlay.__new__(_Overlay)
        session = overlay.session = Mock(fbo=None, closed=False)
        session.update.side_effect = lambda **kw: overlay.destroyed()
        overlay.name = "test"
        view = Mock()
        overlay._render_view(view)
        session.close.assert_called_once()
        view.author.assert_not_called()
        session.pump.assert_not_called()

    def test_camera_change_marks_first_submission(self):
        overlay = _Overlay.__new__(_Overlay)
        overlay.rendered = None
        session = overlay.session = Mock(fbo=None, closed=False, submitting=False)
        session.update.return_value = False
        view = Mock()
        overlay._render_view(view)
        view.author.assert_called_once_with(session.stage)
        self.assertTrue(session.submitting)
        session.pump.assert_called_once()

    def test_quad_on_left_monitor(self):
        self.assertEqual(_rectangle((-800, 20, 800, 600), (100, 80, 300, 200), 1),
                         (-700, 340, 300, 200))

    def test_high_dpi_bottom_right(self):
        self.assertEqual(_rectangle((15, 20, 1000, 600), (1000, 0, 1000, 600), 2),
                         (515, 320, 500, 300))

    def test_reject_overlay_outside_own_pane(self):
        with self.assertRaises(ValueError):
            _rectangle((0, 0, 100, 100), (80, 0, 30, 100), 1)

    def test_perspective_dehomogenizes_and_preserves_shift(self):
        corners = ((-1., -1., -2., 2.), (3., 1., -2., 2.))
        self.assertEqual(_projection(corners, True), (100., 50., 25., 0.))

    def test_orthographic_uses_world_lengths(self):
        corners = ((-8., -6., -12., 2.), (8., 2., -12., 2.))
        self.assertEqual(_projection(corners, False), (80., 40., 0., -10.))

    def test_invalid_projection_is_rejected(self):
        for z in (0., float("nan")):
            with self.assertRaises(ValueError):
                _projection(((-1., -1., z, 1.), (1., 1., z, 1.)), True)


if __name__ == "__main__":
    unittest.main()
