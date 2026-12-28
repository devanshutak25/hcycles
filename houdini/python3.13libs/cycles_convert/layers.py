# SPDX-License-Identifier: Apache-2.0
"""Common fallback for shader mixes and bottom-to-top material stacks."""
import re
from copy import deepcopy

from .graph import Graph, Link, Node
from .translate import pick


_SHADER = {"mixshader", "shadermix", "shadernodemixshader", "mixclosure",
           "mixmaterial", "materialmix", "octanemixmaterial", "matmix",
           "mtlxmixsurfaceshader", "ndmixsurfaceshader", "mtlxmixshader"}
_STACK = {"materialblender", "rsmaterialblender", "materiallayer", "layershader",
          "mtlxlayershader", "layeredmaterial", "compositematerial",
          "vrayblendmtl", "mtlblend", "vraymtlblend", "vraynodemtlblend"}
_DATA = {"rscolormix": "color", "mixrgba": "color", "rsmathmix": "float",
         "rsmathmixvector": "vector", "layerfloat": "float", "layerrgba": "color",
         "rscolorlayer": "color"}


def _operator(name):
    name = re.sub(r"::\d+(?:\.\d+)*$", "", name.lower())
    name = re.sub(r"^(?:vop/)?(?:(?:arnold|redshift|cycles|octane|vray|mtlx|blender)[:._]+)?", "", name)
    return name.replace("_", "").replace(" ", "")


