"""Opt-in primary sample control for a single interactive preview stream."""

from math import isfinite


class PreviewQuality:
    """Keep one instance per viewport and update serially once per frame.

    Pass the original ray budget each time. The result limits the next sparse
    preview only. Keep the scheduler's separate time deadline in effect.
    """

    _STEPS = 16

    def __init__(self):
        self.reset()

    def reset(self):
        """Forget feedback when replacing the preview stream."""
        self._level = self._STEPS

    def update(self, *, speed, elapsed_ms, frame_budget_ms, ray_budget):
        """Use current speed in viewport spans/sec and previous frame cost.

        Supply zero elapsed time before the first frame. A zero budget for
        either time or rays suspends sampling without changing feedback.
        """
        if type(ray_budget) is not int or ray_budget < 0:
            raise ValueError("Expected a nonnegative integer ray budget")
        if any(not isfinite(x) or x < 0 for x in (speed, elapsed_ms, frame_budget_ms)):
            raise ValueError("Expected finite nonnegative speed and frame times")
        if not ray_budget or not frame_budget_ms:
            return 0

        # One viewport span per second caps sampling at a quarter. Even
        # sustained fast motion keeps a small allowance for fresh samples.
        motion_limit = int(self._STEPS / (1 + 3 * speed))
        level = self._level
        if elapsed_ms > frame_budget_ms:
            level = int(level * (frame_budget_ms / elapsed_ms))
        elif elapsed_ms <= 0.85 * frame_budget_ms:
            # Require headroom before recovering to avoid toggling near budget.
            level += 2
        self._level = max(1, min(level, motion_limit))
        return max(1, ray_budget * self._level // self._STEPS)
