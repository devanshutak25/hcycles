"""Single-threaded fake delegate and husk callback checks."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LIB = Path(__file__).resolve().parents[3] / "houdini" / "python3.13libs"
with patch.object(sys, "path", [str(LIB), *sys.path]):
    from cycles_performance import performance_rows
    with patch.dict(sys.modules, karma_stats=SimpleNamespace(
            State=object, formatTime=lambda n: f"{n}s", formatMemory=lambda n: f"{n}B")):
        import cycles_stats


class Diagnostics(unittest.TestCase):
    def test_delegate(self):
        stats = dict(totalClockTime=12, loadClockTime=2, ttfp=3,
                     totalMemory=1024, peakMemory=2097152,
                     system_memory={"peak": 999}, renderProgressAnnotation="Denoising")
        rows = dict(performance_rows(stats))
        self.assertEqual(rows["Render Time"], "10 s")
        self.assertEqual(rows["Cycles Memory"], "current 1 KiB, peak 2 MiB")
        self.assertEqual(rows["Time to First Pixel"], "3 s")
        for label in ("Synchronization", "Path Tracing", "Denoising", "Display"):
            self.assertEqual(rows[label], "not timed separately")

    def test_husk_aliases_and_zero(self):
        stats = {"system_time": {"wallclock": 4, "totaltime": 99},
                 "load_time": {"wallclock": 0}, "peakMemory": 0}
        rows = dict(performance_rows({"render_stats": stats}))
        self.assertEqual(rows["Load Time"], "0 s")
        self.assertEqual(rows["Render Time"], "4 s")
        self.assertEqual(rows["Cycles Memory"], "current not reported, peak 0 B")

    def test_incomplete_or_inconsistent(self):
        for stats in ({}, {"render_stats": None}, dict(totalClockTime=2),
                      dict(totalClockTime=1, loadClockTime=2),
                      dict(load_time=None, totalClockTime=float("nan"), ttfp=-1,
                           totalMemory=True, peakMemory=float("inf"))):
            rows = dict(performance_rows(stats))
            self.assertEqual(rows["Render Time"], "not reported")
            self.assertEqual(rows["Time to First Pixel"], "not reported")
            self.assertEqual(rows["Cycles Memory"], "current not reported, peak not reported")

    def test_verbose_callback(self):
        lines = []
        state = cycles_stats.State()
        state.say = lines.append
        state.render_stats = dict(totalClockTime=5, loadClockTime=1, peakMemory=42,
                                  cyclesWarnings="Example warning")
        state.verbosity = 2
        state.sayVerboseInfo()
        self.assertIn("Render Time: 4s", [line.strip() for line in lines])
        self.assertTrue(any("peak 42B" in line for line in lines))
        self.assertIn("Example warning", lines)
        lines.clear()
        state.verbosity = 1
        state.sayVerboseInfo()
        self.assertEqual(lines, [])


if __name__ == "__main__":
    unittest.main()
