# SPDX-License-Identifier: Apache-2.0
"""Lower canonical graphs to typed MaterialX nodes for Houdini and USD."""

from dataclasses import dataclass, field
import re

from .graph import Link
from .units import scene_graph


def _name(value):
    return re.sub(r"^(?=\d)", "_", re.sub(r"[^A-Za-z0-9_]", "_", value)) or "material"


def _surface(scalars, colors, vectors, toggle):
    return {**dict.fromkeys(scalars.split(), "float"), **dict.fromkeys(colors.split(), "color3"),
            **dict.fromkeys(vectors.split(), "vector3"), toggle: "boolean"}


_SURFACES = {
    "standard_surface": _surface(
        "base diffuse_roughness metalness specular specular_roughness specular_IOR specular_anisotropy "
        "specular_rotation transmission transmission_depth transmission_scatter_anisotropy "
        "transmission_dispersion transmission_extra_roughness subsurface subsurface_scale "
        "subsurface_anisotropy sheen sheen_roughness coat coat_roughness coat_anisotropy coat_rotation "
        "coat_IOR coat_affect_color coat_affect_roughness thin_film_thickness thin_film_IOR emission",
        "base_color specular_color transmission_color transmission_scatter subsurface_color "
        "subsurface_radius sheen_color coat_color emission_color opacity",
        "coat_normal normal tangent", "thin_walled"),
    "open_pbr_surface": _surface(
        "base_weight base_diffuse_roughness base_metalness specular_weight specular_roughness "
        "specular_ior specular_roughness_anisotropy transmission_weight transmission_depth "
        "transmission_scatter_anisotropy transmission_dispersion_scale transmission_dispersion_abbe_number "
        "subsurface_weight subsurface_radius subsurface_scatter_anisotropy fuzz_weight fuzz_roughness "
        "coat_weight coat_roughness coat_roughness_anisotropy coat_ior coat_darkening thin_film_weight "
        "thin_film_thickness thin_film_ior emission_luminance geometry_opacity",
        "base_color specular_color transmission_color transmission_scatter subsurface_color "
        "subsurface_radius_scale fuzz_color coat_color emission_color",
        "geometry_normal geometry_coat_normal geometry_tangent geometry_coat_tangent", "geometry_thin_walled"),
}
_TYPES = {"float": "float", "color": "color3", "vector": "vector3", "string": "string"}
_WIDTH = {"color3": 3, "color4": 4, "vector2": 2, "vector3": 3}


@dataclass
class _Shader:
    name: str
    op: str
    signature: str
    result: str
    inputs: dict = field(default_factory=dict)
    colorspace: str = ""


def _definition(node, rgba, source_type):
    """Return NodeDef suffix, output type and input types."""
    op = node.op
    t = _TYPES.get(node.kind)
    if op in _SURFACES:
        return "surfaceshader", "surfaceshader", _SURFACES[op]
    if op == "mix_shader":
        return "surfaceshader", "surfaceshader", dict(fg="surfaceshader", bg="surfaceshader", mix="float")
    if op == "displacement":
        return "float", "displacementshader", dict(displacement="float", scale="float")
    if op == "texcoord":
        return "vector2", "vector2", dict(index="integer")
    if op in ("normalmap", "bump"):
        port = {"in": "vector3"} if op == "normalmap" else {"height": "float"}
        return ("float" if op == "normalmap" else "vector3"), "vector3", dict(port, scale="float", normal="vector3")
    if op in ("mincomponent", "maxcomponent") and t == "float":
        src = node.meta.get("component_type") or source_type or "color3"
        if src in ("color3", "vector3"):
            return src, "float", {"in": src}
        return None
    if op == "extract":
        src = source_type if source_type in _WIDTH else "color3"
        return src, "float", {"in": src, "index": "integer"}
    if op == "constant" and t:
        return t, t, dict(value=t)
    if t not in ("float", "color3", "vector3"):
        return None
    if op == "image":
        t = "color4" if rgba else t
        return t, t, dict(file="filename", default=t, texcoord="vector2", uaddressmode="string", vaddressmode="string")
    if op in ("add", "subtract", "multiply", "divide", "power"):
        return t, t, dict(in1=t, in2=t)
    if op == "mix":
        return t, t, dict(fg=t, bg=t, mix="float")
    if op == "invert":
        return t, t, {"in": t}
    if op == "clamp":
        return t, t, {"in": t, "low": t, "high": t}
    if op == "combine3" and t != "float":
        return t, t, dict(in1="float", in2="float", in3="float")
    if op == "noise3d":
        return t, t, dict(position="vector3", amplitude="float" if t == "float" else "vector3", pivot="float")


