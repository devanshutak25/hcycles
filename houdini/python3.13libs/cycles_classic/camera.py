# SPDX-License-Identifier: Apache-2.0
"""OBJ camera to standalone Cycles XML. Frame arguments are in Houdini frames."""
import math
from xml.etree import ElementTree as ET


def is_camera(node):
    """Only an OBJ cam provides the projection and transform we export."""
    if node is None:
        return False
    kind = node.type()
    return kind.category().name() == "Object" and kind.name() == "cam"


def _number(value, name):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"Non-finite {name}")
    return value


def _positive(value, name):
    value = _number(value, name)
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _size(value, name):
    value = _positive(value, name)
    if not value.is_integer():
        raise ValueError(f"{name} must be an integer")
    return int(value)


def _matrix(camera, frame, to_time, sx, sy):
    world = camera.worldTransformAtTime(to_time(frame))
    m = [_number(x, "camera transform") for x in world.asTuple()]
    if len(m) != 16 or m[3::4] != [0, 0, 0, 1]:
        raise ValueError("Expected an affine 4x4 camera transform")
    # Houdini uses row vectors and looks down local -Z. Strip inherited
    # uniform/nonuniform scale so it cannot change focal length or clipping.
    axes = []
    for i, scale in enumerate((sx, sy, -1)):
        axis = m[i*4:i*4+3]
        length = _positive(math.hypot(*axis), "camera axis length")
        unit = [v / length for v in axis]
        if any(abs(sum(a*b for a, b in zip(unit, prev))) > 1e-5 for prev in axes):
            raise ValueError("Sheared or singular camera transform")
        axes.append(unit)
        m[i*4:i*4+3] = [v * scale for v in unit]
    return m


def _values(numbers):
    return " ".join(format(x, ".12g") if x else "0" for x in numbers)


def camera_xml(camera, frame, **options):
    """Return a transform containing camera and optional motion blur settings."""
    if not is_camera(camera):
        path = camera.path() if camera is not None else None
        raise ValueError(f"Expected an OBJ camera at {path!r}")
    to_time = options.get("frame_to_time")
    if to_time is None:
        import hou
        to_time = hou.frameToTime
    frame = _number(frame, "frame")

    def parm(name, default, at=frame):
        p = camera.parm(name)
        if p is None:
            return default
        if isinstance(default, str):
            return p.evalAsStringAtFrame(at)
        return p.evalAtFrame(at)

    width = _size(options.get("width") or parm("resx", 1280), "width")
    height = _size(options.get("height") or parm("resy", 720), "height")
    aspect = width / height
    # Keep the authored projection when a preview dimension rounds down.
    divisor = _size(options.get("preview_divisor", 1), "preview divisor")
    width, height = max(1, width // divisor), max(1, height // divisor)
    pixel = _positive(parm("aspect", 1), "pixel aspect")
    near = _positive(parm("near", 0.001), "near")
    far = _positive(parm("far", 10000), "far")
    if far <= near:
        raise ValueError("far must exceed near")
    attrs = dict(width=str(width), height=str(height), nearclip=str(near), farclip=str(far))
    projection = parm("projection", "perspective")
    # Standalone recomputes the viewplane with half-width max(1, aspect).
    sx, sy = 1.0, 1 / pixel
    if projection == "perspective":
        attrs["camera_type"] = "perspective"

        def fov(at):
            aperture = _positive(parm("aperture", 41.4214, at), "aperture")
            focal = _positive(parm("focal", 50, at), "focal")
            return 2 * math.atan(aperture / (2 * focal * max(1, aspect)))

        attrs["fov"] = str(fov(frame))
    elif projection in ("ortho", "orthographic"):
        attrs["camera_type"] = "orthograph"
        sx = _positive(parm("orthowidth", 2), "orthowidth") / (2 * max(1, aspect))
        sy *= sx
    else:
        raise ValueError(f"Unsupported camera projection {projection!r}")

    matrix = _matrix(camera, frame, to_time, sx, sy)
    root = ET.Element("transform", matrix=_values(matrix))
    if options.get("motion_blur"):
        shutter = _number(options.get("shutter", parm("shutter", 0.5)), "shutter")
        if shutter < 0:
            raise ValueError("Negative shutter")
        if shutter:
            steps = _size(options.get("motion_steps", 3), "motion_steps")
            if steps < 2:
                raise ValueError("Motion blur requires at least two samples")
            position = options.get("motion_position", "center")
            offsets = {"start": 0, "center": -0.5, "end": -1}
            if position not in offsets:
                raise ValueError("Expected start, center or end motion_position")
            start = frame + offsets[position] * shutter
            samples = []
            for i in range(steps):
                at = start + shutter * i / (steps - 1)
                m = matrix if at == frame else _matrix(camera, at, to_time, sx, sy)
                # Unlike <transform>, graph sockets read raw Cycles 3x4 rows.
                samples.extend(m[r + 4*c] for r in range(3) for c in range(4))
            attrs.update(motion=_values(samples), shuttertime=str(shutter),
                         motion_position=position)
            if projection == "perspective":
                pre, post = fov(start), fov(start + shutter)
                mid = fov(start + shutter / 2)
                attrs["fov"] = str(mid)
                if pre != mid or post != mid:
                    attrs.update(use_perspective_motion="true", fov_pre=str(pre),
                                 fov_post=str(post))
            ET.SubElement(root, "integrator", motion_blur="true")
    ET.SubElement(root, "camera", attrs)
    return ET.tostring(root, encoding="unicode")
