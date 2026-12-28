# SPDX-License-Identifier: Apache-2.0
"""Redshift Houdini VOPs to the portable material graph."""
import re

from ..graph import Graph, Link, Node
from ..translate import pick, translate


_STANDARD = {
    "base": "base_color_weight", "base_color": "base_color",
    "diffuse_roughness": "diffuse_roughness", "metalness": "metalness",
    "specular": "refl_weight", "specular_color": "refl_color",
    "specular_roughness": "refl_roughness", "specular_IOR": "refl_ior",
    "specular_anisotropy": "refl_aniso", "specular_rotation": "refl_aniso_rotation",
    "transmission": "refr_weight", "transmission_color": "refr_color",
    "transmission_extra_roughness": "refr_roughness",
    "transmission_depth": "ss_depth", "transmission_scatter": "ss_scatter_color",
    "transmission_scatter_anisotropy": "ss_phase",
    "subsurface": "ms_amount", "subsurface_color": "ms_color",
    "subsurface_radius": "ms_radius", "subsurface_scale": "ms_radius_scale",
    "subsurface_anisotropy": "ms_phase",
    "sheen": "sheen_weight", "sheen_color": "sheen_color", "sheen_roughness": "sheen_roughness",
    "coat": "coat_weight", "coat_color": "coat_color", "coat_roughness": "coat_roughness",
    "coat_IOR": "coat_ior", "coat_anisotropy": "coat_aniso",
    "coat_rotation": "coat_aniso_rotation", "coat_normal": "coat_bump_input",
    "thin_film_thickness": "thinfilm_thickness", "thin_film_IOR": "thinfilm_ior",
    "emission": "emission_weight", "emission_color": "emission_color",
    "opacity": "opacity_color", "thin_walled": "refr_thin_walled", "normal": "bump_input",
}
_OPEN = """
base_weight base_color base_diffuse_roughness base_metalness specular_weight specular_color
specular_ior specular_roughness specular_roughness_anisotropy geometry_tangent
transmission_weight transmission_color transmission_depth transmission_scatter
transmission_scatter_anisotropy transmission_dispersion_scale transmission_dispersion_abbe_number
subsurface_weight subsurface_color subsurface_radius subsurface_radius_scale
subsurface_scatter_anisotropy fuzz_weight fuzz_color fuzz_roughness coat_weight coat_color
coat_darkening coat_ior coat_roughness coat_roughness_anisotropy geometry_coat_tangent
geometry_coat_normal thin_film_weight thin_film_thickness thin_film_ior emission_luminance
emission_color geometry_opacity geometry_normal geometry_thin_walled
""".split()
_BINARY = {"Mul": "multiply", "Add": "add", "Sub": "subtract", "Div": "divide", "Pow": "power"}
_SURFACES = {"StandardMaterial", "OpenPBRMaterial", "Material"}


def _short(op):
    return re.sub(r"::\d+(?:\.\d+)*$", "", op).split(":")[-1]


def matches(op: str) -> bool:
    return bool(re.fullmatch(r"(?i)(?:redshift|rs):{1,2}\w+(?:::\d+(?:\.\d+)*)?", op)
                or op in ("StandardMaterial", "OpenPBRMaterial")
                or op.startswith(("RSMath", "RSColor", "RSScalar")))


def _on(value):
    return value not in (False, None, "", "0", "false", "off")


