# SPDX-License-Identifier: Apache-2.0
"""Host-independent texture paths, sampling intent and explicit file replacement."""

from pathlib import Path, PureWindowsPath
import posixpath
import re

from .graph import Link


_TILE = re.compile(r"<(udim|uvtile)>|%\(udim\)d", re.I)
_NUMBERED_TILE = re.compile(r"(?<!\d)1(?!000)\d{3}(?=\.[^./]+$)")
_DYNAMIC = re.compile(r"^[a-z][\w+.-]+:|[$`#]|%[^%/]+%|%0?\d*d|<[^>]+>", re.I)
_SPACES = {
    "non-color": "raw", "non-color data": "raw", "utility - raw": "raw",
    "data": "raw", "raw": "raw", "auto": "", "automatic": "",
    "srgb": "srgb_texture", "srgb_texture": "srgb_texture", "srgb_tx": "srgb_texture",
    "lin_rec709": "lin_rec709", "acescg": "acescg",
}


def _path(value, base_dir):
    path = _TILE.sub(lambda m: "<" + (m[1] or "UDIM").upper() + ">", str(value).replace("\\", "/"))
    if not path or _dynamic(path):
        return path
    if base_dir is not None and not (path.startswith("/") or PureWindowsPath(path).drive):
        base = str(base_dir).replace("\\", "/")
        if _dynamic(base):
            return posixpath.join(base, path)
        path = posixpath.join(Path(base).absolute().as_posix(), path)
    return posixpath.normpath(path)


def _dynamic(path):
    return bool(_DYNAMIC.search(_TILE.sub("", path)))


def _image_path(node, base_dir):
    path = _path(node.inputs["file"], base_dir)
    if node.meta.get("udim") is True and not _TILE.search(path):
        path = _NUMBERED_TILE.sub("<UDIM>", path)
    return path


def _files(path):
    """Return matched tile identifiers. A literal file has the single identifier ''."""
    if not path or _dynamic(path):
        return set()
    target = Path(path)
    token = _TILE.search(target.name)
    if not token:
        return {""} if target.is_file() else set()
    pattern = (r"(1\d{3})" if token[0] == "<UDIM>" else r"(u[1-9]\d*_v[1-9]\d*)")
    match = re.compile(re.escape(target.name[:token.start()]) + pattern +
                       re.escape(target.name[token.end():])).fullmatch
    if not target.parent.is_dir():
        return set()
    return {m[1] for entry in target.parent.iterdir()
            if (m := match(entry.name)) and m[1] != "1000" and entry.is_file()}


def _uses(graph):
    """Walk upstream once per intent, including through shared math networks."""
    pending = []
    for node in graph.nodes.values():
        for socket, link in node.inputs.items():
            if not isinstance(link, Link):
                continue
            if node.op in ("standard_surface", "open_pbr_surface"):
                pending.append((link, "color" if socket.endswith("color") else "data"))
            elif (node.op in ("normalmap", "bump", "displacement", "extract", "combine3")
                  or (node.op in ("mix", "mix_shader") and socket == "mix")
                  or socket == "texcoord"):
                pending.append((link, "data"))
    seen = set()
    uses = {}
    while pending:
        link, intent = pending.pop()
        if link.output == "alpha" or (link.node, intent) in seen:
            continue
        seen.add((link.node, intent))
        node = graph.nodes.get(link.node)
        if node is None:
            continue
        if node.op == "image":
            uses.setdefault(link.node, set()).add(intent)
        elif node.op not in ("normalmap", "bump", "displacement", "extract", "combine3"):
            pending.extend((v, intent) for k, v in node.inputs.items()
                           if isinstance(v, Link) and k != "mix")
    return uses


def _note(graph, key, message, category="unsupported"):
    if (category, key, message) not in graph.notes:
        graph.note(category, key, message)


def normalize(graph, base_dir=None, check_files=False):
    """Normalize canonical images in place. File checks are opt-in and never expand expressions."""
    uses = _uses(graph)
    for key, node in graph.nodes.items():
        if node.op != "image":
            continue
        intent = uses.get(key, set())
        space = str(node.meta.get("colorspace") or "").strip()
        space = _SPACES.get(space.casefold(), space)
        if len(intent) > 1:
            _note(graph, key, "Shared texture has both color and data uses. Verify its color space.",
                  "approximated")
        if intent == {"data"} and space and space != "raw":
            _note(graph, key, f"Data texture retains explicit color space {space}. Verify sampling.",
                  "info")
        if not space and (intent == {"data"} or node.kind in ("float", "vector")):
            space = "raw"
        node.meta["colorspace"] = space
        value = node.inputs.get("file")
        if not isinstance(value, str) or not value.strip():
            _note(graph, key, "Missing or nonliteral image file path.")
            continue
        path = node.inputs["file"] = _image_path(node, base_dir)
        if node.meta.get("udim") is True and not _TILE.search(path):
            _note(graph, key, f"Cannot identify tile number in tiled texture: {path}")
        else:
            node.meta["udim"] = bool(_TILE.search(path))
        if check_files:
            if _dynamic(path):
                _note(graph, key, f"Deferred texture file check for {path}", "info")
                continue
            try:
                if not _files(path):
                    _note(graph, key, f"Missing texture file or tiles: {path}")
            except (OSError, ValueError) as exc:
                _note(graph, key, f"Cannot check texture {path}: {exc}")
    return graph


def relink(graph, replacements, base_dir=None):
    """Replace exact paths in place, validating the whole mapping before any edit.

    Both sides use the same base directory. Reject unmatched keys, missing files,
    tile format changes and incomplete replacement sets. No disk writes.
    """
    images = {}
    for node in graph.nodes.values():
        value = node.inputs.get("file")
        if node.op == "image" and isinstance(value, str) and value.strip():
            images.setdefault(_path(value, base_dir), []).append(node)
    changes = {}
    for source, destination in replacements.items():
        old = _path(source, base_dir)
        new = _path(destination, base_dir)
        if old not in images or old in changes:
            raise ValueError(f"Unknown or duplicate texture path: {old}")
        originals = {_image_path(node, base_dir) for node in images[old]}
        if len(originals) != 1:
            raise ValueError(f"Ambiguous tiled and literal texture path: {old}")
        original = originals.pop()
        if _TILE.findall(original) != _TILE.findall(new):
            raise ValueError(f"Texture tile format changed: {new}")
        tiles = _files(new)
        if not tiles or (_TILE.search(original) and not _files(original) <= tiles):
            raise ValueError(f"Missing replacement file or tiles: {new}")
        changes[old] = new
    for old, new in changes.items():
        for node in images[old]:
            node.inputs["file"] = new
            node.meta["udim"] = bool(_TILE.search(new))
    return graph
