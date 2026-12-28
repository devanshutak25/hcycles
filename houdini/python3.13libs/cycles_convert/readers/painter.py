# SPDX-License-Identifier: Apache-2.0
"""Read exported Painter, ambientCG and Poly Haven texture sets without an image SDK."""
from pathlib import Path
import re

from ..graph import Graph, Link, Node
from ..translate import translate

_MAP = "painter::texture"
_SET = "painter::texture_set"
_HEIGHT = "painter::height"
_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".tga", ".exr", ".hdr", ".bmp", ".webp"}
_PACK = {
    "orm": "ao rough metal", "rma": "rough metal ao", "mra": "metal rough ao",
    "mr": "- rough metal", "maskmap": "metal ao - smooth",
    "metallicsmoothness": "metal - - smooth", "basecoloropacity": "base - - opacity",
}
_ALIASES = {
    "base": "basecolor basecolour albedo diffuse diff color colour",
    "rough": "rough roughness", "metal": "metal metallic metalness",
    "ao": "ao occlusion ambientocclusion", "smooth": "smoothness gloss glossiness",
    "normal": "normal norm nor nrm", "gl": "normalgl normalopengl norgl nrmgl",
    "dx": "normaldx normaldirectx nordx nrmdx", "height": "height displacement disp displ",
    "opacity": "opacity alpha alphamask", "emission": "emission emissive emit",
    "orm": "orm arm occlusionroughnessmetallic occlusionroughnessmetalness ambientocclusionroughnessmetallic",
    "rma": "rma roughnessmetallicao", "mra": "mra mrao metallicroughnessao",
    "mr": "metallicroughness", "maskmap": "maskmap",
    "metallicsmoothness": "metallicsmoothness metallicgloss",
    "basecoloropacity": "basecoloropacity albedotransparency",
}
_ROLES = {alias: role for role, names in _ALIASES.items() for alias in names.split()}
_SIZE = re.compile(r"[._ -]+(\d+k(?:-?(?:jpg|png|exr))?|512|1024|2048|4096|8192|16384)$", re.I)
_TILE = re.compile(r"(?<=[._ -])1(?!000)\d{3}$")


def matches(op):
    return op in (_MAP, _SET, _HEIGHT)


def _parse(path):
    if path.suffix.lower() not in _EXT:
        return None
    stem = path.stem
    tile = _TILE.search(stem)
    # 1024 also occurs as a resolution. Prefer a pixel count unless dot-separated.
    if tile and (tile[0] != "1024" or stem.endswith(".1024")):
        stem = stem[:tile.start() - 1]
        path = path.with_name(path.stem[:tile.start()] + "<UDIM>" + path.suffix)
    size = _SIZE.search(stem)
    if size:
        stem = stem[:size.start()]
    words = list(re.finditer(r"[^._ -]+", stem))
    for i in range(max(0, len(words) - 5), len(words)):
        role = _ROLES.get("".join(word[0] for word in words[i:]).lower())
        if role:
            name = stem[:words[i].start()].rstrip("._ -")
            before = _SIZE.search(name)
            if before:
                name = name[:before.start()]
            return (name, (size or before)[1].lower() if size or before else ""), role, path
    return None


def load(path):
    """Select one directory of maps or use a member image to select its set and size."""
    path = Path(path).resolve(strict=True)
    folder = path if path.is_dir() else path.parent
    selected = None
    if path != folder:
        parsed = _parse(path)
        if not parsed:
            raise ValueError(f"Unrecognized map filename: {path.name}")
        selected = parsed[0]
    groups = {}
    unknown = []
    for entry in sorted(folder.iterdir(), key=lambda p: p.name.casefold()):
        if not entry.is_file() or entry.suffix.lower() not in _EXT:
            continue
        parsed = _parse(entry)
        if not parsed:
            unknown.append(entry.name)
            continue
        group, role, image = parsed
        if selected is None or group == selected:
            groups.setdefault(group, {}).setdefault(role, set()).add(image.as_posix())
    if not groups:
        raise ValueError(f"No recognized texture maps in {folder}")
    if len(groups) != 1:
        raise ValueError("Multiple texture sets or sizes. Select a member image.")
    (name, size), images = next(iter(groups.items()))
    paths = {}
    for role, files in images.items():
        if len(files) > 1:
            raise ValueError(f"Ambiguous {role} maps: {sorted(files)}")
        paths[role] = next(iter(files))
    graph = _build(name or folder.name, paths)
    graph.meta["resolution"] = size
    for filename in unknown:
        graph.note("unsupported", "surface", f"Skipped unrecognized image {filename}")
    return graph


