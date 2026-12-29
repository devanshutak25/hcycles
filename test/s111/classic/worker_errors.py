# SPDX-License-Identifier: Apache-2.0
"""Exercise Classic renderer diagnostics without Houdini or a render device."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_classic import hydra_output, worker


class WorkerErrors(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.image = self.root / "image.exr"

    def test_missing_husk_points_to_houdini(self):
        with self.assertRaisesRegex(RuntimeError, "Classic Hydra husk.*HFS") as error:
            hydra_output._run([str(self.root / "missing-husk")], self.image, None)
        self.assertNotIn("HCYCLES_STANDALONE", str(error.exception))
        self.assertIsInstance(error.exception.__cause__, OSError)

    def test_missing_standalone_keeps_its_own_guidance(self):
        with self.assertRaisesRegex(RuntimeError, "standalone.*HCYCLES_STANDALONE"):
            worker.render("<cycles/>", self.image, executable=self.root / "missing-cycles")

    def test_zero_exit_without_usable_image(self):
        with patch.object(worker, "_run", return_value=0):
            for empty in (False, True):
                if empty:
                    self.image.touch()
                with self.assertRaisesRegex(RuntimeError, "missing or empty image"):
                    hydra_output._run(["husk"], self.image, None)

    def test_crash_preserves_hex_status_and_bounded_log(self):
        def crash(cmd, stdout, stderr, cancel, **kwargs):
            stderr.write(b"noise" * 3000 + b"\rOptiX device lost")
            return -1073741819

        with patch.object(worker, "_run", side_effect=crash), self.assertRaisesRegex(
                RuntimeError, "0xC0000005") as error:
            hydra_output._run(["husk"], self.image, None)
        self.assertTrue(str(error.exception).endswith("OptiX device lost"))
        self.assertLess(len(str(error.exception)), 9000)

    def test_cancel_takes_precedence_over_exit(self):
        with patch.object(worker, "_run", return_value=1), self.assertRaises(worker.RenderCancelled):
            hydra_output._run(["husk"], self.image, iter([False, True]).__next__)


if __name__ == "__main__":
    unittest.main()
