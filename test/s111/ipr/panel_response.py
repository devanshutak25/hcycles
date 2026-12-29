# SPDX-License-Identifier: Apache-2.0
"""Private hython. Measure automatic panel updates from HOM edits through Qt presentation."""
import sys
from time import perf_counter

from PySide6 import QtCore
from hython_session import SCENE, QtWidgets, Usd, hou, viewer, np


def run(device, regular=False):
    scene = Usd.Stage.CreateInMemory()
    assert scene.GetRootLayer().ImportFromString(SCENE)
    light = scene.GetPrimAtPath("/key").GetAttribute("inputs:intensity")
    camera = scene.GetPrimAtPath("/cam").GetAttribute("xformOp:translate")
    control = hou.node("/obj").createNode("null")
    # The panel validates the OBJ camera before requesting the detached USD snapshot.
    input_camera = hou.node("/obj").createNode("cam")
    control.parm("ty").set(40)
    panel = viewer.createInterface()
    if regular:
        panel.first_preview.blockSignals(True)
    panel.camera.setEditText(input_camera.path())
    panel.setAttribute(QtCore.Qt.WA_DontShowOnScreen)
    panel.device.setCurrentText(device)
    panel.samples.setValue(32)
    panel.settings["cycles:integrator:use_denoise"].setChecked(False)
    panel.show()
    app.processEvents()
    loop = QtCore.QEventLoop()
    timeout = QtCore.QTimer()
    timeout.setSingleShot(True)
    timeout.timeout.connect(loop.quit)
    present = panel.publish_image

    def elapsed():
        return round(1000 * (perf_counter() - start), 1)

    def snapshot():
        scans.append(elapsed())
        panel.frame = hou.frame()
        light.Set(control.parm("ty").eval())
        camera.Set((control.parm("tx").eval(), 2.5, 6.))
        return Usd.Stage.Open(scene.Flatten()), "/cam", 384, 288

    def publish(image, done):
        present(image, done)
        r, g, b, a = image[144, 192]
        valid = a > .99 and np.isfinite([r, g, b]).all()
        if not intensity:
            valid &= r == g == b == 0
        elif x:
            valid &= r > 0 and abs(r - b) < r * .25
        else:
            valid &= r > 0 and r > b * 1.5
        if valid:
            hits.append(elapsed())
        else:
            misses.append((elapsed(), image[144, 192].tolist(), float(np.max(image[..., 3]))))
        if done:
            result.append(bool(valid))
            loop.quit()

    panel.stage_snapshot = snapshot
    panel.publish_image = publish
    try:
        for edit, intensity, x, delay in (("startup", 40., 0., 0), ("off", 0., 0., 11),
                                          ("on", 40., 0., 35), ("pan", 40., 2., 19),
                                          ("return", 40., 0., 48)):
            if delay:
                # Avoid measuring only edits synchronized to the previous display tick.
                QtCore.QTimer.singleShot(delay, loop.quit)
                loop.exec()
            scans, hits, misses, result = [], [], [], []
            start = perf_counter()
            if edit == "startup":
                panel.start()
                assert panel.controller is not None, panel.status.text()
            else:
                control.setParms({"tx": x, "ty": intensity})
            timeout.start(15000)
            loop.exec()
            timeout.stop()
            print(device, edit, "scan_ms", scans, "first_ms", hits[:1], "done_ms", elapsed(),
                  "misses", misses, panel.status.text(), flush=True)
            assert not misses, (device, edit, "invalid preview before completion", misses)
            assert result == [True] and len(scans) == 1, (result, scans)
            with panel.controller.current():
                actual = panel.controller.engine.GetRendererSetting("cycles:device")
            assert str(actual).upper() == device, actual
    finally:
        panel.stop()
        panel.close()
        control.destroy()
        input_camera.destroy()


if __name__ == "__main__":
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    run(sys.argv[1], "--regular" in sys.argv)
