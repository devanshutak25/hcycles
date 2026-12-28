# SPDX-License-Identifier: Apache-2.0
"""Single-material MaterialX documents, independent of host and SDK bindings."""

from pathlib import Path
import xml.etree.ElementTree as ET

from .. import mtlx
from ..units import DISTANCES
from ..graph import Graph, Link, Node
from ..translate import translate


_PREFIX = "mtlx_xml:"
_KINDS = {"surfaceshader": "surface", "displacementshader": "displacement",
          "volumeshader": "volume", "vector2": "vector", "vector3": "vector",
          "color3": "color", "color4": "color", "float": "float", "string": "string"}


def matches(op):
    return op.startswith(_PREFIX)


def _literal(port, graph, key):
    value, typ = port.get("value"), port.get("type")
    if typ in ("filename", "string"):
        return value
    if typ == "float":
        return float(value)
    if typ == "integer":
        return int(value)
    if typ == "boolean" and value.lower() in ("true", "false", "0", "1"):
        return value.lower() in ("true", "1")
    if typ in ("color3", "vector3", "color4"):
        parts = tuple(map(float, value.split(",")))
        if len(parts) != int(typ[-1]):
            raise ValueError(f"Invalid {typ} at {key}")
        if len(parts) == 4 and parts[3] != 1:
            graph.note("approximated", key, "Dropped alpha from color4 literal")
        return parts[:3]
    graph.note("unsupported", key, f"Cannot read {typ} literal on {port.get('name')}")


def _named(elements):
    result = {}
    for element in elements:
        name = element.get("name")
        if not name or name in result:
            raise ValueError(f"Missing or duplicate MaterialX name {name!r}")
        result[name] = element
    return result


def load(path):
    """Read a raw graph. Resolve local nodegraph outputs and interface values."""
    root = ET.parse(path).getroot()
    if root.tag != "materialx":
        raise ValueError("Expected a MaterialX document")
    materials = root.findall("surfacematerial")
    if len(materials) > 1:
        raise ValueError("Expected a single MaterialX surface material")
    material = materials[0] if materials else None
    graph = Graph(material.get("name") if material is not None else Path(path).stem)
    groups = _named(g for g in root.findall("nodegraph") if not g.get("nodedef"))
    scopes = {"": root, **groups}
    interfaces = {s: _named(g.findall("input")) for s, g in scopes.items()}
    outputs = {s: _named(g.findall("output")) for s, g in scopes.items()}

    def read(port, scope, key, seen=()):
        if port is None or port in seen:
            raise ValueError(f"Missing or cyclic MaterialX reference at {key}")
        if "nodegraph" in port.attrib:
            group = port.get("nodegraph")
            ports = outputs.get(group, {})
            output = port.get("output")
            if not output and len(ports) == 1:
                output = next(iter(ports))
            return read(ports.get(output), group, key, seen + (port,))
        if "interfacename" in port.attrib:
            return read(interfaces[scope].get(port.get("interfacename")), scope, key, seen + (port,))
        if "nodename" in port.attrib:
            source = port.get("nodename")
            channel = port.get("channels", port.get("output", "out"))
            if channel not in ("out", "r", "g", "b", "a", "alpha", "rgb"):
                graph.note("unsupported", key, f"Unsupported MaterialX output {channel}")
                return None
            return Link(f"{scope}/{source}" if scope else source, channel)
        if "value" in port.attrib:
            return _literal(port, graph, key)

    for scope, group in scopes.items():
        if group.get("fileprefix"):
            graph.note("unsupported", scope, "MaterialX fileprefix is not applied")
        for element in group:
            if element.tag.endswith("}include"):
                graph.note("unsupported", scope, "External XML includes are not loaded")
            if element.tag in ("input", "output", "nodegraph", "surfacematerial") or not element.get("type"):
                continue
            name, typ = element.get("name"), element.get("type")
            if not name:
                raise ValueError(f"Unnamed MaterialX node {element.tag}")
            key = f"{scope}/{name}" if scope else name
            meta = {"mtlx_type": typ}
            if element.tag == "open_pbr_surface":
                meta["distance_units"] = {}
            inputs = {}
            for socket, port in _named(element.findall("input")).items():
                if element.tag == "displacement" and socket == "displacement" and port.get("type") == "vector3":
                    meta["vector_displacement"] = True
                if "distance_units" in meta and socket in DISTANCES:
                    source = interfaces[scope].get(port.get("interfacename"), port)
                    unit = port.get("unit") or source.get("unit")
                    if unit:
                        meta["distance_units"][socket] = unit
                if element.tag in ("mincomponent", "maxcomponent") and socket == "in":
                    meta["component_type"] = port.get("type")
                value = read(port, scope, key)
                if value is not None:
                    inputs[socket] = value
                if socket == "file":
                    space = port.get("colorspace") or element.get("colorspace")
                    if space:
                        meta["colorspace"] = space
            graph.add(key, _PREFIX + element.tag, inputs, _KINDS.get(typ, typ), meta)

    if material is not None:
        for name, port in _named(material.findall("input")).items():
            if name not in ("surfaceshader", "displacementshader"):
                graph.note("unsupported", graph.name, f"Unsupported material port {name}")
                continue
            value = read(port, "", graph.name)
            if isinstance(value, Link):
                graph.outputs[_KINDS[name]] = value
    else:
        for key, node in graph.nodes.items():
            if node.kind in ("surface", "displacement") and "/" not in key:
                if node.kind in graph.outputs:
                    raise ValueError(f"Ambiguous MaterialX {node.kind} output")
                graph.outputs[node.kind] = Link(key)
    if "surface" not in graph.outputs:
        raise ValueError("No connected MaterialX surface")
    return graph.validate()


