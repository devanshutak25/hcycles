# SPDX-License-Identifier: Apache-2.0
"""Shared conversion entry points for Houdini, USD and standalone tools."""
from contextlib import nullcontext
from dataclasses import dataclass, field
from importlib import import_module

from .graph import Graph
from . import diagnostics, textures

READERS = ("redshift", "arnold", "octane", "lama", "renderman", "vray",
           "moonray", "houdini", "blender", "preview",
           "corona", "delight", "mdl", "unreal", "unity", "gltf", "megascans",
           "painter", "mtlx_xml", "legacy", "luxcore")


def _reader(name):
    return import_module(".readers." + name, __package__)


def canonicalize(raw, engine="auto", *, base_dir=None, check_files=False):
    """Select the adapter by the connected surface, never by a stray utility."""
    raw.validate()
    if "surface" not in raw.outputs:
        raise ValueError(f"{raw.name} has no connected surface")
    op = raw.nodes[raw.outputs["surface"].node].op
    if engine == "auto" and raw.meta.get("cycles_convert_version") == 1:
        graph = Graph.from_dict(raw.to_dict())
        textures.normalize(graph, base_dir=base_dir, check_files=check_files)
        return graph.validate()
    if engine == "auto":
        engine = next((name for name in READERS if _reader(name).matches(op)), None)
        if engine is None:
            raise ValueError(f"Unsupported surface {op!r} on {raw.name}")
    if engine not in READERS:
        raise ValueError(f"Unknown renderer {engine!r}")
    graph = _reader(engine).convert(raw).validate()
    if "surface" not in graph.outputs:
        raise ValueError(f"{engine} could not translate {op!r} on {raw.name}")
    graph.meta["engine"] = engine
    graph.meta["cycles_convert_version"] = 1
    textures.normalize(graph, base_dir=base_dir, check_files=check_files)
    return graph.validate()


def _targets(target):
    if target == "both":
        return ("mtlx", "cycles")
    if target in ("mtlx", "cycles"):
        return (target,)
    raise ValueError(f"Unknown target {target!r}")


def _writer(name):
    return import_module("." + name, __package__)


