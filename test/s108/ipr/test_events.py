# SPDX-License-Identifier: Apache-2.0
"""Single-threaded fake HOM tests. No worker or host is started."""

import gc
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from weakref import ref

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_classic import ipr, scene, camera, lights
from cycles_classic.events import SceneEvents


class Source:
    def __init__(self, *children):
        self.children = list(children)
        self.callbacks = []

    def allSubChildren(self):
        return tuple(self.children)

    def addEventCallback(self, *args):
        self.callbacks.append(args)

    def removeEventCallback(self, *args):
        self.callbacks.remove(args)

    def emit(self, kind):
        for args in tuple(self.callbacks):
            if len(args) == 1 or kind in args[0]:
                args[-1](event_type=kind, node=self)


class EventsTest(unittest.TestCase):
    def setUp(self):
        names = ("ChildCreated ChildDeleted BeingDeleted NameChanged FlagChanged "
                 "InputRewired InputDataChanged ParmTupleChanged ParmTupleAnimated "
                 "ParmTupleChannelChanged SpareParmTemplatesChanged ChildReordered ChildSwitched")
        self.frame = 1
        self.context = "asset1"
        self.view = "cam1"
        self.hou = SimpleNamespace(nodeEventType=SimpleNamespace(**{k: k for k in names.split()}),
                                   hipFile=Source(), frame=lambda: self.frame)
        self.obj = Source()
        self.obj.path = lambda: "/obj/geo"
        self.obj.sessionId = lambda: 42
        self.root = Source(self.obj)

    def adapter(self, complete=True):
        events = SceneEvents(self.hou, [self.root], lambda: self.context,
                             complete=complete, view=lambda: self.view)
        self.addCleanup(events.close)
        return events

    def test_change_hint_defers_subscription_rebuild(self):
        events = self.adapter()
        token = events.revision()
        self.assertFalse(events.changed_since(token))
        with patch.object(self.root, "allSubChildren", wraps=self.root.allSubChildren) as walk:
            self.obj.emit("ParmTupleChanged")
            self.assertTrue(events.changed_since(token))
            self.root.emit("ChildCreated")
            self.assertTrue(events.changed_since(token))
            walk.assert_not_called()
            current = events.revision()
            walk.assert_called_once()
        self.assertFalse(events.changed_since(current))
        events.close()
        self.assertFalse(events.changed_since(current))
        self.assertFalse(events.changed_since(None))

    def test_poll(self):
        events = self.adapter()
        snapshots = []
        extracted = []

        def geometry(obj, frame):
            extracted.append((obj, frame))
            yield from ()

        def snapshot():
            snapshots.append(self.view)
            return scene.export(self.root, self.obj, self.frame, tracker=events.tracker)

        with (patch.object(ipr, "Thread") as thread,
              patch.object(camera, "camera_xml", return_value="<camera/>"),
              patch.object(lights, "lights", return_value=""),
              patch.object(scene, "_objects", return_value=[self.obj]),
              patch.object(scene, "_geometry", geometry)):
            controller = ipr.Controller(snapshot, None, None, events=events)
            self.addCleanup(controller.close)
            self.assertTrue(controller.update())
            self.assertFalse(controller.update())
            self.assertEqual(len(snapshots), 1)
            self.view = "cam2"
            controller.update()
            self.assertEqual(len(snapshots), 2)
            self.assertEqual(len(extracted), 1)
            self.obj.emit("ParmTupleChanged")
            self.obj.emit("InputRewired")
            self.assertEqual(len(snapshots), 2)
            controller.update()
            self.assertEqual(len(extracted), 2)
            self.frame += 1
            controller.update()
            self.context = None
            controller.update()
            controller.update()
            self.assertEqual(len(extracted), 5)
            self.context = "asset1"
            controller.update()
            self.assertTrue(controller.update(force=True))
            self.assertEqual(len(extracted), 7)
            thread.return_value.start.assert_called_once()
            controller.close()
            controller.close()
            self.assertFalse(controller.update())
            self.assertIsNone(events.revision())
            self.assert_clean()

    def assert_clean(self):
        for source in (self.obj, self.root, self.hou.hipFile):
            self.assertEqual(source.callbacks, [])

    def test_network_and_hip_changes(self):
        events = self.adapter()
        first = events.revision()
        new = Source()
        self.root.emit("ChildCreated")
        self.root.children.append(new)
        second = events.revision()
        self.assertNotEqual(first, second)
        self.assertEqual(len(new.callbacks), 1)
        new.emit("InputDataChanged")
        self.assertNotEqual(second, events.revision())
        new.emit("BeingDeleted")
        self.root.children.remove(new)
        self.root.emit("ChildDeleted")
        third = events.revision()
        self.assertFalse(new.callbacks)
        self.hou.hipFile.emit("AfterLoad")
        self.assertNotEqual(third, events.revision())
        events.close()
        self.assert_clean()

    def test_fallback(self):
        self.assertIsNone(self.adapter(False).revision())
        self.assert_clean()
        with patch.object(self.obj, "addEventCallback", side_effect=RuntimeError):
            events = self.adapter()
        self.assertIsNone(events.revision())
        self.assertIsNone(events.tracker.revision(self.obj, 1))
        self.assert_clean()

    def test_deleted_node_does_not_block_other_cleanup(self):
        events = self.adapter()
        self.obj.callbacks.clear()
        events.close()
        self.assert_clean()

    def test_closed_events_release_scene_without_cyclic_collection(self):
        # Holding a geometry tracker for a late export must not pin the viewer
        # or the scene roots. Keep collection off to expose ownership cycles.
        enabled = gc.isenabled()
        gc.disable()
        try:
            events = SceneEvents(self.hou, [self.root], lambda: "scene", complete=True)
            tracker = events.tracker
            owner = ref(events)
            self.assertIsNotNone(events.revision())
            self.assertIsNotNone(tracker.revision(self.obj, 1))
            events.close()
            del events
            self.assertIsNone(owner())
            self.assertIsNone(tracker.revision(self.obj, 1))
            self.assert_clean()
        finally:
            if enabled:
                gc.enable()

    def test_failed_lookup_and_resubscription(self):
        events = self.adapter()
        original = events.revision()
        with patch.object(self.hou, "frame", side_effect=RuntimeError):
            self.assertIsNone(events.revision())
        self.assertNotEqual(original, events.revision())
        self.root.emit("ChildCreated")
        with patch.object(self.root, "allSubChildren", side_effect=RuntimeError):
            self.assertIsNone(events.revision())
        self.assert_clean()


if __name__ == "__main__":
    unittest.main()
