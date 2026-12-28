# SPDX-License-Identifier: Apache-2.0
"""Read a Corona material graph exported by scripts/corona/export_material.py."""
import json
from pathlib import Path

from ..graph import Graph, Link, Node
from ..translate import pick, translate


_SURFACE = {"coronaphysicalmtl", "coronamtl", "coronalegacymtl"}
_WHITE = (1., 1., 1.)


def matches(op):
    return op.lower() in _SURFACE | {"coronabitmap", "coronanormal", "coronacolor"}


def load(path):
    raw = Graph.from_dict(json.loads(Path(path).read_text(encoding="utf-8-sig")))
    root = raw.outputs.get("surface")
    if not root or raw.nodes[root.node].op.lower() not in _SURFACE:
        raise ValueError("Expected a Corona Physical or legacy surface")
    return raw


def convert(raw):
    def mapper(key, node, inputs, out):
        op = node.op.lower()
        names = {name: name for name in inputs}
        unused = set(inputs)

        def get(*aliases, default=None):
            name = pick(names, *aliases)
            if name is None:
                return default
            unused.discard(name)
            return inputs[name]

        def add(label, operation, values, kind="float"):
            name = key + "__" + label
            while name in raw.nodes or name in out.nodes:
                name += "_"
            return out.add(name, operation, values, kind)

        def finish(result):
            if unused:
                out.note("unsupported", key, "Unused inputs: " + ", ".join(sorted(unused)))
            return result

        if op in {"coronabitmap", "bitmaptexture"}:
            path = get("filename", "file", "filePath")
            if not isinstance(path, str) or not path:
                out.note("unsupported", key, "Missing bitmap filename")
                return None
            return finish(Node("image", {"file": path}, node.kind))
        if op == "coronacolor":
            color = get("color", "colorSolid")
            return finish(Node("constant", {"value": color})) if color is not None else None
        if op == "coronanormal":
            source = get("normalMap", "texmap", "input")
            if source is None:
                return None
            return finish(Node("normalmap", {"in": source, "scale": get(
                "normalStrength", "strength", "multiplier", default=1.)}, "vector"))
        if op not in _SURFACE:
            return None

        physical = op == "coronaphysicalmtl"

        def slot(stem, value, kind="float"):
            if physical:
                wire = get(stem + "Texmap", stem + "Map")
                enabled = get(stem + "TexmapOn", default=True)
                amount = get(stem + "MapAmount", default=100.)
            else:
                wire = get("texmap" + stem)
                enabled = get("texmapOn" + stem, default=True)
                amount = get("mapamount" + stem, default=100.)
            if wire is None or not enabled or amount == 0:
                return value
            if amount == 100:
                return wire
            return add(stem, "mix", {"fg": wire, "bg": value, "mix": amount / 100.}, kind)

        if physical:
            rough = slot("baseRoughness", get("baseRoughness", "roughness", default=.5))
            gloss = get("roughnessMode", default=0) in (1, "glossiness", "Glossiness")
            values = {
                "base": get("baseLevel", default=1.),
                "base_color": slot("base", get("baseColor", default=(.5,)*3), "color"),
                "metalness": slot("metalness", get("metalnessMode", "metalness", default=0.)),
                "specular_IOR": slot("baseIor", get("baseIor", "ior", default=1.5)),
                "transmission": slot("refractionAmount", get("refractionAmount", default=0.)),
                "thin_walled": get("useThinMode", default=False),
                "coat": slot("clearcoatAmount", get("clearcoatAmount", default=0.)),
                "coat_roughness": slot("clearcoatRoughness", get("clearcoatRoughness", default=.1)),
                "coat_IOR": slot("clearcoatIor", get("clearcoatIor", default=1.5)),
            }
            height = get("baseBumpTexmap", "bumpTexmap")
            enabled = get("baseBumpTexmapOn", default=True)
            scale = get("baseBumpMapAmount", default=1.)
        else:
            rough = slot("ReflectGlossiness", get("reflectGlossiness", default=1.))
            gloss = True
            values = {
                "base": get("levelDiffuse", default=1.),
                "base_color": slot("Diffuse", get("colorDiffuse", "diffuse", default=(.5,)*3), "color"),
                "specular": get("levelReflect", default=0.),
                "specular_color": slot("Reflect", get("colorReflect", default=_WHITE), "color"),
                "specular_IOR": slot("FresnelIor", get("fresnelIor", default=1.5)),
                "transmission": get("levelRefract", default=0.),
                "transmission_color": slot("Refract", get("colorRefract", default=_WHITE), "color"),
            }
            height = get("texmapBump")
            enabled = get("texmapOnBump", default=True)
            scale = get("mapamountBump", default=1.)
            out.note("approximated", key, "Legacy reflection and refraction share one IOR and roughness")
        if gloss:
            rough = add("roughness", "invert", {"in": rough}) if isinstance(rough, Link) else 1. - rough
        values["specular_roughness"] = rough
        values["emission"] = get("selfIllumLevel", "levelSelfIllum", default=0.)
        values["emission_color"] = slot("selfIllum", get(
            "selfIllumColor", "colorSelfIllum", default=_WHITE), "color")
        opacity = slot("opacity", get("opacityColor", "colorOpacity", default=_WHITE), "color")
        level = get("opacityLevel", "levelOpacity", default=1.)
        if level != 1.:
            opacity = add("opacity", "multiply", {"in1": opacity, "in2": level}, "color")
        values["opacity"] = opacity
        if isinstance(height, Link) and enabled and scale:
            source = out.nodes[height.node]
            if source.op == "normalmap":
                if scale != 1.:
                    strength = source.inputs["scale"]
                    if isinstance(strength, Link) or isinstance(scale, Link):
                        strength = add("strength", "multiply", {"in1": strength, "in2": scale})
                    else:
                        strength *= scale
                    height = add("normal", "normalmap", {**source.inputs,
                                 "scale": strength}, "vector")
            else:
                height = add("bump", "bump", {"height": height, "scale": scale}, "vector")
            values["normal"] = height
            out.note("approximated", key, "Check bump strength and normal orientation")
        return finish(Node("standard_surface", values, "surface"))

    return translate(raw, mapper).validate()


def sample():
    raw = Graph("Corona Physical")
    bitmap = raw.add("map", "CoronaBitmap", {"filename": "wood.png"})
    raw.outputs["surface"] = raw.add("material", "CoronaPhysicalMtl",
                                     {"baseTexmap": bitmap, "baseRoughness": .35}, "surface")
    return raw
