# SPDX-License-Identifier: Apache-2.0
"""Translate authored NVIDIA MDL template inputs without loading MDL code."""

from ..graph import Graph, Link, Node
from ..translate import translate
from . import preview


_WHITE = (1.,) * 3
_CORE = {"diffuse", "scratched_metal_v2", "scratched_plastic_v2",
         "flex_material_v2", "thin_glass_v2", "thick_glass_v2"}


def _template(op):
    name = op.lower().split("(", 1)[0].lstrip(":").removeprefix("mdl::").removeprefix("mdl:")
    name = name.removeprefix("nvidia::")
    for omni in ("omnipbr", "omniglass"):
        if name in (omni, f"{omni}::{omni}"):
            return omni
    module, _, symbol = name.rpartition("::")
    if module == "core_definitions" and symbol in _CORE:
        return symbol
    return ""


def matches(op: str) -> bool:
    return bool(_template(op))


def shader_id(shader) -> str:
    """Return a USD shader ID or identify an MDL sourceAsset by its exported symbol."""
    if not shader:
        return ""
    ident = shader.GetIdAttr().Get()
    if shader.GetImplementationSource() != "sourceAsset":
        return str(ident or "")
    for source in ("mdl", ""):
        asset = shader.GetSourceAsset(source)
        path = getattr(asset, "path", asset) or ""
        if not path or not path.lower().endswith(".mdl"):
            continue
        module = path.replace("\\", "/").split("/")[-1][:-4]
        symbol = str(shader.GetSourceAssetSubIdentifier(source) or "")
        if not symbol:
            return module if module.lower() in ("omnipbr", "omniglass") else f"mdl::{module}::<unknown>"
        if module.lower() == "core_definitions" and "::" not in symbol:
            return f"mdl::nvidia::core_definitions::{symbol}"
        return symbol if matches(symbol) or "::" in symbol else f"mdl::{module}::{symbol}"
    return str(ident or "")


def _core(name, take):
    if name == "diffuse":
        return dict(base_color=take("diffuse_color", (.8,) * 3), specular=0.,
                    diffuse_roughness=take("roughness", 0.))
    if name.endswith("glass_v2"):
        thin = name == "thin_glass_v2"
        color = take("glass_color", (.95,) * 3)
        values = dict(base=0., transmission=1., thin_walled=thin,
                      specular_IOR=take("ior", 1.4), specular_roughness=take("roughness", 0.),
                      transmission_color=color)
        if not thin:
            values.update(transmission_depth=take("base_thickness", .1))
        return values
    values = dict(specular_anisotropy=take("anisotropy", 0.),
                  specular_rotation=take("anisotropy_rotation", 0.))
    if name == "scratched_metal_v2":
        values.update(base_color=take("metal_color", (.9,) * 3), metalness=1.,
                      specular=take("glossy_weight", .9), specular_roughness=take("roughness", .2))
    elif name == "scratched_plastic_v2":
        values.update(base_color=take("diffuse_color", (.5,) * 3), specular_IOR=take("ior", 1.4),
                      specular=take("reflectivity", 1.), specular_roughness=take("roughness", .2))
    else:
        values.update(base_color=take("base_color", (.5,) * 3), metalness=take("is_metal", 0.),
                      diffuse_roughness=take("diffuse_roughness", 0.), specular=take("reflectivity", 1.),
                      specular_roughness=take("reflection_roughness", .3), specular_IOR=take("ior", 1.5),
                      transmission=take("transparency", 0.), transmission_color=take("transmission_color", _WHITE),
                      thin_walled=take("thin_walled", False))
    return values


