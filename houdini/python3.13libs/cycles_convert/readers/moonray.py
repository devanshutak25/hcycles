# SPDX-License-Identifier: Apache-2.0
"""MoonRay RDL2 shader IDs and DW_MOONRAY Houdini VOPs."""
import re

from ..graph import Graph, Link, Node
from ..translate import pick, translate

_WHITE = (1., 1., 1.)
_SURFACES = {
    "BaseMaterial", "DwaBaseMaterial", "DwaSolidDielectricMaterial", "DwaMetalMaterial",
    "DwaRefractiveMaterial", "DwaEmissiveMaterial", "DwaSkinMaterial", "DwaFabricMaterial",
    "DwaVelvetMaterial", "DwaToonMaterial", "HairDiffuseMaterial", "HairMaterial",
}
_OPS = _SURFACES | {
    "DwaLayerMaterial", "DwaMixMaterial", "DwaSwitchMaterial", "SwitchMaterial",
    "ImageMap", "ImageNormalMap", "RgbToNormalMap", "NormalDisplacement",
    "ConstantColorMap", "ConstantScalarMap", "FloatToRgbMap", "RgbToFloatMap",
    "OpMap", "BlendMap", "ClampMap", "LayerMap",
}
_NAMES = {name.lower(): name for name in _OPS}


def _name(op):
    match = re.fullmatch(
        r"(?:Vop::)?(?:(?:dw_moonray|moonray|rdl2):{1,2})?([a-z0-9]+)(?:_v\d+|::\d+(?:\.\d+)*)?",
        op, re.I)
    return _NAMES.get(match[1].lower()) if match else None


def matches(op: str) -> bool:
    return _name(op) is not None


def _surface(op, get, add, warn):
    if op == "BaseMaterial":
        def weight(name, default):
            return get(name + "_factor", default) if get(name, True) else 0.

        p = dict(base=weight("diffuse", 1.), base_color=get("diffuse_color", _WHITE),
                 specular=weight("specular", .1), specular_color=get("specular_color", _WHITE),
                 specular_roughness=get("specular_roughness", .3),
                 specular_IOR=get("index_of_refraction", 1.),
                 transmission=weight("transmission", 0.), transmission_color=get("transmission_color", _WHITE),
                 emission=weight("emission", 0.), emission_color=get("emission_color", _WHITE),
                 opacity=weight("opacity", 1.) if get("opacity", True) else 1.)
        warn("Legacy BaseMaterial Fresnel and directional diffuse/translucency lobes differ")
    else:
        emissive = op == "DwaEmissiveMaterial"
        metal = op == "DwaMetalMaterial"
        glass = op == "DwaRefractiveMaterial"
        velvet = op == "DwaVelvetMaterial"
        hair = op.startswith("Hair")
        diffuse = get("show_diffuse", not (glass or emissive))
        albedo = get("hair_color" if hair else "albedo", _WHITE)
        metallic = get("metallic", float(metal))
        tint = get("metallic_color", _WHITE)
        if metallic == 1:
            albedo = tint
        elif metallic != 0 and tint != albedo:
            albedo = add("mix", dict(fg=tint, bg=albedo, mix=metallic))
            warn("Diffuse and conductor colors share Standard Surface base color")
        p = dict(base=float(bool(diffuse or metallic)), base_color=albedo, metalness=metallic,
                 diffuse_roughness=get("diffuse_roughness", 0.),
                 specular=get("specular", 1.) if get("show_specular", not (emissive or velvet)) else 0.,
                 specular_roughness=get("roughness", get("warp_roughness", .5)),
                 specular_IOR=get("refractive_index", 1.5),
                 transmission=get("transmission", float(glass)) if get("show_transmission", True) else 0.,
                 transmission_color=get("transmission_color", _WHITE),
                 opacity=get("presence", 1.), thin_walled=get("thin_geometry", False))
        if get("show_emission", emissive):
            p.update(emission=1., emission_color=get("emission", _WHITE))
        if get("show_clearcoat", False) or get("show_moisture", False):
            layer = "moisture" if get("show_moisture", False) else "clearcoat"
            p.update(coat=get("moisture_mask" if layer == "moisture" else layer, 1.),
                     coat_roughness=get(layer + "_roughness", .25 if layer == "moisture" else .1),
                     coat_IOR=get(layer + "_refractive_index", 1.5))
            if get("use_independent_" + layer + "_normal", False):
                normal = get("independent_" + layer + "_normal")
                if isinstance(normal, Link):
                    p["coat_normal"] = normal
        if get("show_fuzz", velvet):
            p.update(sheen=get("fuzz", 1.), sheen_color=get("fuzz_albedo", _WHITE),
                     sheen_roughness=get("fuzz_roughness", .25))
            warn("Fuzz represented by sheen")
        radius = get("scattering_radius", 0.)
        if radius and diffuse:
            p.update(subsurface=1., subsurface_color=albedo,
                     subsurface_radius=get("scattering_color", _WHITE), subsurface_scale=radius)
            warn("Subsurface profile and radius units can differ")
        if hair or op in ("DwaToonMaterial", "DwaFabricMaterial", "DwaVelvetMaterial"):
            warn(f"{op} specialty lobes reduced to Standard Surface")
        if get("show_glitter", False) or get("iridescence", 0.) or get("metallic_edge_color", _WHITE) != _WHITE:
            warn("Glitter, iridescence and separate conductor edge tint omitted")
        if (get("use_dispersion", False) or get("use_independent_transmission_roughness", False)
                or get("use_independent_transmission_refractive_index", False)
                or get("diffuse_transmission_color", (0., 0., 0.)) != (0., 0., 0.)):
            warn("Independent and diffuse transmission settings omitted")
    p["specular_anisotropy"] = get("anisotropy", 0.)
    normal = get("input_normal")
    if isinstance(normal, Link) and get("input_normal_dial", 1.) != 0:
        p["normal"] = normal
        if get("input_normal_dial", 1.) != 1:
            warn("Input normal dial treated as full strength")
    if isinstance(p["opacity"], (int, float)):
        p["opacity"] = (float(p["opacity"]),) * 3
    return Node("standard_surface", p, "surface")


