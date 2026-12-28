# SPDX-License-Identifier: Apache-2.0
"""Lower RenderMan Lama closures to Standard Surface and shader mixes."""
from dataclasses import replace
import re

from ..graph import Graph, Link, Node
from ..translate import pick, translate

_NAMES = {
    "surface", "mix", "layer", "add", "diffuse", "conductor", "dielectric",
    "emission", "sheen", "sss", "translucent", "generalizedschlick",
    "iridescence", "hairchiang", "lpe", "tricolorsss",
}
_WHITE = (1., 1., 1.)
_BLACK = (0., 0., 0.)
_GREY = (.18, .18, .18)


def _name(op):
    token = re.sub(r"::[0-9.]+$", "", op.lower())
    token = re.split(r"[:/|.]", token)[-1].replace("_", "")
    match = re.fullmatch(r"(?:nd|mtlx|rman|pxr)?lama([a-z]+?)(?:bsdf|edf)?", token)
    return match[1] if match and match[1] in _NAMES else None


def matches(op: str) -> bool:
    return _name(op) is not None


def _surface(**params):
    return Node("standard_surface", {"base": 0., "specular": 0., **params}, "surface")


def _mix(bg, fg, factor):
    return Node("mix_shader", {"bg": bg, "fg": fg, "mix": factor}, "surface")


def _network(name, key, inputs, out, helper):
    def branch(*aliases):
        link = pick(inputs, *aliases)
        if isinstance(link, Link) and out.nodes[link.node].kind == "surface":
            return link
        out.note("unsupported", key, f"Missing or invalid Lama closure on {aliases[0]}")

    if name == "surface":
        front = branch("materialFront", "front", "material", "bxdf")
        if pick(inputs, "materialBack", "back") or pick(inputs, "materialSides") in (2, "2"):
            out.note("approximated", key, "Separate sides unavailable, using the front material")
        if pick(inputs, "exteriorIOR", default=1.) != 1.:
            out.note("unsupported", key, "Exterior IOR ignored")
        presence = pick(inputs, "presence", "opacity", default=1.)
        if front is None or presence == 1.:
            return front
        empty = helper("transparent", "standard_surface",
                       {"base": 0., "specular": 0., "opacity": _BLACK}, "surface")
        return _mix(empty, front, presence)

    if name == "layer":
        bg = branch("materialBase", "base", "bottom")
        fg = branch("materialTop", "top")
        factor = pick(inputs, "topMix", "mix", default=1.)
        out.note("approximated", key, "Layer uses topMix without thickness or inter-layer scattering")
    else:
        bg = branch("material1", "bg")
        fg = branch("material2", "fg")
        factor = pick(inputs, "mix", default=0.)
    if not bg or not fg:
        return bg or fg
    if name == "add":
        a = pick(inputs, "weight1", default=1.)
        b = pick(inputs, "weight2", default=0.)
        out.note("approximated", key, "Additive weights normalized for shader mix, total gain lost")
        if isinstance(a, Link) or isinstance(b, Link):
            total = helper("sum", "add", {"in1": a, "in2": b})
            safe = helper("denominator", "clamp", {"in": total, "low": 1e-8, "high": 2.})
            factor = helper("ratio", "divide", {"in1": b, "in2": safe})
        elif a + b == 0:
            return _surface()
        else:
            factor = b / (a + b)
    return _mix(bg, fg, factor)


def _ior(inputs, helper, key, out):
    mode = pick(inputs, "fresnelMode")
    f0 = pick(inputs, "reflectivity")
    if mode in (1, "1", "scientific", "Scientific") or f0 is None:
        return pick(inputs, "IOR", default=1.5)
    if isinstance(f0, Link):
        bounded = helper("f0", "clamp", {"in": f0, "low": 0., "high": .9999})
        root = helper("sqrt", "power", {"in1": bounded, "in2": .5})
        num = helper("numerator", "add", {"in1": 1., "in2": root})
        den = helper("denominator", "subtract", {"in1": 1., "in2": root})
        return helper("ior", "divide", {"in1": num, "in2": den})
    if not 0 <= f0 <= .9999:
        out.note("approximated", key, "Reflectivity clamped for finite dielectric IOR")
    root = max(0., min(f0, .9999)) ** .5
    return (1. + root) / (1. - root)


