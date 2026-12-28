# SPDX-License-Identifier: Apache-2.0
"""Read one material exported by scripts/unity/ExportCyclesLit.cs."""

import json
from pathlib import Path

from ..graph import Graph, Link, Node
from ..translate import translate

URP = "Universal Render Pipeline/Lit"
HDRP = "HDRP/Lit"
_TEXTURE = "Unity/Texture2D"


def matches(op: str) -> bool:
    return op in (URP, HDRP, _TEXTURE)


def load(path) -> Graph:
    path = Path(path).resolve()
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.get("format") != "unity-lit-v1" or data.get("shader") not in (URP, HDRP):
        raise ValueError("Expected unity-lit-v1 URP or HDRP Lit export")
    graph = Graph(data["name"], meta={"source": str(path)})
    values = {}
    textures = {}
    for prop in data["properties"]:
        name = prop["name"]
        if name in values:
            raise ValueError(f"Duplicate Unity property {name}")
        if prop["type"] == "float":
            values[name] = float(prop["value"])
        elif prop["type"] == "color":
            r, g, b, a = prop["rgba"]
            values[name] = (float(r), float(g), float(b))
            if name == "_BaseColor":
                values["_BaseColorAlpha"] = float(a)
        elif prop["type"] == "texture":
            if not prop.get("file"):
                graph.note("unsupported", "lit", f"No source file for {name}")
                continue
            file = (path.parent / prop["file"]).resolve()
            if not file.is_file():
                graph.note("unsupported", "lit", f"Missing source texture {file}")
            space = "srgb_texture" if prop.get("srgb", name in (
                "_BaseMap", "_BaseColorMap", "_EmissionMap", "_EmissiveColorMap", "_SpecGlossMap")) else "raw"
            identity = (str(file), space)
            if identity not in textures:
                textures[identity] = graph.add(name, _TEXTURE, {"file": str(file)}, meta={"colorspace": space})
            values[name] = textures[identity]
            if prop.get("st", [1, 1, 0, 0]) != [1, 1, 0, 0]:
                graph.note("unsupported", "lit", f"{name} tiling and offset ignored")
        else:
            raise ValueError(f"Unknown property type for {name}")
    graph.outputs["surface"] = graph.add("lit", data["shader"], values, "surface",
                                         {"keywords": data.get("keywords", [])})
    return graph.validate()


def convert(raw: Graph) -> Graph:
    def mapper(key, node, p, out):
        if node.op == _TEXTURE:
            return Node("image", p)
        if node.op not in (URP, HDRP):
            return None
        hd = node.op == HDRP
        used = set()

        def add(label, op, kind="float", **inputs):
            name = key + "__" + label
            while name in raw.nodes or name in out.nodes:
                name += "_"
            return out.add(name, op, inputs, kind)

        def texture(name):
            used.add(name)
            return p.get(name)

        def channel(image, index):
            if index == 3:
                return Link(image.node, "alpha")
            return add("rgb"[index], "extract", **{"in": image, "index": index})

        def product(label, a, b, kind="float"):
            if a is None:
                return b
            if b == 1 or b == (1.,) * 3:
                return a
            return add(label, "multiply", kind, in1=a, in2=b)

        def remap(label, x, low, high):
            if low == 0:
                return product(label, x, high)
            return add(label, "mix", bg=low, fg=high, mix=x)

        base = texture("_BaseColorMap" if hd else "_BaseMap")
        color = product("tint", base, p.get("_BaseColor", (1.,) * 3), "color")
        metal = p.get("_Metallic", 0.)
        smooth = p.get("_Smoothness", .5)
        ao = None
        surface = {"base": 1.}
        albedo_gloss = not hd and p.get("_SmoothnessTextureChannel") == 1
        if hd:
            mask = texture("_MaskMap")
            if mask:
                def masked(label, index):
                    return remap(label, channel(mask, index), p.get(label + "Min", 0.), p.get(label + "Max", 1.))
                metal = masked("_MetallicRemap", 0)
                ao = masked("_AORemap", 1)
                smooth = masked("_SmoothnessRemap", 3)
            if p.get("_MaterialID", 1) != 1:
                out.note("approximated", key, "HDRP specialty material treated as standard Lit")
            surface["coat"] = p.get("_CoatMask", 0.)
        else:
            spec = p.get("_WorkflowMode", 1) == 0
            gloss = texture("_SpecGlossMap" if spec else "_MetallicGlossMap")
            if spec:
                metal = 0.
                surface["specular_color"] = gloss or p.get("_SpecColor", (.2,) * 3)
                out.note("approximated", key, "Specular reflectance mapped to specular tint")
            elif gloss:
                metal = channel(gloss, 0)
            source = base if albedo_gloss else gloss
            if source:
                smooth = product("smoothness", channel(source, 3), smooth)
            occ = texture("_OcclusionMap")
            if occ:
                strength = p.get("_OcclusionStrength", 1.)
                ao = add("ao", "mix", bg=1., fg=channel(occ, 1), mix=strength)
        if ao is not None:
            color = product("occluded", color, ao, "color")
            out.note("approximated", key, "Occlusion darkens base color under all lighting")
        rough = add("roughness", "invert", **{"in": smooth}) if isinstance(smooth, Link) else 1. - smooth
        surface.update(base_color=color, metalness=metal, specular_roughness=rough)
        normal = texture("_NormalMap" if hd else "_BumpMap")
        if normal:
            surface["normal"] = add("normal", "normalmap", "vector", **{
                "in": normal, "scale": p.get("_NormalScale" if hd else "_BumpScale", 1.)})
        emit = texture("_EmissiveColorMap" if hd else "_EmissionMap")
        tint = p.get("_EmissiveColor" if hd else "_EmissionColor", (0.,) * 3)
        if (hd or "_EMISSION" in node.meta.get("keywords", ["_EMISSION"])) and tint != (0.,) * 3:
            surface.update(emission=1., emission_color=product("emission", emit, tint, "color"))
        clip = p.get("_AlphaCutoffEnable" if hd else "_AlphaClip", 0)
        if clip or p.get("_SurfaceType" if hd else "_Surface", 0):
            alpha = product("alpha", channel(base, 3) if base and not albedo_gloss else None,
                            p.get("_BaseColorAlpha", 1.))
            if clip and isinstance(alpha, Link):
                out.note("approximated", key, "Textured alpha clipping retained as continuous opacity")
            elif clip:
                alpha = float(alpha >= p.get("_AlphaCutoff" if hd else "_Cutoff", .5))
            surface["opacity"] = (add("opacity", "combine3", "color", in1=alpha, in2=alpha, in3=alpha)
                                  if isinstance(alpha, Link) else (alpha,) * 3)
        for name, value in p.items():
            if isinstance(value, Link) and name not in used and out.nodes[value.node].op == "image":
                out.note("unsupported", key, f"Unused Unity texture {name}")
        return Node("standard_surface", surface, "surface")

    return translate(raw, mapper).validate()


def sample() -> Graph:
    graph = Graph("Unity Lit")
    mask = graph.add("mask", _TEXTURE, {"file": "mask.png"}, meta={"colorspace": "raw"})
    graph.outputs["surface"] = graph.add("lit", HDRP, {"_MaskMap": mask}, "surface")
    return graph
