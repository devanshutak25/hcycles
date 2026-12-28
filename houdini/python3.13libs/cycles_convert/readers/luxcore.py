# SPDX-License-Identifier: Apache-2.0
"""Read material networks from LuxCore text SDL (.scn) property assignments."""

from pathlib import Path
import re
import shlex

from ..graph import Graph, Link, Node
from ..translate import translate


def matches(op: str) -> bool:
    return op.lower().startswith(("luxcore:material:", "luxcore:texture:"))


def _value(text, field):
    # Non-POSIX quoting keeps backslashes in Windows paths.
    lexer = shlex.shlex(text, posix=False)
    lexer.whitespace_split = True
    tokens = list(lexer)
    if not tokens:
        raise ValueError("Empty SDL property")
    if len(tokens) == 1 and tokens[0][0] in "\"'":
        return tokens[0][1:-1]
    if field in ("material", "material1", "material2", "file", "type"):
        return " ".join(tokens)
    try:
        numbers = tuple(map(float, tokens))
    except ValueError:
        return " ".join(tokens)
    if len(numbers) == 1:
        return numbers[0]
    return numbers if len(numbers) == 3 else " ".join(tokens)


def load(path, material=None) -> Graph:
    path = Path(path).resolve()
    props = {"materials": {}, "textures": {}, "objects": {}}
    with path.open(encoding="utf-8-sig") as stream:
        for lineno, line in enumerate(stream, 1):
            lhs, _, rhs = line.partition("=")
            match = re.fullmatch(r"scene\.(materials|textures|objects)\.([^.]+)\.(.+)", lhs.strip())
            if not match:
                continue
            group, name, field = match.groups()
            if group == "objects" and field != "material":
                continue
            try:
                props[group].setdefault(name, {})[field] = _value(rhs, field)
            except ValueError as exc:
                raise ValueError(f"{path}:{lineno}: {exc}") from exc

    materials = props["materials"]
    if not materials:
        raise ValueError("Expected scene.materials properties in a LuxCore text scene")
    if material is None:
        material = next((p["material"] for p in props["objects"].values()), next(iter(materials)))
    if material not in materials:
        raise ValueError(f"Unknown LuxCore material {material!r}")
    raw = Graph(material, meta={"source": str(path), "materials": list(materials)})
    if len(materials) > 1:
        raw.note("info", material, "Selected one material from " + ", ".join(materials))
    pending = [("materials", material)]
    raw.outputs["surface"] = Link("materials." + material)
    while pending:
        group, name = pending.pop()
        key = group + "." + name
        if key in raw.nodes:
            continue
        values = props[group][name].copy()
        op = str(values.pop("type", "unknown")).lower()
        kind = "float" if op == "constfloat1" else "color"
        if group == "materials":
            kind = "surface"
        for field, value in list(values.items()):
            if field == "file" and isinstance(value, str):
                if value:
                    values[field] = str(path.parent / value)
                continue
            target = "materials" if field in ("material1", "material2") else "textures"
            if isinstance(value, str) and value in props[target] and field in (
                    "material1", "material2", "texture1", "texture2", "amount", "kd", "ks",
                    "kt", "kr", "uroughness", "vroughness", "interiorior", "exteriorior",
                    "bumptex", "normaltex", "emission", "transparency", "sigma", "fresnel",
                    "texture", "base", "ka", "depth", "index", "k", "n"):
                values[field] = Link(target + "." + value)
                pending.append((target, value))
        raw.add(key, f"luxcore:{group[:-1]}:{op}", values, kind)
    return raw.validate()


def _map(key, node, inputs, out):
    if not matches(node.op):
        return None
    _, family, op = node.op.lower().split(":", 2)
    remaining = inputs.copy()

    def take(name, default=None):
        value = remaining.pop(name, default)
        if isinstance(value, str):
            out.note("unsupported", key, f"Unresolved {name} value {value!r}")
            return default
        return value

    def finish(result):
        if remaining:
            out.note("unsupported", key, "Ignored properties " + ", ".join(sorted(remaining)))
        return result

    if op == "mix":
        surface = family == "material"
        base = "material" if surface else "texture"
        bg, fg = take(base + "1"), take(base + "2")
        if bg is None or fg is None or (surface and not all(isinstance(v, Link) for v in (bg, fg))):
            out.note("unsupported", key, "Mix requires both inputs")
            return None
        return finish(Node("mix_shader" if surface else "mix",
                           {"bg": bg, "fg": fg, "mix": take("amount", 0.5)}, node.kind))

    if family == "texture":
        if op in ("constfloat1", "constfloat3"):
            return finish(Node("constant", {"value": take("value", 1.0)}, node.kind))
        if op in ("scale", "add", "subtract"):
            return finish(Node("multiply" if op == "scale" else op,
                               {"in1": take("texture1", 1.0), "in2": take("texture2", 1.0)}, node.kind))
        if op == "imagemap":
            file = remaining.pop("file", None)
            if not isinstance(file, str) or not file:
                out.note("unsupported", key, "Missing image filename")
                return None
            meta = {}
            if remaining.get("gamma") in (1, 2.2):
                meta["colorspace"] = "raw" if remaining.pop("gamma") == 1 else "srgb_texture"
                if meta["colorspace"] == "srgb_texture":
                    out.note("approximated", key, "Gamma 2.2 treated as sRGB")
            gain = take("gain", 1.0)
            image = Node("image", {"file": file}, "color", meta)
            if gain != 1:
                source = out.add(key + ".image", image.op, image.inputs, image.kind, meta)
                return finish(Node("multiply", {"in1": source, "in2": gain}))
            return finish(image)
        return None

    if op in ("matte", "roughmatte", "glossy2"):
        params = {"base": 1.0, "base_color": take("kd", (0.5,) * 3), "specular": 0.0}
        if op == "glossy2":
            params.update(specular=1.0, specular_color=take("ks", (0.5,) * 3))
    elif op == "mirror":
        params = {"metalness": 1.0, "base_color": take("kr", (1.0,) * 3), "specular_roughness": 0.0}
    elif op in ("glass", "archglass", "roughglass"):
        params = {"transmission": 1.0, "transmission_color": take("kt", (1.0,) * 3),
                  "specular_color": take("kr", (1.0,) * 3), "specular_IOR": take("interiorior", 1.5),
                  "specular_roughness": 0.0, "thin_walled": op == "archglass"}
    else:
        return None
    if op in ("glossy2", "roughglass"):
        rough = take("uroughness", 0.1)
        if remaining.get("vroughness") == rough:
            remaining.pop("vroughness")
        params["specular_roughness"] = rough
    if op != "matte":
        out.note("approximated", key, f"{op} represented by Standard Surface")
    emission = take("emission")
    if emission is not None:
        params.update(emission=1.0, emission_color=emission)
    normal = take("normaltex")
    if normal is not None:
        params["normal"] = out.add(key + ".normal", "normalmap", {"in": normal}, "vector")
    height = take("bumptex")
    if height is not None:
        bump = {"height": height}
        if "normal" in params:
            bump["normal"] = params["normal"]
        params["normal"] = out.add(key + ".bump", "bump", bump, "vector")
        out.note("approximated", key, "Bump uses target height scale")
    return finish(Node("standard_surface", params, "surface"))


def convert(raw: Graph) -> Graph:
    return translate(raw, _map)


def sample() -> Graph:
    raw = Graph("LuxCore")
    color = raw.add("textures.paint", "luxcore:texture:constfloat3", {"value": (0.2, 0.4, 0.6)})
    raw.outputs["surface"] = raw.add("materials.paint", "luxcore:material:matte", {"kd": color}, "surface")
    return raw
