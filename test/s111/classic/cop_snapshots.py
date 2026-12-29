# SPDX-License-Identifier: Apache-2.0
"""Disposable hython. Check real COP snapshots across XML, USD and a Solaris sublayer."""
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import Element

import hou
import numpy as np
import OpenImageIO as oiio
from pxr import Sdf, Usd, UsdGeom, UsdLux, UsdShade

from cycles_classic import cop_textures, hydra_ipr, lights, usd_scene


def check(path, rgba):
    image = oiio.ImageBuf(path)
    assert image.read(), image.geterror()
    assert tuple(image.spec().channelnames) == ("R", "G", "B", "A")
    actual = image.getpixel(0, 0)
    print("pixel", actual, "file", path, flush=True)
    np.testing.assert_allclose(actual, rgba, atol=.001, rtol=0)


cop = hou.node("/img").createNode("copnet").createNode("constant")
cop.parm("signature").set("f4")
dome = hou.node("/obj").createNode("envlight")
dome.parm("env_map").set("op:" + cop.path())
if dome.parm("skymap_enable"):
    dome.parm("skymap_enable").set(0)
with TemporaryDirectory(prefix="cop10-") as tmp, cop_textures.job_directory(tmp):
    colors = [(2., .25, .125, .5), (.125, 1.5, .25, .75)]
    files = []
    for i, rgba in enumerate(colors):
        cop.parmTuple("f4").set(rgba)
        stage = Usd.Stage.CreateInMemory()
        UsdGeom.Camera.Define(stage, "/cam")
        notes = []
        usd_scene._light(stage, dome, "envlight", 1, notes)
        assert not notes, notes
        path = "/Lights" + dome.path()
        texture = stage.GetPrimAtPath(path).GetAttribute("inputs:texture:file").Get().path
        assert Path(texture).is_relative_to(Path(tmp) / "cop")
        check(texture, rgba)
        graph = Element("shader")
        # A repeat cook must reuse pixels even when a fresh EXR would have
        # a new timestamp. Prohibit a second encode for the same image.
        with patch.object(oiio, "ImageOutput") as writer:
            lights._environment(graph, dome, 1, "1 1 1", 0)
            writer.create.assert_not_called()
        assert graph.find("environment_texture").get("filename") == texture
        usd = (Path(tmp) / f"scene{i}.usda").as_posix()
        assert stage.GetRootLayer().Export(usd)
        sub = hou.node("/stage").createNode("sublayer")
        sub.parm("filepath1").set(usd)
        snapshot, *_ = hydra_ipr.solaris_stage(sub, "/cam")
        assert snapshot.GetPrimAtPath(path).GetAttribute("inputs:texture:file").Get().path == texture
        sub.destroy()
        files.append(texture)
    assert files[0] != files[1]
    check(files[0], colors[0])
    cop.destroy()
    notes = []
    usd_scene._light(Usd.Stage.CreateInMemory(), dome, "envlight", 1, notes)
    print("fallback", notes)
    assert notes and "frame 1" in notes[0]


def check_orientation(tmp):
    pixels = np.array([[[2, .25, .5, 1], [0, .5, 0, 1]],
                       [[0, 0, 1, 1], [0, 0, 0, .5]]], dtype=np.float32)
    source = (Path(tmp) / "corners.exr").as_posix()
    assert oiio.ImageBuf(pixels).write(source)
    file = hou.node("/img").createNode("copnet").createNode("file")
    try:
        file.parm("filename").set(source)
        file.parm("addaovs").pressButton()
        baked = cop_textures.resolve("op:" + file.path(), 1)
        actual = oiio.ImageBuf(baked).get_pixels(oiio.FLOAT)
        np.testing.assert_array_equal(actual, pixels)
    finally:
        file.parent().destroy()


def animated_preview(tmp):
    legacy = hou.node("/img").createNode("img").createNode("color")
    legacy.parm("overridesize").set(1)
    legacy.parmTuple("size").set((8, 8))
    legacy.parm("colorr").setExpression("$F / 8")
    reference = "op:" + legacy.path()
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.Camera.Define(stage, "/cam")
    dome = UsdLux.DomeLight.Define(stage, "/dome").CreateTextureFileAttr()
    dome.Set(Sdf.AssetPath(reference))
    shader = UsdShade.Shader.Define(stage, "/map")
    filename = shader.CreateInput("filename", Sdf.ValueTypeNames.String).GetAttr()
    filename.Set(reference)
    image = shader.CreateInput("file", Sdf.ValueTypeNames.Asset).GetAttr()
    image.Set(Sdf.AssetPath(reference), 1)
    image.Set(Sdf.AssetPath("unchanged.exr"), 3)
    other = stage.DefinePrim("/volume", "OpenVDBAsset")
    other.CreateAttribute("filePath", Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath("op:/obj/fog"))
    usd = (Path(tmp) / "animated.usda").as_posix()
    assert stage.GetRootLayer().Export(usd)
    sub = hou.node("/stage").createNode("sublayer")
    sub.parm("filepath1").set(usd)
    original = hou.frame()
    files = []
    try:
        for frame in (1, 2, 1):
            hou.setFrame(frame)
            with patch.object(cop_textures, "resolve", wraps=cop_textures.resolve) as cook:
                snapshot, *_ = hydra_ipr.solaris_stage(sub, "/cam")
                cook.assert_called_once_with(reference, frame)
            baked = snapshot.GetAttributeAtPath(dome.GetPath()).Get().path
            assert snapshot.GetAttributeAtPath(filename.GetPath()).Get() == baked
            assert snapshot.GetAttributeAtPath(image.GetPath()).Get(frame).path == baked
            assert snapshot.GetAttributeAtPath(image.GetPath()).Get(3).path.endswith("unchanged.exr")
            assert snapshot.GetAttributeAtPath("/volume.filePath").Get().path == "op:/obj/fog"
            assert sub.stage().GetAttributeAtPath(dome.GetPath()).Get().path == reference
            check(baked, (frame / 8, 1, 1, 1))
            files.append(baked)
        assert files[0] != files[1]
        check(files[0], (.125, 1, 1, 1))
    finally:
        sub.destroy()
        legacy.parent().destroy()
        hou.setFrame(original)


with TemporaryDirectory(prefix="cop-preview-") as tmp, cop_textures.job_directory(tmp):
    check_orientation(tmp)
    animated_preview(tmp)
print("PASS COP snapshots")
