# SPDX-License-Identifier: Apache-2.0
"""Read Cycles VOPs, cycles_* USD shaders and Blender shader node identifiers."""
import re

from ..graph import Graph, Link, Node
from ..translate import pick, translate

_BLENDER = {
    "BsdfPrincipled": "principled_bsdf", "BsdfOpenPBR": "open_pbr_bsdf",
    "BsdfDiffuse": "diffuse_bsdf", "BsdfGlossy": "glossy_bsdf",
    "BsdfAnisotropic": "glossy_bsdf", "BsdfMetallic": "metallic_bsdf",
    "BsdfGlass": "glass_bsdf", "BsdfRefraction": "refraction_bsdf",
    "BsdfTransparent": "transparent_bsdf", "Emission": "emission",
    "MixShader": "mix_closure", "TexImage": "image_texture",
    "TexCoord": "texture_coordinate", "UVMap": "uv_map", "Math": "math",
    "VectorMath": "vector_math", "Clamp": "clamp", "MixRGB": "mix",
    "Mix": "mix_color", "RGB": "color", "Value": "value",
    "SeparateColor": "separate_color", "SeparateRGB": "separate_color",
    "CombineColor": "combine_color", "CombineRGB": "combine_color",
    "SeparateXYZ": "separate_xyz", "CombineXYZ": "combine_xyz",
    "NormalMap": "normal_map", "Bump": "bump", "Displacement": "displacement",
}
_OPS = set(_BLENDER.values()) | {"mix_float", "mix_vector", "uvmap"}
_OPEN = """
base_weight base_color base_diffuse_roughness base_metalness specular_weight specular_color
specular_roughness specular_ior specular_roughness_anisotropy transmission_weight
transmission_color transmission_depth transmission_scatter transmission_scatter_anisotropy
transmission_dispersion_scale transmission_dispersion_abbe_number subsurface_weight
subsurface_color subsurface_radius subsurface_radius_scale subsurface_scatter_anisotropy
fuzz_weight fuzz_color fuzz_roughness coat_weight coat_color coat_roughness coat_ior
coat_roughness_anisotropy coat_darkening thin_film_weight thin_film_thickness thin_film_ior
specular_haze specular_haze_spread specular_retroreflectivity emission_weight
emission_luminance emission_color geometry_opacity geometry_thin_walled geometry_normal
geometry_tangent geometry_coat_normal geometry_coat_tangent
""".split()


def _op(name):
    name = re.sub(r"::\d+(?:\.\d+)*$", "", name)
    if name.startswith("cycles::"):
        return name[8:]
    name = name.split("::")[-1]
    if name.startswith("ShaderNode"):
        return _BLENDER.get(name[10:])
    for prefix in ("cycles_", "cycles:", "blender:cycles:"):
        if name.startswith(prefix):
            return name[len(prefix):]
    return None


def matches(op: str) -> bool:
    return _op(op) in _OPS


def _surface(op, get, note, scale):
    if op == "open_pbr_bsdf":
        return Node("open_pbr_surface", {k: get(k) for k in _OPEN if get(k) is not None}, "surface")

    color = get("color", default=(.8,) * 3)
    params = {}
    if op == "principled_bsdf":
        base = get("base_color", default=color)
        alpha = get("alpha", default=1.)
        params.update(base=1., base_color=base, metalness=get("metallic", default=0.),
                      specular_roughness=get("roughness", default=.5),
                      specular_IOR=get("ior", default=1.5),
                      specular=scale(get("specular_ior_level", "specular", default=.5), 2., "specular"),
                      opacity=alpha if isinstance(alpha, Link) else (alpha,) * 3,
                      subsurface_scale=get("subsurface_scale", default=.005),
                      emission_color=get("emission_color", "emission", default=(0.,) * 3),
                      emission=get("emission_strength", default=1. if get("emission", "emission_color") is not None else 0.))
        aliases = {
            "diffuse_roughness": "diffuse_roughness", "specular_color": "specular_tint",
            "specular_anisotropy": "anisotropic", "specular_rotation": "anisotropic_rotation",
            "transmission": "transmission_weight transmission", "subsurface": "subsurface_weight subsurface",
            "subsurface_radius": "subsurface_radius", "subsurface_anisotropy": "subsurface_anisotropy",
            "coat": "coat_weight clearcoat", "coat_color": "coat_tint", "coat_IOR": "coat_ior",
            "coat_roughness": "coat_roughness clearcoat_roughness", "coat_normal": "coat_normal clearcoat_normal",
            "sheen": "sheen_weight sheen", "sheen_color": "sheen_tint", "sheen_roughness": "sheen_roughness",
            "thin_film_thickness": "thin_film_thickness", "thin_film_IOR": "thin_film_ior",
            "thin_walled": "thin_wall thin_walled", "tangent": "tangent",
        }
        for target, names in aliases.items():
            value = get(*names.split())
            if value is not None and not (target in ("coat_normal", "tangent") and value == (0.,) * 3):
                if target.endswith("_color") and isinstance(value, (int, float)):
                    note(f"Legacy scalar {names} tint omitted")
                    continue
                params[target] = value
        for lobe in ("transmission", "subsurface"):
            if params.get(lobe):
                params[lobe + "_color"] = base
        note("Principled uses Standard Surface lobes; specular level, transmission tint and SSS are approximate")
        for name in ("retroreflectivity", "transmission_dispersion_scale", "transmission_roughness"):
            if get(name):
                note(f"{name} omitted")
    elif op == "diffuse_bsdf":
        params.update(base=1., base_color=color, specular=0., diffuse_roughness=get("roughness", default=0.))
    elif op in ("glossy_bsdf", "metallic_bsdf"):
        params.update(base=1., base_color=color, metalness=1., specular_roughness=get("roughness", default=.2),
                      specular_anisotropy=get("anisotropy", default=0.), specular_rotation=get("rotation", default=0.))
        note("Metallic reflection approximates the source distribution and Fresnel response")
    elif op in ("glass_bsdf", "refraction_bsdf"):
        params.update(base=0., transmission=1., transmission_color=color, specular_IOR=get("ior", default=1.5),
                      specular_roughness=get("roughness", default=0.), specular=float(op == "glass_bsdf"))
        note("Standard Surface approximates the refractive closure")
    elif op == "transparent_bsdf":
        params.update(base=0., specular=0., opacity=(0.,) * 3)
        if get("color", default=(1.,) * 3) != (1.,) * 3:
            note("Transparent BSDF tint omitted")
    elif op == "emission":
        params.update(base=0., specular=0., emission_color=get("color", default=(1.,) * 3),
                      emission=get("strength", default=1.))
    else:
        return None
    if get("normal") not in (None, (0., 0., 0.)):
        params["normal"] = get("normal")
    return Node("standard_surface", params, "surface")


