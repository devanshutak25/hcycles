# SPDX-License-Identifier: Apache-2.0
"""Shared normal, bump and displacement fallback for renderer readers."""
import re

from .graph import Link, Node
from .translate import pick


def _token(value):
    return re.sub("[^a-z0-9]", "", str(value).lower())


def _enabled(value):
    return str(value).lower() not in ("", "0", "0.0", "false", "off", "no", "none")


def map_node(key, node, inputs, out):
    """Return a canonical Node, adding upstream arithmetic only when needed."""
    op = _token(re.sub(r"::[0-9.]+$", "", node.op.lower()))
    prefix = next((p for p in ("shadernode", "redshift", "cycles", "arnold", "mtlx",
                                "renderman", "karma", "octane", "vray", "rs", "ai", "nd")
                   if op.startswith(p)), "")
    name = op[len(prefix):]
    if prefix == "nd":
        name = re.sub(r"(?:float|vector3)?(?:displacementshader|vector3|float)$", "", name)
    if name not in {"normalmap", "pxrnormalmap", "bump", "bumpmap", "bump2d", "bump3d",
                    "pxrbump", "displacement", "vectordisplacement", "pxrdisplace"}:
        return None

    def get(*names, default=None):
        return pick(inputs, *names, default=default)

    def warn(message):
        out.note("approximated", key, message)

    def flag(*names, default=False):
        value = get(*names, default=default)
        if isinstance(value, Link):
            warn(f"Linked {names[0]} switch replaced with {default}")
            return default
        return _enabled(value)

    def add(suffix, op, values, kind, meta=None):
        stem = f"{key}__{suffix}"
        candidate = stem
        i = 1
        while candidate in out.nodes:
            candidate = f"{stem}_{i}"
            i += 1
        return out.add(candidate, op, values, kind, meta)

    def math(op, a, b, kind="float"):
        if not isinstance(a, Link) and not isinstance(b, Link):
            if isinstance(a, tuple) or isinstance(b, tuple):
                return tuple(math(op, x, y) for x, y in zip(
                    a if isinstance(a, tuple) else (a,) * 3,
                    b if isinstance(b, tuple) else (b,) * 3))
            if op == "multiply":
                return a * b
            if op == "subtract":
                return a - b
            return a + b
        if kind != "float" and isinstance(b, (float, int)):
            b = (b,) * 3
        return add(op, op, {"in1": a, "in2": b}, kind)

    def rgb(value):
        return isinstance(value, tuple) or (
            isinstance(value, Link) and value.output != "alpha" and
            value.node in out.nodes and out.nodes[value.node].kind in ("color", "vector"))

    def scalar(value):
        if not rgb(value):
            return value
        warn("Using the red channel for scalar height")
        if isinstance(value, tuple):
            return value[0]
        return add("height", "extract", {"in": value, "index": 0}, "float")

    cycles = prefix in ("cycles", "shadernode")
    rs = prefix in ("redshift", "rs")
    mode = _token(get("inputType", default=0))
    normal = name in ("normalmap", "pxrnormalmap")
    if name == "bumpmap":
        normal = mode in ("1", "2", "normal", "normalmap", "tangent", "tangentspacenormal",
                          "object", "objectspacenormal")
        if not normal and mode not in ("0", "height", "heightfield", "bump"):
            warn("Unknown bump input type interpreted as height")
    space = _token(get("space", "vectorSpace", default=""))
    if normal:
        value = get("in", "input", "color", "inputRGB", "map", "texMap", "texture")
        if value is None:
            value = get("tex0", "filename", "file")
        if isinstance(value, str) and value:
            value = add("image", "image", {"file": value}, "color", {"colorspace": "raw"})
            warn("Using default UVs and sampling for the embedded normal texture")
        if value is None or isinstance(value, str):
            out.note("unsupported", key, "Missing normal map input")
            return None
        if (space not in ("", "0", "tangent", "tangentspace", "uvtangent")
                or mode in ("2", "object", "objectspacenormal")
                or not flag("tangentSpace", default=True)):
            warn("Non-tangent normal interpreted in tangent space")
        if any(get(k) not in (None, "", (0, 0, 0)) for k in ("normal", "tangent", "bitangent", "uvMap")):
            warn("Custom normal basis or UV set omitted")
        if _token(get("order", default="XYZ")) != "xyz":
            warn("Normal channel order interpreted as XYZ")
        signed = flag("unbiasedNormalMap", "signed") or not flag("colorToSigned", default=True)
        flips = [flag("flip" + c, "invert" + c) for c in "xyz"]
        if _token(get("convention", "format")) in ("directx", "dx", "1"):
            flips[1] = not flips[1]
        if signed or any(flips):
            factor = 0.5 if signed else 1.0
            gain = tuple(-factor if f else factor for f in flips)
            bias = tuple(0.5 if signed else float(f) for f in flips)
            value = math("add", math("multiply", value, gain, "color"), bias, "color")
        return Node("normalmap", {"in": value, "scale": get("scale", "strength", "bumpScale",
                    "intensity", default=1.0)}, "vector", dict(node.meta))

    if rs and any(get(k, default=d) != d for k, d in (
            ("oldrange_min", 0), ("oldrange_max", 1), ("newrange_min", 0), ("newrange_max", 1))):
        warn("Custom Redshift range remapping omitted")
    base = get("normal", "inputN", "baseNormal")
    if name in ("bump", "bumpmap", "bump2d", "bump3d", "pxrbump"):
        height = get("height", "bumpMap", "input", "in", "inputBump", "bumpValue", "map", "texture")
        if height is None or isinstance(height, str):
            out.note("unsupported", key, "Missing numeric bump height")
            return None
        scale = get("scale", "distance", "bumpHeight", "bumpScale", "bumpDepth", "amount",
                    default=0.1 if cycles else 1.0)
        strength = get("strength", default=1.0)
        if strength != 1:
            if cycles:
                warn("Bump strength folded into distance")
            scale = math("multiply", scale, strength)
        if name == "bump3d":
            warn("3D bump approximated with height derivatives")
        if flag("invert", "invertBump", "reverse"):
            scale = math("multiply", scale, -1.0)
        values = {"height": scalar(height), "scale": scale}
        if base not in (None, (0, 0, 0)):
            values["normal"] = base
        return Node("bump", values, "vector", dict(node.meta))

    vector = (name == "vectordisplacement" or "vector" in _token(get("signature", "type"))
              or op.startswith("nddisplacementvector3"))
    if rs:
        encoding = _token(get("mapEncoding", default=2))
        vector |= encoding in ("0", "vector", "vectordisplacement")
        if encoding not in ("0", "2", "vector", "vectordisplacement", "height", "scalar"):
            warn("Unknown Redshift displacement encoding interpreted as height")
    value = get("vector" if vector else "height", "displacement", "texMap", "dispScalar",
                "input", "in", "map", "texture", "vector")
    if value is None or isinstance(value, str):
        out.note("unsupported", key, "Missing numeric displacement input")
        return None
    if (not rs and not cycles and get("height", "dispScalar") is None
            and not op.startswith("nddisplacementfloat")
            and _token(get("signature")) not in ("default", "float")):
        vector |= rgb(value)
    if vector and not rgb(value):
        warn("Replicating scalar displacement across XYZ")
        value = (add("xyz", "combine3", dict.fromkeys(("in1", "in2", "in3"), value), "vector")
                 if isinstance(value, Link) else (value,) * 3)
    if not vector:
        value = scalar(value)
    if base not in (None, (0, 0, 0)):
        warn("Custom displacement normal omitted")
    if space not in ("", "object", "objectspace") or (vector and (rs or (cycles and not space))):
        warn("Displacement interpreted in object space without a basis transform")
    mid = get("midlevel", "midpoint", "zeroValue", default=0.5 if cycles and not vector else 0.0)
    if mid != 0:
        if vector and isinstance(mid, Link):
            mid = add("midlevel", "combine3", dict.fromkeys(("in1", "in2", "in3"), mid), "vector")
        value = math("subtract", value, mid, "vector" if vector else "float")
    meta = dict(node.meta)
    if vector:
        meta["vector_displacement"] = True
    return Node("displacement", {"displacement": value, "scale": get("scale", "dispAmount",
                "amount", "strength", default=1.0)}, "displacement", meta)
