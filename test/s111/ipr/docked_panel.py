# SPDX-License-Identifier: Apache-2.0
"""Run from uiready.py in a disposable Houdini GUI with an empty scene.

Set CYCLES_IPR_TEST_LOG to a new file in a private test directory.
Set CYCLES_IPR_TEST_PACKED=1 to time snapshots with 1,000 packed copies.
The launcher owns the process. Only a PASS line indicates success.
"""
import os
from pathlib import Path
import sys
from time import monotonic
import traceback

import hou
from PySide6 import QtCore

LOG = Path(os.environ["CYCLES_IPR_TEST_LOG"])
LIB = Path(__file__).resolve().parents[3] / "houdini/python3.13libs"


def log(text):
    with LOG.open("a", encoding="utf8") as output:
        print(text, file=output)


def wait_for(condition, description):
    deadline = monotonic() + 10
    while not condition():
        if monotonic() > deadline:
            raise TimeoutError(description)
        yield 50


def steps():
    obj = hou.node("/obj")
    assert not obj.children(), "Use a fresh, disposable Houdini desktop"
    sys.path.insert(0, str(LIB))
    pane = hou.ui.paneTabOfType(hou.paneTabType.NetworkEditor).pane()
    tab = pane.createTab(hou.paneTabType.PythonPanel)
    tab.setActiveInterface(hou.pypanel.interfaceByName("cycles_classic"))
    yield from wait_for(tab.activeInterfaceRootWidget, "Cycles IPR panel")
    panel = tab.activeInterfaceRootWidget()
    panel.start_button.click()
    assert panel.controller is None and "/obj" in panel.status.text()
    panel.camera.setEditText("/obj/missing")
    panel.start_button.click()
    assert panel.controller is None and panel.camera.currentText() == "/obj/missing"
    panel.camera.clearEditText()
    obj.createNode("cam", "another_camera")
    cam = obj.createNode("cam")
    cam.setParms(dict(tz=4, resx=160, resy=120))
    geo = obj.createNode("geo")
    box = geo.createNode("box")
    packed = os.environ.get("CYCLES_IPR_TEST_PACKED") == "1"
    output = box
    if packed:
        pack = geo.createNode("pack")
        pack.setInput(0, box)
        line = geo.createNode("line")
        line.parm("points").set(1000)
        line.parmTuple("dir").set((1., 0., 0.))
        line.parm("dist").set(3000.)
        output = geo.createNode("copytopoints")
        output.setInput(0, pack)
        output.setInput(1, line)
        snapshot = panel.stage_snapshot
        scans = []

        def timed_snapshot():
            started = monotonic()
            data = snapshot()
            scans.append(round(1000 * (monotonic() - started), 2))
            log(("snapshot_ms", scans[-1]))
            instances = data[0].GetPrimAtPath("/Objects" + geo.path() + "/instances")
            assert len(instances.GetAttribute("protoIndices").Get()) == 1000
            return data

        panel.stage_snapshot = timed_snapshot
    output.setDisplayFlag(True)
    output.setRenderFlag(True)
    key = obj.createNode("hlight")
    key.setParms(dict(tx=1, ty=2, tz=3, light_intensity=30))
    log((panel.display.currentText(), panel.ocio_view.currentText(), panel.config_error))
    cam.setSelected(True, clear_all_selected=True)
    panel.scale.setCurrentIndex(0)
    panel.samples.setValue(8)
    panel.settings["cycles:integrator:use_denoise"].setChecked(False)
    panel.start_button.click()
    assert panel.camera.currentText() == cam.path()
    from cycles_classic import hydra_ipr, viewport
    for module in (hydra_ipr, viewport):
        log(module.__file__)
        assert Path(module.__file__).resolve().is_relative_to(LIB)

    def new_frame():
        return panel.linear_frame is not image and panel.controller and not panel.controller.active

    image = None
    for index, value in enumerate((30, 0, 30)):
        if index:
            for intensity in (2, 14, 35, value):
                key.parm("light_intensity").set(intensity)
        yield from wait_for(new_frame, f"light intensity {value}")
        image = panel.linear_frame
        center = image[60, 80]
        log((panel.status.text(), panel.color_note.text(), center.tolist()))
        assert center[3] > .99 and bool(center[0] > 0) == bool(value)

    if packed:
        for x in (-3, 0):
            cam.parm("tx").set(x)
            yield from wait_for(new_frame, f"camera x {x}")
            image = panel.linear_frame
            log(("camera", x, image[60, 80].tolist(), panel.fast_scan))
            assert bool(image[60, 80, 0] > 0) == (x == 0)
        count = len(scans)
        yield 650
        assert len(scans) == count, "Idle panel exported the scene again"

    assert panel.cpu is not None
    old = panel.view.display.cacheKey()
    panel.exposure.setValue(-2)
    assert old != panel.view.display.cacheKey() and image is panel.linear_frame
    panel.auto.setChecked(False)
    geo.parm("tx").set(3)
    yield 450
    assert image is panel.linear_frame
    panel.refresh()
    yield from wait_for(new_frame, "manual refresh")
    assert panel.linear_frame[60, 80, 0] == 0
    panel.auto.setChecked(True)
    panel.refresh()
    ctrl = panel.controller
    panel.stop()
    assert ctrl.closed and not panel.live.isActive() and not panel.poll.isActive()
    panel.start()
    yield 150
    ctrl = panel.controller
    assert ctrl is not None
    tab.close()
    yield from wait_for(lambda: ctrl.closed, "panel destruction")
    log("Dock passed")

    viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    assert viewer.isCurrentTab()
    assert viewport.toggle(viewer, samples=2)
    overlay = viewport._overlays[viewer.name()]
    yield 500
    assert viewer.name() in viewport._overlays
    assert not viewport.toggle(viewer)
    assert not overlay.timer.isActive() and overlay.session is None
    assert viewport.toggle(viewer, samples=2)
    other = viewer.pane().createTab(hou.paneTabType.NetworkEditor)
    yield from wait_for(lambda: viewer.name() not in viewport._overlays, "overlay tab switch")
    other.close()


def step():
    try:
        delay = next(flow)
    except StopIteration:
        log("PASS")
        log("finished")
    except Exception:
        log(traceback.format_exc())
        log("finished")
    else:
        QtCore.QTimer.singleShot(delay, step)


flow = steps()
QtCore.QTimer.singleShot(1800, step)
