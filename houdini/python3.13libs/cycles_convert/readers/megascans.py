# SPDX-License-Identifier: Apache-2.0
"""Read a single local Megascans texture set or its Bridge JSON manifest."""
import json
from pathlib import Path
import re

from ..graph import Graph, Link, Node
from ..translate import translate

_OPS = {"megascans:surface": "standard_surface", "megascans:texture": "image",
        "megascans:normal": "normalmap", "megascans:height": "displacement",
        "megascans:multiply": "multiply", "megascans:add": "add"}
_ROLES = {
    "albedo": "base_color", "basecolor": "base_color", "diffuse": "base_color",
    "roughness": "specular_roughness", "metalness": "metalness", "metallic": "metalness",
    "normal": "normal", "normalgl": "normal", "normalopengl": "normal",
    "normaldx": "normal", "normaldirectx": "normal", "opacity": "opacity",
    "alpha": "opacity", "displacement": "height", "height": "height",
    "ao": "ao", "ambientocclusion": "ao", "occlusion": "ao",
    "emissive": "emission_color", "emission": "emission_color",
}
_PACKED = {"ordp": ("ao", "specular_roughness", "height"),
           "orm": ("ao", "specular_roughness", "metalness"),
           "rma": ("specular_roughness", "metalness", "ao")}
_EXT = {".exr", ".tif", ".tiff", ".png", ".jpg", ".jpeg", ".tga", ".bmp", ".tx", ".hdr"}
_SIZE = re.compile(r"(?<![a-z0-9])(\d+)(k|x\d+)?(?![a-z0-9])", re.I)


def matches(op):
    return op in _OPS


def convert(raw):
    def mapper(key, node, inputs, out):
        if matches(node.op):
            return Node(_OPS[node.op], inputs, node.kind)
    return translate(raw, mapper)


def _resolution(label):
    for match in _SIZE.finditer(str(label)):
        n, unit = match.groups()
        if unit or int(n) in (256, 512, 1024, 2048, 4096, 8192, 16384, 32768):
            return int(n) * (1024 if (unit or "").lower() == "k" else 1)
    return 0


def _role(label):
    return re.sub("[^a-z0-9]", "", label.lower())


def _filename_role(path):
    parts = re.split(r"[^a-z0-9]+", path.stem.lower())
    for end in range(len(parts), 0, -1):
        for start in range(max(0, end - 2), end):
            token = "".join(parts[start:end])
            if token in _ROLES or token in _PACKED:
                return token
    return ""


def _entries(data, role="", size=0):
    """Flatten Bridge map lists and component resolution/format variants."""
    if isinstance(data, list):
        for item in data:
            yield from _entries(item, role, size)
    elif isinstance(data, str):
        yield role, data, size
    elif isinstance(data, dict):
        role = role or _role(str(data.get("type") or data.get("name") or ""))
        size = _resolution(data.get("resolution")) or size
        for field in ("path", "uri", "file", "filename"):
            if isinstance(data.get(field), str):
                yield role, data[field], size
                break
        for field in ("uris", "resolutions", "formats", "variants", "maps"):
            if field in data:
                yield from _entries(data[field], role, size)
        for key, item in data.items():
            if _role(key) in _ROLES or _role(key) in _PACKED:
                yield from _entries(item, _role(key), size)


