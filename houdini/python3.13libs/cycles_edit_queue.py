"""Single UI-thread edit batching for the optional raster preview callback."""

from time import monotonic_ns


class EditQueue:
    """Use the preview's Handoff and single-shot timer, with an injectable clock.

    Keep each target's last complete replacement in last-write order. Camera
    and instances are dirty markers because the widget owns their latest state.
    """

    def __init__(self, state, timer, clock=monotonic_ns):
        self.state = state
        self.timer = timer
        self.clock = clock
        self.pending = {}

    def push(self, kind, target=None, value=None):
        if kind in ("material", "lighting"):
            if type(target) is not str or not target:
                raise ValueError("Expected a nonempty target identifier")
        elif kind not in ("camera", "instances") or target is not None or value is not None:
            raise ValueError("Expected a camera or instances marker or a keyed replacement")
        now = self.clock()
        if not self.pending:
            self.limit = now + 180_000_000
        self.due = min(self.limit, now + 32_000_000)
        self.generation = self.state.edit()
        key = (kind, target)
        self.pending.pop(key, None)
        self.pending[key] = value
        # Never restart a running timer. A busy input stream could starve it.
        self.arm()

    def arm(self):
        if self.pending and not self.timer.isActive():
            remaining = self.due - self.clock()
            self.timer.start(max(0, (remaining + 999_999) // 1_000_000))

    def take(self):
        """Detach before invoking user code so reentrant edits start a new batch."""
        if not self.pending:
            return None
        if self.state.generation != self.generation:
            self.clear()
            return None
        if self.clock() < self.due:
            self.arm()
            return None
        edits = self.pending
        self.pending = {}
        return self.generation, edits

    def clear(self):
        self.timer.stop()
        self.pending.clear()
