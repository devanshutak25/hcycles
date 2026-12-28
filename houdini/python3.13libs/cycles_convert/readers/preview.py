# SPDX-License-Identifier: Apache-2.0
"""USD Preview Surface and single-material PBR texture sets."""

from pathlib import Path
import re

from ..graph import Graph, Link, Node
from ..translate import pick, translate


_SURFACES = {"usdpreviewsurface", "generic_pbr", "genericpbr", "pbr", "pbr_surface"}
_IMAGES = {"usduvtexture", "pbr_texture"}
_UVS = {"usdprimvarreader", "usdprimvarreader_float2", "primvarreader", "primvarreader_float2"}
_PACKED = {"orm": "orm", "arm": "orm", "rma": "rmo", "mra": "mro",
           "occlusionroughnessmetallic": "orm", "aoroughnessmetallic": "orm",
           "metallicroughness": "-rm"}


def _op(name):
    return re.sub(r"::\d+(?:\.\d+)*$", "", name.lower()).split(":")[-1]


def matches(op: str) -> bool:
    return _op(op) in _SURFACES | _IMAGES | _UVS


def _surface(key, inputs, out, usd):
    def add(suffix, op, values, kind="color"):
        return out.add(f"{key}__{suffix}", op, values, kind)

    if not usd:
        for alias, order in _PACKED.items():
            packed = pick(inputs, alias)
            if not isinstance(packed, (Link, tuple)):
                continue
            for index, channel in enumerate(order):
                if channel == "-":
                    continue
                names = {"o": ("occlusion", "ambientOcclusion", "ao"),
                         "r": ("roughness", "specularRoughness"),
                         "m": ("metallic", "metalness", "metal")}[channel]
                if pick(inputs, *names) is None:
                    inputs[names[0]] = (packed[index] if isinstance(packed, tuple) else
                                        add(channel, "extract", {"in": packed, "index": index}, "float"))
    base = pick(inputs, "diffuseColor", "baseColor", "albedo", "diffuse", default=(.18,) * 3)
    ao = pick(inputs, "occlusion", "ambientOcclusion", "ao", default=1)
    if ao != 1:
        base = add("occlusion", "multiply", {"in1": base, "in2": ao})
        out.note("approximated", key, "Occlusion multiplies base color, including direct lighting.")
    rough = pick(inputs, "roughness", "specularRoughness")
    gloss = pick(inputs, "glossiness", "gloss")
    if rough is None and gloss is not None:
        rough = add("roughness", "invert", {"in": gloss}, "float")
    values = {
        "base": 1., "base_color": base,
        "specular_roughness": .5 if rough is None else rough,
        "specular_IOR": pick(inputs, "ior", "specularIOR", default=1.5),
        "coat": pick(inputs, "clearcoat", "coat", default=0.),
        "coat_roughness": pick(inputs, "clearcoatRoughness", "coatRoughness", default=.01),
    }
    workflow = pick(inputs, "useSpecularWorkflow", default=False)
    if isinstance(workflow, Link):
        out.note("approximated", key, "Dynamic workflow switch fixed to metallic.")
    if workflow in (True, "1", "true", "specular"):
        values["specular_color"] = pick(inputs, "specularColor", default=(0.,) * 3)
        out.note("approximated", key, "Specular workflow reflectance mapped to specular tint.")
    else:
        values["metalness"] = pick(inputs, "metallic", "metalness", "metal", default=0.)
    emission = pick(inputs, "emissiveColor", "emissionColor", "emissive", "emission")
    if emission is not None and emission != (0.,) * 3:
        values.update(emission=pick(inputs, "emissionStrength", default=1.), emission_color=emission)
    opacity = pick(inputs, "opacity", "alpha", default=1.)
    threshold = pick(inputs, "opacityThreshold", "alphaCutoff", default=0.)
    if threshold:
        if isinstance(opacity, (int, float)) and isinstance(threshold, (int, float)):
            opacity = float(opacity >= threshold)
        else:
            out.note("approximated", key, "Linked opacity cutoff retained as continuous opacity.")
    if isinstance(opacity, Link) and (opacity.output == "alpha" or out.nodes[opacity.node].kind == "float"):
        opacity = add("opacity", "combine3", {k: opacity for k in ("in1", "in2", "in3")})
    values["opacity"] = (opacity,) * 3 if isinstance(opacity, (float, int)) else opacity
    normal = pick(inputs, "normal", "normalMap")
    if normal is not None and normal != (0., 0., 1.):
        if isinstance(normal, Link) and out.nodes[normal.node].op in ("normalmap", "bump"):
            values["normal"] = normal
        else:
            if usd:
                # Preview consumes signed tangent vectors. Canonical normalmap decodes [0,1].
                if isinstance(normal, tuple):
                    normal = tuple(.5 * (x + 1) for x in normal)
                else:
                    normal = add("normal_half", "multiply", {"in1": normal, "in2": (.5,) * 3})
                    normal = add("normal_encode", "add", {"in1": normal, "in2": (.5,) * 3})
            values["normal"] = add("normal", "normalmap", {
                "in": normal, "scale": pick(inputs, "normalScale", "normalStrength", default=1.)
            }, "vector")
    return Node("standard_surface", values, "surface")


