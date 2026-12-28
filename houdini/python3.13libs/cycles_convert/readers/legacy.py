# SPDX-License-Identifier: Apache-2.0
"""Single-material Wavefront and ASCII FBX 7400/7500 reader."""

import csv
from math import sqrt, isfinite
from pathlib import Path
import re
import shlex

from ..graph import Graph, Link, Node
from ..translate import translate


def matches(op: str) -> bool:
    return op in {"wavefront:mtl", "wavefront:map", "fbx:Lambert", "fbx:Phong", "fbx:Texture"}


def _number(value):
    result = float(value)
    if not isfinite(result):
        raise ValueError(f"Non-finite material value {value}")
    return result


def _texture(graph, key, path, kind, fbx=False):
    if not path.is_file():
        graph.note("info", key, f"Texture not found locally: {path}")
    return graph.add(key, "fbx:Texture" if fbx else "wavefront:map",
                     {"FileName": str(path)}, kind,
                     {"colorspace": "srgb_texture" if kind == "color" else "raw"})


def _lines(path):
    with path.open(encoding="utf-8-sig") as source:
        for line in source:
            parts = line.partition("#")[0].strip().split(None, 1)
            if parts:
                yield parts[0], parts[1].strip() if len(parts) > 1 else ""


def _wavefront(path, material):
    libraries = [path]
    if path.suffix.lower() == ".obj":
        libraries = []
        for op, value in _lines(path):
            if op == "mtllib" and value:
                if (path.parent / value.strip('"')).is_file():
                    libraries.append(path.parent / value.strip('"'))
                else:
                    libraries.extend(path.parent / name.strip('"') for name in shlex.split(value, posix=False))
            elif op == "usemtl" and not material:
                material = value.strip('"')
    records = {}
    for library in libraries:
        current = None
        for op, value in _lines(library):
            if op == "newmtl":
                value = value.strip('"')
                if not value or value in records:
                    raise ValueError(f"Missing or duplicate newmtl name: {value!r}")
                current = []
                records[value] = library, current
            elif current is not None:
                current.append((op, value))
    name = material or next(iter(records), None)
    if name not in records:
        raise ValueError(f"No matching MTL material {name!r} in {path}")
    library, lines = records[name]
    graph = Graph(name, meta={"library": str(library), "materials": list(records)})
    inputs = {}
    for op, value in lines:
        if op in {"Kd", "Ks", "Ke"}:
            channels = value.split()
            if channels[:1] in (["spectral"], ["xyz"]):
                graph.note("unsupported", name, f"{op} requires RGB")
            elif len(channels) in (1, 3):
                inputs[op] = tuple(map(_number, channels * (3 if len(channels) == 1 else 1)))
            else:
                raise ValueError(f"Expected RGB for {op}")
        elif op in {"Ns", "Ni", "d", "Tr", "Pr", "Pm"}:
            inputs[op] = _number(value)
        elif op in {"map_Kd", "map_Ks", "map_Ke", "map_d", "map_Pr", "map_Pm", "bump", "map_Bump", "map_bump", "norm"}:
            if not value or value.startswith("-"):
                graph.note("unsupported", name, f"Missing filename or unsupported options for {op}: {value}")
                continue
            kind = "color" if op.startswith("map_K") else "vector" if op == "norm" else "float"
            inputs[op] = _texture(graph, op, library.parent / value.strip('"'), kind)
        else:
            graph.note("unsupported", name, f"Ignored MTL property {op}")
    graph.outputs["surface"] = graph.add("material", "wavefront:mtl", inputs, "surface")
    return graph


def _fbx_records(source):
    # Track scope so template defaults and Model properties cannot leak into materials.
    stack = []
    for line in source:
        line = line.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("}"):
            if not stack:
                raise ValueError("Unexpected FBX closing brace")
            stack.pop()
            continue
        block = line.endswith("{")
        tag, sep, value = line.removesuffix("{").partition(":")
        if sep and tag in {"FBXVersion", "Material", "Texture", "ShadingModel", "P",
                           "FileName", "RelativeFilename", "C"}:
            fields = next(csv.reader([value.strip()], skipinitialspace=True), [])
            yield stack, tag, fields
        if block:
            stack.append(tag)
    if stack:
        raise ValueError("Unclosed FBX block")


_COLORS = {"DiffuseColor", "SpecularColor", "EmissiveColor"}
_FACTORS = {"DiffuseFactor", "SpecularFactor", "EmissiveFactor", "TransparencyFactor",
            "Shininess", "ShininessExponent", "BumpFactor"}