def convert(raw: Graph) -> Graph:
    raw.validate()
    prepared = Graph(raw.name, raw.nodes, dict(raw.outputs), list(raw.notes), raw.meta)
    for terminal in ("volume", "displacement"):
        link = prepared.outputs.get(terminal)
        if link and matches(raw.nodes[link.node].op):
            prepared.outputs.pop(terminal)
            prepared.note("unsupported", link.node, f"MDL {terminal} closure omitted")

    def mapper(key, node, inputs, out):
        name = _template(node.op)
        if not name:
            if node.op.lower() in ("usduvtexture", "usdprimvarreader_float2"):
                return preview._map(key, node, inputs, out)
            return None

        def add(suffix, op, args, kind="color", **meta):
            target = f"{key}__{suffix}"
            while target in raw.nodes or target in out.nodes:
                target += "_"
            return out.add(target, op, args, kind, meta)

        def take(socket, default=None):
            return inputs.pop(socket, default)

        def enabled(socket, default=False):
            value = take(socket, default)
            if isinstance(value, Link):
                out.note("unsupported", key, f"Dynamic {socket} fixed to {default}")
                return default
            return bool(value)

        def texture(socket, default=None, data=False):
            value = take(socket)
            if isinstance(value, str) and value:
                return add(socket, "image", {"file": value}, colorspace="raw" if data else "auto")
            return value if isinstance(value, (Link, tuple)) else default

        def channel(value, index=0):
            if isinstance(value, tuple):
                return value[index]
            if isinstance(value, Link) and value.output != "alpha" and out.nodes[value.node].kind != "float":
                return add("channel", "extract", {"in": value, "index": index}, "float")
            return value

        def blend(base, image, weight):
            if image is None or weight == 0:
                return base
            if weight == 1:
                return image
            return add("blend", "mix", {"bg": base, "fg": image, "mix": weight}, "float")

        out.note("approximated", key, f"{node.op} mapped to Standard Surface without evaluating MDL")
        if name in _CORE:
            values = _core(name, take)
        elif name == "omniglass":
            values = dict(base=0., transmission=1., thin_walled=take("thin_walled", False),
                          specular_IOR=take("glass_ior", 1.491),
                          transmission_color=texture("glass_color_texture", take("glass_color", _WHITE)),
                          specular_color=texture("reflection_color_texture", take("reflection_color", _WHITE)),
                          specular_roughness=blend(take("frosting_roughness", 0.),
                                                   channel(texture("roughness_texture", data=True)),
                                                   take("roughness_texture_influence", 1.)))
        else:
            base = texture("diffuse_texture", take("diffuse_color_constant", (.2,) * 3))
            for socket, identity in (("diffuse_tint", _WHITE), ("albedo_brightness", 1.)):
                tint = take(socket, identity)
                if tint != identity:
                    base = add(socket, "multiply", {"in1": base, "in2": tint})
            orm = texture("ORM_texture", data=True) if enabled("enable_ORM_texture") else None
            rough = orm or texture("reflectionroughness_texture", data=True) or texture("reflection_roughness_texture", data=True)
            metal = orm or texture("metallic_texture", data=True)
            ao = orm or texture("ao_texture", data=True)
            amount = take("ao_to_diffuse", 0.)
            if ao and amount != 0:
                base = add("ao", "multiply", {"in1": base, "in2": blend(1., channel(ao), amount)})
            level = take("specular_level", .5)
            values = dict(base_color=base,
                          specular=add("specular", "multiply", {"in1": level, "in2": 2.}, "float")
                          if isinstance(level, Link) else level * 2.,
                          specular_roughness=blend(take("reflection_roughness_constant", .5),
                                                   channel(rough, 1 if orm else 0),
                                                   take("reflection_roughness_texture_influence", 0.)),
                          metalness=blend(take("metallic_constant", 0.), channel(metal, 2 if orm else 0),
                                          take("metallic_texture_influence", 0.)))
            if enabled("enable_emission"):
                values.update(emission_color=texture("emissive_color_texture", take("emissive_color", (1., 1., .1))),
                              emission=take("emissive_intensity", 1.))
        if enabled("enable_opacity"):
            opacity = take("opacity_constant", 1.)
            if enabled("enable_opacity_texture", name == "omniglass"):
                image = texture("opacity_texture", data=True)
                if image is not None:
                    if take("opacity_mode", "mono_average") == "mono_alpha" and isinstance(image, Link) and out.nodes[image.node].op == "image":
                        opacity = Link(image.node, "alpha")
                    else:
                        opacity = channel(image)
                        out.note("approximated", key, "Opacity uses the red channel")
            values["opacity"] = (add("opacity", "combine3", dict.fromkeys(("in1", "in2", "in3"), opacity))
                                 if isinstance(opacity, Link) else (opacity,) * 3)
        normal = texture("normalmap_texture", data=True)
        if normal is not None:
            flips = (enabled("flip_tangent_u"), enabled("flip_tangent_v", True), False)
            if any(flips):
                normal = add("sign", "multiply", {"in1": normal, "in2": tuple(-1. if f else 1. for f in flips)})
                normal = add("offset", "add", {"in1": normal, "in2": tuple(float(f) for f in flips)})
            values["normal"] = add("normal", "normalmap", {"in": normal, "scale": take("bump_factor", 1.)}, "vector")
        elif "normal" in inputs:
            values["normal"] = take("normal")
        if inputs:
            out.note("unsupported", key, "Unused MDL inputs: " + ", ".join(sorted(inputs)))
        return Node("standard_surface", values, "surface")

    return translate(prepared, mapper).validate()


def load(path, material_path=None) -> Graph:
    """Read one USD material via the shared USD discovery path."""
    from pxr import Usd, UsdShade
    from ..discovery import read_usd

    stage = Usd.Stage.Open(str(path))
    materials = ([UsdShade.Material.Get(stage, material_path)] if material_path else
                 [UsdShade.Material(p) for p in stage.Traverse() if p.IsA(UsdShade.Material)
                  and UsdShade.Material(p).GetSurfaceOutput("mdl")])
    if len(materials) != 1 or not materials[0]:
        raise ValueError("Specify the path of one USD material with an mdl surface")
    raw = read_usd(materials[0], "mdl")
    # Older discovery versions only read info:id. Resolve missing IDs in place.
    for key, node in raw.nodes.items():
        if node.op == "Shader":
            op = shader_id(UsdShade.Shader.Get(stage, key))
            if op:
                node.op = op
                missing = ("unsupported", key, "Shader has no info:id")
                if missing in raw.notes:
                    raw.notes.remove(missing)
    return raw


def sample() -> Graph:
    graph = Graph("OmniPBR")
    graph.outputs["surface"] = graph.add("shader", "OmniPBR", {
        "diffuse_texture": "paint.png", "metallic_constant": .7,
        "reflectionroughness_texture": "roughness.png", "reflection_roughness_texture_influence": 1.,
        "normalmap_texture": "normal.png", "flip_tangent_v": False}, "surface")
    return graph
