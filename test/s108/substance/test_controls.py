# SPDX-License-Identifier: Apache-2.0
"""Tiny, synchronous fakes only."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
import cycles_substance
from cycles_substance import parameters as p, runtime, tool
from cycles_substance.live import Watch


class Template:
    def __init__(self, name, label, *args, tags=None, **options):
        self.name = lambda: name
        self.label = label
        self.tags = lambda: tags or {}
        self.parmTemplates = lambda: options.get("parm_templates", ())
        self.defaultValue = lambda: options.get("default_value", (0,))
        self.menuLabels = lambda: options["menu_labels"]
        self.hidden = False
        self.isHidden = lambda: self.hidden

    def hide(self, value):
        self.hidden = value


class Folder(Template):
    pass


class Numeric(Template):
    pass


class Node:
    folder = None

    def __init__(self):
        self.data = {}
        self.callbacks = {}
        self.parmTemplateGroup = lambda: self
        self.setParmTemplateGroup = lambda group: None
        self.find = lambda name: self.folder if name == p._FOLDER else None
        self.replace = lambda name, folder: self.append(folder)
        self.parmTuple = lambda name: NS(eval=lambda: self.data[name])
        self.evalParm = lambda name: self.data[name][0]
        self.addEventCallback = self.callbacks.__setitem__
        self.removeEventCallback = lambda events, callback: self.callbacks.pop(events)

    def append(self, folder):
        self.folder = folder
        for t in p._leaves(hou, folder):
            self.data.setdefault(t.name(), t.defaultValue())

    def emit(self, name=None, event="edit"):
        for callback in tuple(self.callbacks.values()):
            callback(event_type=event, parm_tuple=NS(name=lambda: name) if name else None)


hou = NS(FolderParmTemplate=Folder, FloatParmTemplate=Numeric, IntParmTemplate=Numeric,
         ToggleParmTemplate=type("Toggle", (Template,), {}), MenuParmTemplate=Template,
         folderType=NS(Simple=1), nodeEventType=NS(BeingDeleted="delete", ParmTupleChanged="edit"))


@patch.dict(sys.modules, hou=hou)
class Controls(unittest.TestCase):
    def test_metadata(self):
        graph = runtime._parse_info("GRAPH-URL pkg://a\nINPUT x FLOAT1\nPRESET Warm")["graphs"][0]
        xml = b"""<sbsdescription><graphs><graph pkgurl="pkg://a"><inputs>
        <input identifier="x" default="0.5"><inputgui group="Wear" label="Amount"/></input>
        </inputs></graph></graphs></sbsdescription>"""
        with patch.object(runtime.shutil, "which", return_value=sys.executable), \
                patch.object(runtime.subprocess, "check_output", return_value=xml):
            runtime._enrich("fake", [graph], 1)
        self.assertEqual(graph["inputs"][0]["group"], "Wear")
        self.assertEqual(graph["presets"], ["Warm"])

    def test_controls(self):
        node = Node()
        desc = dict(id="pkg://a", presets=["Deep Blue"], inputs=[
            dict(id="x", type="FLOAT1", default=0.5, group="Wear"),
            dict(id="y", type="INTEGER2", default=[2, 3]),
            dict(id="$outputsize", type="INTEGER2", default=[8, 8]),
            dict(id="missing", type="FLOAT1", default=None)])
        self.assertEqual(p.configure(node, desc, render_only=True), ["$outputsize", "missing"])
        x, y = node.folder.parmTemplates()
        node.data[x.name()] = (0.75,)
        p.configure(node, desc, render_only=True, dynamic=True)
        menu, wear, general = node.folder.parmTemplates()
        self.assertEqual((wear.label, general.label), ("Wear", "General"))
        self.assertEqual(p.render_settings(node), ({"x": 0.75, "y": [2, 3]}, None))
        node.data[menu.name()] = (1,)
        self.assertEqual(p.render_settings(node), ({"x": 0.75}, "Deep Blue"))
        node.data.update(sbs_archive=("fake",), sbs_graph=("pkg://a",),
                         sbs_cache=("cache",), sbs_size=(512,))
        fake_cache = NS(generate=lambda **kw: kw)
        fake_native = NS(refresh=lambda target, maps: (target, maps))
        with patch.multiple(cycles_substance, cache=fake_cache, native=fake_native, create=True):
            target, settings = tool.refresh(node, "builder")
        self.assertEqual(target, "builder")
        self.assertEqual(settings, dict(path="fake", cache_dir="cache", graph="pkg://a",
                                        resolution=512, preset="Deep Blue", parameters={"x": 0.75}))
        p.configure(node, dict(desc, inputs=[desc["inputs"][1]]), dynamic=True)
        self.assertEqual(p.render_settings(node), ({}, "Deep Blue"))
        p.configure(node, desc, render_only=True)
        self.assertEqual(p.render_settings(node), ({"x": 0.75, "y": [2, 3]}, None))
        with self.assertRaises(ValueError):
            p.configure(node, dict(desc, inputs=desc["inputs"] * 2), dynamic=True)

    def test_watch(self):
        node, builder = Node(), Node()
        pending, results, errors = [], [], []
        hou.ui = NS(addEventLoopCallback=pending.append, removeEventLoopCallback=pending.remove,
                    setStatusMessage=errors.append)
        now = 0
        watch = Watch(node, builder, lambda n, b: results.append((now, b)), 2, lambda: now)
        node.emit("sbs_build")
        self.assertFalse(pending)
        node.emit("cycles_sbs_x")
        now = 1
        node.emit("cycles_substance_preset_a")
        self.assertEqual(len(pending), 1)
        now = 2
        pending[0]()
        self.assertFalse(results)
        now = 3
        pending[0]()
        self.assertEqual(results, [(3, builder)])
        self.assertFalse(pending)
        watch.refresh = lambda n, b: 1 / 0
        node.emit()
        now = 5
        pending[0]()
        self.assertTrue(errors)
        node.emit("sbs_size")
        builder.emit(event="delete")
        watch.close()
        self.assertFalse(pending or node.callbacks or builder.callbacks)


if __name__ == "__main__":
    unittest.main()
