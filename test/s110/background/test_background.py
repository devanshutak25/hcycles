# SPDX-License-Identifier: Apache-2.0
"""No Houdini, subprocess, Qt event loop or renderer required."""
from concurrent.futures import Future
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini" / "python3.13libs"))
from cycles_classic import background, hydra_output, rop, worker


class BackgroundTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.target = Path(directory.name) / "result.exr"
        self.target.write_bytes(b"previous")

    def start_frame(self, sequence=range(1, 2)):
        pending = Future()
        with patch.object(background, "ThreadPoolExecutor") as pool:
            pool.return_value.submit.return_value = pending
            job = background.Queue(None, sequence)
        with patch.object(background, "_capture",
                          lambda node, frame, allocate: allocate(self.target).write_bytes):
            self.assertTrue(job.tick())
        self.assertTrue(job.tick())
        return job, pending

    def test_range(self):
        self.assertEqual(list(background.frames(-2, 2, 2)), [-2, 0, 2])
        for args in ((1, 0, 1), (1, 2, 0), (1, 2, -1)):
            with self.assertRaises(ValueError):
                background.frames(*args)

    def test_late_cancel_wins(self):
        job, pending = self.start_frame()
        job.image.write_bytes(b"new")
        pending.set_result(None)
        job.cancel()
        self.assertFalse(job.tick())
        self.assertEqual(job.status, "Cancelled")
        self.assertEqual(self.target.read_bytes(), b"previous")
        self.assertFalse(job.image.parent.exists())

    def test_cancel_during_image_validation(self):
        job, pending = self.start_frame()
        job.image.write_bytes(b"new")
        pending.set_result(None)

        def validate(image):
            job.cancel()
            return True

        with patch.object(Path, "is_file", validate):
            self.assertFalse(job.tick())
        self.assertEqual(job.status, "Cancelled")
        self.assertEqual(job.completed, 0)
        self.assertEqual(self.target.read_bytes(), b"previous")
        self.assertFalse(job.image.parent.exists())

    def test_cleanup_failure_reports_published_frame(self):
        job, pending = self.start_frame(range(1, 3))
        job.image.write_bytes(b"new")
        pending.set_result(None)
        directory = job.directory
        self.addCleanup(directory.cleanup)
        with patch.object(directory, "cleanup", side_effect=PermissionError("locked")):
            self.assertFalse(job.tick())
        self.assertIn(f"Published {self.target}", job.status)
        self.assertIn("Cleanup failed: locked", job.status)
        self.assertEqual(job.completed, 1)
        self.assertEqual(self.target.read_bytes(), b"new")

    def test_partial_or_empty_image(self):
        for failure in (True, False):
            job, pending = self.start_frame()
            if failure:
                job.image.write_bytes(b"partial")
                pending.set_exception(RuntimeError("renderer failed"))
            else:
                job.image.touch()
                pending.set_result(None)
            self.assertFalse(job.tick())
            self.assertIn("failed", job.status)
            self.assertEqual(job.completed, 0)
            self.assertEqual(self.target.read_bytes(), b"previous")
            self.assertFalse(job.image.parent.exists())

    def test_repeat_does_not_replace_completed_frame(self):
        job, pending = self.start_frame(range(1, 3))
        job.image.write_bytes(b"first")
        pending.set_result(None)
        self.assertTrue(job.tick())
        self.assertEqual(job.completed, 1)
        with patch.object(background, "_capture",
                          lambda node, frame, allocate: allocate(self.target)):
            self.assertFalse(job.tick())
        self.assertIn("Repeated output", job.status)
        self.assertEqual(self.target.read_bytes(), b"first")

    def test_capture_failure_restores_subframe(self):
        hou = Mock()
        hou.frame.return_value = 2.5
        with patch.dict(sys.modules, hou=hou), patch.object(
                rop, "frame_inputs", side_effect=ValueError("missing camera")):
            with self.assertRaisesRegex(ValueError, "missing camera"):
                background._capture(None, 7, None)
        self.assertEqual([call.args for call in hou.setFrame.call_args_list], [(7,), (2.5,)])

    def test_husk_cancel_after_exit(self):
        with patch.object(worker, "_run", return_value=0) as run:
            cancel = Mock(side_effect=[False, True])
            with self.assertRaises(worker.RenderCancelled):
                hydra_output._run(["fake"], self.target, cancel)
            self.assertIs(run.call_args.args[-1], cancel)

    def test_hydra_capture_scopes_assets_and_filters_stage_arguments(self):
        from cycles_classic import cop_textures
        hou = Mock()
        hou.getenv.return_value = "/fake"
        usd_scene = Mock()

        def snapshot(*args, **kwargs):
            self.assertEqual(cop_textures._job.get(), self.target.parent.resolve() / "cop")
            self.assertEqual(kwargs, dict(root="root", width=64, height=32, world="/mat/sky",
                                          motion_blur=True, shutter=.25, motion_steps=5))
            return Mock(), "/Camera", 64, 32

        usd_scene.classic_stage.side_effect = snapshot
        previous = cop_textures._job.get()
        with patch.dict(sys.modules, {"hou": hou, "cycles_classic.usd_scene": usd_scene}), \
                patch.object(hydra_output, "_settings") as settings:
            run = hydra_output.prepare("root", "cam", self.target, 4, passes="depth",
                                       threads=0, width=64, height=32, world="/mat/sky",
                                       motion_blur=True, shutter=.25, motion_steps=5,
                                       custom_aovs="test")
        self.assertTrue(callable(run))
        self.assertEqual(settings.call_args.args[-1]["passes"], ["color", "depth"])
        self.assertEqual(cop_textures._job.get(), previous)