def _surface(key, op, inputs, out):
    legacy = op == "Material"
    pbr = op == "OpenPBRMaterial"
    table = {k: k for k in _OPEN} if pbr else dict(_STANDARD)
    if legacy:
        table.update(base="diffuse_weight", base_color="diffuse_color",
                     subsurface_color="ms_color0", subsurface_radius="ms_radius0",
                     metalness="refl_metalness")
        out.note("approximated", key, "Legacy Fresnel and first scattering layer mapped to Standard Surface")
    values = {}
    for target, source in table.items():
        value = pick(inputs, source, target)
        if value is None:
            continue
        if target.endswith(("normal", "tangent")) and not isinstance(value, Link):
            if value in (0, (0, 0, 0)):
                continue
        if source in ("refl_roughness", "coat_roughness", "sheen_roughness", "refr_roughness"):
            if _on(pick(inputs, source.replace("roughness", "isGlossiness"))):
                value = (out.add(key + "__" + source, "invert", {"in": value}, "float")
                         if isinstance(value, Link) else 1.0 - value)
        if target.endswith("thin_walled") and not isinstance(value, Link):
            value = _on(value)
        values[target] = value

    if not pbr:
        values.setdefault("base", 1.0)
        values.setdefault("base_color", (0.5,) * 3)
        values.setdefault("specular_roughness", 0.0 if legacy else 0.2)
        values.setdefault("coat_roughness", 0.0)
        if values.get("transmission_extra_roughness"):
            out.note("approximated", key, "Refraction roughness used as extra transmission roughness")
        for name in ("refr_abbe", "transl_weight", "ms_weight1", "ms_weight2", "ss_amount"):
            if pick(inputs, name):
                out.note("unsupported", key, f"{name} omitted")
        if pick(inputs, "overall_color", default=(1,) * 3) != (1,) * 3:
            out.note("unsupported", key, "Overall color tint omitted")
    if legacy:
        mode = str(pick(inputs, "refl_fresnel_mode", default="3"))
        if mode not in ("0", "1", "2", "3"):
            out.note("unsupported", key, f"Unknown legacy Fresnel mode {mode}, using IOR")
        if mode != "2":
            values.pop("metalness", None)
        if mode == "1":
            values.update(metalness=1.0, base_color=pick(inputs, "refl_reflectivity", default=(0.04,) * 3),
                          specular_color=pick(inputs, "refl_edge_tint", default=(0,) * 3))
            out.note("approximated", key, "Edge tint treated as metal, replacing diffuse")
        elif mode == "0":
            ior = pick(inputs, "refl_ior3", default=(1.5,) * 3)
            values["specular_IOR"] = sum(ior) / 3 if isinstance(ior, tuple) else 1.5
            out.note("approximated", key, "Advanced Fresnel uses mean constant IOR or 1.5, dropping extinction")
        if isinstance(values.get("subsurface_radius"), (int, float)):
            values["subsurface_radius"] = (values["subsurface_radius"],) * 3
        if not _on(pick(inputs, "refr_use_base_IOR", default=True)):
            out.note("unsupported", key, "Separate refraction IOR omitted")
    for name, value in inputs.items():
        if isinstance(value, Link) and value not in values.values() and not (
                name in table.values() and name.endswith("_roughness")):
            out.note("unsupported", key, f"Unmapped surface connection {name}")
    return Node("open_pbr_surface" if pbr else "standard_surface", values, "surface")


def _remap(key, inputs, out, value, kind, field=False):
    prefix = "range_" if field else "_"
    zero, one = (0., 1.) if kind == "float" else ((0.,) * 3, (1.,) * 3)
    lo, hi, start, end = [pick(inputs, side + prefix + bound, default=d)
                          for side in ("old", "new") for bound, d in (("min", zero), ("max", one))]

    def binary(label, op, a, b):
        return out.add(key + "__" + label, op, {"in1": a, "in2": b}, kind)

    if lo == hi or (isinstance(lo, tuple) and isinstance(hi, tuple) and any(a == b for a, b in zip(lo, hi))):
        out.note("unsupported", key, "Zero-width input range, remap skipped")
        return value
    if lo != zero or hi != one:
        value = binary("unit", "divide", binary("offset", "subtract", value, lo),
                       binary("width", "subtract", hi, lo))
    if not field and _on(pick(inputs, "clamp", default=True)):
        value = out.add(key + "__clamp", "clamp", {"in": value, "low": zero, "high": one}, kind)
    if start != zero or end != one:
        value = binary("result", "add", start, binary("scaled", "multiply", value,
                       binary("span", "subtract", end, start)))
    return value


