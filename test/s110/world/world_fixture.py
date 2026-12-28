# SPDX-License-Identifier: Apache-2.0
"""Manual hython fixture with hCycles loaded. Does not render or save the HIP."""
import math
from unittest.mock import patch

import hou
from pxr import Usd, UsdLux, UsdShade

from cycles_classic import usd_world


def snapshot(node, frame=12):
    stage = Usd.Stage.CreateInMemory()
    warnings = []
    ok = usd_world.author(stage, node.path(), frame, warnings)
    assert ok and not warnings, warnings
    dome = UsdLux.DomeLight.Get(stage, "/ClassicWorld/Dome")
    path = dome.GetPrim().GetAttribute("inputs:cycles:light:world_material").Get()
    material = UsdShade.Material.Get(stage, path)
    assert dome.GetIntensityAttr().Get() == 1 and material
    return stage, material


def shader(material, identifier):
    return next(p for p in material.GetPrim().GetChildren()
                if p.GetAttribute("info:id").Get() == identifier)


def main():
    world = hou.node("/stage").createNode("cyclesworld")
    try:
        world.parmTuple("r").set((0, 35, 0))
        net = world.hm().builder(world)
        for preset in ("hdri", "gradient", "hdri_camera", "sky", "color"):
            world.parm("preset").set(preset)
            world.hm().apply_preset(world)
            stage, material = snapshot(world)
            assert material.GetOutput("cycles:surface").HasConnectedSource()
            assert stage.GetPrimAtPath("/ClassicWorld/Dome").GetAttribute(
                "xformOp:rotateXYZ").Get()[1] == 35
            if preset == "sky":
                sky = shader(material, "cycles_sky_texture")
                angle = world.parm("sun_elevation").evalAtFrame(12)
                assert math.isclose(sky.GetAttribute("inputs:sun_elevation").Get(),
                                    math.radians(angle), abs_tol=1e-6)
            if preset == "gradient":
                coords = shader(material, "cycles_texture_coordinate")
                assert not coords.GetAttribute("inputs:ob_tfm")
                matrix = hou.hmath.buildTranslate((1, 2, 3)).asTuple()
                net.node("texture_coordinate").parmTuple("ob_tfm").set(matrix)
                stage, material = snapshot(net)
                coords = shader(material, "cycles_texture_coordinate")
                assert tuple(coords.GetAttribute("inputs:ob_tfm").Get()[3]) == (1., 2., 3., 1.)
                ramp = shader(material, "cycles_rgb_ramp")
                for field in ("ramp", "ramp_alpha"):
                    assert len(ramp.GetAttribute("inputs:" + field).Get()) == 256
            if preset == "hdri":
                env = net.node("environment_texture")
                with patch("cycles_classic.cop_textures.resolve", return_value="D:/cop.exr") as bake:
                    env.parm("filename").set("op:/img/world/OUT", follow_parm_reference=False)
                    stage, material = snapshot(net, 3.5)
                    bake.assert_called_once_with("op:/img/world/OUT", 3.5)
                    texture = shader(material, "cycles_environment_texture")
                    assert texture.GetAttribute("inputs:filename").Get().path == "D:/cop.exr"

        fog = net.createNode("cycles_scatter_volume")
        fog.parm("density").set(0.02)
        net.node("output").setInput(1, fog)
        stage, material = snapshot(net)
        for terminal in ("surface", "volume"):
            assert material.GetOutput("cycles:" + terminal).HasConnectedSource()
        stage, material = snapshot(fog)
        assert material.GetOutput("cycles:volume").HasConnectedSource()
        assert not material.GetOutput("cycles:surface")

        for path in ("", "relative", world.path() + "/missing", net.createNode("cycles_diffuse_bsdf").path()):
            stage = Usd.Stage.CreateInMemory()
            warnings = []
            ok = usd_world.author(stage, path, 1, warnings)
            assert not ok and bool(warnings) == bool(path)
            assert not stage.GetPrimAtPath("/ClassicWorld")
    finally:
        world.destroy()


if __name__ == "__main__":
    main()
