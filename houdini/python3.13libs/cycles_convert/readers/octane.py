# SPDX-License-Identifier: Apache-2.0
"""Read Octane for Houdini VOP graphs without loading Octane."""
import re

from ..graph import Graph, Link, Node
from ..translate import pick, translate


def _op(name):
    match = re.fullmatch(r"(?:octane::)?NT_([A-Z0-9_]+)(?:::\d+(?:\.\d+)*)?", name, re.I)
    return match[1].upper() if match else ""


def matches(op: str) -> bool:
    return bool(_op(op)) and (op.lower().startswith("octane::") or
                              _op(op).startswith(("MAT_", "TEX_", "PROJ_")))


def _image(key, node, op, p, out):
    alpha = op == "TEX_ALPHAIMAGE"
    kind = "color" if op == "TEX_IMAGE" else "float"
    path = pick(p, "A_FILENAME", "filename", "file", default="")
    if not isinstance(path, str) or not path:
        out.note("unsupported", key, "Missing Octane image file")
        return None
    args = {"file": path}
    if "projection" in p:
        args["texcoord"] = p["projection"]
    space = p.get("colorSpace", "NAMED_COLOR_SPACE_SRGB")
    spaces = {"SRGB": "srgb_texture", "OTHER": "raw", "LINEAR_SRGB": "lin_rec709",
              "LINEAR_SRGB_WITH_LEGACY_GAMMA": "lin_rec709", "ACESCG": "ACEScg",
              "ACES2065_1": "ACES2065-1"}
    meta = dict(node.meta)
    if isinstance(space, Link):
        out.note("unsupported", key, "Connected image color space omitted")
    else:
        meta["colorspace"] = spaces.get(str(space).removeprefix("NAMED_COLOR_SPACE_"), str(space))
    for axis in "UV":
        mode = str(p.get("borderMode" + axis, 0))
        wrap = {"0": "periodic", "4": "mirror", "3": "clamp"}.get(mode)
        if not wrap:
            out.note("unsupported", key, f"Octane border mode {mode} on {axis}")
        else:
            meta["wrap_" + axis.lower()] = wrap
    if "transform" in p or p.get("gamma", 1) != 1 or p.get("A_IMAGE_CHOSEN_LAYER_NAME"):
        out.note("unsupported", key, "Image transform, custom gamma or layer selection omitted")
    image = out.add(key, "image", args, "color" if alpha else kind, meta)
    result = Link(key, "alpha") if alpha else image
    if p.get("invert"):
        if not p.get("linearSpaceInvert", 1):
            out.note("approximated", key, "Inverting after color conversion")
        result = out.add(key + "__invert", "invert", {"in": result}, kind)
    power = p.get("power", 1)
    if power != 1:
        result = out.add(key + "__power", "multiply", {"in1": result, "in2": power}, kind)
    return result


def _scalar(value, out):
    return isinstance(value, (int, float)) or (
        isinstance(value, Link) and (value.output == "alpha" or out.nodes[value.node].kind == "float"))


def _surface(key, op, p, out):
    diffuse = op == "MAT_DIFFUSE"
    glass = op == "MAT_SPECULAR"
    opacity = p.get("opacity", 1.0)
    args = {"base": 0.0 if glass else 1.0, "specular": 0.0 if diffuse else 1.0,
            "opacity": (opacity,) * 3 if isinstance(opacity, (int, float)) else opacity}
    if not glass:
        args["base_color"] = pick(p, "albedo", "diffuse", "base_color", default=(0.7,) * 3)
    if diffuse:
        args["diffuse_roughness"] = p.get("roughness", 0.0)
    else:
        args["specular_roughness"] = p.get("roughness", 0.0 if glass else 0.0632)
        args["specular_IOR"] = p.get("ior", 1.5)
        spec = pick(p, "reflection", "specular", default=1.0)
        args["specular" if _scalar(spec, out) else "specular_color"] = spec
        for src, dst in (("anisotropyTexture", "specular_anisotropy"), ("rotation", "specular_rotation"),
                         ("coatingRoughness", "coat_roughness"), ("coatingIor", "coat_IOR"),
                         ("sheenRoughness", "sheen_roughness")):
            if src in p:
                args[dst] = p[src]
    if op == "MAT_UNIVERSAL":
        args["metalness"] = pick(p, "metallic", "metalness", default=0.0)
        if str(p.get("metallicMode", 0)) != "0" or p.get("edgeTint", (1, 1, 1)) != (1, 1, 1):
            out.note("unsupported", key, "Complex metallic IOR and edge tint omitted")
    if glass or "transmission" in p:
        mode = str(p.get("transmissionType", 0))
        args["thin_walled"] = p.get("thinWall", mode in ("2", "3"))
        if diffuse or mode in ("1", "3"):
            out.note("approximated", key, "Diffuse transmission mapped to thin-walled refraction")
            args["thin_walled"] = True
    for src, dst in (("transmission", "transmission"), ("coating", "coat"), ("sheen", "sheen")):
        value = p.get(src, 1.0 if glass and src == "transmission" else 0.0)
        if _scalar(value, out):
            args[dst] = value
        elif isinstance(value, tuple) and value[0] == value[1] == value[2]:
            args[dst] = value[0]
        else:
            args[dst] = 1.0
            args[dst + "_color"] = value
            out.note("approximated", key, f"Using {src} as tint at full weight")
    if "normal" in p:
        args["normal"] = out.add(key + "__normal", "normalmap", {"in": p["normal"]}, "vector")
    if "bump" in p:
        bump = {"height": p["bump"], "scale": p.get("bumpHeight", 0.001)}
        if "normal" in args:
            bump["normal"] = args["normal"]
        args["normal"] = out.add(key + "__bump", "bump", bump, "vector")
    for name in ("medium", "layer", "emission", "roundEdges", "coatingNormal", "coatingBump",
                 "sheenNormal", "sheenBump", "filmwidth", "dispersion_coefficient_B", "matte"):
        if p.get(name):
            out.note("unsupported", key, f"Octane {name} omitted")
    out.note("approximated", key, "Standard Surface approximates Octane BRDF and lobe weighting")
    return Node("standard_surface", args, "surface")


