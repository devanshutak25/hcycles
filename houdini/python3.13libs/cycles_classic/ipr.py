# SPDX-License-Identifier: Apache-2.0
"""Interactive standalone renders with a single replaceable pending snapshot."""

from threading import Event, Lock, Thread, current_thread, main_thread


def _require_main_thread():
    if current_thread() is not main_thread():
        raise RuntimeError("IPR controller calls require the main thread")


class Controller:
    """Call update on edits and pump from a main-thread timer.

    render(xml, cancel) runs serially off-thread and should poll cancel().
    pump raises the latest snapshot or render failure once, on the UI thread.
    Optional revision() supplies an immutable token covering every snapshot
    input and diagnostic. None means unknown and always takes a snapshot.
    Alternatively pass one SceneEvents adapter. update() polls its revision
    and close() releases its subscriptions. Use its tracker in snapshot().
    """

    def __init__(self, snapshot, render, publish, *, revision=None, events=None):
        if events is not None and revision is not None:
            raise ValueError("Specify either events or revision")
        self._events = events
        self._revision = events.revision if events is not None else revision
        self._last_revision = None
        self._snapshot = snapshot
        self._render = render
        self._publish = publish
        self._lock = Lock()
        self._closed = False
        self._running = False
        self._xml = None
        self._cancel = Event()
        self._pending = False
        self._ready = None

    def update(self, *, force=False):
        """Snapshot now. Pass force=True for changes outside the XML."""
        _require_main_thread()
        if self._closed:
            return False
        try:
            if force and self._events is not None:
                self._events.invalidate()
            token = self._revision() if self._revision is not None and not force else None
            if token is not None and self._xml is not None and token == self._last_revision:
                return False
            xml = self._snapshot()
            if not isinstance(xml, str):
                raise TypeError("IPR snapshot must return an XML string")
        except Exception as error:
            with self._lock:
                if not self._closed:
                    self._discard()
                    self._ready = (None, error)
            return False

        with self._lock:
            self._last_revision = token
            if self._closed or (not force and xml == self._xml):
                return False
            self._discard()
            self._xml = xml
            self._cancel = Event()
            self._pending = True
            if not self._running:
                try:
                    Thread(target=self._run, name="Cycles IPR", daemon=True).start()
                except Exception as error:
                    self._discard()
                    self._ready = (None, error)
                    return False
                self._running = True
        return True

    def _discard(self):
        # Called under the lock. Each request owns a distinct cancellation
        # event, even when the user edits A -> B -> A during a render.
        self._cancel.set()
        self._pending = False
        self._xml = None
        self._ready = None

    def _run(self):
        while True:
            with self._lock:
                if not self._pending:
                    self._running = False
                    return
                self._pending = False
                xml, cancel = self._xml, self._cancel
            try:
                result = (self._render(xml, cancel.is_set), None)
            except Exception as error:
                result = (None, error)
            with self._lock:
                if not cancel.is_set():
                    self._ready = result

    def pump(self):
        """Publish at most one result. Return True when a path was published."""
        _require_main_thread()
        with self._lock:
            if self._ready is None:
                return False
            path, error = self._ready
            self._ready = None
            request = self._cancel
            if error is not None:
                self._xml = None  # Permit retrying the same snapshot.
        if error is not None:
            raise error
        try:
            self._publish(path)
        except Exception:
            with self._lock:
                if self._cancel is request:
                    self._xml = None
            raise
        return True

    def close(self):
        """Cancel outstanding work without blocking the UI. Safe to repeat."""
        _require_main_thread()
        with self._lock:
            self._closed = True
            self._discard()
        if self._events is not None:
            self._events.close()
