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
import hashlib
import json
import os
import sys

import hou
from PySide6 import QtCore, QtWidgets

import cycles_lightmix
from cycles_lightmix_weights import (MAX_WEIGHT, effective_weights, read_looks, valid_group,
                                     weights_string)

SLIDER_MAX = 4.0  # The slider's range; the number field goes higher
SLIDER_STEPS = 400

# (Light Mix on, GroupRow.row() of each group) as sent last. The renders keep the mix when the
# panel closes, so the next panel starts from it.
_sent = (False, [])


_submission = 0
_hip_generation = 0
LOOK_KEY = "cycles_light_mixer_looks_v1"


def settings_node():
    selected = [node for node in hou.selectedNodes()
                if node.type().category() == hou.lopNodeTypeCategory()
                and node.type().nameComponents()[2] == "cyclesrendersettings"]
    return selected[0] if len(selected) == 1 else None


def inventory(stage):
    members = []
    rows, objects = cycles_lightmix.light_groups(stage, members)
    digest = hashlib.sha256(json.dumps(sorted(members)).encode()).hexdigest()
    groups = objects.union(*(names for _, names in rows)) - {""}
    return sorted(groups), digest, rows, objects


def _hip_event(event_type):
    """A new or opened scene starts without the mix of the one before."""
    global _sent, _hip_generation
    if event_type in (hou.hipFileEventType.AfterClear, hou.hipFileEventType.AfterLoad):
        _hip_generation += 1
        _sent = (False, [])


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
        self.spin.setRange(0.0, MAX_WEIGHT)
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
        self._pushed = None
        self._generation = _hip_generation
        self._submission = _submission
        self._library_key = None
        self._members = None
        self._look_members = None
        self._original = None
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
        self.owner = QtWidgets.QLabel()
        self.owner.setWordWrap(True)
        self.owner.setToolTip("Show A/B changes live weights. Apply keeps them. Cancel restores the prior panel mix.")
        layout.addWidget(self.owner)
        self.slots = []
        for letter in ("A", "B"):
            line = QtWidgets.QHBoxLayout()
            combo = QtWidgets.QComboBox()
            combo.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
            self.slots.append(combo)
            recall = QtWidgets.QPushButton("Show " + letter)
            recall.setToolTip("Live switch. Settled edits can restart Cycles.")
            recall.clicked.connect(lambda checked=False, box=combo: self.recall(box.currentText()))
            line.addWidget(combo, 1)
            line.addWidget(recall)
            layout.addLayout(line)
        actions = QtWidgets.QHBoxLayout()
        for label, callback in (("Save as...", self.save), ("Apply", self.apply),
                                ("Cancel", self.cancel), ("Bake...", self.bake)):
            button = QtWidgets.QPushButton(label)
            button.clicked.connect(lambda checked=False, fn=callback: fn())
            actions.addWidget(button)
        layout.addLayout(actions)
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

    def library(self):
        node = settings_node()
        raw = node.userData(LOOK_KEY) if node else None
        key = (node.path() if node else None, raw)
        if key != self._library_key:
            self._library_key = key
            try:
                self.looks = read_looks(raw)
            except ValueError:
                self.looks = None
            self.owner.setText(("Looks on " + node.path() if node else
                                "Select one Cycles Render Settings LOP for looks and baking.")
                               if self.looks is not None else "Invalid saved looks. Saving disabled.")
            for i, combo in enumerate(self.slots):
                previous = combo.currentText()
                combo.clear()
                combo.addItems(sorted(self.looks or {}))
                combo.setCurrentIndex(combo.findText(previous) if previous in (self.looks or {})
                                      else min(i, combo.count() - 1))
        return node

    def save(self):
        self.refresh()
        node = self.library()
        if not node or self.looks is None or not self._members or not self._rows:
            self.status.setText("Select render settings and display a stage with light groups.")
            return
        if not all(map(valid_group, self._rows)):
            self.status.setText("Rename invalid groups before saving.")
            return
        choice, name = hou.ui.readInput("Look name", buttons=("Save", "Cancel"), close_choice=1)
        name = name.strip()
        if choice or not name:
            return
        if name in self.looks and not self.confirm("Replace look %s?" % name, "Replace"):
            return
        look = dict(weights=self.effective(), members=self._members)
        try:
            with hou.undos.group("Save Cycles lighting look"):
                node.setUserData(LOOK_KEY, json.dumps({**self.looks, name: look}, sort_keys=True))
        except hou.Error as exc:
            self.status.setText(str(exc))
            return
        self.library()
        self._look_members = self._members
        self.slots[1 if len(self.looks) > 1 else 0].setCurrentText(name)
        self.status.setText("Saved %s. Save the HIP to keep it." % name)

    @staticmethod
    def confirm(message, action):
        return hou.ui.displayMessage(message, buttons=(action, "Cancel"), default_choice=1,
                                     close_choice=1, title="Cycles Light Mixer") == 0

    def restore(self, enabled, rows):
        for name, weight, mute, solo in rows:
            row = self._rows[name]
            with QtCore.QSignalBlocker(row):
                row.set_weight(weight)
                row.mute.setChecked(mute)
                row.solo.setChecked(solo)
        with QtCore.QSignalBlocker(self.enable):
            self.enable.setChecked(enabled)
        self.push()

    def recall(self, name):
        previous = self._library_key
        self.refresh(submit=False)
        if previous != self._library_key:
            self.status.setText("Look library changed. Choose the look again.")
            return
        look = (self.looks or {}).get(name)
        if not look or not self._members:
            self.status.setText("Choose a saved look and display its stage.")
            return
        if look["members"] != self._members or look["weights"].keys() != self._rows.keys():
            self.status.setText("Group membership changed. Save a new look before switching.")
            return
        if self._original is None:
            self._original = (self.enable.isChecked(), [row.row() for row in self._rows.values()],
                              self._look_members)
        self._look_members = self._members
        self.restore(True, [(g, w, False, False) for g, w in look["weights"].items()])

    def apply(self):
        # Live switches already submitted the selected weights.
        if self._original is not None:
            self._original = None
            self.status.setText("Kept the current viewport mix. Bake separately to edit lights.")

    def cancel(self):
        self.refresh()
        if self._original is not None:
            original, self._original = self._original, None
            enabled, rows, self._look_members = original
            self.restore(enabled, rows)

    def bake(self):
        self.refresh()
        node = self.library()
        weights = self.effective()
        text = weights_string(weights)
        if self._submission != _submission:
            self.status.setText("Another mixer changed the viewport. Recall the desired look first.")
            return
        if not node or not self._members or not self.enable.isChecked() or not text:
            self.status.setText("Select render settings and enable a non-unit mix to bake.")
            return
        if self._look_members and self._look_members != self._members:
            self.status.setText("Membership changed since recall. Reset or save a new look first.")
            return
        if len(weights) != len(self._rows) or any("$" in g or "`" in g for g in weights):
            self.status.setText("Rename invalid or expression-like group names before baking.")
            return
        try:
            stage = node.stage()
            if stage is None:
                self.status.setText("The selected settings have no cooked stage.")
                return
            _, members, rows, objects = inventory(stage)
            if members != self._members:
                self.status.setText("Group membership differs on the selected LOP. Bake cancelled.")
                return
            lights, skipped = cycles_lightmix.bake_plan(rows, objects, weights)
            if skipped:
                hou.ui.displayMessage("Bake cancelled. " + cycles_lightmix.skipped_message(skipped))
                return
            warning = ""
            if any(w == 0 and any(map(cycles_lightmix.is_dome, lights[g]))
                   for g, w in weights.items()):
                warning += "\nA zeroed dome can remove world volume retained in preview."
            if cycles_lightmix.weights_from_stage(stage):
                warning += "\nRender settings already author mix weights. Check for double weighting."
            if not self.confirm("Create an editable Python LOP below %s?\n%s%s\n"
                                "Zero weights turn lights off. Clear viewport weights before "
                                "viewing the baked branch." % (node.path(), text, warning), "Bake"):
                return
            with hou.undos.group("Bake Cycles lighting look"):
                out = node.parent().createNode("pythonscript", "cycles_bake_lightmix")
                try:
                    out.setInput(0, node)
                    out.moveToGoodPosition()
                    cycles_lightmix.configure_bake(out, text)
                except Exception:
                    out.destroy()
                    raise
        except hou.Error as exc:
            self.status.setText(str(exc))

    def refresh(self, force=False, submit=True):
        if self._generation != _hip_generation:
            self._look_members = None
            self._generation = _hip_generation
            self._removed.clear()
            self._original = self._library_key = self._pushed = None
            with QtCore.QSignalBlocker(self.enable):
                self.enable.setChecked(False)
            for row in self._rows.values():
                row.deleteLater()
            self._rows.clear()
            force = True
        self.library()
        if self._submission != _submission:
            # Another panel has taken ownership. Never cancel over its edit.
            self._original = None
        # A new viewport render starts without the mix: send it again
        created = created_renders()
        if created != self._created:
            self._created = created
            self._pushed = None
            force = True
        stage, serial = viewport_stage()
        if not force and serial == self._serial:
            return
        if serial != self._serial:
            self._original = None
        self._serial = serial
        if stage is None:
            self._members = None
            # The viewer is hidden or closed: its groups are unknown, not gone
            self.status.setText("No Solaris scene viewer.")
            return
        # shortcut: traverses the whole stage at each change; cache per layer if big stages lag
        groups, members, _, _ = inventory(stage)
        if members != self._members:
            self._original = None
        self._members = members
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
        if submit and self.enable.isChecked() and self._submission == _submission:
            self.push()
        if not groups:
            self.status.setText("The stage has no light groups: set Light Group on the lights, "
                                "or Light Group per Light on the Cycles Render Settings LOP.")

    def reset(self):
        self._look_members = self._original = None
        self._removed.clear()
        for row in self._rows.values():
            for button in (row.mute, row.solo):
                button.blockSignals(True)
                button.setChecked(False)
                button.blockSignals(False)
            row.set_weight(1.0)
        self.push()

    def effective(self):
        return effective_weights([row.row() for row in self._rows.values() if valid_group(row.group)])

    def weights(self):
        return weights_string(self.effective())

    def push(self):
        global _sent, _submission
        rows = [row.row() for row in self._rows.values()]
        _sent = (self.enable.isChecked(), [*self._removed.values(), *rows])
        weights = weights_string(effective_weights([row for row in rows if valid_group(row[0])]))
        request = (self.enable.isChecked(), weights)
        if request == self._pushed and self._submission == _submission:
            return
        count = set_viewport_light_mix(self.enable.isChecked(), weights)
        _submission += 1
        self._submission = _submission
        self._pushed = request if count else None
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
