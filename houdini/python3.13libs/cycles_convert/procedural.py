# SPDX-License-Identifier: Apache-2.0
"""Shared procedural mappings and explicit host-independent UV preview baking."""

import math
import operator
from pathlib import Path
import re
import struct
import zlib

from .graph import Link, Node
from .translate import pick


_BINARY = {"add": operator.add, "subtract": operator.sub, "multiply": operator.mul,
           "divide": operator.truediv, "power": math.pow}
_NOISE = {"noise", "noise3d", "noisetexture", "texnoise", "shadernodetexnoise",
          "unifiednoise", "turbnoise", "aanoise", "fractal3d", "fractalnoise"}
_CHECKER = {"checker", "checkerboard", "checkertexture", "texchecker", "shadernodetexchecker"}


def _token(name):
    return re.sub("[^a-z0-9]", "", str(name).lower())


def _helper(out, key, suffix, op, inputs, kind, meta=None):
    name = f"{key}__{suffix}"
    while name in out.nodes:
        name += "_"
    return out.add(name, op, inputs, kind, meta)


def map_node(key, node, inputs, out):
    """Map common VOP, MaterialX and Cycles sockets after translating upstream links."""
    name = re.sub(r"::[0-9.]+$", "", node.op).split(":")[-1].lower()
    name = re.sub(r"^nd_(.+)_(float|color3|vector3)$", r"\1", name)
    op = _token(name).removeprefix("mtlx").removeprefix("cycles")
    kind = node.kind

    def get(*names, default=None):
        return pick(inputs, *names, default=default)

    def result(operation, values):
        return Node(operation, values, kind, dict(node.meta))

    if op in _NOISE | _CHECKER:
        checker = op in _CHECKER
        position = get("position", "vector", "pos", "P", "texcoord", "uv")
        scale = get("scale", "frequency", "freq", default=5.0 if checker or "tex" in op else 1.0)
        if scale != 1 or checker:
            if position is None:
                position = _helper(out, key, "uv", "texcoord", {"index": 0}, "vector")
                out.note("approximated", key, "Using UV0 for implicit procedural coordinates")
            if scale != 1:
                position = _helper(out, key, "frequency", "multiply",
                                   {"in1": position, "in2": scale}, "vector")
        values = {}
        if position is not None:
            values["position"] = position
        if checker:
            # Preserve both editable colors. The UV baker replaces just the mask.
            mask = _helper(out, key, "checker", "noise3d",
                           {**values, "amplitude": 0.5, "pivot": 0.5},
                           "float", {"pattern": "checker",
                                     "animated_source": bool(node.meta.get("animation"))})
            out.note("approximated", key, "Checker uses a noise mask until UV baking is enabled")
            return result("mix", {"fg": get("color1", "colorA", default=(0.8,)*3),
                                  "bg": get("color2", "colorB", default=(0.2,)*3), "mix": mask})
        native = op == "noise3d"
        values.update(amplitude=get("amplitude", "amp", default=1.0 if native else 0.5),
                      pivot=get("pivot", "bias", default=0.0 if native else 0.5))
        if not native or get("detail", "distortion", "octaves", "offset") is not None:
            out.note("approximated", key, "Using noise3d without source-specific fractal or offset controls")
        return result("noise3d", values)

    math_node = op in {"math", "vectormath", "shadernodemath", "shadernodevectormath"}
    if math_node:
        kind = "vector" if "vector" in op else "float"
        op = _token(get("math_type", "operation", "vector_math_type", "type"))
        if op not in _BINARY:
            return None
    if op in _BINARY:
        first = get("in1", "a", "input1", "value", "vector", "value1", "vector1", "base")
        second = get("in2", "b", "input2", "value2", "vector2", "value_001", "vector_001", "exponent")
        if second is None and get("value", "vector") is not None:
            second = get("value1", "vector1")
        if first is None or second is None:
            return None
        values = {"in1": first, "in2": second}
        if math_node and get("use_clamp", "clamp") in (True, "true", "on", "1"):
            return result("clamp", {"in": _helper(out, key, op, op, values, kind),
                                    "low": 0.0, "high": 1.0})
        return result(op, values)
    if op in {"mix", "lerp", "mixrgb"}:
        if _token(get("blend_type", "blend", default="mix")) != "mix":
            return None
        fg = get("fg", "b", "color2", "in2")
        bg = get("bg", "a", "color1", "in1")
        if fg is not None and bg is not None:
            return result("mix", {"fg": fg, "bg": bg, "mix": get("mix", "fac", "factor", "bias", default=0.5)})
    if op in {"constant", "value", "rgb", "shadernodevalue", "shadernodergb"}:
        value = get("value", "color", "val", "const", "rgb")
        if value is not None:
            if op.endswith("value"):
                kind = "float"
            return result("constant", {"value": value})
    if op in {"clamp", "invert"}:
        value = get("in", "input", "value", "color")
        if value is None:
            return None
        if op == "invert":
            if get("fac", "factor", default=1) != 1 or get("amount", default=1) != 1:
                return None
            return result(op, {"in": value})
        return result(op, {"in": value, "low": get("low", "min", default=0.0),
                           "high": get("high", "max", default=1.0)})
    if op in {"texcoord", "uvcoord", "texturecoordinate"}:
        return Node("texcoord", {"index": get("index", default=0)}, "vector", dict(node.meta))
    return None


