# SPDX-License-Identifier: Apache-2.0
"""3Delight for Houdini VOP snapshots. No renderer or host dependency."""
import json
import re
from copy import deepcopy

from ..graph import Graph, Link, Node
from ..translate import pick, translate


_OPS = {"principled", "terminal", "texture", "uv", "normalmap", "bump",
        "displacement", "mix", "multiply", "add", "invert", "noise"}
_PORTS = {
    "base": ("base_weight", "diffuse_weight"),
    "base_color": ("color", "diffuse_color", "base_layer_color"),
    "metalness": ("metallic", "base_metallic", "base_metalness"),
    "specular": ("specular_level", "base_specular_level"),
    "specular_roughness": ("roughness", "base_roughness"),
    "specular_anisotropy": ("anisotropy", "base_anisotropy"),
    "specular_IOR": ("ior", "refraction_ior"),
    "coat": ("coating_thickness", "coat_thickness", "clearcoat"),
    "coat_color": ("coating_color",),
    "coat_roughness": ("coating_roughness", "clearcoat_roughness"),
    "subsurface": ("subsurface_weight", "sss_weight"),
    "subsurface_color": ("sss_color",),
    "subsurface_scale": ("sss_scale",),
    "subsurface_anisotropy": ("sss_anisotropy",),
    "transmission": ("refraction_weight", "refraction"),
    "transmission_color": ("refraction_color",),
    "transmission_scatter": ("refraction_scattering",),
    "emission": ("incandescence_intensity", "emission_intensity"),
    "emission_color": ("incandescence_color", "incandescence"),
    "opacity": ("base_opacity",),
    "normal": ("input_normal",),
    "coat_normal": ("coating_normal",),
}


def _op(name):
    name = re.sub(r"::\d+(?:\.\d+)*$", "", name.lower())
    name = name.removeprefix("vop/").removeprefix("vop::")
    qualified = re.match(r"(?:3delight|delight|dl|nsi):{1,2}", name)
    if qualified:
        name = name[qualified.end():]
    elif not name.startswith("dl"):
        return None
    name = name.removeprefix("dl").replace("_", "")
    return name if name in _OPS else None


def matches(op: str) -> bool:
    return _op(op) is not None


def load(path) -> Graph:
    """Load a serialized discovery Graph, not a renderer NSI command stream."""
    with open(path, encoding="utf-8-sig") as stream:
        return Graph.from_dict(json.load(stream))


def _roots(raw):
    graph = deepcopy(raw.validate())
    for terminal, link in list(graph.outputs.items()):
        node = graph.nodes[link.node]
        if _op(node.op) != "terminal":
            continue
        del graph.outputs[terminal]
        for port in ("surface", "displacement", "volume"):
            source = pick(node.inputs, port, port + "_shader", "in_" + port)
            if port == "displacement" and source is None:
                source = pick(node.inputs, "disp")
            if isinstance(source, Link):
                graph.outputs.setdefault(port, source)
        for name, source in node.inputs.items():
            if isinstance(source, Link) and source not in graph.outputs.values():
                graph.note("unsupported", link.node, f"Unused terminal input {name}")
        if not graph.outputs:
            graph.note("unsupported", link.node, "No connected 3Delight terminal input")
    # The shared translator recognizes r/g/b and alpha output names.
    for node in graph.nodes.values():
        for name, source in node.inputs.items():
            if isinstance(source, Link) and _op(graph.nodes[source.node].op) == "texture":
                channel = source.output.lower().replace("_", "")
                channel = {"red": "r", "green": "g", "blue": "b", "outcolora": "alpha",
                           "outred": "r", "outgreen": "g", "outblue": "b"}.get(channel, channel)
                if channel not in ("r", "g", "b", "a", "out", "rgb", "color", "outcolor", "outrgb",
                                   "outr", "outg", "outb", "outcolorr", "outcolorg", "outcolorb",
                                   "alpha", "outalpha", "outa"):
                    graph.note("approximated", source.node, f"Texture output {source.output} treated as RGB")
                node.inputs[name] = Link(source.node, channel)
    return graph


def _surface(get, add, note, direct, out):
    p = {port: v for port, aliases in _PORTS.items() if (v := get(port, *aliases)) is not None}
    p.setdefault("base", 1.)
    if isinstance(p.get("opacity"), (float, int)):
        p["opacity"] = (float(p["opacity"]),) * 3
    if "emission_color" in p:
        p.setdefault("emission", 1.)
    if "transmission_color" in p and "transmission" not in p:
        p["transmission"] = float(p["transmission_color"] != (0., 0., 0.))
        note("Inferred refraction weight from color")
    if p.get("coat"):
        note("Coating thickness approximated by coat weight")
    for control in ("refraction_density", "refraction_roughness", "subsurface_merge_set",
                    "coating_specular_level", "anisotropy_direction"):
        if get(control) not in (None, 0, "", (0., 0., 0.)):
            note(f"Independent {control} omitted", "unsupported")
    if p.get("specular") is not None:
        note("Disney specular level used as Standard Surface specular weight")
    value = get("disp_normal_bump_value")
    if value is not None and value != (0., 0., 0.) and value != 0:
        mode = str(get("disp_normal_bump_type", "map_type", default="")).lower()
        scale = get("disp_normal_bump_intensity", "intensity", default=1.)
        if isinstance(value, Link) and out.nodes[value.node].kind == "displacement":
            if direct:
                out.outputs["displacement"] = value
            else:
                note("Cannot route a second displacement terminal", "unsupported")
        elif "normal" in mode:
            if "directx" in mode or "directx" in str(get("normal_map_orientation")).lower():
                value = add("add", {"in1": add("multiply", {"in1": value, "in2": (1., -1., 1.)},
                                               "color"), "in2": (0., 1., 0.)}, "color")
            p["normal"] = add("normalmap", {"in": value, "scale": scale}, "vector")
        elif "bump" in mode or "displace" in mode:
            if isinstance(value, tuple):
                value = value[0]
            elif isinstance(value, Link) and value.output != "alpha" and out.nodes[value.node].kind != "float":
                value = add("extract", {"in": value, "index": 0}, "float")
            if "bump" in mode:
                p["normal"] = add("bump", {"height": value, "scale": scale}, "vector")
            elif direct:
                center = get("disp_normal_bump_center", "displacement_center",
                             default=.5 if "0.5" in mode else 0.)
                if center:
                    value = add("subtract", {"in1": value, "in2": center}, "float")
                out.outputs["displacement"] = add("displacement", {"displacement": value, "scale": scale},
                                                  "displacement")
                note("Object-space displacement scale depends on the target transform")
            else:
                note("Embedded displacement conflicts with another terminal or layer", "unsupported")
        else:
            note(f"Unknown disp_normal_bump_type {mode!r}", "unsupported")
    return Node("standard_surface", p, "surface")

