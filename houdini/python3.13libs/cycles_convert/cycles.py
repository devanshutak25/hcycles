# SPDX-License-Identifier: Apache-2.0
"""Compile a canonical graph once for the editable VOP and native USD targets."""

import re

from .graph import Link
from .units import scene_graph
from .materialx import COLOR_SPACES, Network
from .plan import BLACK, WHITE, Socket, as_color, kind


def _name(key):
    name = re.sub(r"[^A-Za-z0-9_]", "_", key.rsplit("/", 1)[-1]) or "shader"
    return "_" + name if name[0].isdigit() else name


# Non-zero MaterialX defaults. Network.standard_surface reads missing scalars as zero.
_STANDARD = dict(base=1., base_color=(.8,) * 3, specular=1., specular_color=WHITE,
                 specular_roughness=.2, specular_IOR=1.5, transmission_color=WHITE,
                 transmission_scatter=BLACK, subsurface_color=WHITE, subsurface_radius=WHITE,
                 subsurface_scale=1., sheen_color=WHITE, sheen_roughness=.3, coat_color=WHITE,
                 coat_roughness=.1, coat_IOR=1.5, thin_film_IOR=1.5, opacity=WHITE,
                 emission_color=WHITE)
_OPEN = frozenset("""
base_weight base_color base_metalness base_diffuse_roughness emission_luminance emission_color
emission_weight specular_weight specular_color specular_roughness specular_roughness_anisotropy
specular_ior specular_haze specular_haze_spread specular_retroreflectivity thin_film_weight
thin_film_thickness thin_film_ior transmission_weight transmission_color transmission_depth
transmission_scatter transmission_scatter_anisotropy transmission_dispersion_scale
transmission_dispersion_abbe_number subsurface_weight subsurface_color subsurface_radius
subsurface_radius_scale subsurface_scatter_anisotropy coat_weight coat_color coat_roughness
coat_roughness_anisotropy coat_ior coat_darkening fuzz_weight fuzz_color fuzz_roughness
geometry_opacity geometry_thin_walled geometry_normal geometry_tangent geometry_coat_normal
geometry_coat_tangent
""".split())


