# SPDX-License-Identifier: Apache-2.0
"""Classic final renders using a private USD snapshot and Houdini's husk."""
from functools import partial
import os
from pathlib import Path
import tempfile

from . import worker

PASSES = {"color": "color4f", "depth": "float", "normal": "float3", "position": "float3",
          "mist": "float", "emission": "color3f", "environment": "color3f",
          "shadow_catcher": "color3f", "albedo": "color3f"}
for lobe in ("diffuse", "glossy", "transmission"):
    for component in ("color", "direct", "indirect"):
        PASSES[f"{lobe}_{component}"] = "color3f"


def _settings(stage, camera, image, options):
    from pxr import Gf, Sdf, Tf, UsdRender
    from cycles_beauty import ensure_float_beauty

    settings = UsdRender.Settings.Define(stage, "/Render/Settings")
    stage.SetMetadata("renderSettingsPrimPath", str(settings.GetPath()))
    settings.CreateCameraRel().SetTargets([camera])
    settings.CreateResolutionAttr(Gf.Vec2i(options["width"], options["height"]))
    types = Sdf.ValueTypeNames
    blur = bool(options.get("motion_blur") and options.get("shutter", .5) > 0)
    for key, dtype, value in (
            ("device", types.Token, options["device"]),
            ("samples", types.Int, options["samples"]),
            ("integrator:motion_blur", types.Bool, blur),
            ("integrator:use_denoise", types.Bool, bool(options["denoise"])),
            ("integrator:use_adaptive_sampling", types.Bool, bool(options["adaptive"]))):
        settings.GetPrim().CreateAttribute("cycles:" + key, dtype).Set(value)
    if blur:
        # The delegate takes an exponent, the Classic ROP takes a sample count.
        steps = max(1, (int(options.get("motion_steps", 3)) - 2).bit_length())
        settings.GetPrim().CreateAttribute("cycles:motion_steps", types.Int).Set(steps)
    product = UsdRender.Product.Define(stage, "/Render/Image")
    product.CreateProductNameAttr(image.as_posix())
    settings.CreateProductsRel().SetTargets([product.GetPath()])
    variables = []
    used = set()

    def add_var(name, source, data_type, source_type="raw"):
        # Keep the raw source intact even if husk would collapse two names
        # to the same layer. Follow the Render Settings LOP suffix convention.
        prim_name = Tf.MakeValidIdentifier(name)
        while prim_name in used:
            prim_name += "_2"
            name += "_2"
        used.add(prim_name)
        var = UsdRender.Var.Define(stage, "/Render/Vars/" + prim_name)
        var.CreateDataTypeAttr(data_type)
        var.CreateSourceNameAttr(source)
        var.CreateSourceTypeAttr(source_type)
        for key, value in (("format", data_type), ("name", name)):
            var.GetPrim().CreateAttribute("driver:parameters:aov:husk:" + key,
                                          types.String).Set(value)
        variables.append(var.GetPath())
        return var.GetPrim()

    for name in options["passes"]:
        if name == "albedo":
            add_var(name, "CDA", PASSES[name], "lpe")
        elif name == "color":
            ensure_float_beauty(add_var(name, name, PASSES[name]))
        else:
            add_var(name, name, PASSES[name])

    if any(key.startswith("aov_cryptomatte_") and value for key, value in options.items()):
        from cycles_rendervars import CRYPTOMATTE

        for toggle, layer, levels_key in CRYPTOMATTE:
            if options.get(toggle):
                levels = int(options.get(levels_key, 8 if layer.endswith("Refract") else 6))
                if not 2 <= levels <= 16:
                    raise ValueError("Cryptomatte levels must be between 2 and 16")
                for rank in range((levels + 1) // 2):
                    name = f"{layer}{rank:02d}"
                    add_var(name, name, "float4")

    if options.get("lightgroups_auto"):
        from cycles_lightmix import LightGroups
        from cycles_rendervars import light_group_rows, write_light_groups

        scene = LightGroups(stage)
        names, messages = write_light_groups(scene, light_group_rows(scene, True))
        for message in dict.fromkeys(messages):
            print("Cycles Classic warning:", message, flush=True)
        for name in dict.fromkeys(filter(None, names)):
            prim = add_var("Combined_" + name, "lightgroup:" + name, "color3f")
            if options["denoise"] and options.get("lightgroups_denoise"):
                prim.CreateAttribute("driver:parameters:aov:cycles:denoise", types.Bool).Set(True)
    if options.get("custom_aovs"):
        from .custom_aovs import add_passes
        add_passes(options["custom_aovs"], add_var)
    product.CreateOrderedVarsRel().SetTargets(variables)


def prepare(root, camera, image, frame, **options):
    """Export on the main thread. Return a callable owning no Houdini or USD objects."""
    import hou
    from .cop_textures import job_directory
    from .usd_scene import classic_stage

    if image.suffix.lower() != ".exr":
        raise ValueError("Classic Hydra requires an EXR output path.")
    names = [name.strip().lower() for name in options["passes"].split(",") if name.strip()]
    unknown = sorted(set(names) - PASSES.keys())
    if unknown:
        raise ValueError("Unsupported passes " + ", ".join(unknown) +
                         ". Supported passes include " + ", ".join(sorted(PASSES)))
    options["passes"] = list(dict.fromkeys(["color", *names]))
    warnings = []
    extra = {key: options[key] for key in ("world", "motion_blur", "shutter", "motion_steps")
             if key in options}
    with job_directory(image.parent):
        stage, path, _, _ = classic_stage(hou, camera, frame, warnings, root=root,
                                          width=options["width"], height=options["height"], **extra)
    for warning in dict.fromkeys(warnings):
        print("Cycles Classic warning:", warning, flush=True)
    usd = image.parent / "scene.usdc"
    _settings(stage, path, image, options)
    if not stage.GetRootLayer().Export(str(usd)):
        raise RuntimeError("Could not save the Classic render snapshot")
    husk = Path(hou.getenv("HFS")) / "bin" / ("husk.exe" if os.name == "nt" else "husk")
    cmd = [str(husk), "-R", "Cycles", "-f", str(frame), "-n", "1"]
    if options["threads"]:
        cmd.extend(["--threads", str(options["threads"])])
    cmd.append(str(usd))
    return partial(_run, cmd, image)


def _run(cmd, image, cancel):
    worker._check_cancel(cancel)
    with (image.parent / "husk.log").open("w+b") as log:
        code = worker._run(cmd, log, log, cancel, husk=True)
        worker._check_cancel(cancel)
        reason = worker._failure_reason(code, image)
        if reason:
            raise RuntimeError(
                f"Classic Hydra failed for {image}: {reason}\n{worker._tail(log)}".rstrip()
            )


def render(root, camera, output, frame, **options):
    target = Path(output).absolute()
    cancel = options.pop("cancel", None)
    worker._check_cancel(cancel)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".cycles-") as temp:
        image = Path(temp) / ("image" + target.suffix)
        run = prepare(root, camera, image, frame, **options)
        run(cancel)
        worker._check_cancel(cancel)
        os.replace(image, target)
    return str(target)