def _fbx(path, material):
    materials, textures, connections = {}, {}, []
    version = None
    with path.open("rb") as stream:
        if stream.read(18).startswith(b"Kaydara FBX Binary"):
            raise ValueError("Binary FBX unsupported. Export ASCII FBX 7400 or 7500.")
    with path.open(encoding="utf-8-sig") as source:
        for scope, tag, fields in _fbx_records(source):
            if tag == "FBXVersion" and scope == ["FBXHeaderExtension"]:
                version = int(fields[0])
                if version not in (7400, 7500):
                    raise ValueError(f"Unsupported ASCII FBX version {version}")
            elif scope == ["Objects"] and tag == "Material":
                mid, label = fields[:2]
                materials[mid] = record = {"name": label.removeprefix("Material::"), "props": {}}
            elif scope == ["Objects", "Material"] and tag == "ShadingModel":
                record["model"] = fields[0].lower()
            elif scope == ["Objects", "Material", "Properties70"] and tag == "P":
                record["props"][fields[0]] = fields[4:]
            elif scope == ["Objects"] and tag == "Texture":
                textures[fields[0]] = texture = {}
            elif scope == ["Objects", "Texture"] and tag in {"FileName", "RelativeFilename"}:
                texture[tag] = fields[0]
            elif scope == ["Connections"] and tag == "C" and fields[0] == "OP":
                connections.append(fields[1:4])
    if version is None:
        raise ValueError("Missing ASCII FBX version")
    candidates = [key for key, item in materials.items() if material is None or item["name"] == material]
    if not candidates or (material is not None and len(candidates) > 1):
        raise ValueError(f"Missing or ambiguous FBX material {material!r}")
    mid = candidates[0]
    record = materials[mid]
    model = record.get("model")
    if model not in {"lambert", "phong"}:
        raise ValueError(f"Unsupported FBX shading model {model!r}")
    graph = Graph(record["name"], meta={"version": version, "materials": [m["name"] for m in materials.values()]})
    inputs = {}
    for prop, values in record["props"].items():
        if prop in _COLORS:
            inputs[prop] = tuple(map(_number, values))
        elif prop in _FACTORS:
            inputs[prop] = _number(values[0])
        else:
            graph.note("unsupported", mid, f"Ignored FBX property {prop}")
    for tid, target, prop in connections:
        if target != mid:
            continue
        tex = textures.get(tid, {})
        filename = tex.get("RelativeFilename") or tex.get("FileName")
        socket = "map_" + prop
        if not filename or prop not in _COLORS | {"NormalMap", "Bump"} or socket in inputs:
            graph.note("unsupported", mid, f"Ignored FBX connection {tid} to {prop}")
            continue
        kind = "color" if prop in _COLORS else "vector" if prop == "NormalMap" else "float"
        key = f"Texture:{tid}:{kind}"
        if key not in graph.nodes:
            _texture(graph, key, path.parent / filename.replace("\\", "/"), kind, True)
        inputs[socket] = Link(key)
    graph.outputs["surface"] = graph.add(mid, "fbx:" + model.title(), inputs, "surface")
    return graph


def load(path, material=None) -> Graph:
    """Select first OBJ usemtl or first declared material unless a name is given."""
    path = Path(path).resolve()
    suffix = path.suffix.lower()
    if suffix in {".mtl", ".obj"}:
        graph = _wavefront(path, material)
    elif suffix == ".fbx":
        try:
            graph = _fbx(path, material)
        except (IndexError, csv.Error) as exc:
            raise ValueError("Malformed ASCII FBX material record") from exc
    else:
        raise ValueError("Expected .obj, .mtl or .fbx")
    graph.meta["source"] = str(path)
    if len(graph.meta["materials"]) > 1:
        graph.note("info", graph.name, f"Selected only {graph.name} from {len(graph.meta['materials'])} materials")
    return graph.validate()


def _map(key, node, src, out):
    if not matches(node.op):
        return None
    if node.op in {"wavefront:map", "fbx:Texture"}:
        return Node("image", {"file": src["FileName"]}, "color" if node.kind == "vector" else node.kind)

    def channel(prop, default, kind="color"):
        value = src.get(prop, default)
        texture = src.get("map_" + prop)
        if texture is None:
            return value
        if (prop not in src and prop != "d") or value in (1., (1.,) * 3):
            return texture
        return out.add(f"{key}:{prop}", "multiply", {"in1": texture, "in2": value}, kind)

    fbx = node.op.startswith("fbx:")
    diffuse, spec, emit = ("DiffuseColor", "SpecularColor", "EmissiveColor") if fbx else ("Kd", "Ks", "Ke")
    values = {"base": src.get("DiffuseFactor", 1.), "base_color": channel(diffuse, (.8,) * 3)}
    out.note("approximated", key, "Legacy lighting mapped to Standard Surface. Phong exponent uses sqrt(2/(Ns+2)).")
    if node.op == "fbx:Lambert":
        values["specular"] = 0.
    else:
        values["specular"] = src.get("SpecularFactor", 1.)
        values["specular_color"] = channel(spec, (1.,) * 3)
        exponent = src.get("Ns", src.get("ShininessExponent", src.get("Shininess", 20.)))
        values["specular_roughness"] = channel("Pr", sqrt(2. / (max(0., exponent) + 2.)), "float")
    if emit in src or "map_" + emit in src:
        values.update(emission=src.get("EmissiveFactor", 1.), emission_color=channel(emit, (0.,) * 3))
    if not fbx:
        values["metalness"] = channel("Pm", 0., "float")
        if "Ni" in src:
            values["specular_IOR"] = src["Ni"]
        if "Tr" in src and "d" in src:
            out.note("approximated", key, "Using d in preference to Tr")
    opacity = channel("d", 1. - src.get("Tr", src.get("TransparencyFactor", 0.)), "float")
    values["opacity"] = opacity if isinstance(opacity, Link) else (opacity,) * 3
    normal = src.get("norm") or src.get("map_NormalMap")
    if normal:
        values["normal"] = out.add(f"{key}:normal", "normalmap", {"in": normal}, "vector")
    bump = src.get("bump") or src.get("map_bump") or src.get("map_Bump")
    if bump:
        params = {"height": bump, "scale": src.get("BumpFactor", 1.)}
        if normal:
            params["normal"] = values["normal"]
        values["normal"] = out.add(f"{key}:bump", "bump", params, "vector")
    return Node("standard_surface", values, "surface")


def convert(raw: Graph) -> Graph:
    return translate(raw, _map).validate()


def sample() -> Graph:
    graph = Graph("Paint")
    tex = graph.add("albedo", "wavefront:map", {"FileName": "paint.png"}, meta={"colorspace": "srgb_texture"})
    graph.outputs["surface"] = graph.add("material", "wavefront:mtl",
                                         {"Kd": (.8, .2, .1), "map_Kd": tex, "Ns": 30.}, "surface")
    return graph
