"""Run through heavy_lock with hython and a private HdCycles package."""
from pathlib import Path
import sys
import time

import hou
import numpy as np
from PySide6 import QtWidgets
from pxr import Usd

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "houdini/python3.13libs"))
from cycles_classic import hydra_ipr, viewer

# Small scene from the s59 IPR AOV diagnostic, with a lit object over a mesh.
SCENE = """#usda 1.0
(
    upAxis = "Y"
)
def Mesh "floor" (prepend apiSchemas = ["MaterialBindingAPI"]) {
    rel material:binding = </mtl/diffuse>
    int[] faceVertexCounts = [4]
    int[] faceVertexIndices = [0, 3, 2, 1]
    point3f[] points = [(-4, 0, -4), (4, 0, -4), (4, 0, 4), (-4, 0, 4)]
}
def Sphere "ball" (prepend apiSchemas = ["MaterialBindingAPI"]) {
    rel material:binding = </mtl/metal>
    double radius = 0.8
    double3 xformOp:translate = (0, 0.8, 0)
    uniform token[] xformOpOrder = ["xformOp:translate"]
}
def SphereLight "key" {
    float inputs:intensity = 40
    float inputs:radius = 0.3
    string inputs:karma:light:lpetag = "key"
    double3 xformOp:translate = (2, 3, 1)
    uniform token[] xformOpOrder = ["xformOp:translate"]
}
def Camera "cam" {
    float focalLength = 30
    float horizontalAperture = 36
    float verticalAperture = 27
    double3 xformOp:translate = (0, 2.5, 6)
    float3 xformOp:rotateXYZ = (-20, 0, 0)
    uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ"]
}
def Scope "mtl" {
    def Material "diffuse" {
        token outputs:surface.connect = </mtl/diffuse/s.outputs:surface>
        def Shader "s" {
            uniform token info:id = "UsdPreviewSurface"
            color3f inputs:diffuseColor = (0.8, 0.8, 0.8)
            token outputs:surface
        }
    }
    def Material "metal" {
        token outputs:surface.connect = </mtl/metal/s.outputs:surface>
        def Shader "s" {
            uniform token info:id = "UsdPreviewSurface"
            color3f inputs:diffuseColor = (0.9, 0.6, 0.3)
            float inputs:metallic = 1
            float inputs:roughness = 0.3
            token outputs:surface
        }
    }
}
"""


def run(linear):
    stage = Usd.Stage.CreateInMemory()
    assert stage.GetRootLayer().ImportFromString(SCENE)
    frames = []

    def publish(image, done):
        if done:
            if not linear:
                image = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(72, 96, 4)
            frames.append(image.copy())

    settings = {"cycles:device": "CPU", "cycles:samples": 32,
                "cycles:integrator:use_denoise": False}
    def snapshot():
        return Usd.Stage.Open(stage.Flatten()), "/cam", 96, 72

    session = hydra_ipr.Session(hou, [hou.node("/obj")], snapshot, publish, settings, "color")
    try:
        if linear:
            assert session.linear, session.readback_warning
        else:
            session.linear = False
        for intensity in (40., 0., 40.):
            stage.GetPrimAtPath("/key").GetAttribute("inputs:intensity").Set(intensity)
            assert session.update(force=True)
            deadline = time.monotonic() + 6.
            while session.active and time.monotonic() < deadline:
                session.pump()
                if session.active:
                    time.sleep(0.04)
            assert not session.active
            frame = frames[-1]
            print("center", intensity, frame.dtype, frame[36, 48].tolist(), flush=True)
            assert np.isfinite(frame).all() and frame[36, 48, 3] >= 0.99
            assert bool(frame[36, 48, 0] > 0) == bool(intensity)
        assert len(frames) == 3
    finally:
        session.close()
        session.close()


def check_panel():
    from unittest.mock import Mock

    panel = viewer.createInterface()
    for mode in (1, 2, 0):
        panel.source.setCurrentIndex(mode)
    controller = panel.controller = Mock()
    panel.rop = None
    panel.set_live(True)
    assert panel.live.isActive()
    scans = []
    def export(**kwargs):
        scans.append(panel.live.isActive())
        return False

    controller.update.side_effect = export
    panel.refresh()
    assert scans == [False] and panel.live.isActive()
    panel.auto.setChecked(False)
    panel.refresh()
    assert scans == [False, False] and not panel.live.isActive()
    panel.stop()
    panel.close()


if __name__ == "__main__":
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    check_panel()
    run(True)
    run(False)
