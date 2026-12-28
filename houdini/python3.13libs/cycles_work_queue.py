"""Opt-in cooperative work scheduling for a single caller-owned event loop."""

from collections import OrderedDict


class WorkQueue:
    """Run one short callback per run_one(). Return True to request another turn.

    Interactive work gets up to interactive_burst consecutive turns while
    background work waits. Background classes rotate independently of arrivals.
    """

    _background = ("maintenance", "indexing", "prefetching")

    def __init__(self, interactive_burst=4):
        if type(interactive_burst) is not int or interactive_burst < 1:
            raise ValueError("Expected a positive integer interactive burst")
        self._burst = interactive_burst
        self._lanes = {kind: OrderedDict() for kind in ("interactive", *self._background)}
        self._next_background = 0
        self._streak = 0
        self._running = False
        self._active = None

    def submit(self, kind, step):
        """Queue a bounded step without invoking it. Return an opaque ticket."""
        if kind not in self._lanes:
            raise ValueError("Unknown work class")
        if not callable(step):
            raise TypeError("Expected a callable step")
        ticket = object()
        self._lanes[kind][ticket] = step
        return ticket

    def cancel(self, ticket):
        """Remove pending work or prevent the current step from rescheduling."""
        if ticket is not None and ticket is self._active:
            self._active = None
            return True
        for lane in self._lanes.values():
            if ticket in lane:
                del lane[ticket]
                return True
        return False

    def _select(self):
        interactive = self._lanes["interactive"]
        count = len(self._background)
        for offset in range(count):
            index = (self._next_background + offset) % count
            lane = self._lanes[self._background[index]]
            if lane:
                if interactive and self._streak < self._burst:
                    self._streak += 1
                    return interactive
                self._streak = 0
                self._next_background = (index + 1) % count
                return lane
        self._streak = 0
        return interactive

    def run_one(self):
        """Return whether a step ran. A failing step is dropped and propagates."""
        if self._running:
            raise RuntimeError("Cannot dispatch recursively")
        lane = self._select()
        if not lane:
            return False
        ticket, step = lane.popitem(last=False)
        self._running = True
        self._active = ticket
        try:
            more = step()
            if more is True and self._active is ticket:
                lane[ticket] = step
        finally:
            self._active = None
            self._running = False
        return True