def _image(key, node, inputs, out, normal=False):
    file = pick(inputs, "tex0", "file", "filename", default="")
    cs = pick(inputs, "tex0_colorSpace", "colorspace", default="")
    meta = dict(node.meta, colorspace="raw" if normal else cs)
    for axis in "UV":
        wrap = "periodic" if _on(pick(inputs, "wrap" + axis, default=True)) else "clamp"
        meta["wrap_" + axis.lower()] = "mirror" if _on(pick(inputs, "mirror" + axis)) else wrap
    for name, default in (("rotate", 0), ("tex0_gamma", 1), ("alpha_is_luminance", 0),
                          ("alpha_multiplier", 1), ("alpha_offset", 0), ("tspace_id", "uv"),
                          ("tex0_anim_enable", 0), ("tone_map_enable", 0), ("tex0_layername", "")):
        if pick(inputs, name, default=default) != default:
            out.note("unsupported", key, f"Texture option {name} omitted")
    image = {"file": file}
    uv = pick(inputs, "uv_context", "texcoord")
    if isinstance(uv, Link):
        image["texcoord"] = uv
    for name, default, op in (("repeats" if normal else "scale", 1, "multiply"), ("offset", 0, "add")):
        amount = pick(inputs, name, default=(default,) * 3)
        if amount != (default,) * 3:
            if "texcoord" not in image:
                image["texcoord"] = out.add(key + "__uv", "texcoord", {"index": 0}, "vector")
            image["texcoord"] = out.add(key + "__" + name, op,
                                        {"in1": image["texcoord"], "in2": amount}, "vector")
    link = out.add(key + "__image" if normal else key, "image", image, "color", meta)
    for name, default, op in (("color_multiplier", (1,) * 3, "multiply"), ("color_offset", (0,) * 3, "add")):
        amount = pick(inputs, name, default=default)
        if amount != default:
            link = out.add(key + "__" + name, op, {"in1": link, "in2": amount})
    return link