def _literal(value, t):
    if t in ("filename", "string"):
        if isinstance(value, str):
            return value
        raise ValueError
    if t in _WIDTH:
        if not isinstance(value, tuple):
            value = (value,) * 3
        return tuple(map(float, value[:_WIDTH[t]])) + ((1.,) if t == "color4" else ())
    if t == "boolean":
        return bool(int(value))
    return int(value) if t == "integer" else float(value)


def _lower(graph):
    graph.validate()
    shaders, mapped, adapters, terminals = [], {}, {}, {}
    needed = set(graph.outputs.values())
    ordered = []
    for key, node in reversed(list(graph.topological())):
        if Link(key) in needed or Link(key, "alpha") in needed:
            ordered.append((key, node))
            needed.update(v for v in node.inputs.values() if isinstance(v, Link))

    def create(key, op, sig, result, **inputs):
        name = _name(key.rsplit("/", 1)[-1])
        shader = _Shader(f"mx_{len(shaders)}_{name}", op, sig, result, inputs)
        shaders.append(shader)
        return shader

    def connect(link, want):
        if link.output not in ("out", "alpha"):
            graph.note("unsupported", link.node, f"Unknown MaterialX output {link.output}")
            return None
        src = mapped.get(link.node)
        if not src:
            return None
        got = src.result
        alpha = link.output == "alpha"
        if (link, want) in adapters:
            return adapters[link, want]
        if alpha:
            if got != "color4":
                return None
            if want != "float":
                src = connect(link, "float")
                got = "float"
        if got == want:
            return src
        if got in _WIDTH and want == "float":
            if not alpha and graph.nodes[link.node].kind != "float":
                graph.note("approximated", link.node, "Using the first component as a scalar")
            out = create("extract", "extract", got, want,
                         **{"in": (got, src), "index": ("integer", 3 if alpha else 0)})
        elif (got in _WIDTH or got == "float") and want in _WIDTH:
            out = create("convert", "convert", got + "_" + want, want, **{"in": (got, src)})
        else:
            return None
        adapters[link, want] = out
        return out

    for key, node in reversed(ordered):
        values = dict(node.inputs)
        upstream = values.get("in")
        src = mapped.get(upstream.node) if isinstance(upstream, Link) else None
        definition = _definition(node, Link(key, "alpha") in needed, src.result if src else None)
        if not definition:
            graph.note("unsupported", key, f"No MaterialX definition for {node.op} ({node.kind})")
            continue
        sig, result, ports = definition
        inputs = {}
        if node.op == "image":
            for axis in "uv":
                mode = node.meta.get("wrap_" + axis)
                if mode:
                    mode = {"repeat": "periodic", "black": "constant"}.get(mode, mode)
                    if mode in ("constant", "clamp", "periodic", "mirror"):
                        values[axis + "addressmode"] = mode
                    else:
                        graph.note("unsupported", key, f"Unknown {axis} wrap mode {mode}")
        for port, value in values.items():
            t = ports.get(port)
            if not t:
                graph.note("unsupported", key, f"No MaterialX {node.op} input {port}")
                continue
            if port == "index" and node.op == "extract" and not isinstance(value, Link):
                if not isinstance(value, (int, float)) or value not in range(_WIDTH[sig]):
                    graph.note("unsupported", key, f"Invalid {sig} component index {value}")
                    continue
            try:
                val = connect(value, t) if isinstance(value, Link) else _literal(value, t)
            except (TypeError, ValueError):
                val = None
            if val is None:
                graph.note("unsupported", key, f"Cannot supply {port} as {t}")
            else:
                inputs[port] = (t, val)
        op = "mix" if node.op == "mix_shader" else node.op
        shader = create(key, op, sig, result, **inputs)
        if op == "image":
            shader.colorspace = node.meta.get("colorspace") or ""
        mapped[key] = shader
    for terminal, link in graph.outputs.items():
        shader = connect(link, terminal + "shader")
        if shader:
            terminals[terminal] = shader
        else:
            graph.note("unsupported", link.node, f"Cannot write MaterialX {terminal} output")
    if not terminals:
        raise ValueError("No supported MaterialX outputs")
    return shaders, mapped, terminals