def _image(normal, get, add, warn):
    file = get("tangent_space_normal_texture" if normal else "texture", "")
    p = {"file": file}
    if not file:
        warn("Missing texture filename")
    if get("use_default_color_when_missing", False):
        p["default"] = get("default_color", (0., 1., 0.))
    uv = get("input_texture_coordinates")
    mode = str(get("texture_coordinates", 0)).lower()
    if mode in ("input texture coordinates", "1" if normal else "2") or isinstance(uv, Link):
        p["texcoord"] = uv if uv is not None else (0., 0., 0.)
    elif mode not in ("0", "texture"):
        warn("Hair coordinates replaced with default UVs")
    if (get("rotation_angle", 0.) or get("offset", (0., 0., 0.)) != (0., 0., 0.)
            or get("scale", _WHITE) not in (_WHITE, (1., 1., 0.)) or get("mip_bias", 0.)):
        warn("Image transform or mip bias omitted")
    if any(get(k + "_enabled", False) for k in ("saturation", "contrast", "gamma", "gain_offset", "TMI_control")):
        warn("Image color corrections omitted")
    wrap = "periodic" if get("wrap_around", True) else "clamp"
    gamma = str(get("gamma", 2)).lower()
    space = "raw" if normal or gamma in ("off", "0") else ""
    if not normal and gamma in ("on", "1"):
        space = "srgb_texture"
        warn("MoonRay gamma 2.2 approximated with sRGB decoding")
    meta = dict(colorspace=space, wrap_u=wrap, wrap_v=wrap)
    if normal:
        source = add("image", p, meta=meta)
        if str(get("normal_encoding", 0)) in ("1", "[-1,1]"):
            source = add("multiply", dict(in1=add("add", dict(in1=source, in2=_WHITE)), in2=.5))
        return Node("normalmap", {"in": source, "scale": 1.}, "vector")
    if get("alpha_only", False):
        return Link(add("image", p, meta=meta).node, "alpha")
    return Node("image", p, "color", meta)


def _reduce_rgb(value, mode, add, warn):
    channels = [add("extract", {"in": value, "index": i}, "float") for i in range(3)]
    if mode in ("7", "luminance"):
        warn("Using Rec.709 luminance weights")
        channels = [add("multiply", dict(in1=c, in2=w), "float")
                    for c, w in zip(channels, (.2126, .7152, .0722))]
    total = dict(in1=add("add", dict(in1=channels[0], in2=channels[1]), "float"), in2=channels[2])
    if mode in ("5", "average"):
        return Node("divide", dict(in1=add("add", total, "float"), in2=3.), "float")
    return Node("add", total, "float")


