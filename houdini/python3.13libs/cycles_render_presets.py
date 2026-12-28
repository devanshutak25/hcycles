# SPDX-License-Identifier: Apache-2.0
"""Opt-in quality presets for the Cycles Render Settings LOP."""


def _quality(samples, minimum, threshold, viewport, total, diffuse, transmission):
    return {
        "cycles:samples": samples,
        "cycles:integrator:use_adaptive_sampling": True,
        "cycles:integrator:adaptive_min_samples": minimum,
        "cycles:integrator:adaptive_threshold": threshold,
        "cycles:use_preview_adaptive_sampling": True,
        "cycles:preview_adaptive_min_samples": 4,
        "cycles:preview_adaptive_threshold": viewport,
        "cycles:integrator:max_bounce": total,
        "cycles:integrator:max_diffuse_bounce": diffuse,
        "cycles:integrator:max_transmission_bounce": transmission,
    }


PRESETS = {
    "lookdev": _quality(64, 8, 0.05, 0.08, 8, 3, 6),
    "interactive": _quality(16, 4, 0.1, 0.15, 4, 2, 4),
    "production": _quality(1024, 32, 0.01, 0.05, 12, 4, 12),
    "animation": _quality(512, 64, 0.015, 0.05, 12, 4, 12),
    "archviz": _quality(2048, 64, 0.005, 0.04, 16, 8, 16),
}


_LABELS = {
    "lookdev": "Lookdev (materials and lighting)",
    "interactive": "Interactive (fast previews)",
    "production": "Production (final stills)",
    "animation": "Animation (frame sequences)",
    "archviz": "Archviz (interiors and glass)",
}


def _choice_label(name):
    values = PRESETS[name]
    return (f"{_LABELS[name]}   |   {values['cycles:samples']} max samples"
            f"   |   {values['cycles:integrator:max_bounce']} bounces")


def apply(node, name):
    """Apply a named preset as one undo step and return its key."""
    if name not in PRESETS:
        raise ValueError("Unknown Cycles render preset: %s" % name)

    import hou

    changes = []
    for key, value in PRESETS[name].items():
        parm = node.parm(hou.text.encodeParm(key))
        if parm is None or parm.isLocked() or parm.keyframes():
            raise ValueError("Expected an editable, unanimated Cycles parameter: %s" % key)
        changes.append((parm, value))

    with hou.undos.group("Cycles render preset: " + name):
        for parm, value in changes:
            parm.set(value, follow_parm_reference=False)
    return name


def choose(node):
    """Show a single-choice dialog. Cancel leaves the node untouched."""
    import hou

    names = tuple(PRESETS)
    selected = hou.ui.selectFromList(
        tuple(_choice_label(name) for name in names),
        exclusive=True, clear_on_cancel=True, title="Cycles Render Preset",
        message=f"Replace final and viewport sampling and bounce settings on {node.path()}.")
    return apply(node, names[selected[0]]) if selected else None
