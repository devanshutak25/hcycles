# SPDX-License-Identifier: Apache-2.0
"""Read a single UE material parameter export. See scripts/unreal/export_material.py."""
import json
from pathlib import Path
import re

from ..graph import Graph, Link, Node
from ..translate import translate
from . import preview

_SURFACE = "Unreal::Material"
_IMAGE = "Unreal::MaterialExpressionTextureSampleParameter2D"
_PACKED = {"orm": "ORM", "arm": "ORM", "rma": "RMA", "mra": "MRA",
           "occlusionroughnessmetallic": "ORM", "aoroughnessmetallic": "ORM"}
_COLORS = {"BaseColor", "EmissiveColor"}
_ROLES = {
    "basecolor": "BaseColor", "albedo": "BaseColor", "diffuse": "BaseColor",
    "normal": "Normal", "metallic": "Metallic", "metalness": "Metallic",
    "roughness": "Roughness", "ao": "AmbientOcclusion", "ambientocclusion": "AmbientOcclusion",
    "opacity": "Opacity", "opacitymask": "OpacityMask", "emissive": "EmissiveColor",
    "emissivecolor": "EmissiveColor", "emissiveintensity": "EmissionStrength",
    "emissivestrength": "EmissionStrength", "normalstrength": "NormalStrength",
    "clearcoat": "ClearCoat", "clearcoatroughness": "ClearCoatRoughness",
    "opacitymaskclipvalue": "OpacityThreshold", **_PACKED,
}


def matches(op: str) -> bool:
    return op in (_SURFACE, _IMAGE)


def _map(key, node, inputs, out):
    if node.op == _IMAGE:
        return Node("image", inputs)
    if node.op == _SURFACE:
        if "OpacityMask" in inputs:
            if "Opacity" in inputs:
                out.note("unsupported", key, "Opacity mask takes precedence over opacity.")
            inputs["Opacity"] = inputs.pop("OpacityMask")
            inputs.setdefault("OpacityThreshold", .3333)
        return preview._surface(key, inputs, out, usd=False)


def convert(raw: Graph) -> Graph:
    return translate(raw, _map).validate()


def _read(data, folder):
    if not isinstance(data, dict) or data.get("format") != "unreal-material-v1":
        raise ValueError("Expected an unreal-material-v1 parameter export")
    graph = Graph(data["name"], meta={"engine": "unreal", "asset": data.get("asset", "")})
    graph.note("approximated", "material", "Parameter names infer PBR inputs. UE expressions, "
               "switches, UV transforms and shading model are not evaluated.")
    for warning in data.get("warnings", []):
        graph.note("unsupported", "material", warning)
    inputs = {}
    images = {}
    for section in ("scalars", "vectors", "textures"):
        params = data.get(section, {})
        if not isinstance(params, dict):
            raise ValueError(f"Expected an object for {section}")
        for name, value in params.items():
            token = re.sub("[^a-z0-9]", "", name.lower())
            if section == "textures":
                token = re.sub("(texture|map|tex)$", "", token)
            role = _ROLES.get(token)
            packed = role in _PACKED.values()
            if (not role or (section == "vectors" and role not in _COLORS)
                    or (section == "scalars" and (packed or role in _COLORS or role == "Normal"))):
                graph.note("unsupported", name, f"Unmapped UE parameter in {section}")
                continue
            if role == "Normal" and role in inputs:
                raise ValueError("Select only one normal map")
            if section == "textures":
                spec = {"file": value} if isinstance(value, str) else value
                if not isinstance(spec, dict) or not isinstance(spec.get("file"), str) or not spec["file"]:
                    raise ValueError(f"Missing texture filename for {name}")
                path = (folder / spec["file"]).resolve()
                space = "sRGB" if role in _COLORS and spec.get("srgb", True) else "raw"
                identity = (path, space)
                if identity not in images:
                    if not path.is_file():
                        graph.note("unsupported", name, f"Missing source image {path}")
                    images[identity] = graph.add("texture:" + name, _IMAGE, {"file": path.as_posix()},
                                                 meta={"colorspace": space, "asset": spec.get("asset", "")})
                value = images[identity]
                if role == "Normal":
                    value = graph.add("normal", "normalmap", {
                        "in": value, "convention": "OpenGL" if spec.get("flip_green", False) else "DirectX",
                        "scale": inputs.get("NormalStrength", 1.)}, "vector")
                elif role not in _COLORS and not packed:
                    channel = spec.get("channel", "r")
                    if channel not in ("r", "g", "b", "a"):
                        raise ValueError(f"Invalid channel for {name}")
                    value = Link(value.node, channel)
            elif section == "vectors":
                if not isinstance(value, list) or len(value) != 3:
                    raise ValueError(f"Expected linear RGB for {name}")
                value = tuple(value)
            elif type(value) not in (float, int):
                raise ValueError(f"Expected number for {name}")
            if role in inputs:
                graph.note("approximated", name, f"Replacing previous {role} parameter.")
            if packed and any(k in inputs for k in _PACKED.values()):
                raise ValueError("Select only one packed map")
            inputs[role] = value
    if not inputs.keys() - {"NormalStrength", "EmissionStrength", "OpacityThreshold"}:
        raise ValueError("No recognized Unreal material parameters")
    graph.outputs["surface"] = graph.add("material", _SURFACE, inputs, "surface")
    return graph.validate()


def load(path) -> Graph:
    source = Path(path)
    if source.suffix.lower() != ".json":
        raise ValueError("Export a material as JSON in Unreal Editor first")
    return _read(json.loads(source.read_text(encoding="utf-8-sig")), source.parent)


def sample() -> Graph:
    graph = Graph("UnrealSample")
    orm = graph.add("orm", _IMAGE, {"file": "rock_ORM.png"}, meta={"colorspace": "raw"})
    graph.outputs["surface"] = graph.add("material", _SURFACE, {
        "BaseColor": (.2, .3, .4), "ORM": orm}, "surface")
    return graph
