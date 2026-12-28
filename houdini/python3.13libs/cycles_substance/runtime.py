# SPDX-License-Identifier: Apache-2.0
"""Host-independent Adobe Substance command-line adapter."""

from collections.abc import Mapping
from copy import deepcopy
from functools import lru_cache
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from uuid import uuid4
import xml.etree.ElementTree as ET

from . import probe


def _run(executable, args, timeout):
    result = subprocess.run([executable, *args], capture_output=True, timeout=timeout,
                            encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"sbsrender {args[0]} failed ({result.returncode}): {detail[-3000:]}")
    return result.stdout


def _parse_info(text):
    graphs = []
    for line in text.splitlines():
        fields = line.strip().split(None, 1)
        if len(fields) != 2:
            continue
        tag, value = fields
        if tag == "GRAPH-URL":
            graphs.append(dict(id=value, inputs=[], outputs=[], presets=[]))
        elif graphs:
            graph = graphs[-1]
            if tag == "PRESET":
                graph["presets"].append(value)
            elif tag == "INPUT":
                name, kind = value.rsplit(None, 1)
                graph["inputs"].append(dict(id=name, type=kind, default=None,
                                            min=None, max=None, label=name))
            elif tag == "OUTPUT":
                name, *usages = value.split()
                usage = next((u for u in usages if u != "UNKNOWN"), name)
                graph["outputs"].append(dict(id=name, usage=usage))
    if not graphs:
        raise ValueError(f"No GRAPH-URL in sbsrender info: {text[:300]}")
    return {"graphs": graphs}


def _typed(raw, kind):
    if raw is None or not kind.startswith(("FLOAT", "INTEGER")):
        return raw
    cast = int if kind.startswith("INTEGER") else float
    values = [cast(v) for v in raw.split(",")]
    return values[0] if len(values) == 1 else values


