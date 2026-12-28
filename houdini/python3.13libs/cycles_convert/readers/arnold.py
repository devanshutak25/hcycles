# SPDX-License-Identifier: Apache-2.0
"""Read HtoA VOP and Arnold USD shader graphs without loading Arnold."""
import re

from ..graph import Graph, Link, Node
from ..translate import pick, translate


_BLACK = (0., 0., 0.)
_WHITE = (1., 1., 1.)
_STANDARD = """
base base_color diffuse_roughness metalness specular specular_color specular_roughness
specular_IOR specular_anisotropy specular_rotation transmission transmission_color
transmission_depth transmission_scatter transmission_scatter_anisotropy
transmission_dispersion transmission_extra_roughness subsurface subsurface_color
subsurface_radius subsurface_scale subsurface_anisotropy coat coat_color coat_roughness
coat_IOR coat_anisotropy coat_rotation coat_normal coat_affect_color coat_affect_roughness
sheen sheen_color sheen_roughness emission emission_color thin_film_thickness
thin_film_IOR thin_walled opacity normal tangent
""".split()
_OPEN = """
base_weight base_color base_diffuse_roughness base_metalness specular_weight
specular_color specular_roughness specular_ior specular_roughness_anisotropy
transmission_weight transmission_color transmission_depth transmission_scatter
transmission_scatter_anisotropy transmission_dispersion_scale transmission_dispersion_abbe_number
subsurface_weight subsurface_color subsurface_radius subsurface_radius_scale
subsurface_scatter_anisotropy fuzz_weight fuzz_color fuzz_roughness coat_weight
coat_color coat_roughness coat_roughness_anisotropy coat_ior coat_darkening
thin_film_weight thin_film_thickness thin_film_ior emission_luminance emission_color
geometry_opacity geometry_thin_walled geometry_normal geometry_coat_normal
geometry_tangent geometry_coat_tangent
""".split()


def _name(op):
    match = re.fullmatch(r"(?:vop/)?arnold:{1,2}(?:mtlx)?(\w+)(?:::\d+(?:\.\d+)*)?", op.lower())
    return match[1] if match else ""


def matches(op: str) -> bool:
    return bool(_name(op))


def _warn_changed(out, key, values, **defaults):
    changed = [name for name, default in defaults.items() if values.get(name, default) != default]
    if changed:
        out.note("unsupported", key, "Ignored Arnold settings " + ", ".join(changed))


def _surface(key, op, values, out):
    standard = op == "standard_surface"
    # Other shared defaults agree with MaterialX. Zero normals select geometry.
    inputs = (dict(base=1., specular=1., specular_roughness=.2, specular_IOR=1.5)
              if standard else dict(base_weight=1., specular_weight=1.,
                                    specular_roughness=.3, specular_ior=1.5))
    inputs["base_color"] = (.8, .8, .8)
    for name in _STANDARD if standard else _OPEN:
        value = pick(values, name)
        if value is None or (name.endswith(("normal", "tangent")) and value == _BLACK):
            continue
        inputs[name] = value
    _warn_changed(out, key, values, transmission_shadow_density=.5, dielectric_priority=0,
                  caustics=False, internal_reflections=True, exit_to_background=False,
                  indirect_diffuse=1., indirect_specular=1., transmit_aovs=False,
                  transmission_transmit_aovs=False)
    if values.get("subsurface_type", "randomwalk") not in ("randomwalk", 1):
        out.note("approximated", key, "Target renderer selects the subsurface model")
    if any(values.get(f"aov_id{i}") or values.get(f"id{i}", _BLACK) != _BLACK for i in range(1, 9)):
        out.note("unsupported", key, "Arnold ID AOVs omitted")
    return Node("standard_surface" if standard else "open_pbr_surface", inputs, "surface")


def _image(key, v, out):
    inputs = {"file": pick(v, "filename", "file", default=""),
              "default": v.get("missing_texture_color", _BLACK)}
    uv = v.get("uvcoords", _BLACK)
    if uv != _BLACK:
        inputs["texcoord"] = uv
    meta = {"colorspace": v.get("color_space", "auto")}
    for axis, target in (("swrap", "wrap_u"), ("twrap", "wrap_v")):
        wrap = v.get(axis, "periodic")
        if wrap not in ("periodic", "mirror", "clamp", "black"):
            out.note("approximated", key, f"Using periodic for {axis}={wrap}")
            wrap = "periodic"
        meta[target] = "constant" if wrap == "black" else wrap
    _warn_changed(out, key, v, uvset="", sscale=1., tscale=1., soffset=0., toffset=0.,
                  sflip=False, tflip=False, swap_st=False, single_channel=False,
                  start_channel=0, filter="smart_bicubic", mipmap_bias=0)
    return Node("image", inputs, "color", meta)