def _load_json(src, engine, index, extract_dir):
    """Graph JSON is shared by all engines. Only native exports need a file reader."""
    import json
    if engine == "corona":
        # Corona's graph reader also validates the surface type.
        return _reader(engine).load(src)
    data = json.loads(src.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a material JSON object in {src.name}")
    if "nodes" in data and "outputs" in data:
        return Graph.from_dict(data)
    if engine == "gltf":
        return _reader(engine).load(src, index=index, extract_dir=extract_dir)
    if engine in ("unity", "unreal", "megascans"):
        return _reader(engine).load(src)
    raise ValueError(f"Expected graph JSON with nodes and outputs in {src.name}. "
                     "For native JSON exports choose --engine unity, unreal, megascans or gltf.")


def load_material(path, engine="auto", *, index=0, extract_dir=None, check_files=False,
                  cache_dir=None, context=None):
    """Read one external asset or serialized graph without changing the source."""
    from pathlib import Path
    src = Path(path).resolve(strict=True)
    if engine != "auto" and engine not in READERS:
        raise ValueError(f"Unknown renderer {engine!r}")
    suffix = src.suffix.lower()
    formats = {".gltf": "gltf", ".glb": "gltf", ".mtlx": "mtlx_xml", ".obj": "legacy",
               ".fbx": "legacy", ".mtl": "legacy", ".scn": "luxcore"}
    if src.is_dir():
        if engine not in ("auto", "preview", "painter", "megascans"):
            raise ValueError(f"Cannot read a texture directory with --engine {engine}")
        reader = engine if engine in ("painter", "megascans") else "preview"
        raw = _reader(reader).load(src) if reader != "preview" else _reader(reader).from_folder(src)
    elif suffix == ".sbsar":
        if not cache_dir:
            raise ValueError("Substance archives require --cache-dir")
        from cycles_substance import convert
        return convert(src, cache_dir)
    elif suffix in (".usd", ".usda", ".usdc", ".usdz"):
        from pxr import Usd, UsdShade
        from .discovery import read_usd
        stage = Usd.Stage.Open(str(src))
        materials = [p for p in stage.Traverse() if p.IsA(UsdShade.Material)]
        if not 0 <= index < len(materials):
            raise ValueError(f"No material at index {index}")
        raw = read_usd(materials[index], context)
    elif suffix == ".json":
        raw = _load_json(src, engine, index, extract_dir)
    else:
        reader = formats.get(suffix, engine)
        if engine not in ("auto", reader):
            raise ValueError(f"Expected --engine {reader} for {src.name}, got {engine}")
        if reader == "auto" or not hasattr(_reader(reader), "load"):
            raise ValueError(f"Specify a compatible --engine for {src.name}")
        kwargs = dict(index=index, extract_dir=extract_dir) if reader == "gltf" else {}
        raw = _reader(reader).load(src, **kwargs)
    return canonicalize(raw, engine, base_dir=src if src.is_dir() else src.parent,
                        check_files=check_files)


def analyze_graph(graph, target="both"):
    """Run the same lowering passes as the writers, without creating host nodes."""
    for name in _targets(target):
        writer = _writer(name)
        if name == "mtlx":
            writer._lower(graph)
        else:
            writer._Compiler(graph).compile()
    return diagnostics.report(graph)


def write_usd(graph, stage, path, target="both", *, variant=None):
    """Add requested contexts to a USD material. Existing terminals are protected."""
    from .bindings import usd_target
    graph.validate()
    targets = _targets(target)
    with usd_target(stage, path, targets, variant):
        for name in targets:
            material = _writer(name).write_usd(graph, stage, path)
    return material


@dataclass
class Result:
    source: str
    graph: Graph | None = None
    materials: dict = field(default_factory=dict)
    message: str = ""
    report: dict = field(default_factory=dict)


def scene_nodes():
    """Supply a traversal root to discovery without scanning the scene twice."""
    import hou
    return [hou.node("/")]


def convert_nodes(nodes, target="both", assign=False, analyze=False, *, engine="auto",
                  check_files=False, bake_dir=None, resolution=512):
    """Build sibling materials as one undoable edit, isolating failures by source."""
    from . import discovery
    return convert_sources(discovery.sources(nodes), target, assign, analyze, engine=engine,
                           check_files=check_files, bake_dir=bake_dir, resolution=resolution)


def convert_sources(sources, target="both", assign=False, analyze=False, *, engine="auto",
                    check_files=False, bake_dir=None, resolution=512):
    """Convert an already discovered batch so a preview and its write use the same sources."""
    import hou
    from . import bindings, procedural
    targets = _targets(target)
    if assign and len(targets) != 1:
        raise ValueError("Choose one destination for reassignment")
    results = []
    with nullcontext() if analyze else hou.undos.group("Convert shader networks"):
        for anchor, raw in sources:
            result = Result(anchor.path())
            results.append(result)
            try:
                graph = result.graph = canonicalize(raw, engine, check_files=check_files)
                if analyze:
                    result.report = analyze_graph(graph, target)
                else:
                    if bake_dir:
                        procedural.bake(graph, bake_dir, resolution)
                    for name in targets:
                        result.materials[name] = _writer(name).build(graph, anchor.parent())
                for index, material in enumerate(result.materials.values(), 1):
                    material.setPosition(anchor.position() + hou.Vector2(3 * index, 0))
                    material.moveToGoodPosition(relative_to_inputs=False,
                                                move_inputs=False, move_outputs=False)
                if not analyze:
                    result.report = diagnostics.report(graph)
                result.report["path"] = result.source
                result.message = diagnostics.format_report(result.report)
                for material in result.materials.values():
                    material.setComment(result.message)
            except Exception as exc:
                for material in result.materials.values():
                    material.destroy()
                result.materials.clear()
                if analyze:
                    result.graph = None
                result.report = diagnostics.failure(result.source, exc)
                result.message = diagnostics.format_report(result.report)
        if assign and not analyze:
            mapping = {r.source: r.materials[target].path() for r in results if r.materials}
            warnings = bindings.reassign(mapping) if mapping else []
            if warnings:
                # Reassignment scans the entire scene once. Keep these batch notes
                # separate from shader compatibility and out of material comments.
                results[0].report["assignment_warnings"] = warnings
                results[0].message += "\n\nScene assignment warnings\n" + "\n".join(warnings)
    return results