class _Compiler(Network):
    def __init__(self, graph, meters_per_unit=None, stage=None):
        graph = scene_graph(graph, meters_per_unit, stage)
        super().__init__({"name": graph.name, "nodes": {}})
        self.source = graph
        self.images = {}

    def value(self, ident, name, default=0.):
        self.used.add(name)
        return self.values.get(name, _STANDARD.get(name, default))

    def connected(self, ident, name):
        return name in self.values

    def resolve(self, link):
        if link.output == "alpha" and link.node in self.images:
            return Socket(self.images[link.node], "alpha", "float")
        socket = self.done[link.node]
        if link.output == "out":
            return socket
        if socket and link.output in ("r", "g", "b", "x", "y", "z"):
            return self.plan.channel(socket, "rgbxyz".index(link.output) % 3)
        self.source.note("unsupported", link.node, f"Unknown Cycles output {link.output}")

    def compile(self):
        graph = self.source.validate()
        pending = list(graph.outputs.values())
        active = set()
        while pending:
            key = pending.pop().node
            if key not in active:
                active.add(key)
                pending.extend(v for v in graph.nodes[key].inputs.values() if isinstance(v, Link))
        for key, node in graph.topological():
            if key not in active:
                continue
            self.values = {}
            self.used = set()
            for field, value in node.inputs.items():
                if isinstance(value, Link):
                    value = self.resolve(value)
                if value is not None:
                    self.values[field] = value
                else:
                    graph.note("unsupported", key, f"Disconnected {field}")
            self.done[key] = self.emit(key, node)
            if self.done[key]:
                for field in sorted(self.values.keys() - self.used):
                    graph.note("unsupported", key, f"Unused Cycles input {field}")
        for terminal, link in graph.outputs.items():
            socket = self.resolve(link)
            expected = "displacement" if terminal == "displacement" else "closure"
            if isinstance(socket, Socket) and socket.kind == expected and (
                    terminal != "volume" or graph.nodes[link.node].kind == "volume"):
                self.plan.outputs[terminal] = socket
            else:
                graph.note("unsupported", link.node, f"No Cycles {terminal} terminal")
        for label, reason in self.plan.not_carried:
            graph.note("unsupported", label, reason)
        if not self.plan.outputs:
            raise ValueError("No supported Cycles terminal")
        return self.plan

    def emit(self, key, node):
        op, name, p = node.op, _name(key), self.plan
        scalar = node.kind == "float"

        def get(field, default=None):
            self.used.add(field)
            return self.values.get(field, default)

        def add(t, output, dtype=node.kind, **parms):
            return Socket(p.add(t, name, **parms), output, dtype)

        if op == "standard_surface":
            self.nodes[key] = {"name": name}
            # The legacy mapping short-circuits inactive lobes and linked-only normals.
            for field in ("transmission_color", "transmission_scatter", "transmission_depth",
                          "transmission_scatter_anisotropy", "coat_anisotropy", "coat_rotation"):
                if self.values.get(field) == _STANDARD.get(field, 0.):
                    self.used.add(field)
            for field in ("normal", "coat_normal", "tangent"):
                if field in self.values and not isinstance(self.values[field], Socket):
                    if self.values[field] != BLACK:
                        self.source.note("unsupported", key, f"Requires a linked {field}")
            if "volume" in p.outputs and get("transmission_depth", 0):
                self.source.note("approximated", key, "Mixed transmission shares one interior")
            return Socket(self.standard_surface(key), "BSDF", "closure")
        if op == "open_pbr_surface":
            return add("open_pbr_bsdf", "BSDF", "closure",
                       **{k: get(k) for k in self.values if k in _OPEN})
        if op == "mix_shader":
            if get("bg") and get("fg"):
                return add("mix_closure", "closure", "closure", fac=get("mix", .5),
                           closure1=get("bg"), closure2=get("fg"))
            self.source.note("unsupported", key, "Shader mix needs both closures")
            return None
        if op == "texcoord":
            if get("index", 0) != 0:
                self.source.note("approximated", key, "Using the active UV set")
            return add("texture_coordinate", "UV", "vector")
        if op == "image":
            filename = get("file", "")
            if not isinstance(filename, str) or not filename:
                self.source.note("unsupported", key, "Image requires a file path")
                return None
            space = node.meta.get("colorspace") or ("raw" if scalar else "")
            modes = []
            for axis in ("wrap_u", "wrap_v"):
                mode = node.meta.get(axis, "periodic")
                if mode not in ("periodic", "mirror", "clamp", "repeat", "black"):
                    self.source.note("approximated", key, f"Using periodic instead of {mode}")
                    mode = "periodic"
                modes.append("periodic" if mode == "repeat" else mode)
            if "<UDIM>" in filename or "<UVTILE>" in filename:
                modes = ["clamp"] * 2
            color = add("image_texture", "color", "color", filename=filename,
                        colorspace=COLOR_SPACES.get(space.lower(), space), alpha_type="auto_scene_linear",
                        extension=modes[0], extension_t=modes[1], vector=get("texcoord"),
                        missing=as_color(get("default", BLACK)))
            self.images[key] = color.node
            return p.channel(color, 0, name + "_red") if scalar else color
        if op == "constant" and node.kind in ("float", "vector", "color"):
            value = get("value", 0.)
            if isinstance(value, Socket):
                return value
            return add("value", "value", value=value) if scalar else add(
                "color", "color", value=as_color(value))
        if op in ("multiply", "add", "subtract", "divide", "power", "invert", "clamp"):
            if op == "invert":
                op, a, b = "subtract", 1., get("in", 0.)
            elif op == "clamp":
                op, a, b = "maximum", p.minimum(get("in", 0.), get("high", 1.)), get("low", 0.)
            else:
                a, b = get("in1", 0.), get("in2", 1. if op in ("multiply", "divide", "power") else 0.)
            if scalar:
                return add("math", "value", math_type=op, value1=a, value2=b)
            return add("vector_math", "vector", math_type=op, vector1=as_color(a), vector2=as_color(b))
        if op == "mix":
            convert = float if scalar else as_color
            def operand(field):
                v = get(field, 0.)
                return v if isinstance(v, Socket) else convert(v)
            return add("mix_float" if scalar else "mix_color", "result", fac=get("mix", .5),
                       a=operand("bg"), b=operand("fg"), use_clamp=0)
        if op in ("mincomponent", "maxcomponent"):
            value = get("in", BLACK)
            result = p.component_extreme(value, op, name)
            return result if isinstance(result, Socket) else add("value", "value", "float", value=result)
        if op == "extract":
            i, value = get("index", 0), get("in", BLACK)
            if i in (0, 1, 2):
                return add("separate_color", "rgb"[int(i)], "float", color=as_color(value))
            self.source.note("unsupported", key, "Channel index must be 0, 1 or 2")
            return None
        if op == "combine3":
            return add("combine_color", "color", r=get("in1", 0.), g=get("in2", 0.), b=get("in3", 0.))
        if op == "normalmap":
            scale = get("scale", 1.)
            if scale != 1.:
                self.source.note("approximated", key, "Normal Map strength differs from XY scaling")
            return add("normal_map", "normal", "vector", color=get("in", (.5, .5, 1.)),
                       strength=scale, base="original")
        if op == "bump":
            return add("bump", "normal", "vector", height=get("height", 0.),
                       distance=get("scale", 1.), normal=get("normal"))
        if op == "displacement":
            p.settings["cycles_displacement_method"] = "both"
            height = get("displacement", 0.)
            # Image textures emit color even when the source requested scalar height.
            vector = node.meta.get("vector_displacement", False)
            if not vector and kind(height) != "float":
                self.source.note("approximated", key, "Using the red channel for scalar height")
                height = p.channel(height, 0, name + "_height")
            return add("vector_displacement" if vector else "displacement", "displacement",
                       "displacement", space="object", midlevel=0., scale=get("scale", 1.),
                       **{"vector" if vector else "height": height})
        if op == "noise3d":
            self.source.note("approximated", key, "Cycles noise has a different pattern")
            noise = add("noise_texture", "fac" if scalar else "color", vector=get("position"),
                        scale=1., detail=0., use_normalize=False)
            return p.add_values(p.multiply(noise, get("amplitude", 1.)), get("pivot", 0.))
        self.source.note("unsupported", key, f"No native Cycles mapping for {op}")


