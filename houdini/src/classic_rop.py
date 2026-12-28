# SPDX-License-Identifier: Apache-2.0
"""Build the Cycles Classic Driver asset with hython."""
import argparse
import sys
from pathlib import Path

NODE_TYPE = "cycles_classic"


def build(filename):
    import hou

    # Build against the adjacent source even if an older package is installed.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python3.13libs"))
    try:
        from cycles_rendervars import CRYPTOMATTE
    finally:
        sys.path.pop(0)

    filename = Path(filename).resolve()
    filename.parent.mkdir(parents=True, exist_ok=True)
    subnet = hou.node("/out").createNode("subnet")
    driver = subnet.createNode("shell", "render_frame")
    # The Shell ROP supplies Houdini's frame scheduler. Leave command empty.
    driver.parm("lpreframe").set("python")
    driver.parm("preframe").set(
        "from cycles_classic.rop import render_frame\nrender_frame(hou.pwd().parent())"
    )
    group = hou.ParmTemplateGroup()
    for name in ("trange", "f"):
        group.append(driver.parmTuple(name).parmTemplate())
        for parm in driver.parmTuple(name):
            parm.deleteAllKeyframes()
            parm.setExpression(f'ch("../{parm.name()}")', hou.exprLanguage.Hscript)

    def string(folder, name, label, default, **kwargs):
        folder.addParmTemplate(hou.StringParmTemplate(
            name, label, 1, default_value=(default,), **kwargs))

    def integer(folder, name, label, default, maximum, help_text, minimum=1):
        folder.addParmTemplate(hou.IntParmTemplate(
            name, label, 1, default_value=(default,), min=minimum, min_is_strict=True,
            max=maximum, help=help_text))

    scene = hou.FolderParmTemplate("classic_scene", "Scene and Output",
                                   folder_type=hou.folderType.Simple)
    string(scene, "backend", "Render Backend", "standalone",
           menu_items=("standalone", "hydra"), menu_labels=("Standalone", "Hydra (Experimental)"),
           menu_type=hou.menuType.Normal,
           help="Standalone renders the Classic XML scene. Hydra translates OBJ geometry to USD "
                "for the Cycles render delegate without creating a LOP network.")
    string(scene, "root", "Scene Root", "/obj", string_type=hou.stringParmType.NodeReference,
           help="Choose the OBJ network or geometry object to export for each frame.")
    string(scene, "camera", "Camera", "/obj/cam1", string_type=hou.stringParmType.NodeReference,
           help="Choose an OBJ camera. The output size below overrides the camera resolution.")
    string(scene, "output", "Output Image", "$HIP/render/$OS.$F4.exr",
           string_type=hou.stringParmType.FileReference, file_type=hou.fileType.Image,
           tags={"filechooser_mode": "write"},
           help="Include $F4 to keep frames separate. Hydra requires EXR.")
    integer(scene, "width", "Width (px)", 1920, 8192, "Output width in pixels.")
    integer(scene, "height", "Height (px)", 1080, 8192, "Output height in pixels.")
    queue = hou.ButtonParmTemplate("queue_render", "Background Render...",
        script_callback="from cycles_classic import background; background.show(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Queue Classic frames. Each frame is captured when its turn starts.")
    scene.addParmTemplate(queue)
    group.append(scene)

    render = hou.FolderParmTemplate("classic_render", "Rendering",
                                    folder_type=hou.folderType.Simple)
    string(render, "device", "Device", "CPU", menu_items=("CPU", "CUDA", "OPTIX", "HIP", "ONEAPI"),
           menu_type=hou.menuType.StringReplace,
           help="Choose a device supported by the selected backend and installed drivers.")
    integer(render, "samples", "Samples per Pixel", 64, 1024,
            "Sample budget for the disk render. Higher values can reduce noise and take longer.")
    integer(render, "threads", "CPU Threads", 0, 128,
            "Use 0 for automatic thread selection or enter a specific thread count.", minimum=0)
    group.append(render)

    hydra = hou.FolderParmTemplate("classic_hydra", "Hydra Settings",
                                   folder_type=hou.folderType.Simple)
    hydra.setConditional(hou.parmCondType.HideWhen, '{ backend != "hydra" }')
    hydra.addParmTemplate(hou.ToggleParmTemplate(
        "denoise", "Denoise", default_value=False,
        help="Request denoising for the final Hydra image. Fine details may soften."))
    hydra.addParmTemplate(hou.ToggleParmTemplate(
        "adaptive", "Adaptive Sampling", default_value=False,
        help="Allow converged pixels to stop sampling before the sample budget is reached."))
    string(hydra, "passes", "Extra AOVs", "",
           help="For example, depth, normal, albedo, emission. Leave blank for beauty only.")
    crypto = hou.FolderParmTemplate("classic_crypto", "Cryptomatte",
                                    folder_type=hou.folderType.Collapsible)
    for refract in (False, True):
        for toggle, layer, levels in CRYPTOMATTE:
            if layer.endswith("Refract") != refract:
                continue
            label = layer.removeprefix("Crypto").removesuffix("Refract")
            crypto.addParmTemplate(hou.ToggleParmTemplate(
                toggle, ("Refracted " if refract else "") + label, default_value=False,
                help=f"Write {layer}00 and subsequent full-float ID layers to the EXR."
                     + (" Trace through transparent and refractive surfaces." if refract else "")))
        name = "aov_cryptomatte_refract_levels" if refract else "aov_cryptomatte_levels"
        crypto.addParmTemplate(hou.IntParmTemplate(
            name, "Refracted Levels" if refract else "Levels", 1,
            default_value=(8 if refract else 6,), min=2, max=16, min_is_strict=True,
            max_is_strict=True, help="Two IDs fit in each layer. Odd values round up."))
    hydra.addParmTemplate(crypto)
    hydra.addParmTemplate(hou.ToggleParmTemplate(
        "lightgroups_auto", "Light Group per Light", default_value=False,
        help="Write Combined_<name> layers for lights, Environment for domes and Rest for "
             "ungrouped geometry. Lights sharing a name contribute to the same layer."))
    group_denoise = hou.ToggleParmTemplate(
        "lightgroups_denoise", "Denoise Light Groups", default_value=False,
        help="Apply final image denoising to individual light group layers too.")
    group_denoise.setConditional(hou.parmCondType.DisableWhen,
                                "{ lightgroups_auto == 0 } { denoise == 0 }")
    hydra.addParmTemplate(group_denoise)
    string(hydra, "world", "World Shader", "", string_type=hou.stringParmType.NodeReference,
           help="Choose a Cycles world graph. Leave blank to use environment lights.")
    string(hydra, "custom_aovs", "Shader AOVs", "",
           help="Comma-separated AOV Output names, e.g. mask:float, tint:color.")
    hydra.addParmTemplate(hou.ToggleParmTemplate("motion_blur", "Motion Blur", default_value=False))
    for field in (
            hou.FloatParmTemplate("shutter", "Shutter (frames)", 1, default_value=(0.5,),
                                  min=0., min_is_strict=True, max=2.),
            hou.IntParmTemplate("motion_steps", "Motion Samples", 1, default_value=(3,),
                                min=2, max=9, min_is_strict=True, max_is_strict=True)):
        field.setConditional(hou.parmCondType.DisableWhen, "{ motion_blur == 0 }")
        hydra.addParmTemplate(field)
    group.append(hydra)

    advanced = hou.FolderParmTemplate("classic_advanced", "Advanced",
                                      folder_type=hou.folderType.Collapsible)
    advanced.setConditional(hou.parmCondType.HideWhen, '{ backend != "standalone" }')
    string(advanced, "executable", "Cycles Executable", "", string_type=hou.stringParmType.FileReference,
           help="Leave blank to use HCYCLES_STANDALONE. Choose a matching standalone Cycles "
                "executable to override the package setting for this render.")
    group.append(advanced)
    asset = subnet.createDigitalAsset(name=NODE_TYPE, hda_file_name=filename.as_posix(),
                                      description="Cycles Classic", min_num_inputs=0,
                                      max_num_inputs=1)
    definition = asset.type().definition()
    asset.allowEditingOfContents()
    asset.node("render_frame").setInput(0, asset.indirectInputs()[0])
    definition.updateFromNode(asset)
    definition.setParmTemplateGroup(group)
    asset.destroy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hda-install-dir", required=True, type=Path)
    parser.add_argument("--filename", default="cycles_classic.hda")
    args = parser.parse_args()
    build(args.hda_install_dir / args.filename)
