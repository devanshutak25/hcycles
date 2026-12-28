# SPDX-License-Identifier: Apache-2.0

"""Host-independent material graphs. Socket names and node keys are opaque strings."""

from dataclasses import dataclass, field
from graphlib import CycleError, TopologicalSorter
from math import isfinite
from typing import Iterator


@dataclass(frozen=True)
class Link:
    node: str
    output: str = "out"


Value = float | int | bool | str | tuple[float, float, float] | Link
_CATEGORIES = ("approximated", "unsupported", "baked", "info")
_OUTPUTS = ("surface", "displacement", "volume")


@dataclass
class Node:
    op: str
    inputs: dict[str, Value] = field(default_factory=dict)
    kind: str = "color"
    meta: dict = field(default_factory=dict)


def _mapping(value, where):
    if not isinstance(value, dict) or not all(isinstance(k, str) for k in value):
        raise ValueError(f"{where} must be an object with string keys")
    return value


def _number(value):
    return type(value) is int or (type(value) is float and isfinite(value))


def _json_value(value):
    """Copy metadata without interpreting dictionaries as links."""
    if isinstance(value, dict):
        return {k: _json_value(v) for k, v in _mapping(value, "metadata").items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(v) for v in value]
    if value is None or isinstance(value, (bool, str)) or _number(value):
        return value
    raise ValueError(f"Invalid JSON metadata value {value!r}")


def _encode(value):
    if isinstance(value, Link):
        return {"node": value.node, "output": value.output}
    return list(value) if isinstance(value, tuple) else value


def _decode(value):
    if isinstance(value, dict):
        if set(value) not in ({"node"}, {"node", "output"}):
            raise ValueError(f"Invalid link {value!r}")
        return Link(**value)
    return tuple(value) if isinstance(value, list) else value


def _check_note(note):
    if (not isinstance(note, (tuple, list)) or len(note) != 3
            or note[0] not in _CATEGORIES or not all(isinstance(s, str) for s in note)):
        raise ValueError(f"Invalid graph note {note!r}")


@dataclass
class Graph:
    name: str
    nodes: dict[str, Node] = field(default_factory=dict)
    outputs: dict[str, Link] = field(default_factory=dict)
    notes: list[tuple[str, str, str]] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    def add(self, key: str, op: str, inputs: dict[str, Value] | None = None,
            kind: str = "color", meta: dict | None = None) -> Link:
        if key in self.nodes:
            raise ValueError(f"Duplicate node {key!r}")
        self.nodes[key] = Node(op, dict(inputs or {}), kind, dict(meta or {}))
        return Link(key)

    def note(self, category: str, node: str, message: str) -> None:
        entry = (category, node, message)
        _check_note(entry)
        self.notes.append(entry)

    def _source(self, link: Link, where: str) -> str:
        if not isinstance(link, Link) or not isinstance(link.node, str) or not isinstance(link.output, str):
            raise ValueError(f"Invalid link at {where}: {link!r}")
        if link.node not in self.nodes:
            raise ValueError(f"Broken link at {where}: missing node {link.node!r}")
        return link.node

    def topological(self) -> Iterator[tuple[str, Node]]:
        """Yield (key, node) once each, dependencies first, including disconnected nodes."""
        sorter = TopologicalSorter()
        for key, node in _mapping(self.nodes, "nodes").items():
            if not isinstance(node, Node) or not isinstance(node.op, str) or not isinstance(node.kind, str):
                raise ValueError(f"Invalid node {key!r}")
            sorter.add(key)
            for socket, value in _mapping(node.inputs, f"{key} inputs").items():
                if isinstance(value, Link):
                    sorter.add(key, self._source(value, f"{key}.{socket}"))
                elif isinstance(value, tuple) and len(value) == 3 and all(map(_number, value)):
                    continue
                elif not (isinstance(value, (str, bool)) or _number(value)):
                    raise ValueError(f"Invalid input at {key}.{socket}: {value!r}")
        for terminal, link in _mapping(self.outputs, "outputs").items():
            if terminal not in _OUTPUTS:
                raise ValueError(f"Unknown graph output {terminal!r}")
            self._source(link, terminal)
        try:
            for key in sorter.static_order():
                yield key, self.nodes[key]
        except CycleError as exc:
            raise ValueError("Graph cycle: " + " -> ".join(exc.args[1])) from exc

    def validate(self) -> "Graph":
        if not isinstance(self.name, str) or not isinstance(self.notes, list):
            raise ValueError("Expected a graph name string and a list of notes")
        for entry in self.notes:
            _check_note(entry)
        _mapping(self.meta, "graph metadata")
        for key, node in self.topological():
            _mapping(node.meta, f"{key} metadata")
        return self

    def to_dict(self) -> dict:
        self.validate()
        return {
            "name": self.name,
            "nodes": {
                key: {"op": node.op, "kind": node.kind, "meta": _json_value(node.meta),
                      "inputs": {k: _encode(v) for k, v in node.inputs.items()}}
                for key, node in self.nodes.items()
            },
            "outputs": {k: _encode(v) for k, v in self.outputs.items()},
            "notes": [list(entry) for entry in self.notes],
            "meta": _json_value(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Graph":
        _mapping(data, "graph")
        if "name" not in data:
            raise ValueError("Missing graph name")
        graph = cls(data["name"], meta=_json_value(_mapping(data.get("meta", {}), "meta")))
        for key, raw in _mapping(data.get("nodes", {}), "nodes").items():
            if "op" not in _mapping(raw, key):
                raise ValueError(f"Missing operator at {key!r}")
            inputs = _mapping(raw.get("inputs", {}), f"{key} inputs")
            meta = _mapping(raw.get("meta", {}), f"{key} metadata")
            graph.add(key, raw["op"], {k: _decode(v) for k, v in inputs.items()},
                      raw.get("kind", "color"), _json_value(meta))
        outputs = _mapping(data.get("outputs", {}), "outputs")
        graph.outputs = {k: _decode(v) for k, v in outputs.items()}
        notes = data.get("notes", [])
        if not isinstance(notes, list):
            raise ValueError("Expected a list of notes")
        for entry in notes:
            _check_note(entry)
            graph.notes.append(tuple(entry))
        return graph.validate()