def _build(name, paths):
    graph = Graph(name)
    maps = {}
    # Dedicated maps take precedence over packed channels.
    for role in sorted(paths, key=lambda r: (r in _PACK, r)):
        filename = paths[role]
        color = role in ("base", "emission", "basecoloropacity")
        space = "raw"
        if color:
            space = "lin_rec709" if Path(filename).suffix.lower() in (".exr", ".hdr") else "srgb_texture"
        kind = "color" if color or role in _PACK or role in ("gl", "dx", "normal") else "float"
        image = graph.add(role, _MAP, {"file": filename}, kind, {"colorspace": space})
        if role not in _PACK:
            maps[role] = image
            continue
        for channel, usage in zip(("r", "g", "b", "alpha"), _PACK[role].split()):
            if usage == "-":
                continue
            if usage in maps:
                graph.note("info", role, f"Skipped {channel}, using {maps[usage].node} for {usage}")
            else:
                maps[usage] = image if usage == "base" else Link(role, channel)
    if "height" in maps:
        graph.outputs["displacement"] = graph.add(
            "displacement", _HEIGHT, {"height": maps.pop("height")}, "displacement")
    graph.outputs["surface"] = graph.add("surface", _SET, maps, "surface")
    return graph.validate()


def convert(raw):
    def mapper(key, node, inputs, out):
        def add(suffix, op, values, kind="float"):
            ident = f"{key}__{suffix}"
            while ident in out.nodes or ident in raw.nodes:
                ident += "_"
            return out.add(ident, op, values, kind)

        if node.op == _MAP:
            return Node("image", inputs, node.kind)
        if node.op == _HEIGHT and "height" in inputs:
            centered = add("center", "subtract", {"in1": inputs["height"], "in2": .5})
            out.note("approximated", key, "Assuming height midpoint 0.5 and scale 0.01 scene units")
            return Node("displacement", {"displacement": centered, "scale": .01}, "displacement")
        if node.op != _SET:
            return None
        values = {"base": 1.0}
        for role, port in (("base", "base_color"), ("rough", "specular_roughness"),
                           ("metal", "metalness"), ("opacity", "opacity"), ("emission", "emission_color")):
            if role in inputs:
                values[port] = inputs[role]
        if "emission" in inputs:
            values["emission"] = 1.0
        if "smooth" in inputs:
            if "rough" in inputs:
                out.note("info", key, "Using roughness in preference to smoothness")
            else:
                values["specular_roughness"] = add("rough", "invert", {"in": inputs["smooth"]})
        if "ao" in inputs:
            values["base_color"] = add("occlusion", "multiply", {
                "in1": inputs.get("base", (.8, .8, .8)), "in2": inputs["ao"]}, "color")
            out.note("approximated", key, "Multiplied AO into base color, affecting direct lighting too")
        normals = [role for role in ("gl", "dx", "normal") if role in inputs]
        if normals:
            role = normals[0]
            normal = inputs[role]
            if len(normals) > 1:
                out.note("info", key, f"Selected {role} normal over {', '.join(normals[1:])}")
            if role == "normal":
                out.note("approximated", key, "Unlabeled tangent normal assumed OpenGL (+Y)")
            if role == "dx":
                rgb = [add(c, "extract", {"in": normal, "index": i}) for i, c in enumerate("rgb")]
                green = add("flip_y", "invert", {"in": rgb[1]})
                normal = add("gl", "combine3", {"in1": rgb[0], "in2": green, "in3": rgb[2]}, "color")
            values["normal"] = add("normal", "normalmap", {"in": normal, "scale": 1.}, "vector")
        return Node("standard_surface", values, "surface")

    return translate(raw, mapper).validate()


def sample():
    return _build("Paint", {"base": "Paint_BaseColor.png", "dx": "Paint_NormalDX.png",
                            "orm": "Paint_OcclusionRoughnessMetallic.png"})
