# SPDX-License-Identifier: Apache-2.0
"""Best-effort V-Ray graph reader. Houdini plugin aliases are unverified."""

import re

from ..graph import Graph, Link, Node
from ..translate import pick, translate


_SURFACES = {"vraymtl", "brdfvraymtl"}
_TEXTURES = {"texbitmap", "bitmapbuffer", "texmix", "texinvert",
             "texacolor", "texfloat", "uvwgenchannel", "vraybitmap"}
_BLACK = (0., 0., 0.)


def _op(name):
    name = re.sub(r"::\d+(?:\.\d+)*$", "", name.lower())
    name = re.sub(r"^(?:vop/)?(?:vray(?:forhoudini)?(?:::|:|_|\.))?", "", name)
    if name.startswith("vraynode") and name[8:] in _SURFACES | _TEXTURES:
        return name[8:]
    if name.startswith("vray") and name[4:] in _SURFACES | _TEXTURES:
        name = name[4:]
    return name


def matches(op: str) -> bool:
    return _op(op) in _SURFACES | _TEXTURES


def _rgb(value):
    return (value,) * 3 if isinstance(value, (int, float)) else value


def _map(key, node, inputs, out):
    op = _op(node.op)
    if op not in _SURFACES | _TEXTURES:
        return None

    # A wired socket takes precedence over a differently named parameter.
    wired = {k: k for k, v in inputs.items() if isinstance(v, Link)}
    params = {k: k for k in inputs}
    used = set()

    def get(*names, default=None):
        name = pick(wired, *names) or pick(params, *names)
        if name is None:
            return default
        used.add(name)
        return inputs[name]

    def finish(result):
        omitted = sorted(inputs.keys() - used)
        if omitted:
            out.note("unsupported", key, "Unused V-Ray inputs include " + ", ".join(omitted))
        return result

    if op == "uvwgenchannel":
        channel = get("uvw_channel", "channel", default=1)
        if not isinstance(channel, (int, float)):
            out.note("unsupported", key, "Expected a numeric UV channel")
            return None
        return finish(Node("texcoord", {"index": max(0, int(channel) - 1)}, "vector"))
    if op in {"texbitmap", "bitmapbuffer", "vraybitmap"}:
        bitmap = get("bitmap", "bitmap_buffer")
        meta = {}
        data = {}
        if isinstance(bitmap, Link) and out.nodes[bitmap.node].op == "image":
            source = out.nodes[bitmap.node]
            data.update(source.inputs)
            if "colorspace" in source.meta:
                meta["colorspace"] = source.meta["colorspace"]
        path = get("file", "filename", "file_path", "texture", default=data.get("file", bitmap))
        if not isinstance(path, str) or not path:
            out.note("unsupported", key, "V-Ray bitmap has no usable file path")
            return None
        data["file"] = path
        uv = get("uvwgen", "uvw", "texcoord", "uv")
        if uv is not None:
            data["texcoord"] = uv
        space = get("color_space", "colorspace", "input_color_space")
        if isinstance(space, str) and space:
            meta["colorspace"] = space
        elif space is not None and not isinstance(space, str):
            out.note("unsupported", key, "Bitmap color space needs manual review")
        return finish(Node("image", data, "color", meta))
    if op in {"texacolor", "texfloat"}:
        scalar = op == "texfloat"
        value = get("texture", "value", "color", default=0. if scalar else _BLACK)
        if isinstance(value, Link):
            return finish(value)
        return finish(Node("constant", {"value": value}, "float" if scalar else "color"))
    if op == "texmix":
        return finish(Node("mix", {
            "bg": get("color_a", "color1", "texture1", default=_BLACK),
            "fg": get("color_b", "color2", "texture2", default=(1., 1., 1.)),
            "mix": get("mix_map", "mix_amount", "amount", "mix", default=0.5),
        }))
    if op == "texinvert":
        return finish(Node("invert", {"in": get("texture", "input", "in", default=_BLACK)},
                           "float" if node.kind == "float" else "color"))

    out.note("approximated", key, "V-Ray to Standard Surface is unverified with the live plugin. "
             "Fresnel, lobe weights and shared reflection/refraction roughness may differ.")
    rough_mode = get("option_use_roughness", "use_roughness", default=False)
    open_pbr = get("option_shading_model", default=0)
    if isinstance(rough_mode, Link) or isinstance(open_pbr, Link):
        out.note("unsupported", key, "Dynamic roughness mode cannot be evaluated")
    use_roughness = str(rough_mode).lower() in {"1", "true", "on", "1.0"} or open_pbr in (1, "1", "OpenPBR")

    def roughness(gloss, suffix):
        if use_roughness:
            return gloss
        if isinstance(gloss, Link):
            return out.add(key + suffix, "invert", {"in": gloss}, "float")
        if not isinstance(gloss, (int, float)):
            out.note("unsupported", key, "Expected numeric glossiness, assuming full gloss")
            return 0.
        return 1. - gloss

    rough = get("reflect_roughness", "reflection_roughness", "specular_roughness")
    if rough is None:
        gloss = get("reflect_glossiness", "reflection_glossiness", "refl_glossiness",
                    "glossiness", default=0. if use_roughness else 1.)
        rough = roughness(gloss, "__reflect_roughness")
    ior = get("refract_ior", "refraction_ior", "ior", default=1.6)
    if not get("fresnel_ior_lock", "lock_fresnel_ior", default=False):
        ior = get("fresnel_ior", "reflection_ior", default=ior)
    data = {
        "base": 1.,
        "base_color": _rgb(get("diffuse", "diffuse_color", "base_color", default=(.5, .5, .5))),
        "diffuse_roughness": get("roughness", "diffuse_roughness", default=0.),
        "metalness": get("metalness", "metallic", default=0.),
        "specular_roughness": rough,
        "specular_IOR": ior,
        "opacity": _rgb(get("opacity", "opacity_color", default=1.)),
    }
    for target, names in (
        ("specular", ("reflect", "reflection", "reflect_color", "reflection_color")),
        ("transmission", ("refract", "refraction", "refract_color", "refraction_color")),
        ("emission", ("self_illumination", "self_illum", "emission_color", "emission")),
    ):
        color = _rgb(get(*names, default=_BLACK))
        data[target] = get(target + "_weight", default=float(color != _BLACK))
        if color != _BLACK:
            data[target + "_color"] = color
    for target, names in (
        ("coat", ("coat_amount", "coat_weight", "coat")),
        ("coat_color", ("coat_color",)),
        ("coat_IOR", ("coat_ior",)),
        ("normal", ("normal", "normal_input")),
        ("thin_walled", ("thin_walled",)),
    ):
        value = get(*names)
        if value is not None:
            data[target] = value
    coat_gloss = get("coat_glossiness")
    if coat_gloss is not None:
        data["coat_roughness"] = roughness(coat_gloss, "__coat_roughness")
    return finish(Node("standard_surface", data, "surface"))


def convert(raw: Graph) -> Graph:
    return translate(raw, _map)


def sample() -> Graph:
    raw = Graph("V-Ray painted metal")
    uv = raw.add("uv", "UVWGenChannel", {"uvw_channel": 1}, "vector")
    bitmap = raw.add("buffer", "BitmapBuffer", {"file": "paint.exr", "color_space": "linear"})
    paint = raw.add("paint", "VRayNodeTexBitmap", {"bitmap": bitmap, "uvwgen": uv})
    raw.outputs["surface"] = raw.add("material", "VRay::BRDFVRayMtl", {
        "diffuse": paint, "reflect": (1., 1., 1.), "reflect_glossiness": Link("paint", "alpha"),
        "metalness": .7, "fresnel_ior": 1.55,
    }, "surface")
    return raw