def _map(key, node, p, out):
    op = _op(node.op)
    if op in ("MAT_DIFFUSE", "MAT_UNIVERSAL", "MAT_GLOSSY", "MAT_SPECULAR"):
        return _surface(key, op, p, out)
    if op in ("TEX_IMAGE", "TEX_FLOATIMAGE", "TEX_ALPHAIMAGE"):
        return _image(key, node, op, p, out)
    if op in ("TEX_FLOAT", "TEX_RGB"):
        scalar = op == "TEX_FLOAT"
        return Node("constant", {"value": pick(p, "A_VALUE", "value",
                    default=0.7 if scalar else (0.7,) * 3)}, "float" if scalar else "color")
    if op == "PROJ_UVW":
        index = p.get("uvSet", 1)
        if isinstance(index, int):
            return Node("texcoord", {"index": max(0, index - 1)}, "vector")
    if op in ("MAT_MIX", "TEX_MIX"):
        material = op == "MAT_MIX"
        prefix = "material" if material else "texture"
        if prefix + "1" in p and prefix + "2" in p:
            return Node("mix_shader" if material else "mix",
                        {"bg": p[prefix + "1"], "fg": p[prefix + "2"], "mix": p.get("amount", 0.5)},
                        "surface" if material else "color")
    if op == "TEX_INVERT" and "texture" in p:
        return Node("invert", {"in": p["texture"]}, "float" if _scalar(p["texture"], out) else "color")
    if op == "TEX_CLAMP" and "input" in p:
        return Node("clamp", {"in": p["input"], "low": p.get("min", 0), "high": p.get("max", 1)},
                    "float" if _scalar(p["input"], out) else "color")
    binary = {"TEX_ADD": "add", "TEX_MULTIPLY": "multiply", "TEX_SUBTRACT": "subtract"}.get(op)
    kind = "color"
    if op == "TEX_MATH_BINARY":
        binary = {"0": "add", "3": "divide", "10": "multiply", "11": "power",
                  "12": "subtract"}.get(str(p.get("operationType", 0)))
        kind = {"64": "color", "2": "float"}.get(str(p.get("A_TEXTURE_VALUE_TYPE", 64)))
    if binary and kind:
        a = pick(p, "texture1", "texture1_" + kind)
        b = pick(p, "texture2", "texture2_" + kind, default=1.0 if op == "TEX_MULTIPLY" else None)
        if a is not None and b is not None:
            if op != "TEX_MATH_BINARY" and _scalar(a, out) and _scalar(b, out):
                kind = "float"
            return Node(binary, {"in1": a, "in2": b}, kind)
    if op == "DISPLACEMENT" and "texture" in p:
        height = p["texture"]
        if p.get("black_level"):
            height = out.add(key + "__offset", "subtract", {"in1": height, "in2": p["black_level"]}, "float")
        out.note("approximated", key, "Scalar displacement omits Octane filtering, direction and tessellation")
        return Node("displacement", {"displacement": height, "scale": p.get("amount", 0.001)}, "displacement")
    return None


def convert(raw: Graph) -> Graph:
    surface = raw.outputs.get("surface")
    if surface and surface.node in raw.nodes and "displacement" not in raw.outputs:
        disp = raw.nodes[surface.node].inputs.get("displacement")
        if isinstance(disp, Link):
            raw = Graph(raw.name, raw.nodes, dict(raw.outputs, displacement=disp), raw.notes, raw.meta)
    out = translate(raw, _map)
    for key in out.nodes:
        if key in raw.nodes and _op(raw.nodes[key].op).startswith("MAT_"):
            disp = raw.nodes[key].inputs.get("displacement")
            if isinstance(disp, Link) and disp != raw.outputs.get("displacement"):
                out.note("unsupported", key, "Separate material displacement omitted")
    return out


def sample() -> Graph:
    raw = Graph("OctaneUniversal")
    uv = raw.add("uv", "octane::NT_PROJ_UVW", {"uvSet": 1}, "vector")
    image = raw.add("image", "octane::NT_TEX_IMAGE", {"A_FILENAME": "albedo.png", "projection": uv})
    tint = raw.add("tint", "octane::NT_TEX_MULTIPLY", {"texture1": image, "texture2": 0.8})
    raw.outputs["surface"] = raw.add("material", "octane::NT_MAT_UNIVERSAL",
                                     {"albedo": tint, "metallic": 0.25, "roughness": 0.4}, "surface")
    return raw
