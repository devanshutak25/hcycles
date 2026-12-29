# SPDX-License-Identifier: Apache-2.0
"""Run under isolated Windows hython with Cycles and an OptiX-capable GPU.

Use a fresh process with other render packages disabled. The first four
restarts warm the driver and library caches. Large changes in unrelated
process handles can confound this diagnostic, so use it outside the GUI.
"""
import gc
from pathlib import Path
from statistics import median
import sys
from time import monotonic, sleep

import psutil
from cycles_classic import hydra_ipr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "s111/ipr"))
from hython_session import SCENE, QtWidgets, Usd, hou


def render(scene):
    def snapshot():
        return Usd.Stage.Open(scene.Flatten()), "/cam", 96, 72

    frames = []

    def publish(image, done):
        if done:
            frames.append(float(image[36, 48, 0]))

    settings = {"cycles:device": "OPTIX", "cycles:samples": 4,
                "cycles:integrator:use_denoise": False}
    session = hydra_ipr.Session(hou, [hou.node("/obj")], snapshot, publish, settings, "color")
    try:
        assert session.linear, session.readback_warning
        assert session.update(force=True)
        deadline = monotonic() + 20
        while session.active:
            assert monotonic() < deadline, "Timed out rendering a single OptiX frame"
            session.pump()
            if session.active:
                sleep(.05)
        assert len(frames) == 1 and frames[0] > 0
        with session.current():
            assert str(session.engine.GetRendererSetting("cycles:device")).upper() == "OPTIX"
    finally:
        session.close()


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("Windows process handles required")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    scene = Usd.Stage.CreateInMemory()
    assert scene.GetRootLayer().ImportFromString(SCENE)
    process = psutil.Process()
    readings = []
    print("Using", hydra_ipr.__file__, flush=True)
    for _ in range(20):
        render(scene)
        app.processEvents()
        gc.collect()
        readings.append(process.num_handles())
    # A fresh compiler thread leaked four handles per restart on the RTX 4090.
    # Compare five-session medians eleven restarts apart to reject that trend
    # without requiring stable counts from the host's background workers.
    increase = median(readings[-5:]) - median(readings[4:9])
    print("Post-close handles", readings, "median increase", increase, flush=True)
    assert increase < 22, "Sustained handle growth across OptiX restarts"
