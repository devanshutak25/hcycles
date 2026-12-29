# SPDX-License-Identifier: Apache-2.0
"""Run in isolated hython with Cycles. Render a COP-backed emissive UV chart."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import hou
import numpy as np
import OpenImageIO as oiio
from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade

from cycles_classic import cop_textures, hydra_ipr, hydra_output


def chart(path, reference):
    stage = Usd.Stage.CreateNew(str(path))
    camera = UsdGeom.Camera.Define(stage, "/Camera")
    camera.CreateProjectionAttr("orthographic")
    camera.CreateHorizontalApertureAttr(20)
    camera.CreateVerticalApertureAttr(20)
    camera.AddTranslateOp().Set(Gf.Vec3d(0, 0, 3))
    quad = UsdGeom.Mesh.Define(stage, "/Quad")
    quad.CreateSubdivisionSchemeAttr("none")
    quad.CreatePointsAttr([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)])
    quad.CreateFaceVertexCountsAttr([4])
    quad.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    types = Sdf.ValueTypeNames
    st = UsdGeom.PrimvarsAPI(quad).CreatePrimvar("st", types.TexCoord2fArray, "vertex")
    st.Set([(0, 0), (1, 0), (1, 1), (0, 1)])
    mat = UsdShade.Material.Define(stage, "/Chart")
    UsdShade.MaterialBindingAPI.Apply(quad.GetPrim()).Bind(mat)
    reader = UsdShade.Shader.Define(stage, "/Chart/UV")
    reader.CreateIdAttr("UsdPrimvarReader_float2")
    reader.CreateInput("varname", types.String).Set("st")
    texture = UsdShade.Shader.Define(stage, "/Chart/Image")
    texture.CreateIdAttr("UsdUVTexture")
    texture.CreateInput("file", types.Asset).Set(Sdf.AssetPath(reference))
    texture.CreateInput("sourceColorSpace", types.Token).Set("raw")
    texture.CreateInput("st", types.Float2).ConnectToSource(reader.CreateOutput("result", types.Float2))
    surface = UsdShade.Shader.Define(stage, "/Chart/Surface")
    surface.CreateIdAttr("UsdPreviewSurface")
    surface.CreateInput("diffuseColor", types.Color3f).Set(Gf.Vec3f(0))
    surface.CreateInput("emissiveColor", types.Color3f).ConnectToSource(
        texture.CreateOutput("rgb", types.Float3))
    mat.CreateSurfaceOutput().ConnectToSource(surface.CreateOutput("surface", types.Token))
    stage.GetRootLayer().Save()


def check(root):
    # EXR row zero is the top edge. Large uniform patches avoid filtering seams.
    expected = np.array([[[2, 0, 0], [0, 1, 0]], [[0, 0, 1], [1, .5, 0]]], dtype=np.float32)
    source = root / "chart.exr"
    assert oiio.ImageBuf(expected.repeat(16, 0).repeat(16, 1)).write(str(source))
    file = hou.node("/img").createNode("copnet").createNode("file")
    file.parm("filename").set(source.as_posix())
    file.parm("addaovs").pressButton()
    reference = "op:" + file.path()
    chart(root / "source.usda", reference)
    sub = hou.node("/stage").createNode("sublayer")
    sub.parm("filepath1").set((root / "source.usda").as_posix())
    preview, camera, *_ = hydra_ipr.solaris_stage(sub, "/Camera")
    asset = "/Chart/Image.inputs:file"
    baked = Path(preview.GetAttributeAtPath(asset).Get().path)
    assert baked.is_file() and baked.is_relative_to(root / "cop")
    assert sub.stage().GetAttributeAtPath(asset).Get().path == reference
    sub.destroy()
    file.parent().destroy()

    image = root / "result.exr"
    scene = root / "preview.usda"
    hydra_output._settings(preview, camera, image, dict(
        width=64, height=64, samples=4, device="CPU", adaptive=False,
        denoise=False, passes=["color"]))
    assert preview.GetRootLayer().Export(str(scene))
    subprocess.run([str(Path(hou.getenv("HFS")) / "bin/husk"), "-R", "Cycles",
                    "--threads", "2", "--headlight", "none", str(scene)],
                   check=True, timeout=60)
    buf = oiio.ImageBuf(str(image))
    assert buf.read(), buf.geterror()
    pixels = buf.get_pixels(oiio.FLOAT)
    assert tuple(buf.spec().channelnames[:3]) == ("R", "G", "B")
    assert pixels.shape[:2] == (64, 64) and np.isfinite(pixels).all()
    actual = pixels[16::32, 16::32, :3]
    print("Rendered RGB corners", actual.tolist(), flush=True)
    np.testing.assert_allclose(actual, expected, atol=.002, rtol=0)
    for y, x in np.ndindex(2, 2):
        patch = pixels[12+32*y:20+32*y, 12+32*x:20+32*x, :3]
        np.testing.assert_allclose(patch, np.broadcast_to(expected[y, x], patch.shape),
                                   atol=.002, rtol=0)


with TemporaryDirectory(prefix="cycles-cop-uv-") as tmp, cop_textures.job_directory(tmp):
    check(Path(tmp).resolve())
print("PASS rendered COP UV orientation")
