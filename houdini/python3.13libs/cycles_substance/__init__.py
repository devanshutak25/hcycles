# SPDX-License-Identifier: Apache-2.0
"""Evaluate a Substance archive or build materials from pre-rendered maps."""
from pathlib import Path


def from_maps(maps, name="Substance", target="both", parent=None):
    """Return a canonical graph, or create editable builders under a VOP network."""
    from .material import canonical
    from cycles_convert import textures, mtlx
    from . import native
    if target not in ("both", "cycles", "mtlx"):
        raise ValueError(f"Unknown material target {target}")
    graph = canonical(maps, name)
    textures.normalize(graph)
    graph.meta.update(cycles_convert_version=1, engine="substance")
    if parent is None:
        return graph
    import hou
    materials = {}
    with hou.undos.group("Create Substance materials"):
        try:
            for label, writer in (("mtlx", mtlx), ("cycles", native)):
                if target in ("both", label):
                    materials[label] = writer.build(graph, parent)
        except Exception:
            for builder in materials.values():
                builder.destroy()
            raise
    return materials


def convert(path, cache_dir, graph="", parameters=None, resolution=1024,
            target="both", parent=None, **options):
    """Evaluate an archive via the configured external Substance renderer."""
    from .cache import generate
    maps = generate(path, cache_dir, graph, parameters or {}, resolution, **options)
    return from_maps(maps, Path(path).stem, target, parent)


def configure(node, path, graph="", *, dynamic=False, **options):
    """Expose one published graph on a Houdini node. Return unsupported controls."""
    from .runtime import inspect_graph
    from .parameters import configure as controls
    return controls(node, inspect_graph(path, graph, **options), dynamic=dynamic)