def _signature(shader):
    if shader.op == "convert":
        return shader.signature.replace("_", "")
    if shader.op == "extract" and shader.signature == "color3":
        return "default"
    if shader.op in _SURFACES or shader.op in ("bump", "normalmap", "displacement"):
        return "default"
    return "default" if shader.signature == "float" else shader.signature


def build(graph, parent, name=None, **options):
    """Build a new editable USD MaterialX Builder under a VOP network."""
    import voptoolutils

    graph = scene_graph(graph, options.get("meters_per_unit"))
    shaders, mapped, terminals = _lower(graph)
    builder = voptoolutils._setupMtlXBuilderSubnet(destination_node=parent, name="cycles_convert_mtlx")
    try:
        builder.setName(_name(name or graph.name + "_mtlx"), unique_name=True)
        for default in ("mtlxstandard_surface", "mtlxdisplacement"):
            builder.node(default).destroy()
        nodes = {}
        for shader in shaders:
            node = builder.createNode("mtlx" + shader.op, shader.name)
            nodes[shader.name] = node
            sig = _signature(shader)
            if node.parm("signature"):
                node.parm("signature").set(sig)
            if shader.colorspace:
                node.parm("filecolorspace").set(shader.colorspace)
            for port, (_, value) in shader.inputs.items():
                if isinstance(value, _Shader):
                    node.setNamedInput(port, nodes[value.name], 0)
                else:
                    parm = node.parmTuple(f"{port}_{sig}") or node.parmTuple(port)
                    if parm is None:
                        graph.note("unsupported", shader.name, f"Missing Houdini parameter {port}")
                        continue
                    parm.set(value if isinstance(value, tuple) else (value,))
        for terminal in ("surface", "displacement"):
            output = builder.node(terminal + "_output")
            if terminal in terminals:
                output.setInput(0, nodes[terminals[terminal].name])
            else:
                output.destroy()
        from .layout import finish
        finish(graph, builder, {k: nodes[s.name] for k, s in mapped.items()})
        return builder
    except Exception:
        builder.destroy()
        raise


def write_usd(graph, stage, path, **options):
    """Author mtlx terminals on a USD material, leaving other contexts intact."""
    from pxr import Sdf, UsdShade
    graph = scene_graph(graph, options.get("meters_per_unit"), stage)

    shaders, mapped, terminals = _lower(graph)
    types = Sdf.ValueTypeNames
    sdf = {"float": types.Float, "integer": types.Int, "boolean": types.Bool,
           "color3": types.Color3f, "color4": types.Color4f, "vector2": types.Float2,
           "vector3": types.Float3, "string": types.String, "filename": types.Asset,
           "surfaceshader": types.Token, "displacementshader": types.Token}
    mat = UsdShade.Material.Define(stage, path)
    outputs = {}
    for shader in shaders:
        child = mat.GetPath().AppendChild(shader.name)
        suffix = 0
        while stage.GetPrimAtPath(child):
            suffix += 1
            child = mat.GetPath().AppendChild(f"{shader.name}_{suffix}")
        node = UsdShade.Shader.Define(stage, child)
        node.CreateIdAttr(f"ND_{shader.op}_{shader.signature}")
        for port, (t, value) in shader.inputs.items():
            inp = node.CreateInput(port, sdf[t])
            if isinstance(value, _Shader):
                if not inp.ConnectToSource(outputs[value.name]):
                    raise ValueError(f"Cannot connect {child}.{port}")
            elif not inp.Set(Sdf.AssetPath(value) if t == "filename" else value):
                raise ValueError(f"Cannot set {child}.{port}")
            if port == "file" and shader.colorspace:
                inp.GetAttr().SetColorSpace(shader.colorspace)
        outputs[shader.name] = node.CreateOutput("out", sdf[shader.result])
    for terminal, shader in terminals.items():
        create = {"surface": mat.CreateSurfaceOutput, "displacement": mat.CreateDisplacementOutput}[terminal]
        if not create("mtlx").ConnectToSource(outputs[shader.name]):
            raise ValueError(f"Cannot connect MaterialX {terminal}")
    for key in mapped:
        if graph.nodes[key].meta.get("animation"):
            graph.note("unsupported", key, "USD MaterialX export uses static values")
    return mat
