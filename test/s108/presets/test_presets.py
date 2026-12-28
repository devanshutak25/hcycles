"""Run with python -B test/s108/presets/test_presets.py."""
from contextlib import nullcontext
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "houdini/python3.13libs"))
import cycles_render_presets as presets
sys.path.pop(0)


class Parm:
    def __init__(self):
        self.value = None
        self.locked = False
        self.keys = ()

    def isLocked(self):
        return self.locked

    def keyframes(self):
        return self.keys

    def set(self, value, *, follow_parm_reference):
        assert not follow_parm_reference
        self.value = value


class TestPresets(unittest.TestCase):
    def setUp(self):
        self.choice = ()
        self.hou = SimpleNamespace(
            text=SimpleNamespace(encodeParm=lambda key: "_" + key),
            undos=SimpleNamespace(group=nullcontext),
            ui=SimpleNamespace(selectFromList=self.select))
        self.enterContext(patch.dict(sys.modules, hou=self.hou))
        self.parms = {"_" + key: Parm() for key in presets.PRESETS["interactive"]}
        self.node = SimpleNamespace(parm=self.parms.get, path=lambda: "/stage/quality")

    def select(self, labels, **options):
        self.assertTrue(options["exclusive"])
        self.assertTrue(options["clear_on_cancel"])
        self.assertIn("/stage/quality", options["message"])
        self.assertEqual(len(labels), len(presets.PRESETS))
        for label, (name, values) in zip(labels, presets.PRESETS.items()):
            self.assertTrue(label.startswith(name.capitalize()))
            self.assertIn(f"{values['cycles:samples']} max samples", label)
            self.assertIn(f"{values['cycles:integrator:max_bounce']} bounces", label)
        return self.choice

    def test_choices(self):
        schema = (ROOT / "houdini/src/rendersettings2ds.py").read_text(encoding="utf8")
        for index, samples in enumerate((64, 16, 1024, 512, 2048)):
            self.choice = (index,)
            name = presets.choose(self.node)
            values = presets.PRESETS[name]
            self.assertEqual(values["cycles:samples"], samples)
            self.assertEqual({k[1:]: p.value for k, p in self.parms.items()}, values)
            for key in values:
                self.assertIn('S("' + key + '"', schema)

    def test_no_writes(self):
        self.assertIsNone(presets.choose(self.node))
        with self.assertRaises(ValueError):
            presets.apply(self.node, "unknown")
        last = list(self.parms)[-1]
        for locked, keys in ((True, ()), (False, (1,))):
            self.parms[last].locked = locked
            self.parms[last].keys = keys
            with self.assertRaises(ValueError):
                presets.apply(self.node, "animation")
        del self.parms[last]
        with self.assertRaises(ValueError):
            presets.apply(self.node, "production")
        self.assertTrue(all(p.value is None for p in self.parms.values()))


if __name__ == "__main__":
    unittest.main()
