"""Cycles Light Mixer: a Python panel with one slider per light group for the viewport light mix.

The Cycles viewport light mix (display options > Cycles > AOVs > Viewport Light Mix) shows the
beauty plus (weight - 1) times each light group, and once the edits settle the lights render with
the weights (one restart). This panel lists the light groups of the stage the Solaris viewport
shows (the Cycles light group or Karma LPE tag of lights and objects), with a weight slider, Mute
and Solo per group, and turns the mix on or off.

Houdini's Python cannot set a render delegate's display options, so the panel sets the mix of the
Cycles viewport renders directly (HdCyclesSetViewportLightMix in hdCycles.dll). The display
options keep their own values: changing the Light Mix toggle or Weights there replaces what the
panel set, and the next panel edit replaces it again. Used by python_panels/cycles_lightmixer.pypanel.
"""

import ctypes
import os
import sys

import hou
from PySide6 import QtCore, QtWidgets

import cycles_lightmix

SLIDER_MAX = 4.0  # The slider's range; the number field goes higher
SLIDER_STEPS = 400

# (Light Mix on, GroupRow.row() of each group) as sent last. The renders keep the mix when the
# panel closes, so the next panel starts from it.
_sent = (False, [])


def _hip_event(event_type):
    """A new or opened scene starts without the mix of the one before."""
    global _sent
    if event_type == hou.hipFileEventType.AfterClear:
        _sent = (False, [])


def effective_weights(rows):
    """{group: weight} from (group, weight, mute, solo) rows: a muted group is 0, and with any
    group soloed every group that is not soloed is 0 (a muted solo too)."""
    solo = any(row[3] for row in rows)
    return {group: 0.0 if mute or (solo and not soloed) else float(weight)
            for group, weight, mute, soloed in rows}


def weights_string(weights):
    """The delegate's weights string (render_delegate.cpp ParseLightMixWeights); weight 1 is the
    default, left out."""
    return " ".join("%s=%s" % (group, "%g" % weight)
                    for group, weight in sorted(weights.items()) if weight != 1.0)


def valid_group(group):
    """Whether the weights string can name the group (no spaces, commas or '=')."""
    return bool(group) and not any(c in group for c in " \t,=")


def scene_groups(stage):
    """The light groups of a stage, sorted."""
    if stage is None:
        return []
    lights, objects = cycles_lightmix.stage_groups(stage)
    return sorted(set(lights) | objects)


def _library(name="HdCyclesSetViewportLightMix"):
    """hdCycles.dll's function `name` if Houdini loaded it (a Cycles render ran), else None.
    Never loads it."""
    root = os.environ.get("CYCLES_ROOT") or hou.text.expandString("$CYCLES_ROOT")
    suffix = ".dll" if os.name == "nt" else ".dylib" if sys.platform == "darwin" else ".so"
    path = os.path.join(root, "dso", "usd", "hdCycles" + suffix)
    try:
        if os.name == "nt":
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetModuleHandleW.restype = ctypes.c_void_p
            handle = kernel32.GetModuleHandleW(path) or kernel32.GetModuleHandleW("hdCycles.dll")
            if not handle:
                return None
            lib = ctypes.CDLL(path, handle=handle)
        else:
            lib = ctypes.CDLL(path, mode=os.RTLD_NOLOAD | os.RTLD_LAZY)
        func = getattr(lib, name)
    except (OSError, AttributeError):
        return None
    func.restype = ctypes.c_int
    return func


def created_renders():
    """The number of Cycles renders (render delegates) created so far, None without hdCycles
    loaded."""
    func = _library("HdCyclesCreatedDelegates")
    return None if func is None else func()


def set_viewport_light_mix(enable, weights):
    """Turn the mix of the Cycles viewport renders on or off with the weights string. Returns the
    number of Cycles viewport renders, None without hdCycles loaded."""
    func = _library()
    if func is None:
        return None
    func.argtypes = (ctypes.c_int, ctypes.c_char_p)
    count = func(1 if enable else 0, weights.encode("utf-8"))
    # A converged viewport takes up the mix only at its next Hydra sync, and GeometryViewport.draw()
    # causes none. Setting the same renderer again does, without a restart of the render. Not a
    # display option: showingMaterials() can return False while the viewport shows materials.
    # Once per edit: a drag is slower with fewer calls, Houdini then draws on its own in between.
    for viewer in _scene_viewers():
        if viewer.currentHydraRenderer() == "Cycles":
            viewer.setHydraRenderer("Cycles")
    return count


