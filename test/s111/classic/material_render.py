# SPDX-License-Identifier: Apache-2.0
"""Run in fresh hython. Verify OBJ Principled assignments in a Classic Hydra EXR."""
from pathlib import Path
import tempfile

import hou
import numpy as np
import OpenImageIO as oiio

from cycles_classic import rop

with tempfile.TemporaryDirectory(prefix="classic-material-") as temp:
    target = Path(temp) / "principled.exr"
    print("output", target, "package", rop.__file__, flush=True)
    obj = hou.node("/obj")
    cam = obj.createNode("cam")
    cam.parm("tz").set(4)
    light = obj.createNode("hlight")
    light.setParms(dict(light_type="point", ty=2, tz=3, light_intensity=30))

    for name, x, color in (("red", -0.65, (0.9, 0.01, 0.01)),
                           ("blue", 0.65, (0.01, 0.01, 0.9))):
        shader = hou.node("/mat").createNode("principledshader::2.0", name)
        shader.parmTuple("basecolor").set(color)
        geo = obj.createNode("geo", name)
        geo.setParms(dict(tx=x, shop_materialpath=shader.path()))
        box = geo.createNode("box")
        box.setDisplayFlag(True)
        box.setRenderFlag(True)

    driver = hou.node("/out").createNode("cycles_classic")
    driver.setParms(dict(backend="hydra", camera=cam.path(), width=96, height=64,
                         device="CPU", threads=3, samples=8, output=target.as_posix()))
    path = rop.render_frame(driver)
    image = oiio.ImageInput.open(str(path))
    assert image, oiio.geterror()
    try:
        names = image.spec().channelnames
        rgb = image.read_image(format=oiio.FLOAT)[:, :, [names.index(c) for c in "RGB"]]
    finally:
        image.close()
    assert rgb.shape == (64, 96, 3) and np.isfinite(rgb).all()

    # Sample inside each front face to catch fallback gray, swapped or shared bindings.
    for x, channel in ((30, 0), (66, 2)):
        mean = rgb[28:36, x-4:x+4].mean(axis=(0, 1))
        print("x", x, "mean RGB", mean, flush=True)
        assert mean[channel] > max(0.005, 3 * np.delete(mean, channel).max()), (x, mean)
