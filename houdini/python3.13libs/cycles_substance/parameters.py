# SPDX-License-Identifier: Apache-2.0
"""Spare parameters for one inspected Substance graph. Call HOM on the main thread."""

import hashlib
import json
import re

_FOLDER = "cycles_substance_inputs"
_TAG = "cycles_substance_id"


def _shape(kind):
    kind = kind.lower().strip()
    if kind in ("bool", "boolean", "toggle"):
        return "bool", 1
    if kind in ("str", "string"):
        return "string", 1
    match = re.fullmatch(r"(float|int|integer|color|vector)([1-4]?)", kind)
    if match:
        base, size = match.groups()
        return ("int" if base == "integer" else base,
                int(size or (3 if base in ("color", "vector") else 1)))
    return None


def _numbers(raw, cast):
    if isinstance(raw, str):
        raw = raw.strip(" []()").replace(",", " ").split()
    if not isinstance(raw, (tuple, list)):
        raw = [raw]
    return tuple(cast(x) for x in raw)


def _template(hou, graph, item, shape):
    identifier = item["id"]
    kind, size = shape
    # Include storage type so incompatible changes never overwrite old channels.
    key = json.dumps([graph, identifier, kind, size]).encode()
    name = "cycles_sbs_" + hashlib.sha256(key).hexdigest()[:24]
    label = item.get("label") or identifier
    tags = {_TAG: identifier}
    default = item.get("default")
    if kind == "string":
        return hou.StringParmTemplate(name, label, 1, default_value=(default or "",), tags=tags)
    if kind == "bool":
        if isinstance(default, (tuple, list)):
            default = default[0]
        if isinstance(default, str):
            default = default.lower().strip() in ("true", "yes", "1", "on")
        return hou.ToggleParmTemplate(name, label, default_value=bool(default), tags=tags)

    cast = int if kind == "int" else float
    components = _numbers(0 if default is None else default, cast)
    if len(components) == 1:
        components *= size
    if len(components) != size:
        raise ValueError(f"{identifier} requires {size} components")
    options = {}
    for bound, reduce in (("min", min), ("max", max)):
        if item.get(bound) is not None:
            options[bound] = reduce(_numbers(item[bound], cast))
    if kind == "color" and size in (3, 4):
        options.update(look=hou.parmLook.ColorSquare, naming_scheme=hou.parmNamingScheme.RGBA)
    template = hou.IntParmTemplate if kind == "int" else hou.FloatParmTemplate
    return template(name, label, size, default_value=components, tags=tags, **options)


def _renderable(item):
    # Without published metadata only the engine knows the authored default.
    return (item["id"] != "$outputsize" and item.get("default") is not None
            and re.fullmatch(r"(FLOAT|INTEGER)[1-4]", item["type"]) is not None)


_GROUP = "cycles_substance_group"
_PRESET = "cycles_substance_preset"


def _leaves(hou, folder):
    for template in folder.parmTemplates():
        if isinstance(template, hou.FolderParmTemplate) and _GROUP in template.tags():
            yield from _leaves(hou, template)
        else:
            yield template


def _is_preset(template):
    return (template.name().startswith(_PRESET + "_")
            and template.tags().get(_GROUP) == "preset")


def _grouped(hou, groups, descriptor):
    presets = descriptor.get("presets")
    controls = []
    if presets:
        labels = tuple(dict.fromkeys(presets))
        key = json.dumps([descriptor["id"], labels]).encode()
        controls.append(hou.MenuParmTemplate(
            _PRESET + "_" + hashlib.sha256(key).hexdigest()[:24], "Published Preset",
            tuple(str(i) for i in range(len(labels) + 1)),
            menu_labels=("Graph Defaults", *labels), tags={_GROUP: "preset"}))
    for label, children in groups.items():
        name = "cycles_sbs_group_" + hashlib.sha256(label.encode()).hexdigest()[:24]
        controls.append(hou.FolderParmTemplate(
            name, label, parm_templates=children, folder_type=hou.folderType.Simple,
            tags={_GROUP: label}))
    return controls


def configure(node, descriptor, *, render_only=False, dynamic=False):
    """Refresh controls in descriptor order. Return ids of unsupported inputs."""
    import hou

    group = node.parmTemplateGroup()
    old = group.find(_FOLDER)
    previous = []
    if old is not None:
        if isinstance(old, hou.FolderParmTemplate):
            previous = list(_leaves(hou, old))
        if not previous or any(_TAG not in t.tags() and not _is_preset(t) for t in previous):
            raise ValueError(f"Unrelated parameter occupies {_FOLDER}")

    groups = {}
    seen, skipped, controls = set(), [], []
    for item in descriptor["inputs"]:
        identifier = item["id"]
        if not identifier or identifier in seen:
            raise ValueError(f"Empty or duplicate Substance input id {identifier!r}")
        seen.add(identifier)
        shape = _shape(item["type"])
        if shape is None or (render_only and not _renderable(item)):
            skipped.append(identifier)
            continue
        template = _template(hou, descriptor["id"], item, shape)
        controls.append(template)
        if dynamic:
            label = (item.get("group") or "").strip() or "General"
            groups.setdefault(label, []).append(template)

    # Keep inactive channels on the node for graph switches and later reloads.
    active = {t.name() for t in controls}
    if dynamic:
        controls = _grouped(hou, groups, descriptor)
    visible = bool(controls)
    for template in previous:
        if _TAG in template.tags() and template.name() not in active:
            template.hide(True)
            controls.append(template)
    if controls:
        folder = hou.FolderParmTemplate(_FOLDER, "Substance", parm_templates=controls,
                                        folder_type=hou.folderType.Simple)
        folder.hide(not visible)
        if old is None:
            group.append(folder)
        else:
            group.replace(_FOLDER, folder)
        node.setParmTemplateGroup(group)
    elif old is not None:
        group.remove(_FOLDER)
        node.setParmTemplateGroup(group)
    return skipped


def values(node, *, render_only=False, overrides_only=False):
    """Evaluate active inputs at the current frame, keyed by original Substance id."""
    import hou

    result = {}
    folder = node.parmTemplateGroup().find(_FOLDER)
    if isinstance(folder, hou.FolderParmTemplate):
        for template in _leaves(hou, folder):
            identifier = template.tags().get(_TAG)
            # Older HIP files may still contain unsupported controls.
            if render_only and (identifier == "$outputsize" or not isinstance(
                    template, (hou.IntParmTemplate, hou.FloatParmTemplate))):
                continue
            if identifier and not template.isHidden():
                components = node.parmTuple(template.name()).eval()
                if overrides_only and tuple(components) == tuple(template.defaultValue()):
                    continue
                value = components[0] if len(components) == 1 else list(components)
                result[identifier] = bool(value) if isinstance(template, hou.ToggleParmTemplate) else value
    return result


def render_settings(node):
    """Read the published preset and explicit numeric overrides together."""
    import hou

    folder = node.parmTemplateGroup().find(_FOLDER)
    templates = folder.parmTemplates() if isinstance(folder, hou.FolderParmTemplate) else ()
    menu = next((t for t in templates if _is_preset(t)), None)
    preset = None
    if menu is not None:
        index = node.evalParm(menu.name())
        if index:
            if not 0 < index < len(menu.menuLabels()):
                raise ValueError("Invalid Substance preset selection")
            preset = menu.menuLabels()[index]
    return values(node, render_only=True, overrides_only=bool(preset)), preset