def convert(raw: Graph) -> Graph:
    def mapper(key, node, inputs, out):
        op = _op(node.op)
        if op not in _OPS:
            return None

        def get(*names, default=None):
            return pick(inputs, *names, default=default)

        def note(message):
            out.note("approximated", key, message)

        def extra(label, operation, values, kind="float"):
            name = key + "__" + label
            while name in raw.nodes or name in out.nodes:
                name += "_"
            return out.add(name, operation, values, kind)

        def scale(value, factor, label):
            if isinstance(value, Link) or isinstance(factor, Link):
                return extra(label, "multiply", {"in1": value, "in2": factor})
            return value * factor

        if op.endswith("_bsdf") or op == "emission":
            return _surface(op, get, note, scale)
        if op == "image_texture":
            file = get("filename", "file", "image", "filepath")
            if not isinstance(file, str) or not file:
                out.note("unsupported", key, "Image has no file path")
                return None
            if str(get("projection", default="flat")).lower() != "flat":
                note("Using flat UV projection")
            modes = {"repeat": "periodic", "extend": "clamp", "clip": "black"}
            u = str(get("extension", default="periodic")).lower()
            v = str(get("extension_t", default=u)).lower()
            meta = dict(colorspace=get("colorspace", "color_space", default=node.meta.get("colorspace", "")),
                        wrap_u=modes.get(u, u), wrap_v=modes.get(v, v))
            values = {"file": file}
            if get("vector", "uv") not in (None, (0., 0., 0.)):
                values["texcoord"] = get("vector", "uv")
            if get("missing") is not None:
                values["default"] = get("missing")
            return Node("image", values, "color", meta)
        if op in ("texture_coordinate", "uv_map", "uvmap"):
            if get("attribute", "uv_map") or get("from_dupli"):
                note("Using the active UV set")
            return Node("texcoord", {"index": 0}, "vector")
        if op in ("value", "color"):
            return Node("constant", {"value": get("value", "color", default=0. if op == "value" else (.5,) * 3)},
                        "float" if op == "value" else "color")
        if op in ("separate_color", "combine_color", "separate_xyz", "combine_xyz"):
            xyz = op.endswith("_xyz")
            mode = str(get("color_type", "mode", default="rgb")).lower()
            if not xyz and mode != "rgb":
                out.note("unsupported", key, f"Unsupported {op} mode {mode}")
                return None
            channels = ("x", "y", "z") if xyz else ("red", "green", "blue")
            kind = "vector" if xyz else "color"
            if op.startswith("combine"):
                return Node("combine3", {f"in{i+1}": get(c[0], c, default=0.)
                                         for i, c in enumerate(channels)}, kind)
            source = get(kind, "image")
            if source is None:
                out.note("unsupported", key, f"Missing {kind} input")
                return None
            outputs = {}

            def component(name):
                for index, channel in enumerate(channels):
                    if name in (channel[0], channel):
                        if index not in outputs:
                            outputs[index] = extra(channel, "extract", {"in": source, "index": index})
                        return outputs[index]
                out.note("unsupported", key, f"Unknown {op} output {name}")

            return component
        if op == "clamp":
            return Node("clamp", {"in": get("value", default=1.), "low": get("min", default=0.),
                                  "high": get("max", default=1.)}, "float")
        if op in ("math", "vector_math"):
            mode = str(get("math_type", "operation", default="add")).lower()
            vector = op == "vector_math"
            kind, socket, default = ("vector", "vector", (0.,) * 3) if vector else ("float", "value", .5)
            values = {"in1": get(socket + "1", socket, default=default),
                      "in2": get(socket + "2", socket + "_001", default=default)}
            if mode == "multiply_add":
                values = {"in1": extra("product", "multiply", values, kind),
                          "in2": get(socket + "3", socket + "_002", default=default)}
                mode = "add"
            if mode not in ("add", "subtract", "multiply", "divide", "power"):
                out.note("unsupported", key, f"Unsupported {op} operation {mode}")
                return None
            if get("use_clamp"):
                return Node("clamp", {"in": extra(mode, mode, values, kind), "low": 0., "high": 1.}, kind)
            return Node(mode, values, kind)
        if op.startswith("mix"):
            fac = get("fac", "factor", "Factor_Float", default=.5)
            if op == "mix_closure":
                a, b = get("closure1", "Shader"), get("closure2", "Shader_001")
                if not isinstance(a, Link) or not isinstance(b, Link):
                    out.note("unsupported", key, "Mix Shader requires two converted closures")
                    return None
                return Node("mix_shader", {"bg": a, "fg": b, "mix": fac}, "surface")
            mode = str(get("blend_type", "mix_type", default="mix")).lower()
            if mode != "mix":
                out.note("unsupported", key, f"Unsupported blend mode {mode}")
                return None
            kind = {"mix_float": "float", "mix_vector": "vector"}.get(op, "color")
            if node.op == "ShaderNodeMix":
                kind = str(get("data_type", default="FLOAT")).lower()
                if kind == "rgba":
                    kind = "color"
                if kind not in ("float", "color", "vector") or get("factor_mode") == "NON_UNIFORM":
                    return None
            if op != "mix" and get("use_clamp", "clamp_factor", default=True):
                fac = extra("factor", "clamp", {"in": fac, "low": 0., "high": 1.}) if isinstance(fac, Link) else min(1., max(0., fac))
            values = {"bg": get("a", "a_" + kind, "color1"), "fg": get("b", "b_" + kind, "color2"), "mix": fac}
            if None in values.values():
                return None
            if get("use_clamp" if op == "mix" else "use_clamp_result", "clamp_result"):
                return Node("clamp", {"in": extra("mix", "mix", values, kind), "low": 0., "high": 1.}, kind)
            return Node("mix", values, kind)
        if op == "normal_map":
            if (str(get("space", default="tangent")).lower() != "tangent" or
                    str(get("convention", default="opengl")).lower() != "opengl" or get("attribute", "uv_map")):
                note("Using OpenGL tangent space with the active UV set")
            return Node("normalmap", {"in": get("color", default=(.5, .5, 1.)), "scale": get("strength", default=1.)}, "vector")
        if op == "bump":
            distance = get("distance", default=.1)
            if get("invert"):
                distance = scale(distance, -1., "invert")
            note("Bump strength and distance combined into one scale")
            values = {"height": get("height", default=0.), "scale": scale(distance, get("strength", default=1.), "scale")}
            if get("normal") not in (None, (0., 0., 0.)):
                values["normal"] = get("normal")
            return Node("bump", values, "vector")
        if op == "displacement":
            height, mid = get("height", default=0.), get("midlevel", default=.5)
            if mid != 0.:
                height = extra("center", "subtract", {"in1": height, "in2": mid})
            if get("normal") or str(get("space", default="object")).lower() != "object":
                note("Using scalar displacement along the default normal")
            return Node("displacement", {"displacement": height, "scale": get("scale", default=1.)}, "displacement")

    result = translate(raw, mapper)
    for node in raw.nodes.values():
        for link in node.inputs.values():
            if (isinstance(link, Link) and link.node in result.nodes and
                    result.nodes[link.node].op == "texcoord" and link.output.lower() not in ("uv", "out")):
                result.note("approximated", link.node, f"Using active UV instead of {link.output}")
    return result


def sample() -> Graph:
    raw = Graph("BlenderPaint")
    uv = raw.add("uv", "cycles_texture_coordinate", kind="vector")
    raw.add("paint", "cycles_image_texture", {"filename": "paint.png", "colorspace": "sRGB",
                                              "vector": Link(uv.node, "UV")})
    rough = raw.add("rough", "cycles_math", {"math_type": "multiply", "value1": Link("paint", "alpha"),
                                              "value2": .65}, "float")
    raw.outputs["surface"] = raw.add("paint_bsdf", "cycles_principled_bsdf",
                                     {"base_color": Link("paint", "color"), "roughness": rough,
                                      "metallic": .25, "ior": 1.45}, "surface")
    return raw
