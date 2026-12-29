# SPDX-License-Identifier: Apache-2.0
"""Run under private hython on one NVIDIA GPU with CUDA and OptiX.

The default smoke test runs four sessions. For a longer stress run, use
--sessions 96 --seconds 472. Redirect stdout to keep the sample records.
The time limit stops new sessions. Use an external process timeout as well.
"""
import argparse
import gc
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep
from weakref import ref

import psutil
from pxr import UsdGeom, Vt

# Load the installed package before importing the shared test scene.
from cycles_classic import hydra_ipr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "s111/ipr"))
from hython_session import QtWidgets, SCENE, Usd, hou, np


def sample(session, device, count, phase):
    process = psutil.Process()
    mem = process.memory_info()
    board = subprocess.check_output(
        ["nvidia-smi", "-i", "0", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        text=True, timeout=5)
    record = dict(session=session, device=device, instances=count, phase=phase,
                  pid=process.pid, rss_mib=mem.rss / 2**20, board_mib=int(board.strip()),
                  blocks=sys.getallocatedblocks())
    if sys.platform == "win32":
        record.update(private_mib=mem.private / 2**20, handles=process.num_handles())
    print(json.dumps(record), flush=True)


def exercise(index, device, count, edits):
    scene = Usd.Stage.CreateInMemory()
    assert scene.GetRootLayer().ImportFromString(SCENE)
    inst = UsdGeom.PointInstancer.Define(scene, "/inst")
    cube = UsdGeom.Cube.Define(scene, "/inst/cube")
    cube.CreateSizeAttr(.039)
    inst.CreatePrototypesRel().SetTargets([cube.GetPath()])
    pts = np.zeros((count, 3), dtype=np.float32)
    half_rows = count // 400
    pts[:, [0, 2]] = np.mgrid[-100:100, -half_rows:half_rows].reshape(2, -1).T * .045
    inst.CreateProtoIndicesAttr(Vt.IntArray(count, 0))

    def snapshot():
        return Usd.Stage.Open(scene.Flatten()), "/cam", 640, 480

    completed = 0
    sphere_red = None

    def publish(image, done):
        nonlocal completed, sphere_red
        if done:
            assert np.isfinite(image).all()
            r, g, b, a = image[240, 320]
            assert a > .99
            if intensity == 0:
                assert r == g == b == 0
            elif x == 0:
                assert r > b * 1.5
                sphere_red = r
            else:
                assert r > 0 and not np.isclose(r, sphere_red)
            completed += 1

    settings = {"cycles:device": device, "cycles:samples": 8,
                "cycles:integrator:use_denoise": False}
    session = hydra_ipr.Session(hou, [hou.node("/obj")], snapshot, publish, settings, "color")
    try:
        assert session.linear, session.readback_warning
        for edit in range(edits):
            intensity, x = [(40., 0.), (0., 0.), (40., 0.), (40., 2.)][edit % 4]
            scene.GetPrimAtPath("/key").GetAttribute("inputs:intensity").Set(intensity)
            scene.GetPrimAtPath("/cam").GetAttribute("xformOp:translate").Set((x, 2.5, 6.))
            pts[:, 1] = .03 + .07 * (edit % 2)
            inst.GetPositionsAttr().Set(Vt.Vec3fArray.FromNumpy(pts))
            deadline = monotonic() + 20
            assert session.update(force=True)
            while session.active:
                assert monotonic() < deadline, (index, edit)
                session.pump()
                if session.active:
                    sleep(.05)
            assert completed == edit + 1
            with session.current():
                active = str(session.engine.GetRendererSetting("cycles:device")).upper()
                assert active == device, (active, device)
            if edit % 32 == 0 or edit in (edits // 2, edits - 1):
                sample(index, device, count, f"edit{edit}")
            sleep(.09)
        return [(type(obj).__name__, ref(obj)) for obj in
                (session, session.events, session.ctx, session.surface, scene)]
    finally:
        session.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", type=int, default=4)
    parser.add_argument("--seconds", type=int, default=90)
    args = parser.parse_args()
    if min(args.sessions, args.seconds) < 1:
        parser.error("Positive session and time limits are required.")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    print("Loaded", hydra_ipr.__file__, flush=True)
    start = monotonic()
    completed_edits = 0
    for i in range(args.sessions):
        backend = ("OPTIX", "CUDA")[i % 2]
        controls = 2 if args.sessions <= 4 else 4
        instances = 20_000 if i % 16 < controls else 100_000
        steps = 160 if i in (4, 5) else 12
        references = exercise(i, backend, instances, steps)
        app.processEvents()
        gc.collect()
        sleep(.25)
        retained = [name for name, obj in references if obj() is not None]
        assert not retained, (i, retained)
        sample(i, backend, instances, "closed")
        completed_edits += steps
        if monotonic() - start >= args.seconds:
            break
    print("PASS", i + 1, "sessions", completed_edits, "edits", flush=True)
