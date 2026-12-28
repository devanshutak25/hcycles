# SPDX-License-Identifier: Apache-2.0
"""Run with private hython. Time forced Hydra updates through a validated center pixel."""
import sys
from time import perf_counter, sleep

from hython_session import check_panel, SCENE, QtWidgets, Usd, hou, hydra_ipr, np


def measure(device):
    scene = Usd.Stage.CreateInMemory()
    assert scene.GetRootLayer().ImportFromString(SCENE)
    light = scene.GetPrimAtPath("/key").GetAttribute("inputs:intensity")
    camera = scene.GetPrimAtPath("/cam").GetAttribute("xformOp:translate")
    settings = {"cycles:device": device, "cycles:samples": 32,
                "cycles:integrator:use_denoise": False}

    def snapshot():
        return Usd.Stage.Open(scene.Flatten()), "/cam", 96, 72

    def publish(image, done):
        elapsed = (perf_counter() - start) * 1000
        r, g, b, a = image[36, 48]
        valid = a > .99 and np.isfinite([r, g, b]).all()
        if not intensity:
            valid &= r == g == b == 0
        elif x:
            valid &= r > 0 and abs(r - b) < r * .2
        else:
            valid &= r > 0 and r > b * 1.5
        if valid:
            hits.append(elapsed)
        if done:
            print(device, edit, "first_valid_ms", round(hits[0], 1) if hits else None,
                  "done_ms", round(elapsed, 1), "center", image[36, 48].tolist(), flush=True)
            assert valid, edit

    start = perf_counter()
    session = hydra_ipr.Session(hou, [hou.node("/obj")], snapshot, publish, settings, "color")
    try:
        assert session.linear, session.readback_warning
        for edit, intensity, x in (("startup", 40., 0.), ("off", 0., 0.), ("on", 40., 0.),
                                   ("pan", 40., 2.), ("return", 40., 0.)):
            hits = []
            if edit != "startup":
                start = perf_counter()
            light.Set(intensity)
            camera.Set((x, 2.5, 6.))
            assert session.update(force=True)
            while session.active:
                assert perf_counter() - start < 30, edit
                session.pump()
                if session.active:
                    sleep(.05)
            assert hits, edit
            if edit == "startup":
                # After first sync the delegate reports the active session device.
                with session.current():
                    actual = session.engine.GetRendererSetting("cycles:device")
                print("requested", device, "active", actual, flush=True)
                assert str(actual).upper() == device, (device, actual)
    finally:
        session.close()


if __name__ == "__main__":
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    check_panel()
    measure(sys.argv[1] if len(sys.argv) > 1 else "CPU")