def _map(key, node, inputs, out):
    op = _op(node.op)
    if op == "_preview_displacement":
        if "displacement" in inputs:
            return Node("displacement", inputs, "displacement")
        return None
    if op in _SURFACES:
        return _surface(key, inputs, out, op == "usdpreviewsurface")
    if op in _UVS:
        name = pick(inputs, "varname", "attribute", default="st")
        uv = re.fullmatch(r"(?:st|uv)(\d*)", str(name), re.I)
        if not uv:
            out.note("unsupported", key, f"Cannot resolve primvar {name!r}. Using UV set 0.")
        return Node("texcoord", {"index": int(uv[1] or 0) if uv else 0}, "vector")
    if op in _IMAGES:
        values = {"file": pick(inputs, "file", "filename", "texture", default="")}
        for socket, alias in (("texcoord", "st"), ("default", "fallback")):
            value = pick(inputs, alias, socket)
            if value is not None:
                values[socket] = value
        meta = {}
        for socket, alias in (("colorspace", "sourceColorSpace"), ("wrap_u", "wrapS"), ("wrap_v", "wrapT")):
            value = pick(inputs, alias, socket)
            if isinstance(value, Link):
                out.note("unsupported", key, f"Dynamic {alias} cannot be represented.")
            elif value is not None:
                meta[socket] = value
        return Node("image", values, "color", meta)


def convert(raw: Graph) -> Graph:
    raw.validate()
    # USD can expose the same shader through both material terminals.
    prepared = Graph(raw.name, dict(raw.nodes), dict(raw.outputs), raw.notes, raw.meta)
    terminal = raw.outputs.get("displacement", raw.outputs.get("surface"))
    if terminal and _op(raw.nodes[terminal.node].op) in _SURFACES:
        inputs = raw.nodes[terminal.node].inputs
        height = pick(inputs, "displacement", "height", "disp")
        prepared.outputs.pop("displacement", None)
        if height is not None and height != 0:
            prepared.outputs["displacement"] = prepared.add(
                f"{terminal.node}__displacement", "_preview_displacement",
                {"displacement": height, "scale": pick(inputs, "displacementScale", default=1.)},
                "displacement")
    out = translate(prepared, _map)
    # Apply RGB scale/bias before channel extraction, leaving the separate alpha socket intact.
    consumers = list(out.nodes.values())
    replacements = {}
    for key, source in raw.nodes.items():
        if key not in out.nodes or _op(source.op) not in _IMAGES:
            continue
        rgb = Link(key)
        for parm, op, identity in (("scale", "multiply", 1.), ("bias", "add", 0.)):
            value = pick(source.inputs, parm, default=identity)
            if isinstance(value, Link):
                out.note("unsupported", key, f"Dynamic texture {parm} omitted.")
            elif value not in (identity, (identity,) * 3):
                rgb = out.add(f"{key}__{parm}", op, {"in1": rgb, "in2": value})
        if rgb != Link(key):
            replacements[Link(key)] = rgb
    for node in consumers:
        for name, value in node.inputs.items():
            if value in replacements:
                node.inputs[name] = replacements[value]
    return out.validate()


