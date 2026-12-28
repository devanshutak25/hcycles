# SPDX-License-Identifier: Apache-2.0
"""Session-only Substance control callbacks. No work on import."""
import math
from time import monotonic

from .parameters import _PRESET


class Watch:
    def __init__(self, node, builder, refresh, delay, clock=monotonic):
        import hou

        if not math.isfinite(delay) or delay < 0:
            raise ValueError("Expected a finite nonnegative delay")
        self.node, self.builder = node, builder
        self.refresh, self.delay, self.clock = refresh, delay, clock
        self.ui = hou.ui
        self.deleted = hou.nodeEventType.BeingDeleted
        self.events = (hou.nodeEventType.ParmTupleChanged, self.deleted)
        self.pending = self.closed = self.running = False
        self.result = self.error = None
        node.addEventCallback(self.events, self._change)
        try:
            builder.addEventCallback((self.deleted,), self._change)
        except Exception:
            node.removeEventCallback(self.events, self._change)
            raise

    def _change(self, event_type, parm_tuple=None, **kwargs):
        if event_type == self.deleted:
            self.close()
            return
        if self.closed:
            return
        if parm_tuple is not None:
            name = parm_tuple.name()
            if name not in ("sbs_size", "sbs_cache") and not name.startswith(
                    ("cycles_sbs_", _PRESET + "_")):
                return
        self.deadline = self.clock() + self.delay
        if not self.pending:
            self.ui.addEventLoopCallback(self._tick)
            self.pending = True

    def _tick(self):
        if self.closed or self.running or not self.pending or self.clock() < self.deadline:
            return
        self._cancel()
        self.running = True
        self.error = self.result = None
        try:
            self.result = self.refresh(self.node, self.builder)
        except Exception as exc:
            self.error = str(exc)
            self.ui.setStatusMessage("Substance refresh failed: " + self.error)
        finally:
            self.running = False

    def _cancel(self):
        if self.pending:
            self.ui.removeEventLoopCallback(self._tick)
            self.pending = False

    def close(self):
        if not self.closed:
            self.closed = True
            self._cancel()
            try:
                self.node.removeEventCallback(self.events, self._change)
            finally:
                self.builder.removeEventCallback((self.deleted,), self._change)
