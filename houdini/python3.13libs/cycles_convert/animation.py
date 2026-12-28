# SPDX-License-Identifier: Apache-2.0
"""Transfer editable Houdini curves and simple in-graph channel references."""

import json
import re

from .graph import Link

_CURVE = re.compile(r"(?:bezier|cubic|linear|constant|ease|easein|easeout|spline)\(\)")
_REFERENCE = re.compile(r"""(ch|chi|chs)\(\s*(['"])([\w./:-]+)\2\s*\)""")
_ALIASES = (
    ("base_color", "basecolor", "baseColor", "diffuse_color", "diffuseColor"),
    ("specular_roughness", "roughness", "rough", "specularRoughness", "refl_roughness"),
    ("metalness", "metallic", "base_metalness"),
    ("specular_IOR", "specular_ior", "ior", "specularIOR"),
    ("coat_IOR", "coat_ior"), ("coat", "coat_weight"),
    ("emission_color", "emitcolor", "emissionColor"),
    ("transmission", "transmission_weight"), ("subsurface", "subsurface_weight"),
    ("sheen", "sheen_weight"), ("file", "filename"),
)


def _component(parm):
    group = parm.tuple()
    name = group.name()
    node = parm.node()
    signature = node.parm("signature")
    if signature and name == "signature":
        raise ValueError("animated shader signature")
    if signature and name not in node.inputNames():
        port, _, suffix = name.rpartition("_")
        if port in node.inputNames() and suffix in signature.menuItems():
            if suffix != signature.evalAsString():
                raise ValueError("inactive shader input")
            name = port
    return dict(name=name, index=list(group).index(parm), size=len(group))


def _curve(data):
    if (data.get("language", "Hscript") != "Hscript"
            or not _CURVE.fullmatch(data.get("expression", "constant()"))
            or "value" not in data or "frame" not in data
            or any(type(v) not in (float, int, bool) for k, v in data.items()
                   if k not in ("expression", "language"))):
        raise ValueError("unsupported expression or keyframe")
    json.dumps(data, allow_nan=False)


def _capture(node, parm, keys):
    channel = _component(parm)
    frames = [k.asJSON(save_keys_in_frames=True) for k in keys]
    data = frames[0]
    ref = _REFERENCE.fullmatch(data.get("expression", "").strip())
    if ref and len(keys) == 1 and data.get("language") == "Hscript":
        path, _, name = ref[3].rpartition("/")
        owner = node.node(path) if path else node
        target = owner.parm(name) if owner else None
        if target is None:
            raise ValueError("unresolved channel reference")
        channel["reference"] = dict(_component(target), path=owner.path(), function=ref[1])
    else:
        for data in frames:
            _curve(data)
        channel["frames"] = frames
        channel["extrapolation"] = [parm.keyframeExtrapolation(b).name() for b in (True, False)]
    return channel


def capture(hou_node) -> dict:
    """Return JSON metadata keyed by component name. Defer diagnostics to apply."""
    result = {}
    for parm in hou_node.parms():
        try:
            keys = parm.keyframes()
            if keys:
                result[parm.name()] = _capture(hou_node, parm, keys)
            elif parm.isTimeDependent():
                result[parm.name()] = {"warning": "time-dependent parameter without keys"}
        except Exception as exc:
            result[parm.name()] = {"warning": str(exc)}
    return result


def _resolve(node, spec, shader):
    name = spec["name"]
    if not re.fullmatch(r"\w+", name):
        raise ValueError("invalid parameter name")
    aliases = next((group for group in _ALIASES if name in group), ())
    signature = node.parm("signature")
    suffix = signature.evalAsString() if signature else "default"
    for port in dict.fromkeys((name, *aliases)):
        group = node.parmTuple(f"{port}_{suffix}") or node.parmTuple(port)
        if group is None:
            continue
        if any(isinstance(shader.inputs.get(n), Link) for n in (name, port, *aliases)):
            raise ValueError("input is connected")
        if len(group) != spec["size"] or not 0 <= spec["index"] < len(group):
            raise ValueError("incompatible tuple size")
        return group[spec["index"]]
    raise ValueError(f"no matching parameter for {name}")


def _restore(parm, channel):
    import hou

    keys = []
    for data in channel["frames"]:
        _curve(data)
        key = hou.Keyframe()
        key.fromJSON(data)
        keys.append(key)
    if not keys:
        raise ValueError("empty curve")
    modes = channel["extrapolation"]
    if any(mode not in ("Cycle", "CycleOffset", "Default", "Extend", "Hold", "Oscillate", "Slope")
           for mode in modes):
        raise ValueError("unsupported extrapolation")
    before, after = [getattr(hou.parmExtrapolate, mode) for mode in modes]
    parm.setKeyframes(keys)
    parm.setKeyframeExtrapolation(True, before)
    parm.setKeyframeExtrapolation(False, after)


def apply(graph, node_map):
    """Apply after building all nodes. Leave static fallbacks for skipped channels."""
    paths = {n.meta.get("path", key): key for key, n in graph.nodes.items()}
    references = {}
    for key, shader in graph.nodes.items():
        channels = shader.meta.get("animation", {})
        if not isinstance(channels, dict):
            graph.note("unsupported", key, "Invalid animation metadata")
            continue
        for name, channel in channels.items():
            try:
                if "warning" in channel:
                    raise ValueError(channel["warning"])
                if key not in node_map:
                    raise ValueError("destination node unavailable")
                parm = _resolve(node_map[key], channel, shader)
                if parm in references or parm.keyframes():
                    raise ValueError("destination already animated")
                if "reference" not in channel:
                    _restore(parm, channel)
                    continue
                ref = channel["reference"]
                other = paths.get(ref["path"])
                if other not in node_map:
                    raise ValueError("reference outside converted network")
                target = _resolve(node_map[other], ref, graph.nodes[other])
                references[parm] = (key, target, ref["function"])
            except Exception as exc:
                graph.note("unsupported", key, f"Animation {name} skipped ({exc})")

    for parm, (key, target, function) in references.items():
        try:
            seen = {parm}
            current = target
            while current in references:
                if current in seen:
                    raise ValueError("cyclic channel reference")
                seen.add(current)
                current = references[current][1]
            path = parm.node().relativePathTo(target.node()) + "/" + target.name()
            expression = f'{function}("{path}")'
            if not _REFERENCE.fullmatch(expression):
                raise ValueError("invalid channel reference")
            import hou
            parm.setExpression(expression, language=hou.exprLanguage.Hscript)
        except Exception as exc:
            graph.note("unsupported", key, f"Animation {parm.name()} skipped ({exc})")