def _enrich(path, graphs, timeout):
    # info omits authored values. Stream only the optional description, never
    # extract archive members to disk. A stripped archive remains renderable.
    seven = shutil.which("7z") or Path(os.getenv("ProgramFiles", ".")) / "7-Zip/7z.exe"
    if Path(seven).is_file():
        cmd = [seven, "x", "-so", "-p-", path, "assemblies/content/*/*.xml"]
    elif tar := shutil.which("tar"):
        cmd = [tar, "-xOf", path, "assemblies/content/*/*.xml"]
    else:
        return
    try:
        data = subprocess.check_output(cmd, timeout=timeout, stdin=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return
    by_url = {g["id"]: g for g in graphs}
    for xml in re.findall(rb"<sbsdescription\b.*?</sbsdescription>", data, re.S):
        try:
            root = ET.fromstring(xml)
        except ET.ParseError:
            continue
        for graph in root.findall("graphs/graph"):
            if graph.get("pkgurl") not in by_url:
                continue
            inputs = {i.get("identifier"): i for i in graph.findall("inputs/input")}
            for item in by_url[graph.get("pkgurl")]["inputs"]:
                node = inputs.get(item["id"])
                if node is None:
                    continue
                gui = node.find("inputgui")
                if gui is not None:
                    item["label"] = gui.get("label") or item["id"]
                    if gui.get("group"):
                        item["group"] = gui.get("group")
                slider = node.find("inputgui/guislider")
                for key, source in (("default", node), ("min", slider), ("max", slider)):
                    if source is not None:
                        try:
                            item[key] = _typed(source.get(key), item["type"])
                        except ValueError:
                            pass  # Leave unrecognized metadata unset.


@lru_cache(maxsize=16)
def _inspect(path, executable, timeout, fingerprint):
    descriptor = _read_descriptor(path, executable, timeout)
    if _fingerprint(path, executable) != fingerprint:
        raise RuntimeError("Substance inputs changed during inspection")
    return descriptor


def _read_descriptor(path, executable, timeout):
    descriptor = _parse_info(_run(executable, ["info", "--input", path], timeout))
    _enrich(path, descriptor["graphs"], timeout)
    return descriptor


def _fingerprint(path, executable):
    from .cache import _digest

    tool = Path(executable)
    stat = tool.stat() if tool.is_file() else None
    return _digest(path), (stat.st_size, stat.st_mtime_ns) if stat else None


def inspect_archive(path, **options):
    """Return independent graph metadata. Clear inspection cache after extractor changes."""
    path = Path(path).resolve(strict=True)
    executable = probe.discover(options.get("executable"))
    timeout = options.get("timeout", 120)
    if not options.get("reuse_inspection", True):
        return _read_descriptor(path, executable, timeout)
    return deepcopy(_inspect(path, executable, timeout, _fingerprint(path, executable)))


def clear_inspection_cache():
    _inspect.cache_clear()


def _parameters(parameters, options):
    """Fold inline preset defaults into explicit overrides before hashing or rendering."""
    preset = options.get("preset")
    if isinstance(preset, Mapping):
        options.pop("preset")
        return {**preset, **(parameters or {})}
    if not preset:
        options.pop("preset", None)
    return dict(parameters or {})


def inspect_graph(path, graph="", **options):
    """Return the first published graph by default, or select by URL or short name."""
    for item in inspect_archive(path, **options)["graphs"]:
        if not graph or graph in (item["id"], item["id"].removeprefix("pkg://")):
            return item
    raise ValueError(f"Unknown Substance graph {graph!r} in {path}")


def _value(name, kind, value):
    shape = re.fullmatch(r"(FLOAT|INTEGER)([1-4])", kind)
    if not shape:
        raise ValueError(f"Unsupported input {name} of type {kind}")
    parts = value if isinstance(value, (list, tuple)) else [value]
    if len(parts) != int(shape[2]):
        raise ValueError(f"{name} requires {shape[2]} components")
    numbers = []
    for part in parts:
        if not isinstance(part, (int, float)) or not math.isfinite(part):
            raise ValueError(f"Expected a finite number for {name}")
        if shape[1] == "INTEGER" and int(part) != part:
            raise ValueError(f"Expected an integer for {name}")
        numbers.append(str(int(part) if shape[1] == "INTEGER" else float(part)))
    return ",".join(numbers)


def render_archive(path, directory, graph="", parameters=None, resolution=1024, **options):
    """Render one graph. Resolution in pixels takes precedence over $outputsize."""
    path = Path(path).resolve(strict=True)
    executable = probe.discover(options.get("executable"))
    options.setdefault("reuse_inspection", False)
    selected = inspect_graph(path, graph, **{**options, "executable": executable})
    values = _parameters(parameters, options)
    preset = options.get("preset")
    if preset and preset not in selected["presets"]:
        raise ValueError(f"Unknown Substance preset {preset!r}")
    size = resolution if isinstance(resolution, (tuple, list)) else (resolution, resolution)
    if len(size) != 2 or any(type(n) is not int or n < 1 or n & (n - 1) for n in size):
        raise ValueError("Substance resolution must be a power of two per axis")
    folder = Path(directory).resolve()
    prefix = uuid4().hex[:12] + "_"
    args = ["render", "--input", path, "--input-graph", selected["id"],
            "--output-path", folder, "--output-format", "png",
            "--output-name", prefix + "{outputNodeName}"]
    if options.get("engine"):
        args += ["--engine", options["engine"]]
    if preset:
        args += ["--use-preset", preset]
    kinds = {item["id"]: item["type"] for item in selected["inputs"]}
    if "$outputsize" in kinds:
        values["$outputsize"] = [n.bit_length() - 1 for n in size]
    for name, value in values.items():
        if name not in kinds or "@" in name:
            raise ValueError(f"Unknown Substance input {name!r}")
        if kinds[name] == "IMAGE":
            args += ["--set-entry", f"{name}@{Path(value).resolve(strict=True)}"]
        else:
            args += ["--set-value", f"{name}@{_value(name, kinds[name], value)}"]
    for output in selected["outputs"]:
        if re.search(r"[/\\:]", output["id"]):
            raise ValueError(f"Unsafe output identifier {output['id']!r}")
    folder.mkdir(parents=True, exist_ok=True)
    _run(executable, args, options.get("timeout", 600))
    maps = {}
    from .usage import resolve
    reserved = {output["usage"] for output in selected["outputs"]}
    for output in selected["outputs"]:
        file = folder / (prefix + output["id"] + ".png")
        if file.is_file() and file.stat().st_size:
            usage = output["usage"]
            key = usage
            if key in maps:
                key = output["id"]
                suffix = 2
                while key in reserved or key in maps or resolve(key) is not None:
                    key = f"{output['id']}_{suffix}"
                    suffix += 1
            maps[key] = str(file)
    if not maps:
        raise RuntimeError(f"sbsrender produced no PNG maps for {selected['id']}")
    return maps