def _noise(x, y, z):
    """Deterministic, smoothly interpolated signed lattice values."""
    i, j, k = math.floor(x), math.floor(y), math.floor(z)
    u, v, w = (t*t*(3-2*t) for t in (x-i, y-j, z-k))

    def corner(a, b, c):
        h = (a*73856093 ^ b*19349663 ^ c*83492791) & 0xffffffff
        h = ((h ^ (h >> 16)) * 0x45d9f3b) & 0xffffffff
        return (h ^ (h >> 16)) / 2147483647.5 - 1

    def row(b, c):
        return (1-u)*corner(i, b, c) + u*corner(i+1, b, c)

    def plane(c):
        return (1-v)*row(j, c) + v*row(j+1, c)

    return (1-w)*plane(k) + w*plane(k+1)


def _triple(value):
    return value if isinstance(value, tuple) else (value,)*3


def _compile(graph, value):
    """Compile only static literals and arithmetic over UV0."""
    if not isinstance(value, Link):
        if not isinstance(value, (tuple, float, int)):
            raise ValueError("non-numeric input")
        return lambda uv: value
    node = graph.nodes[value.node]
    if value.output != "out" or node.meta.get("animation"):
        raise ValueError(f"animated or non-default output at {value.node}")
    if node.op == "texcoord" and node.inputs.get("index", 0) == 0:
        return lambda uv: uv
    if node.op == "constant":
        return _compile(graph, node.inputs["value"])
    if node.op in _BINARY:
        a = _compile(graph, node.inputs["in1"])
        b = _compile(graph, node.inputs["in2"])
        fn = _BINARY[node.op]

        def evaluate(uv):
            x, y = a(uv), b(uv)
            if isinstance(x, tuple) or isinstance(y, tuple):
                return tuple(map(fn, _triple(x), _triple(y)))
            return fn(x, y)
        return evaluate
    raise ValueError(f"unsupported dependency {value.node} ({node.op})")


def _chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))


def _png(graph, node, size):
    if (node.kind not in ("float", "color") or node.meta.get("animation")
            or node.meta.get("animated_source")):
        raise ValueError("requires a static float or color")
    if node.inputs.keys() - {"position", "amplitude", "pivot"}:
        raise ValueError("unrecognized noise inputs")
    position = (_compile(graph, node.inputs["position"]) if "position" in node.inputs
                else lambda uv: uv)
    amp = _compile(graph, node.inputs.get("amplitude", 1.0))
    pivot = _compile(graph, node.inputs.get("pivot", 0.0))
    checker = node.meta.get("pattern") == "checker"
    channels = 1 if node.kind == "float" else 3
    pack = struct.Struct(">" + "H"*channels).pack
    stream = zlib.compressobj()
    data = bytearray()
    clipped = False
    for row in range(size):
        line = bytearray(b"\0")
        for col in range(size):
            uv = ((col+0.5)/size, 1-(row+0.5)/size, 0.0)
            x, y, z = position(uv)
            n = (2*(sum(map(math.floor, (x, y, z))) % 2)-1 if checker else _noise(x, y, z))
            a, p = amp(uv), pivot(uv)
            if channels == 1:
                samples = (n*a+p,)
            else:
                samples = tuple(n*s+t for s, t in zip(_triple(a), _triple(p)))
            if not all(map(math.isfinite, samples)):
                raise ValueError("non-finite sample")
            clipped |= min(samples) < 0 or max(samples) > 1
            line.extend(pack(*(round(65535*min(1, max(0, s))) for s in samples)))
        data.extend(stream.compress(line))
    data.extend(stream.flush())
    header = struct.pack(">IIBBBBB", size, size, 16, channels-1, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", data)
            + _chunk(b"IEND", b"")), clipped


def _save(directory, key, data):
    directory.mkdir(parents=True, exist_ok=True)
    stem = "bake_" + re.sub("[^A-Za-z0-9_-]", "_", key)[-72:]
    index = 0
    while True:
        path = directory / (stem + (f"_{index}" if index else "") + ".png")
        try:
            handle = path.open("xb")
        except FileExistsError:
            index += 1
            continue
        try:
            with handle:
                handle.write(data)
        except OSError:
            path.unlink(missing_ok=True)
            raise
        return path


def bake(graph, directory, resolution=512):
    """Replace supported noise nodes in place with exclusive, linear 16-bit PNGs."""
    if type(resolution) is not int or resolution < 1:
        raise ValueError("resolution must be a positive integer")
    graph.validate()
    directory = Path(directory).resolve()
    for key, node in graph.nodes.items():
        if node.op != "noise3d":
            continue
        try:
            data, clipped = _png(graph, node, resolution)
        except (KeyError, TypeError, ValueError, ArithmeticError) as error:
            graph.note("unsupported", key, f"Skipped UV bake: {error}")
            continue
        path = _save(directory, key, data)
        graph.nodes[key] = Node("image", {"file": path.as_posix()}, node.kind,
                                {**node.meta, "colorspace": "raw", "wrap_u": "periodic",
                                 "wrap_v": "periodic"})
        if clipped:
            graph.note("approximated", key, "Clipped out-of-range samples to [0, 1]")
        pattern = "checker" if node.meta.get("pattern") == "checker" else "grayscale value noise"
        graph.note("approximated", key, f"Sampled {pattern} over one UV0 tile at z=0")
        graph.note("baked", key, f"{resolution}x{resolution} UV bake: {path.as_posix()}")
    return graph
