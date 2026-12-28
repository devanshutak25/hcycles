# SPDX-License-Identifier: Apache-2.0
"""Private hython volume_splat.py /path/to/fog.vdb [volume|splats]

Use a unit fog sphere at the origin with a density grid.
"""
from pathlib import Path
import sys
import tempfile

import hou
import numpy as np
import OpenImageIO as oiio
from pxr import UsdVol
from cycles_classic import rop, usd_scene


def check_volume(obj, fixture):
    source = obj.createNode("file")
    source.parm("file").set(fixture.as_posix())
    output = source.createOutputNode("null")
    output.setDisplayFlag(True)
    output.setRenderFlag(True)
    stage = snapshot()
    volume = UsdVol.Volume.Get(stage, "/Objects" + obj.path() + "/volume")
    assert volume, source.errors()
    density = UsdVol.OpenVDBAsset.Get(stage, volume.GetFieldPath("density"))
    assert density.GetFieldNameAttr().Get() == "density"
    assert Path(density.GetFilePathAttr().Get().path).samefile(fixture)


def check_splats(obj):
    sop = obj.createNode("python")
    code = (Path(__file__).resolve().parents[2] / "s110/splats/baked.py").read_text()
    sop.parm("python").set(code.replace('CASE = "sh"', 'CASE = "color"'))
    sop.setDisplayFlag(True)
    sop.setRenderFlag(True)
    stage = snapshot()
    prim = stage.GetPrimAtPath("/Objects" + obj.path() + "/splats")
    assert prim and prim.GetTypeName() == "ParticleField3DGaussianSplat", sop.errors()
    np.testing.assert_allclose(prim.GetAttribute("opacities").Get(), [.25, .8])
    sh = prim.GetAttribute("radiance:sphericalHarmonicsCoefficients")
    assert not sh or not sh.HasAuthoredValue()


def snapshot():
    notes = []
    stage = usd_scene.classic_stage(hou, cam, 1, notes, width=64, height=64)[0]
    print("capture", notes, flush=True)
    return stage


def render(case):
    target = root / (case + ".exr")
    driver.parm("output").set(target.as_posix())
    print("render", target, flush=True)
    path = rop.render_frame(driver)
    image = oiio.ImageInput.open(str(path))
    assert image, oiio.geterror()
    try:
        names = image.spec().channelnames
        rgb = image.read_image(format=oiio.FLOAT)[:, :, [names.index(c) for c in "RGB"]]
    finally:
        image.close()
    print(case, rgb.shape, rgb.min(), rgb.max(), rgb.mean(), flush=True)
    assert rgb.shape == (64, 64, 3) and np.isfinite(rgb).all()
    if case == "volume":
        assert np.max(np.abs(rgb[24:40, 24:40].mean((0, 1)) - rgb[:4, :4].mean((0, 1)))) > .005
    else:
        red, green = rgb[:, :, 0], rgb[:, :, 1]
        assert (red - green)[:, :32].max() > .01
        assert (green - red)[:, 32:].max() > .01


with tempfile.TemporaryDirectory(prefix="classic-fields-") as temp:
    root = Path(temp)
    print(root, rop.__file__, flush=True)
    scene = hou.node("/obj")
    cam = scene.createNode("cam")
    cam.parm("tz").set(4)
    light = scene.createNode("hlight")
    light.parmTuple("t").set((1., 2., 3.))
    light.parm("light_intensity").set(50.)
    driver = hou.node("/out").createNode("cycles_classic")
    driver.setParms(dict(backend="hydra", camera=cam.path(), width=64, height=64,
                         samples=16, device="CPU", threads=3))
    for case in sys.argv[2:] or ("volume", "splats"):
        obj = scene.createNode("geo", case)
        if case == "volume":
            check_volume(obj, Path(sys.argv[1]).resolve(strict=True))
        else:
            assert case == "splats"
            check_splats(obj)
        render(case)
        obj.destroy()
