# SPDX-License-Identifier: Apache-2.0
"""Optional main-thread Houdini event coverage for one Classic IPR controller."""

from weakref import ref

from .ipr import _require_main_thread
from .scene import GeometryTracker


class SceneEvents:
    """Watch disjoint network roots and their descendants until close().

    context() returns an immutable token for non-node inputs (camera choice,
    export options, external revisions), or None if coverage is uncertain.
    view() optionally separates view-only settings that cannot affect geometry.
    Only opt in with complete=True when all other inputs are event-covered.
    Pass events.tracker to scene.export and events=events to Controller.
    """

    def __init__(self, hou, roots, context, *, complete=False, view=None):
        _require_main_thread()
        self._hou = hou
        self._context = context
        self._view = view
        self._roots = tuple(roots)
        self._subscriptions = []
        self._dirty_tree = False
        self._active = False
        self._epoch = object()
        self._current = None
        # A bound method would keep the watcher, its context and the network
        # roots alive through the tracker even after the session closes.
        owner = ref(self)

        def geometry_revision(obj, frame):
            events = owner()
            current = events._current if events is not None else None
            return current if current is not None and current[1] == frame else None

        self.tracker = GeometryTracker(geometry_revision)
        if complete is True and self._roots:
            self._subscribe()

    def _subscribe(self):
        self._dirty_tree = False
        # A deleted host object may reject removal. An orphaned callback
        # must neither own the panel nor affect a later subscription.
        owner = ref(self)
        generation = self._subscription = object()

        def callback(event_type=None, **kwargs):
            events = owner()
            if events is not None and generation is events._subscription:
                events._change(event_type)

        try:
            kind = self._hou.nodeEventType
            self._structure = (kind.ChildCreated, kind.ChildDeleted, kind.BeingDeleted)
            self._events = self._structure + (
                kind.NameChanged, kind.FlagChanged, kind.InputRewired,
                kind.InputDataChanged, kind.ParmTupleChanged, kind.ParmTupleAnimated,
                kind.ParmTupleChannelChanged, kind.SpareParmTemplatesChanged,
                kind.ChildReordered, kind.ChildSwitched,
            )
            hip = self._hou.hipFile
            hip.addEventCallback(callback)
            self._subscriptions.append((hip, (callback,)))
            for root in self._roots:
                self._watch(root, callback)
                for node in root.allSubChildren():
                    self._watch(node, callback)
            self._active = True
        except Exception:
            # An inaccessible subtree or missing HOM API makes reuse unsafe.
            self.close()

    def _watch(self, node, callback):
        args = (self._events, callback)
        node.addEventCallback(*args)
        self._subscriptions.append((node, args))

    def invalidate(self):
        """Also usable for explicit external changes and forced refreshes."""
        _require_main_thread()
        self._epoch = object()
        self._current = None
        self.tracker.clear()

    def _change(self, event_type):
        if self._active:
            self.invalidate()
            # Defer traversal until deletion/creation has actually finished.
            if event_type in self._structure or event_type not in self._events:
                self._dirty_tree = True

    def changed_since(self, revision):
        """Cheap callback-only hint. Leave tree rebuilds and frame reads to revision()."""
        return self._active and revision is not None and revision[0][0] is not self._epoch

    def revision(self):
        _require_main_thread()
        if self._dirty_tree:
            self.close()
            self._subscribe()
        if self._active:
            try:
                epoch = self._epoch
                frame = self._hou.frame()
                context = self._context()
                view = self._view() if self._view is not None else ()
                if (frame is not None and context is not None and view is not None
                        and epoch is self._epoch):
                    self._current = (epoch, frame, context)
                    return self._current, view
            except Exception:
                # Keep polling the original snapshot even if token lookup fails.
                pass
        self.invalidate()
        return None

    def close(self):
        _require_main_thread()
        self._active = self._dirty_tree = False
        self._subscription = None
        self.invalidate()
        while self._subscriptions:
            owner, args = self._subscriptions.pop()
            try:
                owner.removeEventCallback(*args)
            except Exception:
                # Deleted nodes may already have lost their callbacks.
                continue