def _scene_viewers():
    return [tab for tab in hou.ui.paneTabs()
            if tab.type() == hou.paneTabType.SceneViewer and tab.isCurrentTab()
            and tab.pwd() is not None
            and tab.pwd().childTypeCategory() == hou.lopNodeTypeCategory()]


def viewport_stage():
    """(stage, serial) of the first Solaris scene viewer, (None, None) without one."""
    for viewer in _scene_viewers():
        try:
            return viewer.stage(), viewer.stageSerial()
        except hou.Error:
            continue
    return None, None


class GroupRow(QtWidgets.QWidget):
    changed = QtCore.Signal()

    def __init__(self, group, parent=None):
        super().__init__(parent)
        self.group = group
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.label = QtWidgets.QLabel(group)
        self.label.setMinimumWidth(120)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(0, SLIDER_STEPS)
        self.spin = QtWidgets.QDoubleSpinBox()
        self.spin.setRange(0.0, 1000.0)
        self.spin.setDecimals(3)
        self.spin.setSingleStep(0.05)
        self.mute = QtWidgets.QToolButton()
        self.mute.setText("M")
        self.mute.setCheckable(True)
        self.mute.setToolTip("Mute: weight 0")
        self.solo = QtWidgets.QToolButton()
        self.solo.setText("S")
        self.solo.setCheckable(True)
        self.solo.setToolTip("Solo: the soloed groups only")
        for widget in (self.label, self.slider, self.spin, self.mute, self.solo):
            layout.addWidget(widget)
        layout.setStretch(1, 1)
        self.set_weight(1.0)
        self.slider.valueChanged.connect(self._slider_moved)
        self.spin.valueChanged.connect(self._spin_changed)
        self.mute.toggled.connect(lambda _checked: self.changed.emit())
        self.solo.toggled.connect(lambda _checked: self.changed.emit())
        if not valid_group(group):
            self.setEnabled(False)
            self.setToolTip("The weights cannot name a light group with spaces, commas or '='.")

    def weight(self):
        return self.spin.value()

    def set_weight(self, weight):
        self.spin.blockSignals(True)
        self.slider.blockSignals(True)
        self.spin.setValue(weight)
        self.slider.setValue(round(min(weight, SLIDER_MAX) / SLIDER_MAX * SLIDER_STEPS))
        self.spin.blockSignals(False)
        self.slider.blockSignals(False)

    def row(self):
        return (self.group, self.weight(), self.mute.isChecked(), self.solo.isChecked())

    def _slider_moved(self, value):
        self.spin.blockSignals(True)
        self.spin.setValue(value * SLIDER_MAX / SLIDER_STEPS)
        self.spin.blockSignals(False)
        self.changed.emit()

    def _spin_changed(self, value):
        self.slider.blockSignals(True)
        self.slider.setValue(round(min(value, SLIDER_MAX) / SLIDER_MAX * SLIDER_STEPS))
        self.slider.blockSignals(False)
        self.changed.emit()


