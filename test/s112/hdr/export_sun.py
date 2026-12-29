# SPDX-License-Identifier: Apache-2.0
"""Run under packaged hython with a world sun_east.usda fixture and a scratch directory."""
from pathlib import Path
import sys

import hou
from pxr import Sdf, Usd

from cycles_classic.hydra_output import _settings


def scene(source):
    stage = Usd.Stage.CreateInMemory()
    assert stage.GetRootLayer().ImportFromString(source.read_text(encoding="utf8"))
    stage.RemovePrim("/Render/settings")
    _settings(stage, "/cam", Path("sun.exr"),
              dict(width=128, height=128, samples=4, device="CPU", denoise=False,
                   adaptive=False, passes=["color"]))
    return stage


def export(source, dest):
    lop = hou.node("/stage").createNode("cyclesrendersettings")
    cooked = lop.stage()
    assert cooked and not lop.errors(), lop.errors()
    path = lop.evalParm("rendervarsparentprimpath") + "/beauty"
    for mode in ("classic", "solaris"):
        stage = scene(source)
        target = "/Render/Vars/color"
        if mode == "solaris":
            assert cooked.GetPrimAtPath(path), path
            assert Sdf.CopySpec(cooked.Flatten(), path, stage.GetRootLayer(), target)
        prim = stage.GetPrimAtPath(target)
        print(mode, prim.GetAttribute("driver:parameters:aov:format").Get(), flush=True)
        assert prim.GetAttribute("driver:parameters:aov:format").Get() == "color4f"
        assert stage.GetRootLayer().Export(str(dest / (mode + ".usda")))


if __name__ == "__main__":
    export(Path(sys.argv[1]), Path(sys.argv[2]))
