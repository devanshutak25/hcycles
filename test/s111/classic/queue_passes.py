# SPDX-License-Identifier: Apache-2.0
"""Exercise a Classic Hydra queue in a fresh hython session with the plugin loaded."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import hou
import numpy as np
import OpenImageIO as oiio

from cycles_classic.background import Queue


def check_frame(path):
    image = oiio.ImageInput.open(str(path))
    assert image, oiio.geterror()
    try:
        manifests = [json.loads(a.value) for a in image.spec().extra_attribs
                     if a.name.startswith("cryptomatte/") and a.name.endswith("/manifest")]
        assert len(manifests) == 1 and len(manifests[0]) == 1, manifests
        name, value = next(iter(manifests[0].items()))
        assert "/box_test/" in name, name
        layers = {}
        for i in range(32):
            if not image.seek_subimage(i, 0):
                break
            key = image.spec().channelnames[0].split(".")[0]
            layers[key] = image.read_image(i, 0, 0, image.spec().nchannels, oiio.FLOAT)
        assert {"depth", "normal", "CryptoObject01", "CryptoObject02"} <= layers.keys()
        beauty = layers["R"][..., :3]
        assert np.isfinite(beauty).all() and beauty.max() > 0
        np.testing.assert_allclose(beauty, layers["Combined_key"] + layers["Combined_Rest"],
                                   atol=1e-5, rtol=1e-4)
        crypto = layers["CryptoObject00"]
        covered = crypto[..., 1] == 1
        assert covered.any()
        assert (crypto[..., 0].view(np.uint32)[covered] == int(value, 16)).all()
        return covered
    finally:
        image.close()


def render(directory):
    obj = hou.node("/obj")
    camera = obj.createNode("cam")
    camera.parm("tz").set(4)
    geo = obj.createNode("geo", "box_test")
    box = geo.createNode("box")
    box.setDisplayFlag(True)
    box.setRenderFlag(True)
    geo.parm("tx").setExpression("($FF-1)*0.12")
    light = obj.createNode("hlight", "key")
    light.parmTuple("t").set((1., 2., 3.))
    light.parm("light_intensity").set(30.)
    driver = hou.node("/out").createNode("cycles_classic")
    hou.setFrame(7)
    driver.setParms(dict(backend="hydra", camera=camera.path(), width=64, height=48,
                         device="CPU", threads=3, samples=4, passes="depth,normal",
                         output=(directory / "test.$F4.exr").as_posix(), motion_blur=1,
                         shutter=.5, motion_steps=3, lightgroups_auto=1, aov_cryptomatte_object=1))
    job = Queue(driver, range(1, 3))
    deadline = time.monotonic() + 120
    try:
        while job.tick():
            assert hou.frame() == 7
            if time.monotonic() > deadline:
                raise TimeoutError(job.status)
            time.sleep(.08)
    except BaseException:
        job.cancel()
        raise
    assert job.completed == 2 and hou.frame() == 7, job.status
    first, second = [check_frame(directory / f"test.{i:04}.exr") for i in (1, 2)]
    assert np.any(first != second), "Object matte did not move between frames"


if __name__ == "__main__":
    with TemporaryDirectory(prefix="classic-queue-") as temp:
        render(Path(temp))
    print("PASS animated Classic queue, light groups and Cryptomatte IDs")
