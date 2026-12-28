# SPDX-License-Identifier: Apache-2.0
"""Translate an assigned Houdini material into a standalone Cycles shader."""
import os
import re
import warnings
from xml.etree import ElementTree as ET

from cycles_convert import discovery
from cycles_convert.api import canonicalize
from cycles_convert.cycles import _Compiler
from cycles_convert.graph import Link
from cycles_convert.plan import Plan, Socket

from . import cop_textures


def _literal(value):
    if isinstance(value, (tuple, list)):
        return " ".join(map(_literal, value))
    if isinstance(value, bool):
        return "1" if value else "0"
    return str(value)


def _xml(plan, name):
    root = ET.Element("shader", name=name)
    if "cycles_displacement_method" in plan.settings:
        root.set("displacement_method", plan.settings["cycles_displacement_method"])
    # The XML reader resolves connections immediately. Reserve its built-in
    # "output" and never put source paths into whitespace-delimited endpoints.
    ids = {key: f"n{i}" for i, key in enumerate(plan.nodes)}
    for key, node in plan.nodes.items():
        attrs = {k: _literal(v) for k, v in node.parms.items()}
        # Match Hydra's enum_tokens.h when writing current Cycles XML.
        if node.type in {"principled_bsdf", "metallic_bsdf", "glossy_bsdf", "glass_bsdf"}:
            distribution = attrs.get("distribution")
            if distribution in ("ggx", "multi_ggx"):
                attrs["distribution"] = "single_ggx" if distribution == "ggx" else "ggx"
        if node.type == "image_texture" and "filename" in attrs:
            attrs["filename"] = re.sub(r"<(?:udim|uvtile)>", lambda m: m[0].upper(),
                                       attrs["filename"], flags=re.IGNORECASE)
        attrs["name"] = ids[key]
        ET.SubElement(root, node.type, attrs)

    def connect(source, dest):
        ET.SubElement(root, "connect", {"from": f"{ids[source.node]} {source.output}", "to": dest})

    for key, field, source in plan.links:
        connect(source, f"{ids[key]} {field}")
    for terminal, source in plan.outputs.items():
        connect(source, f"output {terminal}")
    return ET.tostring(root, encoding="unicode")


def _native(raw):
    """Already-native Cycles VOPs need no intermediate surface conversion."""
    plan = Plan(raw.name)
    for key, node in raw.topological():
        op = node.op.split("::")[0]
        if not op.startswith("cycles_"):
            raise ValueError(f"Mixed native Cycles network contains {node.op}")
        plan.add(op.removeprefix("cycles_"), key)
        for field, value in node.inputs.items():
            if isinstance(value, Link):
                value = Socket(value.node, value.output)
            plan.set(key, field, value)
    for terminal, link in raw.outputs.items():
        plan.outputs[terminal] = Socket(link.node, link.output)
    return plan


def _plan(raw):
    surface = raw.outputs.get("surface")
    if surface and raw.nodes[surface.node].op.startswith("cycles_"):
        return _native(raw)
    return _Compiler(canonicalize(raw)).compile()


def _assigned(path, frame=None):
    import hou

    materials = discovery.sources(path)
    if len(materials) != 1:
        raise ValueError(f"Expected one material, found {len(materials)}")
    plan = _plan(materials[0][1])
    for node in plan.nodes.values():
        filename = node.parms.get("filename")
        if filename:
            expanded = (hou.text.expandString(filename) if frame is None
                        else hou.text.expandStringAtFrame(filename, frame))
            if expanded.startswith("op:"):
                node.parms["filename"] = cop_textures.resolve(
                    expanded, hou.frame() if frame is None else frame)
            else:
                node.parms["filename"] = os.path.abspath(expanded).replace("\\", "/")
    return plan


def shader(path, name, frame=None):
    """Return one shader fragment. Unassigned geometry gets neutral diffuse."""
    if path:
        try:
            return _xml(_assigned(path, frame), name)
        except (ImportError, ValueError, RuntimeError, LookupError, TypeError) as exc:
            warnings.warn(f"Using diffuse material for {path}: {exc}", RuntimeWarning, stacklevel=2)
    return _xml(default_plan(), name)


def default_plan():
    """Use the same neutral surface in both Classic backends."""
    plan = Plan()
    key = plan.add("diffuse_bsdf", "default", color=(0.5, 0.5, 0.5))
    plan.outputs["surface"] = Socket(key, "BSDF", "closure")
    return plan
