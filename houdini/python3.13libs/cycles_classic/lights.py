# SPDX-License-Identifier: Apache-2.0
"""Export Houdini OBJ lights into a Cycles standalone scene."""
import math
import os
import warnings
from xml.etree.ElementTree import Element, SubElement, tostring


def _numbers(values):
    return " ".join(format(x, ".9g") for x in values)


def _value(node, frame, key, default):
    parm = node.parm(key)
    if parm is None:
        return default
    if isinstance(default, str):
        return parm.evalAsStringAtFrame(frame)
    return parm.evalAtFrame(frame)


def _transform(node, frame):
    import hou
    return node.worldTransformAtTime(hou.frameToTime(frame))


def _connect(graph, source, target):
    SubElement(graph, "connect", {"from": source, "to": target})


def _environment(graph, node, frame, color, index):
    name = f"sky{index}"
    filename = _value(node, frame, "env_map", "")
    if filename.startswith("op:"):
        from .cop_textures import resolve
        try:
            filename = resolve(filename, frame)
        except ValueError as exc:
            warnings.warn(str(exc), RuntimeWarning)
            filename = ""
    if _value(node, frame, "skymap_enable", False):
        warnings.warn(f"{node.path()} requires a baked environment map, using constant color")
        filename = ""
    if filename:
        # Texture mapping inverts XYZ rotation. Convert from Houdini Y-up
        # to the equirectangular sampler's Z-up after undoing OBJ rotation.
        x, y, z = _transform(node, frame).extractRotates()
        rotation = _numbers(map(math.radians, (x - 90, y, z)))
        SubElement(graph, "environment_texture", name=name + "_map",
                   filename=os.path.abspath(filename).replace("\\", "/"),
                   **{"tex_mapping.rotation": rotation})
        SubElement(graph, "mix", name=name + "_tint", mix_type="multiply",
                   fac="1", color2=color)
        _connect(graph, name + "_map color", name + "_tint color1")
    SubElement(graph, "background", name=name, color=color, strength="1")
    if filename:
        _connect(graph, name + "_tint color", name + " color")
    return name + " background"


def _objects(root):
    for obj in root.children():
        kind = obj.type().name().split("::")[0]
        if kind in ("hlight", "light", "envlight", "ambient", "subnet"):
            if obj.isObjectDisplayed():
                if kind == "subnet":
                    yield from _objects(obj)
                else:
                    yield obj, kind


def lights(root, frame):
    """Return sibling XML elements, with one additive world and no default fill."""
    scene = Element("fragment")
    world = SubElement(scene, "background")
    skies = []
    shader = None
    for obj, kind in _objects(root):
        def read(key, default):
            return _value(obj, frame, key, default)

        if not read("light_enable", True):
            continue
        power = read("light_intensity", 1) * 2 ** read("light_exposure", 0.0)
        color = _numbers(power * read("light_color" + c, 1) for c in "rgb")
        if kind in ("envlight", "ambient"):
            skies.append(_environment(world, obj, frame, color, len(skies)))
            continue

        shape = read("light_type", "point")
        attrs = {}
        if shape in ("grid", "disk"):
            mode = "area"
            attrs.update(sizeu=str(read("areasize1", 1)), sizev=str(read("areasize2", 1)),
                         ellipse=str(shape == "disk").lower())
        elif shape in ("distant", "sun"):
            mode = "sun"
            attrs["angle"] = str(math.radians(read("vm_envangle", 0)) if shape == "sun" else 0)
        elif shape in ("point", "sphere"):
            mode = "point"
            if shape == "sphere":
                attrs["radius"] = str(read("areasize1", 1) / 2)
            if read("coneenable", False):
                mode = "spot"
                angle = max(0.001, min(180, read("coneangle", 45)))
                attrs.update(angle=str(math.radians(angle)),
                             smooth=str(min(1, max(0, 2 * read("conedelta", 0) / angle))))
        else:
            warnings.warn(f"{obj.path()} unsupported light shape {shape}, skipping")
            continue
        if shape in ("grid", "disk", "sphere"):
            attrs["normalize"] = str(bool(read("normalizearea", True))).lower()
        if shader is None:
            shader = SubElement(scene, "shader", name="__classic_light_emission")
            SubElement(shader, "emission", name="emit", color="1 1 1", strength="1")
            _connect(shader, "emit emission", "output surface")
        state = SubElement(scene, "state", shader=shader.get("name"))
        # The XML reader transposes Houdini's row-major matrix on input.
        transform = SubElement(state, "transform", matrix=_numbers(_transform(obj, frame).asTuple()))
        shadow = read("shadow_type", "raytrace") not in ("off", "0")
        SubElement(transform, "light", name=obj.path(), light_type=mode,
                   strength=color, cast_shadow=str(shadow).lower(), use_mis="true", **attrs)

    if skies:
        output = skies[0]
        for i, other in enumerate(skies[1:], 1):
            name = f"sum{i}"
            SubElement(world, "add_closure", name=name)
            _connect(world, output, name + " closure1")
            _connect(world, other, name + " closure2")
            output = name + " closure"
        SubElement(scene, "light", light_type="background", use_mis="true")
    else:
        SubElement(world, "background", name="black", color="0 0 0", strength="0")
        output = "black background"
    _connect(world, output, "output surface")
    return "\n".join(tostring(child, encoding="unicode") for child in scene)
