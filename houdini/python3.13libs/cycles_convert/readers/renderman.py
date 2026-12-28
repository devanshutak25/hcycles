# SPDX-License-Identifier: Apache-2.0
"""RenderMan Bxdfs and patterns, independent of the RenderMan runtime."""
from dataclasses import replace
import re

from ..graph import Graph, Link, Node
from ..translate import pick, translate

_BLACK = (0., 0., 0.)
_WHITE = (1., 1., 1.)
_GRAY = (.18, .18, .18)
_OPS = {
    "pxrsurface", "pxrdisney", "pxrdisneybsdf", "pxrconstant", "pxrdisplace",
    "pxrtexture", "pxrmanifold2d", "pxrnormalmap", "pxrbump", "pxrmix",
    "pxrclamp", "pxrinvert", "pxrtofloat", "pxrtofloat3",
}


def _name(op):
    op = re.sub(r"::[0-9.]+$", "", op.lower())
    return re.split(r"[:/]", op)[-1]


def matches(op: str) -> bool:
    return _name(op) in _OPS


def _active(value):
    return any(value) if isinstance(value, tuple) else bool(value)


def _surface(key, op, get, out):
    opacity = get("presence", 1.)
    if isinstance(opacity, (int, float)):
        opacity = (opacity,) * 3
    elif isinstance(opacity, Link) and (opacity.output == "alpha" or out.nodes[opacity.node].kind == "float"):
        opacity = out.add(key + "__opacity", "combine3", {s: opacity for s in ("in1", "in2", "in3")})
    p = {"opacity": opacity}
    normal = get("bumpNormal")
    if _active(normal):
        p["normal"] = normal

    if op == "pxrconstant":
        p.update(base=0., specular=0., emission=1., emission_color=get("emitColor", _WHITE))
    elif op == "pxrsurface":
        out.note("approximated", key, "PxrSurface lobes share Standard Surface energy and Fresnel parameters")
        p.update(base=get("diffuseGain", 1.), base_color=get("diffuseColor", _GRAY),
                 diffuse_roughness=get("diffuseRoughness", 0.),
                 transmission=get("refractionGain", 0.), transmission_color=get("refractionColor", _WHITE),
                 thin_walled=get("thinGlass", False), emission=get("glowGain", 0.),
                 emission_color=get("glowColor", _WHITE), sheen=get("fuzzGain", 0.),
                 sheen_color=get("fuzzColor", _WHITE), subsurface=get("subsurfaceGain", 0.),
                 subsurface_color=get("subsurfaceColor", (.83, .791, .753)),
                 subsurface_radius=get("subsurfaceDmfpColor", (.851, .557, .395)),
                 subsurface_scale=get("subsurfaceDmfp", 10.))
        for prefix, target in (("specular", "specular"), ("clearcoat", "coat")):
            physical = get(prefix + "FresnelMode", 0) in (1, "1", "physical", "Physical")
            face = get(prefix + "FaceColor", _BLACK)
            edge = get(prefix + "EdgeColor", _BLACK)
            enabled = physical or _active(face) or _active(edge)
            p[target] = get(prefix + "Gain", float(enabled))
            p[target + "_color"] = _WHITE if physical else (face if _active(face) else edge)
            p[target + "_roughness"] = get(prefix + "Roughness", .2 if target == "specular" else 0.)
            p[target + "_anisotropy"] = get(prefix + "Anisotropy", 0.)
            ior = get(prefix + "Ior", 1.5)
            if isinstance(ior, tuple):
                if len(set(ior)) > 1:
                    out.note("approximated", key, prefix + " RGB IOR averaged")
                ior = sum(ior) / 3
            p[target + "_IOR"] = ior
        if _active(p["transmission"]) or _active(get("reflectionGain")):
            p.update(specular_IOR=get("glassIor", 1.5), specular_roughness=get("glassRoughness", .1),
                     specular=get("reflectionGain", 0.), specular_color=_WHITE)
            out.note("approximated", key, "Glass replaces the primary specular lobe")
        if _active(get("clearcoatBumpNormal")):
            p["coat_normal"] = get("clearcoatBumpNormal")
        for name in ("inputMaterial", "roughSpecularFaceColor", "roughSpecularEdgeColor",
                     "roughSpecularFresnelMode", "iridescenceFaceGain", "iridescenceEdgeGain",
                     "specularExtinctionCoeff", "clearcoatExtinctionCoeff", "singlescatterGain",
                     "shortSubsurfaceGain", "longSubsurfaceGain", "diffuseTransmitGain",
                     "subsurfaceTransmitGain", "diffuseBumpNormal", "specularBumpNormal", "glassBumpNormal"):
            if _active(get(name)):
                out.note("unsupported", key, "Dropped PxrSurface " + name)
    else:
        out.note("approximated", key, "Disney specular, sheen, clearcoat and subsurface use Standard Surface lobes")
        bsdf = op == "pxrdisneybsdf"
        base = get("baseColor", _GRAY if bsdf else (.2, .5, .8))
        emit = get("emitColor", _BLACK)
        gloss = get("clearcoatGloss", 1.)
        rough = (out.add(key + "__rough", "invert", {"in": gloss}, "float")
                 if isinstance(gloss, Link) else 1. - gloss)
        p.update(base=1., base_color=base, metalness=get("metallic", 0.),
                 specular=get("specReflectScale", 1.) if bsdf else get("specular", .5),
                 specular_IOR=get("ior", 1.5), specular_roughness=get("roughness", .25),
                 specular_anisotropy=get("anisotropic", 0.), sheen=get("sheen", 0.),
                 coat=get("clearcoat", 0.), coat_roughness=rough, subsurface=get("subsurface", 0.),
                 subsurface_color=get("subsurfaceColor", _BLACK), emission=float(_active(emit)),
                 emission_color=emit, transmission=get("specTrans", 0.),
                 transmission_color=get("transColor", _WHITE), thin_walled=get("isThin", False))
        for name in ("specularTint", "diffTrans", "subsurfaceMult"):
            if _active(get(name)):
                out.note("unsupported", key, "Dropped Disney " + name)
    return Node("standard_surface", p, "surface")


