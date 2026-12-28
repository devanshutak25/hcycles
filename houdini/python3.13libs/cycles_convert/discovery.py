# SPDX-License-Identifier: Apache-2.0
"""Read reachable Houdini VOP and USD Shade networks without editing the source."""
from .graph import Graph, Link

_TERMINALS = ("surface", "displacement", "volume")
_OUTPUTS = {"suboutput", "subnetconnector", "redshift_material", "arnold_material",
            "octane_material", "redshift_usd_material"}
_WRAPPERS = _OUTPUTS | {"mtlxsurfacematerial", "mtlxvolumematerial", "collect"}


def _kind(dtype):
    name = str(dtype).lower()
    if name in _TERMINALS:
        return name
    if name in ("float", "double", "half", "int", "bool"):
        return "float"
    if name in ("string", "asset", "token"):
        return "string"
    if name.startswith(("vector", "normal", "point", "float3", "float2", "texcoord")):
        return "vector"
    return "color"


def _store(graph, key, inputs, name, value):
    if isinstance(value, (str, float, int, Link)):
        inputs[name] = value
    elif isinstance(value, tuple) and len(value) == 3 and all(
            isinstance(v, (float, int)) for v in value):
        inputs[name] = value
    elif value is not None:
        graph.note("unsupported", key, f"Cannot represent value of {name} in material graph")


def _parms(node, graph):
    import hou
    types = hou.parmTemplateType
    result = {}
    for parm in node.parmTuples():
        t = parm.parmTemplate().type()
        if t not in (types.String, types.Menu, types.Int, types.Float, types.Toggle):
            if t == types.Ramp:
                graph.note("unsupported", node.path(), f"Ramp {parm.name()} requires baking")
            continue
        try:
            if t == types.String:
                try:
                    value = parm[0].unexpandedString()
                    if "`" in value:
                        value = parm[0].evalAsString()
                except hou.OperationFailed:
                    value = parm[0].evalAsString()
            elif t == types.Menu:
                value = parm[0].evalAsString()
            else:
                value = parm.eval()
                if len(value) == 1:
                    value = value[0]
                elif len(value) != 3 and parm.isAtDefault():
                    continue
            _store(graph, node.path(), result, parm.name(), value)
        except hou.Error as exc:
            graph.note("unsupported", node.path(), f"Cannot read {parm.name()} ({exc})")
    # Overloaded MaterialX nodes keep inactive defaults alongside the active tuple.
    for name in node.inputNames():
        active = f"{name}_{result.get('signature', 'default')}"
        if active in result:
            result[name] = result[active]
    return result


def _wires(node):
    names = node.inputNames()
    for wire in node.inputConnections():
        source = wire.inputNode()
        if source is not None:
            yield names[wire.inputIndex()], source, wire.outputIndex()


def _snapshot(graph, roots):
    try:
        from .animation import capture
    except ImportError:
        capture = None
    pending = list(roots)
    while pending:
        node = pending.pop()
        key = node.path()
        if key in graph.nodes:
            continue
        inputs = _parms(node, graph)
        meta = dict(path=key, position=list(node.position()), color=list(node.color().rgb()))
        if capture:
            try:
                animation = capture(node)
                if animation:
                    meta["animation"] = animation
            except Exception as exc:
                graph.note("unsupported", key, f"Animation capture failed ({exc})")
        for name, source, index in _wires(node):
            inputs[name] = Link(source.path(), source.outputNames()[index])
            pending.append(source)
        dtype = next(iter(node.outputDataTypes()), "color")
        graph.add(key, node.type().name(), inputs, _kind(dtype), meta)


def _op(node):
    return node.type().nameComponents()[2]


def _material(anchor):
    graph = Graph(anchor.name(), meta={"path": anchor.path()})
    roots = {}
    seen = set()

    def follow(node, index=None, socket=""):
        if (node, index, socket) in seen:
            return
        seen.add((node, index, socket))
        op = _op(node)
        if op in _WRAPPERS:
            for name, source, output in _wires(node):
                if name.lower().startswith("backsurface"):
                    graph.note("unsupported", node.path(), "Separate back surface")
                else:
                    follow(source, output, name)
            return
        if op in ("subnet", "materialbuilder") or op.endswith(("materialbuilder", "material_builder")):
            for child in node.children():
                if _op(child) in _OUTPUTS:
                    follow(child)
                elif _op(child) == "output" and child.inputConnections():
                    follow(child, 0)
            return
        types = node.outputDataTypes()
        if index is None:
            # A direct Principled/Preview shader also advertises a displacement
            # socket. Only emit that socket when the material actually wires it.
            index = next((types.index(t) for t in _TERMINALS if t in types), 0)
        dtype = types[index] if types else ""
        terminal = next((t for t in _TERMINALS if socket.lower().startswith(t)), dtype)
        if terminal not in _TERMINALS:
            if dtype in ("material", "bsdf", "shader") or (not socket and node.isMaterialFlagSet()):
                terminal = "surface"
            else:
                graph.note("unsupported", node.path(), f"Unknown terminal {socket} ({dtype})")
                return
        link = Link(node.path(), node.outputNames()[index] if types else "out")
        if terminal in graph.outputs and graph.outputs[terminal] != link:
            # A builder may also publish a universal USD preview fallback.
            previous = roots[terminal]
            if _op(previous) == "usdpreviewsurface" and op != "usdpreviewsurface":
                graph.note("info", previous.path(), f"Skipped preview {terminal}")
            else:
                graph.note("unsupported", node.path(), f"Additional {terminal} terminal")
                return
        graph.outputs[terminal] = link
        roots[terminal] = node

    follow(anchor)
    if graph.outputs:
        _snapshot(graph, roots.values())
        return graph.validate()


