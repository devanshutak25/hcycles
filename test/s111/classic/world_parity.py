# SPDX-License-Identifier: Apache-2.0
"""Run in a fresh hython with Cycles loaded. Writes two pairs of small CPU EXRs."""
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import hou
import numpy as np
import OpenImageIO as oiio
from pxr import Gf, UsdLux

from cycles_classic import hydra_ipr, hydra_output, usd_scene


def render(stage, root, tag):
    scene = root / f"{tag}.usda"
    image = root / f"{tag}.exr"
    options = dict(width=96, height=64, samples=8, device="CPU", adaptive=False,
                   denoise=False, passes=["color"])
    hydra_output._settings(stage, "/Camera", image, options)
    assert stage.GetRootLayer().Export(str(scene))
    subprocess.run([str(Path(hou.getenv("HFS")) / "bin/husk"), "-R", "Cycles",
                    "--threads", "4", "--headlight", "none", str(scene)],
                   check=True, timeout=90)
    buf = oiio.ImageBuf(str(image))
    assert buf.read(), buf.geterror()
    assert tuple(buf.spec().channelnames[:3]) == ("R", "G", "B")
    pixels = buf.get_pixels(oiio.FLOAT)
    assert pixels.shape[:2] == (64, 96) and np.isfinite(pixels).all()
    assert pixels[32, 30, 0] > pixels[32, 30, 2] and pixels[32, 66, 2] > pixels[32, 66, 0]
    return pixels


obj = hou.node("/obj")
assert not obj.children(), "Use an empty scene"
cam = obj.createNode("cam")
cam.parm("tz").set(4)
key = obj.createNode("hlight", "key")
key.setParms(dict(light_type="point", ty=2, tz=3, light_intensity=30))
for name, x, color in [("red", -.65, (.9, .01, .01)), ("blue", .65, (.01, .01, .9))]:
    mat = hou.node("/mat").createNode("principledshader::2.0", name)
    mat.parmTuple("basecolor").set(color)
    geo = obj.createNode("geo", name)
    geo.setParms(dict(tx=x, shop_materialpath=mat.path()))
    box = geo.createNode("box")
    box.setDisplayFlag(True)
    box.setRenderFlag(True)

with TemporaryDirectory() as tmp:
    root = Path(tmp)
    base = root / "shared.usda"
    notes = []
    # Share the camera, mesh and converted material bindings. Recreate the
    # light in UsdLux and cook the actual World LOP for the Solaris side.
    stage = usd_scene.classic_stage(hou, cam, 1, notes, width=96, height=64)[0]
    assert not notes, notes
    stage.RemovePrim("/Lights")
    light = UsdLux.SphereLight.Define(stage, "/Lights/obj/key")
    light.CreateRadiusAttr(0)
    light.CreateTreatAsPointAttr(True)
    light.CreateIntensityAttr(30 / (4 * math.pi))
    light.AddTranslateOp().Set(Gf.Vec3d(0, 2, 3))
    assert stage.GetRootLayer().Export(str(base))
    sub = hou.node("/stage").createNode("sublayer")
    sub.parm("filepath1").set(base.as_posix())
    world = hou.node("/stage").createNode("cyclesworld")
    world.setInput(0, sub)
    world.parmTuple("r").set((0, 35, 0))
    backgrounds = []
    for preset in ("gradient", "color"):
        world.parm("preset").set(preset)
        world.hm().apply_preset(world)
        classic = usd_scene.classic_stage(hou, cam, 1, notes, width=96, height=64,
                                          world=world.path())[0]
        solaris = hydra_ipr.solaris_stage(world, "/Camera")[0]
        assert not notes, notes
        for snapshot in (classic, solaris):
            assert snapshot.GetPrimAtPath("/Lights/obj/key")
            assert sum(p.IsA(UsdLux.DomeLight) for p in snapshot.Traverse()) == 1
        a = render(classic, root, preset + "_classic")
        b = render(solaris, root, preset + "_solaris")
        print(preset, "max delta", np.max(np.abs(a - b)), flush=True)
        np.testing.assert_allclose(a, b, rtol=1e-5, atol=1e-6)
        backgrounds.append(a[0, 0, :3])
    assert np.max(np.abs(backgrounds[0] - backgrounds[1])) > .1