class LightMixer(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        if _hip_event not in hou.hipFile.eventCallbacks():
            hou.hipFile.addEventCallback(_hip_event)
        enabled, rows = _sent
        self._rows = {}
        # group -> GroupRow.row() of groups that left the stage, for their return
        self._removed = {row[0]: row for row in rows}
        self._serial = None
        self._pushed = None  # The weights string sent last
        layout = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        self.enable = QtWidgets.QCheckBox("Light Mix")
        self.enable.setToolTip("The viewport light mix of the Cycles renders (one restart)")
        self.enable.setChecked(enabled)
        refresh = QtWidgets.QPushButton("Refresh")
        refresh.setToolTip("List the light groups of the viewport's stage again")
        reset = QtWidgets.QPushButton("Reset")
        reset.setToolTip("Every weight 1, nothing muted or soloed")
        top.addWidget(self.enable)
        top.addStretch(1)
        top.addWidget(refresh)
        top.addWidget(reset)
        layout.addLayout(top)
        self.rows_widget = QtWidgets.QWidget()
        self.rows_layout = QtWidgets.QVBoxLayout(self.rows_widget)
        self.rows_layout.addStretch(1)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.rows_widget)
        layout.addWidget(scroll, 1)
        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.enable.toggled.connect(lambda _checked: self.push())
        refresh.clicked.connect(lambda _checked=False: self.refresh(force=True))
        reset.clicked.connect(lambda _checked=False: self.reset())
        # The stage changes with the display flag and edits: list its groups again then
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self._created = created_renders()
        self.refresh(force=True)

    def refresh(self, force=False):
        # A new viewport render starts without the mix: send it again
        created = created_renders()
        if created != self._created:
            self._created = created
            if self.enable.isChecked():
                self.push()
        stage, serial = viewport_stage()
        if not force and serial == self._serial:
            return
        self._serial = serial
        if stage is None:
            # The viewer is hidden or closed: its groups are unknown, not gone
            self.status.setText("No Solaris scene viewer.")
            return
        # shortcut: traverses the whole stage at each change; cache per layer if big stages lag
        groups = scene_groups(stage)
        for group in list(self._rows):
            if group not in groups:
                row = self._rows.pop(group)
                self._removed[group] = row.row()
                row.deleteLater()
        for index, group in enumerate(groups):
            if group not in self._rows:
                row = GroupRow(group)
                if group in self._removed:
                    _group, weight, mute, solo = self._removed.pop(group)
                    row.set_weight(weight)
                    row.mute.setChecked(mute)
                    row.solo.setChecked(solo)
                row.changed.connect(self.push)
                self._rows[group] = row
            self.rows_layout.insertWidget(index, self._rows[group])
        self.status.setText("")
        # Other groups can mean other weights: a soloed one left, or one came beside a soloed one
        if self.enable.isChecked() and self.weights() != self._pushed:
            self.push()
        if not groups:
            self.status.setText("The stage has no light groups: set Light Group on the lights, "
                                "or Light Group per Light on the Cycles Render Settings LOP.")

    def reset(self):
        self._removed.clear()
        for row in self._rows.values():
            for button in (row.mute, row.solo):
                button.blockSignals(True)
                button.setChecked(False)
                button.blockSignals(False)
            row.set_weight(1.0)
        self.push()

    def weights(self):
        return weights_string(effective_weights(
            [row.row() for row in self._rows.values() if valid_group(row.group)]))

    def push(self):
        global _sent
        _sent = (self.enable.isChecked(),
                 [*self._removed.values(), *(row.row() for row in self._rows.values())])
        weights = self._pushed = self.weights()
        count = set_viewport_light_mix(self.enable.isChecked(), weights)
        if count is None:
            self.status.setText("No Cycles render in this session yet: render the viewport with "
                                "Cycles first.")
        elif count == 0:
            self.status.setText("No Cycles viewport render.")
        else:
            self.status.setText("Weights: %s" % (weights or "(all 1)"))

    def closeEvent(self, event):
        self.timer.stop()
        super().closeEvent(event)


def _self_check():
    """python cycles_lightmixer.py --self-check, with stubs for hou / PySide6 (no Houdini)."""
    rows = [("key", 2.0, False, False), ("fill", 0.5, True, False), ("rim", 1.0, False, False)]
    assert effective_weights(rows) == {"key": 2.0, "fill": 0.0, "rim": 1.0}
    assert weights_string(effective_weights(rows)) == "fill=0 key=2"
    solo = [("key", 2.0, False, True), ("fill", 0.5, False, False), ("rim", 1.0, True, True)]
    assert effective_weights(solo) == {"key": 2.0, "fill": 0.0, "rim": 0.0}
    assert weights_string({"a": 1.0}) == ""
    assert weights_string({"b": 0.25, "a": 1.5}) == "a=1.5 b=0.25"
    assert cycles_lightmix.parse_weights(weights_string({"b": 0.25, "a": 1.5}))[0] == {
        "a": 1.5, "b": 0.25}
    assert valid_group("Light_1") and not valid_group("a b") and not valid_group("a=b")
    assert not valid_group("a,b") and not valid_group("")
    print("cycles_lightmixer self-check OK")


if __name__ == "__main__" and "--self-check" in sys.argv:
    _self_check()
