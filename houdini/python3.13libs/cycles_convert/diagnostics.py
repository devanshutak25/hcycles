# SPDX-License-Identifier: Apache-2.0

"""Structural compatibility of a translated material, including reader and writer notes."""

from .graph import Graph, Link


_SUPPORTED = frozenset("""
    standard_surface open_pbr_surface image texcoord constant multiply add subtract
    divide power mix invert clamp extract combine3 normalmap bump displacement
    mix_shader noise3d mincomponent maxcomponent
""".split())


def _fix(category, message, op):
    """Choose guidance from the existing reader and writer notes."""
    text = message.casefold()
    if category == "baked":
        return "Keep the source network and regenerate the texture after parameter or UV changes."
    if text.startswith("graph cycle"):
        return "Break the feedback connection in the listed nodes and analyze again."
    if text.startswith(("broken link", "invalid link", "disconnected", "requires a linked",
                        "shader mix needs", "mix requires", "missing numeric", "missing normal map",
                        "cannot supply", "unknown cycles output", "unknown materialx output")):
        return "Reconnect the indicated input to a supported output of the same socket type."
    if text.startswith(("unsupported surface", "material has no connected outputs")) or any(
            phrase in text for phrase in ("no connected surface", "could not translate")):
        return "Connect a supported surface shader to the material output and verify the source renderer."
    if category == "failed":
        return "Check the source format, renderer and file access, then retry this material separately."
    if "color and data" in text or "color space" in text:
        return "Separate color and data samplers. Set data maps to raw and verify the color map profile."
    if text.startswith(("missing texture file", "cannot identify tile")) or "udim" in text:
        return "Relink the texture and verify the <UDIM> pattern and tile files for tiled images."
    if "file path" in text or text.startswith(("missing file", "cannot check texture")):
        return "Set a readable image file path and rerun analysis with --check-files."
    if "current value" in text or "animation" in text or "static values" in text:
        return "Recreate the animated parameter on the destination and check its keyframes."
    if "wrap mode" in text or "using periodic" in text:
        return "Choose a supported image wrap mode and inspect sampling outside the 0–1 UV range."
    if "channel" in text or "component" in text:
        return "Select the intended texture channel explicitly before connecting the scalar input."
    if "blend mode" in text or "linear mixes" in text:
        return "Rebuild the layer blend and mask in the destination or bake the combined color."
    if "uv set" in text or op == "texcoord":
        return "Bind the intended UV set explicitly and check texture placement."
    if op in ("normalmap", "bump") or "normal map" in text:
        return "Check the normal map convention, raw sampling and strength on the destination."
    if op == "noise3d" or "noise" in text:
        return "Bake the source noise to a texture and reconnect it using the same coordinates."
    if category == "approximated":
        return "Compare the affected input with the source and tune its destination value or rebuild the mapping."
    return "Replace the unsupported node with supported operators or bake its data output to a texture."


def failure(path, error):
    """Report failures before a usable canonical graph exists."""
    message = str(error)
    fix = _fix("failed", message, "")
    return {"path": path, "status": "failed", "error": message, "suggested_fix": fix}


def report(graph: Graph) -> dict:
    """Assess the current graph without mutating it or predicting render quality.

    Coverage counts distinct output dependencies with a canonical operator and
    no unsupported note on that node. Dropped source nodes have no representation
    in this denominator, but their notes still affect the assessment.
    """
    warnings, info = [], []
    counts = dict.fromkeys(("unsupported", "approximated", "baked", "info"), 0)
    unsupported = set()

    def record(category, key, message):
        node = graph.nodes.get(key) if key else None
        path = node.meta.get("path") if node else None
        location = path if isinstance(path, str) and path else key or graph.name
        entry = {"category": category, "node": key, "location": location,
                 "message": message}
        if category != "info":
            entry["operator"] = node.op if node else None
            entry["suggested_fix"] = _fix(category, message, entry["operator"])
        counts[category] += 1
        if category == "unsupported":
            unsupported.add(key)
        (info if category == "info" else warnings).append(entry)

    reachable = set()
    try:
        graph.validate()
    except ValueError as error:
        record("unsupported", "", str(error))
        status = "invalid"
    else:
        for note in graph.notes:
            record(*note)
        pending = list(graph.outputs.values())
        if not pending:
            record("unsupported", "", "Material has no connected outputs.")
        while pending:
            key = pending.pop().node
            if key in reachable:
                continue
            reachable.add(key)
            node = graph.nodes[key]
            if node.op not in _SUPPORTED and key not in unsupported:
                record("unsupported", key, f"Unknown canonical operator {node.op!r}.")
            pending.extend(value for value in node.inputs.values() if isinstance(value, Link))

        if not any(graph.nodes[link.node].op in _SUPPORTED for link in graph.outputs.values()):
            status = "unsupported"
        elif unsupported:
            status = "partial"
        elif warnings:
            status = "with limitations"
        else:
            status = "compatible"

    covered = len(reachable - unsupported)
    return {
        "name": graph.name,
        "status": status,
        "outputs": sorted(graph.outputs),
        "coverage": {"covered": covered, "reachable": len(reachable),
                     "ratio": covered / len(reachable) if reachable else None},
        "visual_fidelity": "unassessed",
        "counts": counts,
        "warnings": warnings,
        "info": info,
    }


def summary(graph: Graph) -> str:
    """Format the same assessment for a material comment or console."""
    return format_report(report(graph))


def format_report(data: dict) -> str:
    if data["status"] == "failed":
        return f"Failed to convert {data['path']}: {data['error']}\n  Suggested fix: {data['suggested_fix']}"
    coverage = data["coverage"]
    amount = (f"{coverage['covered']}/{coverage['reachable']} reachable nodes"
              if coverage["reachable"] else "unavailable")
    lines = [f"{data['name']} — compatibility: {data['status']}",
             f"Graph coverage: {amount}. Visual fidelity has not been assessed."]
    for item in data["warnings"] + data["info"]:
        lines.append(f"- {item['category']} at {item['location']}: {item['message']}")
        if item.get("suggested_fix"):
            lines.append(f"  Suggested fix: {item['suggested_fix']}")
    return "\n".join(lines)
