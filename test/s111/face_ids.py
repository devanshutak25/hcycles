# SPDX-License-Identifier: Apache-2.0
"""Run in a Cycles-enabled Houdini environment with Python, OIIO and husk on PATH."""
import argparse
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import OpenImageIO as oiio

SCENE = """#usda 1.0
(
    renderSettingsPrimPath = "/Render/settings"
)
def Sphere "sphere" {}
def Camera "camera" {
    double3 xformOp:translate = (0, 0, 5)
    uniform token[] xformOpOrder = ["xformOp:translate"]
}
def Scope "Render" {
    def RenderSettings "settings" {
        rel camera = </camera>
        uniform int2 resolution = (96, 64)
        rel products = [</Render/product>]
        custom int cycles:samples = 4
        custom token cycles:device = "DEVICE"
        custom bool cycles:abort_no_gpu = REQUIRE_GPU
    }
    def RenderProduct "product" {
        token productName = "ids.exr"
        rel orderedVars = [</Render/beauty>, </Render/element>, </Render/primid>]
    }
    def RenderVar "beauty" {
        uniform token dataType = "color4f"
        string driver:parameters:aov:husk:name = "C"
        token driver:parameters:aov:husk:format = "color4h"
        uniform string sourceName = "C.*[LO]"
        uniform token sourceType = "lpe"
    }
"""
VAR = """
    def RenderVar "NAME" {
        uniform token dataType = "TYPE"
        token driver:parameters:aov:husk:format = "FORMAT"
        string driver:parameters:aov:husk:channel_prefix = "id"
        string driver:parameters:aov:husk:name = "NAME"
        uniform string sourceName = "ray:NAME"
        uniform token sourceType = "raw"
    }
"""


def render(root, dtype, storage, device):
    scene = root / f"{dtype}-{storage}.usda"
    output = scene.with_suffix(".exr")
    variables = "".join(VAR.replace("NAME", name) for name in ("element", "primid"))
    settings = SCENE.replace("DEVICE", device).replace("REQUIRE_GPU", "false" if device == "CPU" else "true")
    scene.write_text(settings + variables.replace("TYPE", dtype).replace("FORMAT", storage) + "}\n")
    subprocess.run(["husk", "-R", "Cycles", "--threads", "4", "-o", output, scene], cwd=root,
                   check=True, timeout=90)
    image = oiio.ImageInput.open(str(output))
    assert image, oiio.geterror()
    layers = {}
    try:
        for i in range(3):
            assert image.seek_subimage(i, 0)
            name = image.spec().channelnames[0].split(".")[0]
            if name in ("element", "primid"):
                raw = image.read_image(i, 0, 0, 1, image.spec().format)
                if storage == "int":
                    # EXR stores unsigned channels. Preserve the -1 background bit pattern.
                    assert raw.dtype == np.uint32
                    raw = raw.view(np.int32)
                else:
                    assert raw.dtype == np.float32
                layers[name] = raw
    finally:
        image.close()
    assert layers["primid"].min() == -1 and layers["primid"].max() > 10
    np.testing.assert_array_equal(layers["element"], np.maximum(0, layers["primid"]))
    return layers


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=("CPU", "CUDA", "OPTIX"), default="CPU")
    device = parser.parse_args().device
    with tempfile.TemporaryDirectory(prefix="cycles-face-ids-") as folder:
        root = Path(folder)
        actual = render(root, "int", "float", device)
        for dtype in ("float", "int"):
            reference = render(root, dtype, dtype, device)
            for key in actual:
                np.testing.assert_array_equal(actual[key], reference[key])
        print(device, "PASS Karma face IDs across mixed, float and integer output")