def _lobe(name, key, inputs, out, helper):
    def get(*names, default=None):
        return pick(inputs, *names, default=default)

    prefix = "genSchlick" if name == "generalizedschlick" else name
    normal = get(prefix + "Normal", "normal", "N")
    params = {"normal": normal} if normal and normal != _BLACK else {}
    rough = get("roughness", default=0. if name in ("diffuse", "translucent", "iridescence") else .1)
    color = get(prefix + "Color", "color", default=_GREY)
    if name == "diffuse":
        return _surface(base=1., base_color=color, diffuse_roughness=rough, **params)
    if name == "emission":
        return _surface(emission=get("intensity", "gain", default=1.),
                        emission_color=get("emissionColor", "color", default=_BLACK))
    if name == "sheen":
        return _surface(sheen=1., sheen_color=get("sheenColor", "color", default=_WHITE),
                        sheen_roughness=rough, **params)
    if name == "sss":
        out.note("approximated", key, "SSS profile and unit convention may differ")
        return _surface(base=1., base_color=color, subsurface=1., subsurface_color=color,
                        subsurface_radius=get("sssRadius", "radius", default=_BLACK),
                        subsurface_scale=get("sssScale", "scale", default=1.),
                        subsurface_anisotropy=get("sssAnisotropy", default=0.), **params)
    if name == "translucent":
        out.note("approximated", key, "Diffuse transmission represented by thin rough transmission")
        return _surface(transmission=1., transmission_color=color, thin_walled=True,
                        specular_roughness=1., **params)
    if name in ("hairchiang", "lpe", "tricolorsss"):
        out.note("unsupported", key, f"No Standard Surface equivalent for Lama {name}")
        return None

    for socket in ("tailMix", "dispersionSpread", "dispersionAbbe", "overrideExteriorIOR",
                   "anisotropyDirection", "direction"):
        value = get(socket)
        if value and value != _BLACK:
            out.note("unsupported", key, f"Lama {socket} ignored")
    params.update(specular=1., specular_roughness=rough,
                  specular_anisotropy=get("anisotropy", default=0.),
                  specular_rotation=get("anisotropyRotation", "rotation", default=0.))
    if name == "conductor":
        out.note("approximated", key, "Metal uses normal-incidence color without edge tint")
        metal = get("reflectivity", "color", default=(.945, .7772, .3737))
        if get("fresnelMode") in (1, "1", "scientific", "Scientific"):
            eta = get("IOR", default=(.18, .42, 1.37))
            k = get("extinction", default=(3.42, 2.35, 1.77))
            if isinstance(eta, tuple) and isinstance(k, tuple):
                metal = tuple(((n-1)**2 + x*x) / ((n+1)**2 + x*x) for n, x in zip(eta, k))
            else:
                out.note("unsupported", key, "Complex IOR maps ignored, using reflectivity")
        tint = get("tint", default=_WHITE)
        if tint != _WHITE:
            metal = helper("tint", "multiply", {"in1": metal, "in2": tint}, "color")
        return _surface(base=1., base_color=metal, metalness=1., **params)
    if name == "iridescence":
        out.note("approximated", key, "Thin film replaces Lama hue and angle ramps")
        lo = get("minFilmThickness", default=400.)
        hi = get("maxFilmThickness", default=800.)
        t = get("relativeFilmThickness", default=.5)
        thickness = helper("film", "mix", {"bg": lo, "fg": hi, "mix": t})
        return _surface(thin_film_thickness=thickness, thin_film_IOR=get("filmIOR", default=1.3),
                        **params)
    if name == "generalizedschlick":
        out.note("approximated", key, "Generalized Schlick profile replaced by dielectric IOR 1.5")
        ior = 1.5
    else:
        ior = _ior(inputs, helper, key, out)
    scatter = get("scatterColor", default=_BLACK)
    if scatter != _BLACK:
        params.update(transmission_scatter=scatter,
                      transmission_scatter_anisotropy=get("scatterAnisotropy", default=0.),
                      transmission_depth=get("absorptionRadius", default=1.))
        out.note("approximated", key, "Interior scattering uses Standard Surface transmission")
    absorption = get("absorptionColor", default=_WHITE)
    if absorption != _WHITE:
        params.update(transmission_depth=get("absorptionRadius", default=1.))
        if get("transmissionTint", default=_WHITE) != _WHITE:
            out.note("unsupported", key, "Absorption takes precedence over transmission tint")
    else:
        absorption = get("transmissionTint", default=_WHITE)
    return _surface(specular_IOR=ior, specular_color=get("reflectionTint", default=_WHITE),
                    transmission=1., transmission_color=absorption, **params)


def convert(raw: Graph) -> Graph:
    def mapper(key, node, inputs, out):
        name = _name(node.op)
        if not name:
            from . import renderman
            return renderman.map_node(key, node, inputs, out)

        def helper(suffix, op, values, kind="float"):
            path = f"{key}__{suffix}"
            while path in raw.nodes or path in out.nodes:
                path += "_"
            return out.add(path, op, values, kind)

        if name in ("surface", "layer", "add", "mix"):
            return _network(name, key, inputs, out, helper)
        return _lobe(name, key, inputs, out, helper)

    # Pxr patterns use resultA and resultR/G/B alongside resultRGB.
    def channel(value):
        if isinstance(value, Link):
            socket = value.output.lower().split(":")[-1]
            if socket in ("resulta", "resultr", "resultg", "resultb"):
                return Link(value.node, socket[-1])
        return value

    nodes = {k: replace(n, inputs={s: channel(v) for s, v in n.inputs.items()})
             for k, n in raw.nodes.items()}
    return translate(replace(raw, nodes=nodes), mapper)


def sample() -> Graph:
    raw = Graph("Lama")
    paint = raw.add("paint", "LamaDiffuse", {"diffuseColor": (.08, .3, .6)}, "surface")
    metal = raw.add("metal", "LamaConductor", {"roughness": .23}, "surface")
    blend = raw.add("blend", "LamaMix", {"material1": paint, "material2": metal, "mix": .35}, "surface")
    raw.outputs["surface"] = raw.add("surface", "LamaSurface", {"materialFront": blend}, "surface")
    return raw
