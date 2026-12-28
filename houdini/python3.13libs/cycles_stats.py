"""husk's verbose render stats for Cycles (UsdRenderers.json "husk.verbose_callback").

Karma's printer (karma_stats.py) reads the Karma-named keys the Cycles render delegate reports
(GetRenderStats). Its Karma-only sections (caches, ray and shader counts, buckets) are replaced by
the Cycles samples, device, times, memory and AOV buffers.
"""
import sys

import karma_stats

from cycles_performance import performance_rows


class State(karma_stats.State):
    def populateStats(self, stats):
        stats["render_stats"].setdefault("cpu_architecture", "")
        super().populateStats(stats)

    def sayVerboseInfo(self):
        if self.verbosity == 9:
            self.dumpRenderStats()
            return
        if self.verbosity < 2:
            return
        stats = self.render_stats
        self.say("Cycles Stats:")
        for label, value in (
                ("Samples", stats.get("cyclesSamples", "?")),
                ("Device", stats.get("cyclesDevice", "?")),
                *performance_rows(stats, karma_stats.formatTime, karma_stats.formatMemory),
                ("Warnings", stats.get("cyclesWarningCount", 0))):
            self.say(f"{label:>20}: {value}")
        if stats.get("cyclesWarnings"):
            self.say(stats["cyclesWarnings"])
        if self.verbosity > 2:
            buffers = stats.get("aov_buffers", ())
            self.sayAovInfo([b["name"] for b in buffers], [b["memory"] for b in buffers],
                            [b["source"] for b in buffers])


if 'global_state' not in globals():
    global_state = State()

if __name__ == "__main__":
    global_state.main(sys.argv)