def _utility(key, op, v, out):
    if op in ("multiply", "divide", "add", "subtract"):
        default = _WHITE if op in ("multiply", "divide") else _BLACK
        return Node(op, {"in1": v.get("input1", default), "in2": v.get("input2", default)})
    if op == "pow":
        return Node("power", {"in1": v.get("base", (2.71828,) * 3), "in2": v.get("exponent", _BLACK)})
    if op == "complement":
        return Node("invert", {"in": v.get("input", _WHITE)})
    if op == "clamp":
        color = v.get("mode") in ("color", 1)
        return Node("clamp", {"in": v.get("input", _BLACK),
                              "low": v.get("min_color", _BLACK) if color else v.get("min", 0.),
                              "high": v.get("max_color", _WHITE) if color else v.get("max", 1.)})
    if op == "float_to_rgb":
        return Node("combine3", {f"in{i}": v.get(c, 0.) for i, c in enumerate("rgb", 1)})
    if op == "mix_rgba":
        return Node("mix", {"bg": v.get("input1", _BLACK), "fg": v.get("input2", _BLACK),
                            "mix": v.get("mix", .5)})
    if op == "mix_shader":
        if v.get("mode", 0) not in (0, "blend"):
            out.note("approximated", key, "Using shader blend for additive mixing")
        _warn_changed(out, key, v, add_transparency=False)
        inputs = {dst: v[src] for src, dst in (("shader1", "bg"), ("shader2", "fg")) if src in v}
        return Node("mix_shader", dict(inputs, mix=v.get("mix", .5)), "surface")
    if op == "normal_map":
        _warn_changed(out, key, v, invert_x=False, invert_y=False, invert_z=False,
                      color_to_signed=True, tangent_space=True, normal=_BLACK, tangent=_BLACK)
        if v.get("order", 0) not in (0, "XYZ") or v.get("tangent_space_type", 0) not in (0, "standard"):
            out.note("approximated", key, "Using default XYZ tangent basis")
        return Node("normalmap", {"in": v.get("input", _BLACK), "scale": v.get("strength", 1.)}, "vector")
    if op in ("bump2d", "bump3d"):
        if op == "bump3d":
            out.note("approximated", key, "Using height derivatives for 3D bump")
        inputs = {"height": v.get("bump_map", 0.), "scale": v.get("bump_height", 1.)}
        if v.get("normal", _BLACK) != _BLACK:
            inputs["normal"] = v["normal"]
        return Node("bump", inputs, "vector")
    return None


def convert(raw: Graph) -> Graph:
    adjustments = {}
    components = {}

    def mapper(key, node, values, out):
        for socket, link in node.inputs.items():
            if not isinstance(link, Link) or socket not in values:
                continue
            source = _name(raw.nodes[link.node].op)
            channel = link.output.lower().split(":")[-1]
            if source == "mix_rgba" and channel in ("a", "alpha"):
                out.note("unsupported", key, f"Disconnected {socket} because RGB mix loses alpha")
                del values[socket]
            elif source in ("normal_map", "bump2d", "bump3d") and channel in ("x", "y", "z"):
                if link not in components:
                    dest = f"{link.node}__component_{channel}"
                    while dest in out.nodes or dest in raw.nodes:
                        dest += "_"
                    args = {"in": values[socket], "index": "xyz".index(channel)}
                    components[link] = out.add(dest, "extract", args, "float")
                values[socket] = components[link]
        op = _name(node.op)
        if op in ("standard_surface", "openpbr_surface"):
            return _surface(key, op, values, out)
        if op == "image":
            adjustments[key] = values
            return _image(key, values, out)
        return _utility(key, op, values, out)

    out = translate(raw, mapper)
    # Insert RGB corrections after socket resolution so alpha bypasses both.
    consumers = [node.inputs for node in out.nodes.values()] + [out.outputs]
    replacements = {}
    for key, values in adjustments.items():
        source = Link(key)
        for name, op, default in (("multiply", "multiply", _WHITE), ("offset", "add", _BLACK)):
            if values.get(name, default) != default:
                dest = f"{key}__{name}"
                while dest in out.nodes:
                    dest += "_"
                # Translation visits upstream images first, including linked gains.
                factor = values[name]
                source = out.add(dest, op, {"in1": source, "in2": replacements.get(factor, factor)})
        if source != Link(key):
            replacements[Link(key)] = source
    for inputs in consumers:
        for name, value in inputs.items():
            if isinstance(value, Link):
                inputs[name] = replacements.get(value, value)
    return out


def sample() -> Graph:
    graph = Graph("Arnold paint")
    graph.add("paint", "arnold::image", {"filename": "paint.<UDIM>.exr", "color_space": "raw"})
    graph.outputs["surface"] = graph.add("finish", "arnold::standard_surface", {
        "base_color": Link("paint", "rgba"), "specular_roughness": Link("paint", "a"),
        "metalness": .65, "coat": .3}, "surface")
    return graph


def sample_openpbr() -> Graph:
    graph = Graph("Arnold OpenPBR")
    tex = graph.add("detail", "arnold:image", {"filename": "detail.exr", "color_space": "raw"})
    normal = graph.add("normal", "arnold:normal_map", {"input": tex, "strength": .7}, "vector")
    graph.outputs["surface"] = graph.add("finish", "arnold:openpbr_surface", {
        "geometry_normal": normal, "base_color": (.3, .15, .1), "coat_weight": .4}, "surface")
    return graph
