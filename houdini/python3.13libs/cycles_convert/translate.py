# SPDX-License-Identifier: Apache-2.0
"""Translate the reachable part of a source graph once, preserving shared inputs."""
from copy import deepcopy
from .graph import Graph, Node, Link


def pick(inputs, *names, default=None):
    def clean(name):
        return "".join(c for c in name.lower() if c.isalnum())
    aliases = {clean(k): v for k, v in inputs.items()}
    for name in names:
        if name in inputs:
            return inputs[name]
        if clean(name) in aliases:
            return aliases[clean(name)]
    return default


def translate(raw, mapper):
    raw.validate()
    out = Graph(raw.name, notes=list(raw.notes), meta=deepcopy(raw.meta))
    memo = {}
    sockets = {}

    def visit(key, node):
        values = {}
        for name, value in node.inputs.items():
            if isinstance(value, Link):
                value = resolve(value)
                if value is None:
                    out.note("unsupported", key, f"Disconnected {name} because its source could not be converted")
                    continue
            values[name] = value
        result = mapper(key, node, values, out)
        if result is None:
            result = common(key, node, values, out)
        if isinstance(result, Node):
            result.meta = {**deepcopy(node.meta), **result.meta}
            result = out.add(key, result.op, result.inputs, result.kind, result.meta)
        if result is None:
            out.note("unsupported", key, f"No mapping for {node.op}")
        memo[key] = result
        return result

    def resolve(link):
        if link in sockets:
            return sockets[link]
        base = memo[link.node]
        if base is None:
            return None
        name = link.output.lower().split(":")[-1]
        # Multi-output readers can materialize just the requested socket.
        if callable(base):
            sockets[link] = base(name)
            return sockets[link]
        result = base
        source = out.nodes[base.node]
        if name in ("alpha", "outalpha", "outa", "a") and source.op == "image":
            result = Link(base.node, "alpha")
        elif (name in ("r", "g", "b", "outr", "outg", "outb", "outcolorr", "outcolorg", "outcolorb")
              and source.kind in ("color", "vector")):
            key = f"{base.node}__channel_{name}"
            while key in raw.nodes or key in out.nodes:
                key += "_"
            result = out.add(key, "extract", {"in": base, "index": "rgb".index(name[-1])}, "float")
        sockets[link] = result
        return result

    pending = list(raw.outputs.values())
    reachable = set()
    while pending:
        key = pending.pop().node
        if key not in reachable:
            reachable.add(key)
            pending.extend(v for v in raw.nodes[key].inputs.values() if isinstance(v, Link))
    for key, node in raw.topological():
        if key in reachable:
            visit(key, node)
    for terminal, link in raw.outputs.items():
        value = resolve(link)
        if value is not None:
            out.outputs[terminal] = value
    return out


def common(key, node, inputs, out):
    from . import layers, normals, procedural
    for module in (normals, layers, procedural):
        result = module.map_node(key, node, inputs, out)
        if result is not None:
            return result
    return None
