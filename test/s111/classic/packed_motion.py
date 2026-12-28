# SPDX-License-Identifier: Apache-2.0
"""Verify packed prototype reuse, placement and shutter coverage in fresh hython."""
from pathlib import Path
from tempfile import TemporaryDirectory

import hou
import numpy as np
import OpenImageIO as oiio
from pxr import UsdGeom

from cycles_classic import rop, usd_scene


def run(directory):
    obj = hou.node("/obj")
    camera = obj.createNode("cam")
    camera.parm("tz").set(5)
    light = obj.createNode("hlight")
    light.setParms(dict(ty=2, tz=3, light_intensity=80))
    geo = obj.createNode("geo")
    geo.parm("tx").set(-1.2)
    geo.parm("ty").setExpression("($FF-7)*2")
    box = geo.createNode("box")
    box.parmTuple("size").set((.55, .55, .55))
    pack = geo.createNode("pack")
    pack.setInput(0, box)
    line = geo.createNode("line")
    line.parm("points").set(3)
    line.parmTuple("dir").set((1., 0., 0.))
    line.parm("dist").set(2.4)
    copies = geo.createNode("copytopoints")
    copies.setInput(0, pack)
    copies.setInput(1, line)
    copies.setRenderFlag(True)
    copies.setDisplayFlag(True)
    hou.setFrame(7)
    notes = []
    stage, *_ = usd_scene.classic_stage(hou, camera, 7, notes, motion_blur=True)
    pi = UsdGeom.PointInstancer.Get(stage, "/Objects" + geo.path() + "/instances")
    assert pi and list(pi.GetProtoIndicesAttr().Get()) == [0, 0, 0], notes
    assert len(pi.GetPrototypesRel().GetTargets()) == 1
    driver = hou.node("/out").createNode("cycles_classic")
    driver.setParms(dict(camera=camera.path(), backend="hydra", width=128, height=80,
                         samples=16, device="CPU", threads=3, shutter=.5, motion_steps=3))
    spans = []
    for blur in (0, 1):
        driver.setParms(dict(output=(directory / f"motion{blur}.exr").as_posix(), motion_blur=blur))
        image = oiio.ImageInput.open(str(rop.render_frame(driver)))
        assert image, oiio.geterror()
        try:
            pixels = image.read_image(format=oiio.FLOAT)
            rgb = pixels[..., [image.spec().channelnames.index(c) for c in "RGB"]]
        finally:
            image.close()
        assert hou.frame() == 7 and np.isfinite(rgb).all()
        mask = rgb.mean(axis=2) > rgb.max() * .05
        columns = np.flatnonzero(mask.any(axis=0))
        groups = np.split(columns, np.where(np.diff(columns) > 1)[0] + 1)
        print("blur", blur, "groups", groups, "peak", rgb.max(), flush=True)
        assert len(groups) == 3 and min(map(len, groups)) > 6
        spans.append([mask[:, group].any(axis=1).sum() for group in groups])
    print("vertical coverage", spans, flush=True)
    assert np.all(np.array(spans[1]) > np.array(spans[0]) * 1.5)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="classic-instances-") as temp:
        run(Path(temp))