_MAPS = {
    "baseColor": "basecolor basecolour albedo diffuse diff color col",
    "metallic": "metallic metalness metal mtl",
    "roughness": "roughness rough rgh",
    "glossiness": "glossiness gloss",
    "occlusion": "occlusion ambientocclusion ao",
    "normal": "normal normalgl normalopengl nrm nor norgl",
    "opacity": "opacity alpha mask",
    "emissiveColor": "emissive emission emissivecolor emit",
    "displacement": "height displacement disp",
}
_ROLES = {alias: role for role, aliases in _MAPS.items() for alias in aliases.split()}
_EXTENSIONS = ".png .jpg .jpeg .tif .tiff .exr .hdr .tga .bmp .tx .webp .dds".split()


def _role(stem):
    words = re.findall("[a-z0-9]+", stem.lower())
    words = [w for w in words if not re.fullmatch(r"\d+k|1\d{3}|udim|\d+bit", w)]
    for count in range(min(4, len(words)), 0, -1):
        token = "".join(words[-count:])
        if token in _PACKED or token in _ROLES:
            return token


def from_folder(path) -> Graph:
    """Read one flat texture set. Explicit maps take precedence over packed channels."""
    folder = Path(path).resolve()
    graph = Graph(folder.name)
    maps = {}
    for file in sorted(folder.iterdir(), key=lambda p: (p.name.lower(), p.name)):
        if not file.is_file() or file.suffix.lower() not in _EXTENSIONS:
            continue
        token = _role(file.stem)
        if not token:
            graph.note("unsupported", file.name, "Unrecognized texture role.")
            continue
        filename = re.sub(r"(?<!\d)(?!1000|1024)1\d{3}(?=\.[^.]+$)", "<UDIM>", file.name)
        if token in _PACKED:
            roles = [({"o": "occlusion", "r": "roughness", "m": "metallic"}[c], ch)
                     for ch, c in zip("rgb", _PACKED[token]) if c != "-"]
        else:
            role = _ROLES[token]
            roles = [(role, "rgb" if role in ("baseColor", "emissiveColor", "normal") else "r")]
        for role, channel in roles:
            candidate = (token in _PACKED, filename, channel)
            if role in maps and candidate != maps[role]:
                candidate, dropped = sorted((candidate, maps[role]))
                graph.note("info", dropped[1], f"Using {candidate[1]} for {role}.")
            maps[role] = candidate
    if not maps:
        raise ValueError(f"No recognized PBR maps in {folder}")
    if "roughness" in maps and "glossiness" in maps:
        graph.note("info", maps.pop("glossiness")[1], "Roughness overrides glossiness.")
    uv = graph.add("uv", "UsdPrimvarReader_float2", {"varname": "st"}, "vector")
    inputs = {}
    for role, (_, filename, channel) in maps.items():
        if filename not in graph.nodes:
            color = role in ("baseColor", "emissiveColor")
            graph.add(filename, "UsdUVTexture", {"file": (folder / filename).as_posix(),
                      "st": uv, "sourceColorSpace": "auto" if color else "raw"})
        inputs[role] = Link(filename, channel)
    graph.outputs["surface"] = graph.add("surface", "generic_pbr", inputs, "surface")
    return graph.validate()


def sample() -> Graph:
    graph = Graph("Preview")
    uv = graph.add("uv", "UsdPrimvarReader_float2", {"varname": "st"}, "vector")
    graph.add("orm", "UsdUVTexture", {"file": "stone_ORM.png", "st": uv, "sourceColorSpace": "raw"})
    graph.outputs["surface"] = graph.add("surface", "UsdPreviewSurface", {
        "diffuseColor": (.3, .2, .1), "occlusion": Link("orm", "r"),
        "roughness": Link("orm", "g"), "metallic": Link("orm", "b")}, "surface")
    return graph