def convert(raw: Graph) -> Graph:
    graph = _roots(raw)

    def mapper(key, node, inputs, out):
        op = _op(node.op)
        if not op:
            return None
        used = set()

        def get(*names, default=None):
            # A wire may use a different spelling from the parameter tuple.
            for name in names:
                value = pick(inputs, name)
                if isinstance(value, Link):
                    used.add(value)
                    return value
            return pick(inputs, *names, default=default)

        def note(message, category="approximated"):
            out.note(category, key, message)

        def add(operation, params, kind):
            ident = key + "__" + operation
            while ident in graph.nodes or ident in out.nodes:
                ident += "_"
            return out.add(ident, operation, params, kind)

        if op == "principled":
            direct = graph.outputs.get("surface")
            result = _surface(get, add, note, direct and direct.node == key and "displacement" not in graph.outputs, out)
        elif op == "texture":
            file = get("texture_file", "texture", "filename", "file", "texture_path", "texture_name", "map", default="")
            params = {"file": file}
            if not file:
                note("Missing texture filename", "unsupported")
            uv = get("uv", "uv_coord", "texcoord", "coordinates", "st")
            if uv is not None:
                params["texcoord"] = uv
            fallback = get("default_color", "default")
            if fallback is not None:
                params["default"] = fallback
            space = get("color_space", "texture_color_space", default=node.meta.get("colorspace", ""))
            meta = {"colorspace": space} if isinstance(space, str) else {}
            for axis in ("u", "v"):
                wrap = get("wrap_" + axis, axis + "_wrap", "wrap")
                if wrap is not None:
                    mode = {"repeat": "periodic", "black": "constant"}.get(str(wrap).lower(), str(wrap).lower())
                    if mode in ("periodic", "mirror", "clamp", "constant"):
                        meta["wrap_" + axis] = mode
                    else:
                        note(f"Unknown {axis} wrap mode {wrap}")
            result = Node("image", params, "color", meta)
        elif op == "uv":
            result = Node("texcoord", {"index": get("index", default=0)}, "vector")
        elif op in ("normalmap", "bump", "displacement"):
            port, kind = {"normalmap": ("in", "vector"), "bump": ("height", "vector"),
                          "displacement": ("displacement", "displacement")}[op]
            value = get(port, "value", "input", "map", "color", "vector_displacement", "height")
            if value is None:
                note(f"No input for {node.op}", "unsupported")
                return None
            if op == "displacement" and get("vector_displacement") not in (None, 0, (0., 0., 0.)):
                note("Vector displacement requires baking", "unsupported")
                return None
            result = Node(op, {port: value, "scale": get("scale", "intensity", "strength", default=1.)}, kind)
        elif op == "noise":
            params = {"amplitude": get("amplitude", default=1.), "pivot": get("pivot", default=0.)}
            position = get("position", "P")
            if position is not None:
                params["position"] = position
            note("Noise algorithm, frequency and fractal settings differ")
            result = Node("noise3d", params, node.kind)
        elif op == "invert":
            result = Node(op, {"in": get("in", "input", "color", default=0.)}, node.kind)
        elif op in ("mix", "multiply", "add"):
            a = get("in1", "input1", "color1", "a", "bg", default=0.)
            b = get("in2", "input2", "color2", "b", "fg", default=1.)
            params = {"in1": a, "in2": b}
            if op == "mix":
                params = {"bg": a, "fg": b, "mix": get("mix", "weight", "factor", default=.5)}
                if node.kind == "surface":
                    op = "mix_shader"
            result = Node(op, params, node.kind)
        else:
            return None
        for port, value in inputs.items():
            if isinstance(value, Link) and value not in used:
                note(f"Unmapped {node.op} input {port}", "unsupported")
        return result

    return translate(graph, mapper).validate()


def sample() -> Graph:
    graph = Graph("3Delight Principled")
    uv = graph.add("uv", "dlUV", kind="vector")
    color = graph.add("albedo", "dlTexture", {"textureFile": "paint.<UDIM>.exr", "uv": uv})
    graph.add("orm", "dlTexture", {"textureFile": "orm.png", "colorSpace": "raw", "uv": uv})
    graph.outputs["surface"] = graph.add("paint", "dlPrincipled", {
        "base_color": color, "roughness": Link("orm", "outColorG"), "metallic": Link("orm", "outColorB"),
        "opacity": Link("albedo", "outAlpha"), "coating_thickness": .2}, "surface")
    return graph