def map_node(key, node, inputs, out):
    """Return a canonical mix, a surviving branch, or None for the next mapper."""
    op = _operator(node.op)
    if op not in _SHADER | _STACK | _DATA.keys():
        if op not in ("mix", "mtlxmix") or node.kind != "surface":
            return None
    kind = _DATA.get(op, "surface")
    stack = op in _STACK or "layer" in op
    wired = {k: k for k, v in inputs.items() if isinstance(v, Link)}
    used = set()

    def get(*names, default=None):
        socket = pick(wired, *names)
        if socket is not None:
            used.add(socket)
            return inputs[socket]
        return pick(inputs, *names, default=default)

    def helper(label, operation, ports, result_kind):
        base = name = f"{key}__{label}"
        n = 1
        while name in out.nodes:
            n += 1
            name = f"{base}_{n}"
        return out.add(name, operation, ports, result_kind)

    def usable(value):
        if isinstance(value, Link):
            source = out.nodes[value.node]
            if source.kind == kind or (kind == "float" and value.output == "alpha"):
                return True
        elif (kind == "float" and isinstance(value, (int, float))) or (
                kind in ("color", "vector") and isinstance(value, tuple)):
            return True
        if value is not None:
            out.note("unsupported", key, f"Ignored incompatible {kind} layer {value}")
        return False

    def scalar(mask, label):
        if isinstance(mask, tuple):
            if len(set(mask)) > 1:
                out.note("approximated", key, f"{label} uses red channel of colored mask")
            return mask[0]
        if isinstance(mask, Link):
            source = out.nodes[mask.node]
            if mask.output == "alpha" or source.kind == "float":
                return mask
            if source.kind in ("color", "vector"):
                out.note("approximated", key, f"{label} uses red channel of linked mask")
                return helper(label, "extract", {"in": mask, "index": 0}, "float")
        elif isinstance(mask, (int, float)):
            return float(mask)
        out.note("unsupported", key, f"Invalid {label}, using full weight")
        return 1.

    layers = []
    if stack:
        base = get("baseMaterial", "baseMtl", "baseShader", "baseColor", "base", "bg", "bottom")
        if usable(base):
            layers.append((base, 1.))
        # Discover sparse arrays by socket number, independently of insertion order.
        indices = sorted({int(i) for name in inputs for i in re.findall(r"\d+", name)})
        for i in indices:
            layer = get(f"layer{i}", f"layer{i}Material", f"layer{i}Color", f"layer{i}Shader",
                        f"shader{i}", f"input{i}", f"material{i}", f"coatMtl{i}",
                        f"coatMaterial{i}", f"mtl{i}", f"color{i}", f"layer{i}Mtl")
            if not usable(layer):
                continue
            enabled = get(f"enable{i}", f"enabled{i}", f"layer{i}Enable", f"layer{i}Enabled",
                          f"layer{i}EnableLayer", f"coatOn{i}", default=True)
            if enabled in (False, "off", "0"):
                continue
            mode = get(f"operation{i}", f"mode{i}", f"layer{i}BlendMode", default=0)
            if mode not in (0, "normal", "over", "blend") or get(
                    f"layer{i}AdditiveMode", f"additive{i}", "additiveMode"):
                out.note("approximated", key, f"Layer {i} blend mode replaced with linear mix")
            mask = get(f"layer{i}BlendColor", f"layer{i}Mask", f"mix{i}", f"mask{i}",
                       f"blend{i}", f"blendAmount{i}", f"layer{i}Blend", default=1.)
            weight = get(f"layer{i}Weight", f"layer{i}Opacity", f"weight{i}", f"opacity{i}", default=1.)
            if not layers and (mask != 1. or weight != 1. or isinstance(enabled, Link)):
                out.note("approximated", key, f"Using layer {i} as base without its mask")
            if layers:
                mask = scalar(mask, f"mask{i}")
                gate = enabled if isinstance(enabled, Link) else 1.
                for label, factor in ((f"weight{i}", weight), (f"enable{i}", gate)):
                    if factor == 1.:
                        continue
                    factor = scalar(factor, label)
                    mask = factor if mask == 1. else helper(
                        label, "multiply", {"in1": mask, "in2": factor}, "float")
            layers.append((layer, mask))
        top = get("top", "layer", "layerMaterial", "topMaterial", "coat", "fg")
        if usable(top):
            if not layers:
                out.note("unsupported", key, "Missing base, using top layer alone")
            mask = get("mask", "blendColor", "weight", "mix", default=1.)
            layers.append((top, scalar(mask, "mask") if layers else 1.))
        out.note("approximated", key, "Layers use ordered linear mixes without inter-layer scattering or alpha compositing")
    else:
        bg = get("bg", "shader1", "closure1", "material1", "input1", "color1", "in1", "a", "shader")
        fg = get("fg", "shader2", "closure2", "material2", "input2", "color2", "in2", "b", "shader_001")
        if usable(bg):
            layers.append((bg, 1.))
        if usable(fg):
            layers.append((fg, scalar(get("mix", "fac", "factor", "amount", "mask",
                                          "mixAmount", "weight", default=.5), "mask")))
        if len(layers) < 2:
            out.note("unsupported", key, "Mix requires two compatible branches")
        if get("mode", default=0) not in (0, "blend", "normal"):
            out.note("approximated", key, "Using linear mix for nonstandard blend mode")

    for socket in wired:
        if socket not in used:
            out.note("unsupported", key, f"Unused layer connection {socket}")
    if not layers:
        return None
    current = layers[0][0]
    if len(layers) == 1:
        return current if isinstance(current, Link) else Node("constant", {"value": current}, kind, deepcopy(node.meta))
    operation = "mix_shader" if kind == "surface" else "mix"
    for index, (fg, mask) in enumerate(layers[1:], 1):
        ports = {"bg": current, "fg": fg, "mix": mask}
        if index == len(layers) - 1:
            return Node(operation, ports, kind, deepcopy(node.meta))
        current = helper(f"layer{index}", operation, ports, kind)


def sample():
    raw = Graph("Layered paint")
    base = raw.add("base", "redshift::StandardMaterial", {}, "surface")
    coat = raw.add("paint", "redshift::StandardMaterial", {"metalness": .4}, "surface")
    mask = raw.add("mask", "redshift::TextureSampler", {"tex0": "paint.exr"})
    raw.outputs["surface"] = raw.add("blend", "redshift::MaterialBlender", {
        "baseMaterial": base, "layer1": coat, "layer1_blend_color": Link(mask.node, "alpha")
    }, "surface")
    return raw