def _map(key, node, inputs, out):
    op = _short(node.op)
    if ":" in node.op and not matches(node.op):
        return None
    # Color math has no alpha socket. Avoid silently reading RGB as opacity.
    for name, source in node.inputs.items():
        if isinstance(source, Link) and source.output.lower() in ("outa", "alpha", "outalpha"):
            link = inputs.get(name)
            if isinstance(link, Link) and link.output != "alpha":
                out.note("unsupported", key, f"Alpha unavailable on {source.node}, using opaque")
                inputs[name] = 1.
    if op in _SURFACES:
        return _surface(key, op, inputs, out)
    if op == "TextureSampler":
        return _image(key, node, inputs, out)
    value = pick(inputs, "input", "in", default=0.)
    if op == "Displacement":
        if str(pick(inputs, "map_encoding", default="2")) != "2":
            out.note("unsupported", key, "Vector displacement requires baking")
            return None
        height = _remap(key, inputs, out, pick(inputs, "texMap", default=0.), "float", True)
        return Node("displacement", {"displacement": height, "scale": pick(inputs, "scale", default=1.)},
                    "displacement")
    if op in ("NormalMap", "BumpMap"):
        mode = "1" if op == "NormalMap" else str(pick(inputs, "inputType", default="0"))
        if mode not in ("0", "1"):
            out.note("unsupported", key, "Object-space normal requires baking")
            return None
        scale = pick(inputs, "scale", default=1.)
        if mode == "0":
            out.note("approximated", key, "Check height bump strength in the destination renderer")
            height = _remap(key, inputs, out, value, "float", True)
            return Node("bump", {"height": height, "scale": scale}, "vector")
        if op == "NormalMap":
            value = _image(key, node, inputs, out, True)
        if any(pick(inputs, k, default=d) != d for k, d in (
                ("oldrange_min", 0), ("oldrange_max", 1), ("newrange_min", 0), ("newrange_max", 1))):
            out.note("unsupported", key, "Normal map range overrides omitted")
        if _on(pick(inputs, "unbiasedNormalMap")):
            out.note("unsupported", key, "Signed normal encoding omitted")
        if _on(pick(inputs, "flipY")):
            value = out.add(key + "__flip", "multiply", {"in1": value, "in2": (1., -1., 1.)})
            value = out.add(key + "__bias", "add", {"in1": value, "in2": (0., 1., 0.)})
        return Node("normalmap", {"in": value, "scale": scale}, "vector")
    if op == "RSColorSplitter":
        # translate.resolve performs channel extraction on this shared input.
        return value if isinstance(value, Link) else Node("constant", {"value": value})
    if op == "RSColorMaker":
        if pick(inputs, "alpha", default=1) != 1:
            out.note("unsupported", key, "Color maker alpha omitted")
        return Node("combine3", {f"in{i}": pick(inputs, name, default=0.)
                                 for i, name in enumerate(("red", "green", "blue"), 1)})
    if op in ("RSColorConstant", "RSScalarConstant", "RSVectorConstant"):
        kind = {"RSColorConstant": "color", "RSScalarConstant": "float", "RSVectorConstant": "vector"}[op]
        return Node("constant", {"value": pick(inputs, "color", "val", "value", "vector",
                                               default=0. if kind == "float" else (0.,) * 3)}, kind)
    if not op.startswith(("RSMath", "RSColor")):
        return None
    kind = "vector" if op.endswith("Vector") else "color" if "Color" in op else "float"
    fn = op.removeprefix("RSMath").removeprefix("RSColor").removesuffix("Vector").removesuffix("Color")
    a = pick(inputs, "input1", "base", "in1", default=0.)
    b = pick(inputs, "input2", "exponent", "in2", default=1.)
    if fn in _BINARY:
        return Node(_BINARY[fn], {"in1": a, "in2": b}, kind)
    if fn == "Mix":
        return Node("mix", {"bg": a, "fg": b, "mix": pick(inputs, "mixAmount", "mix", default=.5)}, kind)
    if fn == "Inv":
        return Node("invert", {"in": value}, kind)
    if fn == "Saturate":
        return Node("clamp", {"in": value, "low": 0., "high": 1.}, kind)
    if fn == "Range":
        mapped = _remap(key, inputs, out, value, kind)
        return mapped if isinstance(mapped, Link) else Node("constant", {"value": mapped}, kind)
    if fn == "Abs":
        value = out.add(key + "__square", "multiply", {"in1": value, "in2": value}, kind)
        fn = "Sqrt"
    if fn == "Sqrt":
        return Node("power", {"in1": value, "in2": .5}, kind)
    if fn == "Neg":
        return Node("multiply", {"in1": value, "in2": -1.}, kind)
    if fn == "Rcp":
        return Node("divide", {"in1": 1., "in2": value}, kind)
    return None


def convert(raw: Graph) -> Graph:
    return translate(raw, _map)


def sample() -> Graph:
    graph = Graph("Redshift painted metal")
    tex = graph.add("albedo", "redshift::TextureSampler", {"tex0": "$HIP/paint.<UDIM>.png",
                                                           "tex0_colorSpace": "srgb_texture"})
    graph.add("split", "redshift::RSColorSplitter", {"input": tex})
    rough = graph.add("roughness", "redshift::RSMathMul", {"input1": Link("split", "outG"),
                                                         "input2": .6}, "float")
    graph.outputs["surface"] = graph.add("paint", "redshift::StandardMaterial",
                                         {"base_color": tex, "metalness": .7,
                                          "refl_roughness": rough, "refl_isGlossiness": True}, "surface")
    return graph
