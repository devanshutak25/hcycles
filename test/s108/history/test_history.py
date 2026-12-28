# SPDX-License-Identifier: Apache-2.0
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_render_history import RenderHistory
from cycles_classic.viewer import _HistoryControls


class HistoryTests(unittest.TestCase):
    def test_limits_and_versions(self):
        h = RenderHistory(2, 12)
        data = bytearray(b"abcd")
        self.assertEqual(h.capture(1, 1, data), 1)
        data[0] = 0
        self.assertEqual(h.compare("A", 1, None)[2], b"abcd")
        for _ in range(2):
            h.capture(1, 1, data)
        self.assertEqual(h.versions, (2, 3))
        h.capture(3, 1, data * 3)
        self.assertEqual(h.versions, (4,))
        with self.assertRaises(KeyError):
            h.compare("B", 4, 3)
        h.clear()
        self.assertEqual(h.capture(1, 1, data), 5)

    def test_bad_capture_is_atomic(self):
        h = RenderHistory(1, 8)
        h.capture(1, 1, b"1234")
        for w, data in [(0, b""), (1, b"123"), (3, bytes(12))]:
            with self.assertRaises(ValueError):
                h.capture(w, 1, data)
        self.assertEqual(h.versions, (1,))
        self.assertEqual(h.capture(1, 1, b"1234"), 2)

    def test_pixels(self):
        h = RenderHistory()
        x, y = bytes([255, 8, 10, 1]), bytes([0, 13, 10, 6])
        a = h.capture(2, 2, x * 4)
        b = h.capture(2, 2, y * 4)
        for wipe, expected in [(0, y+y), (50, x+y), (100, x+x)]:
            self.assertEqual(h.compare("Wipe", a, b, wipe), (2, 2, expected * 2))
        self.assertEqual(h.compare("Difference", a, b)[2], bytes([255, 5, 0, 255]) * 4)
        with self.assertRaises(ValueError):
            h.compare("Wipe", a, b, -1)
        with self.assertRaises(ValueError):
            h.compare("Difference", a, h.capture(1, 1, y))

    def test_panel(self):
        class Box(Mock):
            def clear(self):
                self.items = []

            def addItem(self, label, value):
                self.items.append(value)

            def findData(self, value):
                return self.items.index(value) if self.items else -1

            def setCurrentIndex(self, index):
                self.currentData.return_value = self.items[index] if index >= 0 else None

        widgets = Mock()
        widgets.QComboBox.side_effect = [Box(), Box(), Mock()]
        shown = []
        panel = _HistoryControls(RenderHistory(2), widgets, Mock(), shown.append,
                                 lambda w, h, data: data)
        panel.mode.currentText.return_value = "Live"
        panel.redraw()
        def publish(data):
            panel.publish(SimpleNamespace(width=lambda: len(data)//4, height=lambda: 1,
                                          constBits=lambda: data))
        for data in (b"abcdefgh", b"12345678"):
            publish(data)
            panel.save()
        panel.mode.currentText.return_value = "Wipe"
        panel.wipe.value.return_value = 50
        panel.redraw()
        publish(b"abcd")
        self.assertEqual(shown[-1], b"abcd5678")
        panel.save()
        self.assertEqual((panel.a.currentData(), panel.b.currentData()), (2, 3))
        self.assertIs(shown[-1], panel.live)
        panel.mode.currentText.return_value = "Live"
        panel.reset()
        self.assertEqual(panel.history.versions, ())
        self.assertIs(shown[-1], panel.live)


if __name__ == "__main__":
    unittest.main()
