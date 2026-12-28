"""Single-threaded cancellation checks with two fake pixels."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))

import numpy as np
from cycles_adaptive_preview import make_on_idle
from cycles_raster import Handoff


class Window:
    def __init__(self):
        self.state = Handoff()

    def camera(self):
        return None, None, 2, 1

    def isVisible(self):
        return True

    def present(self, generation, rgba):
        return self.state.present(generation, lambda: rgba)


class Cancellation(unittest.TestCase):
    def setUp(self):
        self.window = Window()
        self.queue = []
        self.calls = []
        self.hook = lambda request: None

        def acquire(request):
            self.calls.append("acquire")

            def sample(batch):
                self.calls.append("sample")
                self.hook(request)
                return [(0, 0, 0)]

            guide = np.ones((1, 2))
            return dict(sample=sample, depth=guide, shadow=guide, glossy=guide)

        def display(request, result):
            self.calls.append("display")
            return np.zeros((1, 2, 4), dtype=np.uint8)

        self.idle = make_on_idle(self.queue.append, acquire, display, ray_budget=2,
                                 time_budget_ms=10, tile_size=1, radius=0, clock=lambda: 0.)

    def schedule(self):
        self.idle(self.window, self.window.state.generation, *self.window.camera())
        return self.queue.pop(0)

    def test_edit_before_next_idle(self):
        def edit(request):
            self.window.state.edit()  # also used by closeEvent
            self.assertTrue(request.cancelled())

        self.hook = edit
        work = self.schedule()
        self.assertFalse(work()())
        self.assertEqual(self.calls, ["acquire", "sample"])

    def test_replaced_and_current(self):
        stale = self.schedule()
        current = self.schedule()
        self.assertFalse(stale()())
        self.assertEqual(self.calls, [])
        self.assertTrue(current()())
        self.assertEqual(self.calls, ["acquire", "sample", "sample", "display"])

    def test_other_frame_wins(self):
        queued = self.schedule()
        self.window.state.accept(0, cycles=True)
        self.assertFalse(queued()())
        self.assertEqual(self.calls, [])

    def test_edit_after_work(self):
        work = self.schedule()
        finish = work()
        self.window.state.edit()
        self.assertFalse(finish())
        self.assertIsNone(self.window.state.frame)

    def test_window_gone(self):
        queued = self.schedule()
        del self.window
        self.assertFalse(queued()())
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