def sources(nodes=None):
    """Discover materials in order. None uses selection, '/' scans the scene."""
    import hou
    if nodes is None:
        nodes = hou.selectedNodes()
    elif isinstance(nodes, (str, hou.Node)):
        nodes = [nodes]
    result = []
    visited = set()
    emitted = set()
    vop = hou.vopNodeTypeCategory()

    def emit(anchor, graph):
        if graph:
            key = (anchor, tuple(sorted(graph.outputs.items())))
            if key not in emitted:
                emitted.add(key)
                result.append((anchor, graph))

    def visit(node):
        if node is None or node in visited:
            return
        visited.add(node)
        if node.type().category() == vop:
            anchor = node
            while anchor.parent().type().category() == vop:
                anchor = anchor.parent()
            if anchor != node:
                graph = _material(anchor)
                if graph and (node.path() in graph.nodes or _op(node) in _OUTPUTS):
                    emit(anchor, graph)
                    return
            users = [user for user in node.outputs() if _op(user) in _WRAPPERS]
            if users and anchor == node:
                for user in users:
                    visit(user)
            else:
                emit(anchor, _material(node))
        elif node.childTypeCategory() == vop:
            for child in node.children():
                if (child.isMaterialFlagSet() or _op(child) in _WRAPPERS or _op(child) == "subnet"
                        or any(t in _TERMINALS for t in child.outputDataTypes())) and not child.outputs():
                    visit(child)
        elif node.isNetwork() and not node.isLockedHDA():
            for child in node.children():
                visit(child)

    for item in nodes:
        visit(hou.node(item) if isinstance(item, str) else item)
    return result


def read_usd(material, context=None):
    """Read one render context, following forwarding ports through NodeGraphs."""
    from pxr import Sdf, UsdShade
    if not isinstance(material, UsdShade.Material):
        material = UsdShade.Material(material)
    if not material:
        raise ValueError("Expected a USD Shade material")
    path = str(material.GetPath())
    graph = Graph(str(material.GetPrim().GetName()), meta={"path": path})
    contexts = {}
    for port in material.GetOutputs():
        prefix, _, terminal = port.GetBaseName().rpartition(":")
        if terminal in _TERMINALS and port.GetAttr().HasAuthoredConnections():
            contexts.setdefault(prefix, {})[terminal] = port
    if context is None and contexts:
        # Prefer known renderer outputs over a generated universal preview.
        native = {"arnold", "redshift", "octane", "ri", "renderman", "vray", "moonray",
                  "karma", "mtlx", "cycles", "mdl", "3delight"}
        context = min(contexts, key=lambda c: ("surface" not in contexts[c], c.lower() not in native, c))
    context = context or ""
    if context not in contexts:
        raise ValueError(f"No connected terminals for context {context!r} on {path}")
    graph.meta["context"] = context
    if len(contexts) > 1:
        graph.note("info", path, f"Reading {context or 'universal'} context from {sorted(contexts)}")

    def resolve(port, chain=(), kind=None):
        attr = port.GetAttr()
        key = str(attr.GetPath())
        if key in chain:
            raise ValueError(f"USD forwarding cycle at {key}")
        connections, invalid = port.GetConnectedSources()
        if invalid:
            graph.note("unsupported", key, f"Invalid connections {invalid}")
        if not connections:
            if attr.GetNumTimeSamples():
                graph.note("unsupported", key, "Only the USD default value is read")
            value = attr.Get()
            if isinstance(value, Sdf.AssetPath):
                if value.resolvedPath:
                    return value.resolvedPath
                layers = attr.GetPropertyStack()
                if layers and layers[0].layer.realPath and value.path.startswith(("./", "../")):
                    return Sdf.ComputeAssetPathRelativeToLayer(layers[0].layer, value.path)
                return value.path
            if type(value).__name__ in ("Vec3f", "Vec3d", "Vec3h", "Vec3i"):
                return tuple(value)
            return value
        if len(connections) > 1:
            graph.note("unsupported", key, "Only the first connection is supported")
        edge = connections[0]
        source, name = edge.source, edge.sourceName
        if edge.sourceType == UsdShade.AttributeType.Input:
            return resolve(source.GetInput(name), chain + (key,), kind)
        output = source.GetOutput(name)
        prim = source.GetPrim()
        if prim.IsA(UsdShade.NodeGraph):
            return resolve(output, chain + (key,), kind)
        shader = UsdShade.Shader(prim)
        ident = str(prim.GetPath())
        if ident not in graph.nodes:
            op = shader.GetIdAttr().Get() if shader else None
            if not op and shader:
                from .readers.mdl import shader_id
                op = shader_id(shader)
            if not op:
                graph.note("unsupported", ident, "Shader has no info:id")
            graph.add(ident, op or str(prim.GetTypeName()) or "unknown",
                      kind=kind or _kind(output.GetTypeName()), meta={"path": ident})
            node = graph.nodes[ident]
            for inp in source.GetInputs():
                _store(graph, ident, node.inputs, inp.GetBaseName(), resolve(inp))
                space = inp.GetAttr().GetColorSpace()
                if space:
                    node.meta["colorspace"] = space
        return Link(ident, name)

    for terminal, port in contexts[context].items():
        value = resolve(port, kind=terminal)
        if isinstance(value, Link):
            node = graph.nodes[value.node]
            if node.op.lower() == "redshift_usd_material":
                for socket, link in node.inputs.items():
                    if socket.lower() in _TERMINALS and isinstance(link, Link):
                        graph.outputs[socket.lower()] = link
                    elif isinstance(link, Link):
                        graph.note("unsupported", value.node, f"Unused Redshift terminal {socket}")
            else:
                graph.outputs[terminal] = value
        else:
            graph.note("unsupported", path, f"Unresolved {terminal} terminal")
    return graph.validate()
