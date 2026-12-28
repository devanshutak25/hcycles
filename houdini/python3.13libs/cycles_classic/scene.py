# SPDX-License-Identifier: Apache-2.0
"""Assemble a classic OBJ snapshot for the Cycles standalone XML reader."""

from xml.etree import ElementTree as ET


# These objects can have render SOPs for their viewport guides.
_GUIDES = {
    "cam", "camera", "stereocam", "switcher", "null", "bone", "muscle",
    "light", "hlight", "envlight", "ambient", "indirectlight", "gilight",
    "portal", "sunlight", "skylight", "arealight", "distantlight",
}


def _objects(node, camera):
    if node.type().category().name() == "Object":
        if node == camera or not node.isObjectDisplayed():
            return
        for key in ("renderable", "vm_renderable"):
            parm = node.parm(key)
            if parm is not None and not parm.eval():
                return
        if node.type().nameComponents()[2] in _GUIDES:
            return

    category = node.childTypeCategory()
    if category is None:
        return
    if category.name() == "Object":
        for child in node.children():
            yield from _objects(child, camera)
    elif category.name() == "Sop" and node.renderNode() is not None:
        yield node


def _check_elements(parent, allowed, source):
    # Shader graphs have their own node vocabulary. Only descend through
    # wrappers that the standalone reader recursively treats as scenes.
    for node in parent:
        if node.tag in ("transform", "state", "object"):
            _check_elements(node, allowed, source)
        elif node.tag not in allowed:
            raise ValueError(f"Unexpected <{node.tag}> in Cycles XML from {source}")


def _fragment(xml, source, allowed):
    """Parse multiple sibling elements without accepting a second scene root."""
    try:
        fragment = ET.fromstring("<fragment>" + xml + "</fragment>")
    except ET.ParseError as exc:
        raise ValueError(f"Invalid Cycles XML from {source}: {exc}") from exc
    for node in fragment.iter():
        if (node.text or "").strip() or (node.tail or "").strip():
            raise ValueError(f"Unexpected content in Cycles XML from {source} at <{node.tag}>")
    _check_elements(fragment, allowed, source)
    return fragment


class GeometryTracker:
    """Main-thread cache for one scene. revision(obj, frame) must cover all
    extraction inputs, including transforms, assignments and packed assets.
    Return None for unknown dependencies. Use immutable revision values.
    """

    def __init__(self, revision):
        self.revision = revision
        self.clear()

    def clear(self):
        self._entries = {}


def _geometry(obj, frame, *, include_special=True, include_instances=True):
    from .instances import instances
    from .mesh import meshes
    from .special import special

    extractors = [meshes]
    if include_instances:
        extractors.append(instances)
    if include_special:
        extractors.append(special)
    for extract in extractors:
        for record in extract(obj, frame):
            source = f"{obj.path()} ({record['name']})"
            geometry = _fragment(record["xml"], source, {"mesh"})
            path = record["material"] if len(geometry) else None
            yield geometry, path, tuple(record.get("warnings", ()))


def export(root, camera, frame, *, tracker=None, **options):
    """Snapshot the current Houdini frame. The caller owns frame changes."""
    from .camera import camera_xml
    from .lights import lights
    from .materials import shader

    warnings = options.get("warnings")
    scene = ET.Element("cycles")
    view = _fragment(camera_xml(camera, frame, **options), camera.path(),
                     {"camera", "integrator", "film"})
    if len(list(view.iter("camera"))) != 1:
        raise ValueError(f"Expected one Cycles camera from {camera.path()}")
    scene.extend(view)
    scene.extend(_fragment(lights(root, frame), "lights", {"shader", "background", "light"}))

    names = {}
    entries = {}
    for obj in _objects(root, camera):
        records = _geometry(obj, frame)
        if tracker is not None:
            revision = tracker.revision(obj, frame)
            if revision is not None:
                key = (obj.path(), obj.sessionId(), frame)
                cached = tracker._entries.get(key)
                records = cached[1] if cached and cached[0] == revision else tuple(records)
                entries[key] = (revision, records)
        for geometry, path, messages in records:
            if warnings is not None:
                warnings.extend(messages)
            if not len(geometry):
                continue
            if path not in names:
                name = f"classic_mat_{len(names) + 1}"
                material = _fragment(shader(path, name, frame), path, {"shader"})
                if (len(material) != 1 or material[0].tag != "shader"
                        or material[0].get("name") != name):
                    raise ValueError(f"Expected shader {name} from {path}")
                scene.extend(material)
                names[path] = name
            state = ET.SubElement(scene, "state", shader=names[path])
            state.extend(geometry)
    xml = ET.tostring(scene, encoding="unicode")
    if tracker is not None:
        # Commit only complete snapshots and drop hidden or removed objects.
        tracker._entries = entries
    return xml


def render_snapshot(xml, output, **options):
    """Render export() output on any thread, using its resolved camera size."""
    from . import worker

    # Standalone's CLI defaults override the XML. Read only the camera prefix
    # so even a large geometry snapshot needs no second full parse.
    parser = ET.XMLPullParser(events=("start",))
    for offset in range(0, len(xml), 4096):
        parser.feed(xml[offset:offset + 4096])
        for _, node in parser.read_events():
            if node.tag == "camera":
                for key in ("width", "height"):
                    if key not in node.attrib:
                        raise ValueError(f"Missing Cycles camera {key}")
                    options[key] = int(node.attrib[key])
                return worker.render(xml, output, **options)
    raise ValueError("No camera in the Cycles scene")
