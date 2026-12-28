# SPDX-License-Identifier: Apache-2.0
"""Editable Substance materials. Call build and refresh on Houdini's main thread."""

from collections import defaultdict
from pathlib import Path

from cycles_convert import cycles
from cycles_convert.graph import Graph

_KEY = "cycles_substance_image"
_USAGE = "cycles_substance_usage"
_PATH = "cycles_substance_filename"


def _images(graph):
    return {key: node.inputs["file"] for key, node in graph.nodes.items()
            if node.op == "image" and isinstance(node.inputs.get("file"), str)}


def build(graph, parent, name=None):
    """Build through the shared Cycles compiler and record managed image paths."""
    sources = defaultdict(list)
    for key, path in _images(graph).items():
        sources[path].append(key)
    builder = cycles.build(graph, parent, name)
    try:
        for node in builder.children():
            if node.type().name() != "cycles_image_texture":
                continue
            path = node.parm("filename").unexpandedString()
            keys = sources[path]
            if len(keys) != 1:
                # Shared files cannot safely identify two different usages.
                graph.note("unsupported", node.name(), "Ambiguous Substance refresh source")
                continue
            node.setUserData(_KEY, keys[0])
            node.setUserData(_USAGE, graph.nodes[keys[0]].meta.get("usage", ""))
            node.setUserData(_PATH, path)
        return builder
    except Exception:
        builder.destroy()
        raise


def refresh(builder, graph):
    """Retarget managed images from a new canonical graph or generated usage map.

    Returns node name -> status. Only changed, existing local cache files are
    applied. Multiple copies of a tagged VOP are ambiguous and left alone.
    """
    if not isinstance(graph, Graph):
        from .material import canonical
        graph = canonical(graph)
    paths = _images(graph.validate())
    managed = defaultdict(list)
    for node in builder.children():
        if node.type().name() == "cycles_image_texture":
            key = node.userData(_KEY)
            if key is not None:
                managed[key].append(node)

    result = {}
    changes = []
    for key, nodes in managed.items():
        for node in nodes:
            parm = node.parm("filename")
            old = node.userData(_PATH)
            path = paths.get(key)
            if len(nodes) != 1:
                status = "duplicate"
            elif not path:
                status = "absent"
            elif node.userData(_USAGE) != graph.nodes[key].meta.get("usage", ""):
                status = "usage_changed"
            elif parm.isLocked() or parm.keyframes() or any(
                    node.inputNames()[c.inputIndex()] == "filename" for c in node.inputConnections()):
                status = "driven_or_locked"
            elif parm.unexpandedString() != old:
                status = "edited"
            elif path == old:
                status = "unchanged"
            elif any(c in path for c in ("$", "`", "\0")) or not Path(path).is_absolute():
                status = "unsafe_path"
            elif not Path(path).is_file():
                status = "missing"
            else:
                changes.append((node, parm, old, path))
                status = "updated"
            result[node.name()] = status

    applied = []
    try:
        for node, parm, old, path in changes:
            parm.set(path, follow_parm_reference=False)
            applied.append((node, parm, old))
            node.setUserData(_PATH, path)
    except Exception:
        for node, parm, old in reversed(applied):
            parm.set(old, follow_parm_reference=False)
            node.setUserData(_PATH, old)
        raise
    return result
