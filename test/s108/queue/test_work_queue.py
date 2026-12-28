"""Tiny synchronous fakes only."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini" / "python3.13libs"))
from cycles_work_queue import WorkQueue


class QueueTests(unittest.TestCase):
    def test_interactive_arrival_between_steps(self):
        queue = WorkQueue()
        calls = []

        def index():
            calls.append("index")
            if len(calls) == 1:
                queue.submit("interactive", lambda: calls.append("edit"))
                return True

        queue.submit("indexing", index)
        self.assertEqual(calls, [])
        for _ in range(3):
            self.assertTrue(queue.run_one())
        self.assertEqual(calls, ["index", "edit", "index"])
        self.assertFalse(queue.run_one())

    def test_sustained_load_rotates_classes_and_jobs(self):
        queue = WorkQueue(interactive_burst=2)
        calls = []

        def repeat(name):
            calls.append(name)
            return True

        for kind, name in (("prefetching", "p"), ("indexing", "i"),
                           ("maintenance", "m"), ("interactive", "a"),
                           ("interactive", "b"), ("maintenance", "n")):
            queue.submit(kind, lambda name=name: repeat(name))
        for _ in range(12):
            queue.run_one()
        self.assertEqual("".join(calls), "abmabiabpabn")

    def test_cancel_pending_and_active(self):
        queue = WorkQueue()
        pending = queue.submit("maintenance", self.fail)

        def cancel_both():
            self.assertTrue(queue.cancel(pending))
            self.assertFalse(queue.cancel(pending))
            self.assertTrue(queue.cancel(active))
            self.assertFalse(queue.cancel(active))
            return True

        active = queue.submit("interactive", cancel_both)
        queue.run_one()
        self.assertFalse(queue.run_one())

    def test_failure_releases_dispatch_guard(self):
        queue = WorkQueue()
        failed = queue.submit("interactive", queue.run_one)
        queue.submit("prefetching", lambda: None)
        with self.assertRaisesRegex(RuntimeError, "recursively"):
            queue.run_one()
        self.assertFalse(queue.cancel(failed))
        self.assertTrue(queue.run_one())
        self.assertFalse(queue.run_one())

    def test_invalid_inputs(self):
        for value in (True, 0, -1, 1.5):
            with self.assertRaises(ValueError):
                WorkQueue(value)
        queue = WorkQueue()
        with self.assertRaises(ValueError):
            queue.submit("unknown", self.fail)
        with self.assertRaises(TypeError):
            queue.submit("interactive", None)


if __name__ == "__main__":
    unittest.main()