def build(graph, parent, name=None, **options):
    """Create an editable USD Cycles Material Builder in a VOP network."""
    import cycles_material_settings
    import voptoolutils
    from . import host

    compiler = _Compiler(graph, options.get("meters_per_unit"))
    plan = compiler.compile()
    builder = parent.createNode("subnet", _name(name or graph.name + "_cycles"))
    try:
        voptoolutils._setupUsdPreviewBuilderSubnet(
            subnet_node=builder, name=builder.name(), mask="cycles " + voptoolutils.USDPREVIEW_TAB_MASK,
            folder_label="USD Cycles Material Builder", render_context="cycles")
        cycles_material_settings.add_settings(builder)
        output = next(n for n in builder.children() if host.type_of(n) == "suboutput")
        for child in builder.children():
            if host.type_of(child) == "usdpreviewsurface":
                child.destroy()
        made = {}
        for key, item in plan.nodes.items():
            shader = made[key] = builder.createNode("cycles_" + item.type, item.name)
            if item.type == "principled_bsdf":
                host.add_materialx_toggles(shader)
            for field, value in item.parms.items():
                host.set_parm(shader, field, value)
        for key, field, socket in plan.links:
            made[key].setNamedInput(field, made[socket.node], socket.output)
        terminals = ("surface", "displacement", "volume")
        for index, socket in enumerate(plan.outputs[t] for t in terminals if t in plan.outputs):
            shader = made[socket.node]
            output.setInput(index, shader, shader.outputNames().index(socket.output))
        for field, value in plan.settings.items():
            builder.parm(field).set(value)
        from .layout import finish
        finish(compiler.source, builder, {key: made[compiler.images.get(key, socket.node)]
                                for key, socket in compiler.done.items() if isinstance(socket, Socket)})
        return builder
    except Exception:
        builder.destroy()
        raise