def map_node(key: str, node: Node, inputs: dict, out: Graph):
    """Map a single translated node. Also used by the Lama reader."""
    op = _name(node.op)
    if op not in _OPS:
        return None

    def get(name, default=None):
        return pick(inputs, name, default=default)

    def warn(*names):
        dropped = [n for n in names if _active(get(n))]
        if dropped:
            out.note("unsupported", key, "Ignored " + ", ".join(dropped))

    if op in ("pxrsurface", "pxrdisney", "pxrdisneybsdf", "pxrconstant"):
        return _surface(key, op, get, out)
    if op == "pxrdisplace":
        warn("dispVector", "modelDispVector")
        return Node("displacement", {"displacement": get("dispScalar", 0.),
                                     "scale": get("dispAmount", 1.) if get("enabled", 1) else 0.}, "displacement")
    if op == "pxrmanifold2d":
        warn("angle", "warp", "randomize", "source", "invertS", "varName", "name_uvSet")
        if (get("scaleS", 1), get("scaleT", 1), get("offsetS", 0), get("offsetT", 0),
                get("invertT", 1)) != (1, 1, 0, 0, 1):
            out.note("approximated", key, "Manifold transforms omitted, using primary UVs")
        return Node("texcoord", {"index": 0}, "vector")
    if op == "pxrtexture":
        warn("firstChannel", "blur", "mipBias", "alphaOffset", "colorOffset")
        if (get("colorScale", _WHITE), get("alphaScale", 1), get("saturation", 1),
                get("invertT", 1)) != (_WHITE, 1, 1, 1):
            out.note("approximated", key, "Texture scaling, saturation or custom T orientation omitted")
        p = {"file": pick(inputs, "filename", "file", default=""), "default": get("missingColor", (1., 0., 1.))}
        if not p["file"]:
            out.note("unsupported", key, "Missing texture filename")
        if isinstance(get("manifold"), Link):
            p["texcoord"] = get("manifold")
        meta = {"colorspace": "srgb_texture" if get("linearize", 0) else "raw"}
        for axis, field in (("u", "swrap"), ("v", "twrap")):
            mode = get(field, "default")
            if mode != "default":
                meta["wrap_" + axis] = "constant" if mode == "black" else mode
        return Node("image", p, "color", meta)
    if op in ("pxrbump", "pxrnormalmap"):
        bump = op == "pxrbump"
        warn("flipX", "flipY", "invertBump", "reverse", "bumpOverlay")
        value = get("inputBump" if bump else "inputRGB", 0. if bump else _BLACK)
        if get("filename") and not isinstance(value, Link):
            img = map_node(key, Node("PxrTexture"), inputs, out)
            value = out.add(key + "__image", "image", img.inputs, "float" if bump else "color", img.meta)
        scale = 0. if get("disable", 0) else get("scale" if bump else "bumpScale", 1.)
        if bump:
            p = {"height": value, "scale": scale}
            if isinstance(get("inputN"), Link):
                p["normal"] = get("inputN")
            return Node("bump", p, "vector")
        return Node("normalmap", {"in": value, "scale": scale}, "vector")
    if op == "pxrmix":
        weight = get("mixer", 0.)
        if get("clampMixer"):
            weight = out.add(key + "__weight", "clamp", {"in": weight, "low": 0., "high": 1.}, "float")
        return Node("mix", {"fg": get("color2", _WHITE), "bg": get("color1", _BLACK), "mix": weight})
    if op == "pxrclamp":
        warn("modulus")
        return Node("clamp", {"in": get("inputRGB", _BLACK), "low": get("min", _BLACK), "high": get("max", _WHITE)})
    if op == "pxrinvert":
        warn("colorModel")
        if not all(get("invertChannel" + str(i), 1) for i in range(3)):
            out.note("approximated", key, "Inverting all RGB channels")
        return Node("invert", {"in": get("inputRGB", _BLACK)})
    if op == "pxrtofloat":
        mode = get("mode", 0)
        if mode not in (0, 1, 2, "0", "1", "2"):
            out.note("unsupported", key, "PxrToFloat requires a single channel")
            return None
        return Node("extract", {"in": get("input", _BLACK), "index": int(mode)}, "float")
    value = get("input", 0.)
    if _active(value):
        warn("inputR", "inputG", "inputB")
    return Node("combine3", {"in" + str(i): value if _active(value) else get("input" + c, 0.)
                             for i, c in enumerate("RGB", 1)})