def convert(raw: Graph) -> Graph:
    def mapper(key, node, inputs, out):
        op = _name(node.op)
        if not op:
            return None

        used_links = set()

        def get(name, default=None):
            value = pick(inputs, name, "inputs:" + name, default=default)
            if isinstance(value, Link):
                used_links.add(value)
            return value

        def warn(message):
            out.note("approximated", key, message)

        def add(operation, values, kind="color", meta=None):
            name = key + "__" + operation
            while name in raw.nodes or name in out.nodes:
                name += "_"
            return out.add(name, operation, values, kind, meta)

        if op in _SURFACES:
            surface = _surface(op, get, add, warn)
            for socket, value in inputs.items():
                if isinstance(value, Link) and value not in used_links:
                    out.note("unsupported", key, f"Unused or disabled {op} binding: {socket}")
            return surface
        if op in ("ImageMap", "ImageNormalMap"):
            result = _image(op == "ImageNormalMap", get, add, warn)
            if isinstance(result, Link):
                image = out.nodes[result.node]
                image.meta = {**node.meta, **image.meta}
            return result
        if op in ("DwaSwitchMaterial", "SwitchMaterial"):
            selected = get("material" + str(get("choice", 0)))
            return selected if isinstance(selected, Link) else None
        if op in ("DwaLayerMaterial", "DwaMixMaterial"):
            if op == "DwaMixMaterial":
                if any(get(f"material{i}") for i in range(2, 64)):
                    return None
                fg, bg, mask = get("material1"), get("material0"), get("mix", 0.)
                if str(get("mix_interpolation", 0)) not in ("0", "linear"):
                    warn("Nonlinear mix interpolation reduced to linear")
            else:
                fg, bg, mask = get("material_A"), get("material_B"), get("mask", 1.)
            if not isinstance(fg, Link) or not isinstance(bg, Link):
                return None
            warn("Dwa parameter layering represented by a shader mix")
            return Node("mix_shader", dict(fg=fg, bg=bg, mix=mask), "surface")
        if op == "ConstantColorMap":
            return Node("constant", {"value": get("color_value", _WHITE)})
        if op == "ConstantScalarMap":
            return Node("constant", {"value": get("scalar_value", 1.)}, "float")
        if op == "FloatToRgbMap":
            return Node("combine3", {f"in{i}": get(c, 1.) for i, c in enumerate("RGB", 1)})
        value = get("input", _WHITE)
        if op == "RgbToNormalMap":
            if isinstance(value, tuple):
                return Node("constant", {"value": value}, "vector")
            return Node("combine3", {f"in{i+1}": add("extract", {"in": value, "index": i}, "float")
                                     for i in range(3)}, "vector")
        if op == "RgbToFloatMap":
            mode = str(get("mode", 5)).lower()
            if mode in ("0", "1", "2", "r", "g", "b"):
                index = int(mode) if mode.isdigit() else "rgb".index(mode)
                return Node("extract", {"in": value, "index": index}, "float")
            if mode not in ("5", "average", "6", "sum", "7", "luminance"):
                return None
            return _reduce_rgb(value, mode, add, warn)
        if op == "ClampMap":
            if not get("clamp", True):
                return value if isinstance(value, Link) else Node("constant", {"value": value})
            return Node("clamp", {"in": value, "low": get("clamp_min", 0.), "high": get("clamp_max", 1.)})
        if op == "BlendMap":
            if (str(get("blend_type", 0)) not in ("linear", "0") or get("threshold_min", 0.)
                    or get("threshold_max", 1.) != 1):
                warn("Blend thresholds and cubic interpolation omitted")
            return Node("mix", dict(fg=get("color_B", _WHITE), bg=get("color_A", _WHITE),
                                    mix=get("blend_amount", .5)))
        if op == "LayerMap" and str(get("mode", 1)) in ("1", "over"):
            return Node("mix", dict(fg=get("input_A", _WHITE), bg=get("input_B", _WHITE), mix=get("mask", 1.)))
        if op == "OpMap":
            mode = str(get("operation", 0)).lower()
            mode = {"0": "add", "1": "subtract", "2": "multiply", "3": "divide",
                    "6": "power", "9": "invert op1"}.get(mode, mode)
            if mode not in ("add", "subtract", "multiply", "divide", "power", "invert op1"):
                return None

            def operand(name):
                factor = get(name + "_factor", 1.)
                color = get(name, _WHITE)
                return color if factor == 1 else add("multiply", dict(in1=color, in2=factor))

            if mode == "invert op1":
                result = Node("invert", {"in": operand("op1")})
            else:
                result = Node(mode, dict(in1=operand("op1"), in2=operand("op2")))
            if get("clamp", False):
                return Node("clamp", {"in": add(result.op, result.inputs), "low": 0., "high": 1.})
            return result
        if op == "NormalDisplacement":
            height = get("height", 1.)
            if isinstance(height, Link):
                if out.nodes[height.node].kind == "color" and height.output != "alpha":
                    average = _reduce_rgb(height, "average", add, warn)
                    height = add(average.op, average.inputs, "float")
                if get("zero_value", 0.):
                    height = add("subtract", dict(in1=height, in2=get("zero_value")), "float")
            return Node("displacement", dict(displacement=height, scale=get("height_multiplier", 1.)), "displacement")
        return None

    return translate(raw, mapper)


def sample() -> Graph:
    graph = Graph("MoonRayWood")
    image = graph.add("wood", "ImageMap", {"texture": "wood.tx"})
    tint = graph.add("tint", "OpMap", {"operation": "multiply", "op1": image, "op2": (.5, .5, .5)})
    normal = graph.add("grain", "ImageNormalMap", {"tangent_space_normal_texture": "grain.tx"}, "vector")
    graph.outputs["surface"] = graph.add("finish", "DW_MOONRAY::DwaBaseMaterial::1",
                                         {"albedo": tint, "roughness": .25, "input_normal": normal}, "surface")
    return graph