def _map(key, node, inputs, out):
    if not matches(node.op):
        return None
    op = node.op.removeprefix(_PREFIX)
    if op == "mix" and node.kind == "surface":
        op = "mix_shader"
    source = inputs.get("in")
    if isinstance(source, Link):
        upstream = out.nodes[source.node]
        if op == "convert" and node.kind in ("color", "vector"):
            # Typed destinations reinsert the appropriate adapter during lowering.
            return source
        if op == "extract" and inputs.get("index") == 3 and upstream.op == "image":
            return Link(source.node, "alpha")
    result = Node(op, inputs, node.kind)
    definition = mtlx._definition(result, False, None)
    if not definition:
        return None
    if op == "image":
        for axis in "uv":
            mode = inputs.get(axis + "addressmode")
            if isinstance(mode, str):
                result.meta["wrap_" + axis] = inputs.pop(axis + "addressmode")
    for socket in set(inputs) - definition[2].keys():
        out.note("unsupported", key, f"Unsupported {op} input {socket}")
        del inputs[socket]
    return result


def convert(raw):
    return translate(raw, _map).validate()


def sample():
    graph = Graph("Paint")
    color = graph.add("albedo", _PREFIX + "image", {"file": "paint.exr"})
    graph.outputs["surface"] = graph.add("paint", _PREFIX + "standard_surface",
                                         {"base_color": color, "metalness": .2}, "surface")
    return graph


def _format(value):
    if isinstance(value, tuple):
        return ", ".join(map(str, value))
    return str(value).lower() if isinstance(value, bool) else str(value)


def write(graph, path):
    """Serialize the shared typed MaterialX lowering of a canonical graph."""
    shaders, mapped, terminals = mtlx._lower(graph)
    root = ET.Element("materialx", version="1.39")
    units = {shader.name: graph.nodes[key].meta.get("distance_units", {})
             for key, shader in mapped.items()}
    for shader in shaders:
        element = ET.SubElement(root, shader.op, name=shader.name, type=shader.result)
        for name, (typ, value) in shader.inputs.items():
            port = ET.SubElement(element, "input", name=name, type=typ)
            if name in units.get(shader.name, {}):
                port.set("unittype", "distance")
                port.set("unit", units[shader.name][name])
            if isinstance(value, mtlx._Shader):
                port.set("nodename", value.name)
            else:
                port.set("value", _format(value))
            if name == "file" and shader.colorspace:
                port.set("colorspace", shader.colorspace)
    for key in mapped:
        if graph.nodes[key].meta.get("animation"):
            graph.note("unsupported", key, "MaterialX XML export uses static values")
    name = mtlx._name(graph.name)
    if any(s.name == name for s in shaders):
        name += "_material"
    material = ET.SubElement(root, "surfacematerial", name=name, type="material")
    for terminal, shader in terminals.items():
        ET.SubElement(material, "input", name=terminal + "shader", type=shader.result, nodename=shader.name)
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    return str(path)