def convert(raw: Graph) -> Graph:
    # Normalize RenderMan-specific socket names without modifying the source.
    notes = list(raw.notes)

    def alias(value, key, name):
        if isinstance(value, Link):
            socket = value.output.lower().split(":")[-1]
            if socket in ("resultr", "resultg", "resultb", "resulta"):
                return Link(value.node, socket[-1])
            if socket in ("resultng", "results", "resultt", "resultradius"):
                notes.append(("unsupported", key, f"Disconnected {name} from {value.output}"))
                return None
        return value

    raw.validate()
    nodes = {}
    for key, node in raw.nodes.items():
        inputs = {s: mapped for s, v in node.inputs.items() if (mapped := alias(v, key, s)) is not None}
        nodes[key] = replace(node, inputs=inputs)
    return translate(replace(raw, nodes=nodes, notes=notes), map_node)


def sample() -> Graph:
    graph = Graph("RenderMan")
    uv = graph.add("uv", "PxrManifold2D", kind="vector")
    graph.add("albedo", "pxrtexture::3.0", {"filename": "paint.<UDIM>.tex", "linearize": 1, "manifold": uv})
    graph.outputs["surface"] = graph.add("paint", "PxrSurface", {
        "diffuseColor": Link("albedo", "resultRGB"), "presence": Link("albedo", "resultA"),
        "specularFresnelMode": 1, "specularRoughness": .32}, "surface")
    return graph