def load(path):
    source = Path(path).resolve(strict=True)
    root = source if source.is_dir() else source.parent
    if source.is_dir():
        manifests = sorted(root.glob("*.json"))
        if len(manifests) > 1:
            raise ValueError("Multiple manifests, select one Megascans JSON file")
        source = manifests[0] if manifests else root
    data = {} if source == root else json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Expected a Megascans JSON object")
    graph = Graph(str(data.get("name") or data.get("id") or root.name),
                  meta={"source": str(source), "asset_id": str(data.get("id", ""))})
    files = sorted(p for p in root.rglob("*") if p.suffix.lower() in _EXT and p.is_file())
    names = {}
    for file in files:
        names.setdefault(file.name.lower(), []).append(file)
    candidates = {}

    def offer(file, role, size, explicit):
        size = size or _resolution(file.stem) or _resolution(file.parent.name)
        packed = role in _PACKED
        roles = _PACKED[role] if packed else (_ROLES[role],)
        for i, port in enumerate(roles):
            rank = (size, not packed, explicit, file.suffix.lower() in (".exr", ".tif", ".tiff"))
            if port not in candidates or rank > candidates[port][0]:
                candidates[port] = rank, file, role, "rgb"[i] if packed else "out"

    referenced = set()
    # A manifest with usable local references defines the set. Otherwise try
    # filename discovery, excluding maps explicitly marked with unknown roles.
    for field in ("maps", "components", "textures"):
        for role, filename, size in _entries(data.get(field)):
            file = Path(filename.replace("\\", "/"))
            if file.suffix.lower() not in _EXT:
                continue
            local = root / file
            if "://" in filename or file.as_posix().startswith("//") or not local.is_file():
                found = names.get(file.name.lower(), [])
                if len(found) != 1:
                    graph.note("unsupported", field, f"Missing or ambiguous local texture {filename}")
                    continue
                local = found[0]
            local = local.resolve()
            referenced.add(local)
            role = role or _filename_role(local)
            if role in _ROLES or role in _PACKED:
                offer(local, role, size, True)
            else:
                graph.note("unsupported", field, f"Unmapped map {role} in {local.name}")
    if not candidates:
        for file in files:
            role = _filename_role(file)
            if role and file.resolve() not in referenced:
                offer(file, role, 0, False)
    if not candidates.keys() - {"ao"}:
        raise ValueError(f"No usable Megascans surface or displacement maps in {source}")
    return _build(graph, candidates)


def _build(graph, candidates):
    ports = {"base": 1.0}
    images = {}
    for port, (rank, file, role, channel) in candidates.items():
        color = port in ("base_color", "emission_color")
        kind = "color" if color or port == "normal" or role in _PACKED else "float"
        space = "raw"
        if color:
            space = "lin_rec709" if file.suffix.lower() in (".exr", ".hdr") else "srgb_texture"
        identity = file, space, kind
        if identity not in images:
            images[identity] = graph.add(f"texture_{len(images)}", "megascans:texture",
                                         {"file": str(file)}, kind,
                                         {"colorspace": space, "resolution": rank[0], "map": role})
        link = Link(images[identity].node, channel)
        if port == "ao":
            graph.note("unsupported", link.node, "Ambient occlusion omitted from Standard Surface")
            continue
        if port == "normal":
            if role in ("normaldx", "normaldirectx") or _filename_role(file) in ("normaldx", "normaldirectx"):
                link = graph.add("flip_y", "megascans:multiply", {"in1": link, "in2": (1., -1., 1.)})
                link = graph.add("offset_y", "megascans:add", {"in1": link, "in2": (0., 1., 0.)})
            elif role == "normal":
                graph.note("info", link.node, "Assuming OpenGL tangent-space normals")
            link = graph.add("normal", "megascans:normal", {"in": link}, "vector")
        if port == "height":
            graph.outputs["displacement"] = graph.add("height", "megascans:height",
                                                       {"displacement": link, "scale": 1.}, "displacement")
            graph.note("approximated", "height", "Unit displacement scale, verify asset scale and midpoint")
            continue
        if port == "emission_color":
            ports["emission"] = 1.
        ports[port] = link
    graph.outputs["surface"] = graph.add("surface", "megascans:surface", ports, "surface")
    return graph.validate()


def sample():
    file = Path("rock_2K_ORDp.png")
    return _build(Graph("Megascans"), {
        port: ((2048,), file, "ordp", channel)
        for port, channel in zip(_PACKED["ordp"], "rgb")
    })