def _usd_type(t, item, field, value):
    if field == "filename":
        return t.Asset
    if field in ("use_clamp", "diffuse_energy_compensation", "metallic_artistic_ior",
                 "coat_constant_tint", "use_normalize"):
        return t.Bool
    if field in ("thin_wall", "geometry_thin_walled"):
        return t.Int
    if isinstance(value, str):
        return t.String
    if field in ("closure1", "closure2"):
        return t.Token
    if field.endswith(("normal", "tangent")) or field in (
            "vector", "vector1", "vector2",
            "scatter_coeffs", "absorption_coeffs", "emission_coeffs") or (
            field == "subsurface_radius" and item.type == "principled_bsdf"):
        return t.Vector3f
    if field.endswith(("_color", "_tint")) or field in (
            "color", "missing", "transmission_scatter", "subsurface_radius_scale") or (
            item.type == "mix_color" and field in ("a", "b")) or item.type == "color":
        return t.Color3f
    if isinstance(value, (tuple, list)) and len(value) == 3:
        return t.Vector3f
    if isinstance(value, bool):
        return t.Bool
    return t.Float


def write_usd(graph, stage, path, **options):
    """Author native shader IDs and Cycles-only terminals on a USD material."""
    compiler = _Compiler(graph, options.get("meters_per_unit"), stage)
    plan = compiler.compile()
    for key in compiler.done:
        if compiler.source.nodes[key].meta.get("animation"):
            graph.note("approximated", key, "Cycles USD writes the current value only")
    return write_plan(plan, stage, path, graph)


def write_plan(plan, stage, path, graph=None):
    """Write a compiled material, including native Classic networks."""
    from pxr import Sdf, UsdShade

    t = Sdf.ValueTypeNames
    material = UsdShade.Material.Define(stage, path)
    root = material.GetPath()
    shaders = {}
    for key, item in plan.nodes.items():
        name = "cy_" + _name(key)
        child = root.AppendChild(name)
        suffix = 1
        while stage.GetPrimAtPath(child):
            suffix += 1
            child = root.AppendChild(f"{name}_{suffix}")
        shader = shaders[key] = UsdShade.Shader.Define(stage, child)
        shader.CreateIdAttr("cycles_" + item.type)
        for field, value in item.parms.items():
            dtype = _usd_type(t, item, field, value)
            if dtype in (t.Vector3f, t.Color3f):
                value = as_color(tuple(value) if isinstance(value, list) else value)
            elif dtype == t.Bool:
                value = bool(value)
            elif dtype == t.Int:
                value = int(value)
            elif dtype == t.Float:
                value = float(value)
            shader.CreateInput(field, dtype).Set(value)

    def source(socket):
        dtype = {"float": t.Float, "color": t.Color3f, "vector": t.Vector3f,
                 "closure": t.Token, "displacement": t.Vector3f}[socket.kind]
        # Native VOP discovery supplies output names without socket kinds.
        output = socket.output.lower()
        if output in ("bsdf", "bssrdf", "closure", "emission", "volume", "background"):
            dtype = t.Token
        elif output in ("alpha", "fac", "factor", "value", "distance", "fresnel", "x", "y", "z",
                        "r", "g", "b", "red", "green", "blue"):
            dtype = t.Float
        elif output in ("color", "image"):
            dtype = t.Color3f
        elif output in ("vector", "normal", "tangent", "uv", "generated", "displacement"):
            dtype = t.Vector3f
        return shaders[socket.node].CreateOutput(socket.output, dtype)

    for key, field, socket in plan.links:
        dtype = _usd_type(t, plan.nodes[key], field, socket)
        shaders[key].CreateInput(field, dtype).ConnectToSource(source(socket))
    for terminal, socket in plan.outputs.items():
        material.CreateOutput("cycles:" + terminal, t.Token).ConnectToSource(source(socket))
    for field, value in plan.settings.items():
        attr = "config:cycles:" + field.removeprefix("cycles_")
        existing = material.GetPrim().GetAttribute(attr)
        # Even an identical override would mask later changes in the source layer.
        if existing and (existing.HasAuthoredValueOpinion() or existing.HasAuthoredConnections()):
            current = existing.Get()
            if graph is not None and (current != value or existing.GetNumTimeSamples()
                                      or existing.HasAuthoredConnections()):
                graph.note("approximated", "",
                           f"Preserved authored {attr} (default {current!r}) instead of setting {value!r}")
            continue
        material.GetPrim().CreateAttribute(attr, t.Token).Set(value)
    return material
