# SPDX-License-Identifier: Apache-2.0
"""Add centered shutter samples to a fresh, default-valued Classic stage."""
import math
import operator

from pxr import UsdGeom


_CAMERA = ("focalLength", "horizontalAperture", "verticalAperture",
           "horizontalApertureOffset", "verticalApertureOffset", "clippingRange",
           "focusDistance", "fStop")
_GEOMETRY = ("points", "normals", "widths", "extent")
_TOPOLOGY = {
    "Mesh": ("faceVertexCounts", "faceVertexIndices", "holeIndices",
             "orientation", "subdivisionScheme"),
    "BasisCurves": ("curveVertexCounts", "type", "basis", "wrap"),
    "Points": ("ids",),
    "PointInstancer": ("ids", "protoIndices", "invisibleIds"),
    "ParticleField3DGaussianSplat": ("ids",),
}


def _value(prim, name):
    attr = prim.GetAttribute(name)
    return attr.Get() if attr else None


def _binding(prim):
    rel = prim.GetRelationship("material:binding")
    return rel.GetTargets() if rel else []


def _attributes(prim):
    if prim.GetTypeName() == "PointInstancer":
        return ("positions", "orientations", "orientationsf", "scales", "extent")
    if prim.GetTypeName() == "ParticleField3DGaussianSplat":
        return ("positions", "orientations", "scales", "extent")
    return _GEOMETRY


def _compatible(base, other):
    # Classic numbers material groups by traversal order. The same path can
    # refer to a different group after a recook, even with identical indices.
    if _binding(base) != _binding(other):
        return False
    for name in _TOPOLOGY[base.GetTypeName()] + ("primvars:id",):
        if _value(base, name) != _value(other, name):
            return False
    if base.GetTypeName() == "PointInstancer":
        if (base.GetRelationship("prototypes").GetTargets() !=
                other.GetRelationship("prototypes").GetTargets()):
            return False
    for name in _attributes(base):
        a, b = _value(base, name), _value(other, name)
        if a is None and b is None:
            continue
        if a is None or b is None or len(a) != len(b):
            return False
        if (base.GetAttribute(name).GetMetadata("interpolation")
                != other.GetAttribute(name).GetMetadata("interpolation")):
            return False
    return True


def _channels(prim):
    xform = UsdGeom.Xformable(prim)
    if xform:
        yield "transform", tuple(op.GetAttr().GetName() for op in xform.GetOrderedXformOps())
    if prim.IsA(UsdGeom.Camera):
        yield "camera", _CAMERA
    elif prim.GetTypeName() in _TOPOLOGY:
        yield "deformation", _attributes(prim)


def author(stage, frame, shutter, steps, snapshot, warnings):
    """Sample absolute frame times. The caller owns playhead restoration."""
    frame, shutter = float(frame), float(shutter)
    if not math.isfinite(frame) or not math.isfinite(shutter) or shutter < 0:
        raise ValueError("Expected a finite frame and finite nonnegative shutter")
    if not shutter:
        return
    steps = operator.index(steps)
    if steps < 2:
        raise ValueError("Motion blur requires at least two samples")
    half = shutter / 2
    times = [frame + half * ((2 * i - steps + 1) / (steps - 1)) for i in range(steps)]
    if not all(math.isfinite(t) for t in times) or len(set(times)) != steps:
        raise ValueError("Shutter sample times must be finite and distinct")

    # Buffer changed attributes only. A late topology change must discard
    # earlier samples too, and a failed cook must leave the input untouched.
    groups = {}
    cameras = []
    for prim in stage.Traverse():
        if prim.IsA(UsdGeom.Camera):
            cameras.append(UsdGeom.Camera(prim))
        for kind, names in _channels(prim):
            attrs = {name: prim.GetAttribute(name) for name in names
                     if prim.GetAttribute(name) and prim.GetAttribute(name).HasAuthoredValueOpinion()}
            if attrs:
                groups[prim.GetPath(), kind] = (attrs, {})

    for i, time in enumerate(times):
        if time == frame:
            continue
        sample = snapshot(time)
        for key, (attrs, changed) in list(groups.items()):
            path, kind = key
            base = stage.GetPrimAtPath(path)
            other = sample.GetPrimAtPath(path)
            reason = None
            if not other or other.GetTypeName() != base.GetTypeName():
                reason = "missing prim or changed type"
            elif kind == "deformation" and not _compatible(base, other):
                reason = "changed topology, binding or attribute layout"
            elif kind == "transform" and _value(base, "xformOpOrder") != _value(other, "xformOpOrder"):
                reason = "changed transform stack"
            elif kind == "camera" and _value(base, "projection") != _value(other, "projection"):
                reason = "changed camera projection"
            if not reason:
                for name, attr in attrs.items():
                    source = other.GetAttribute(name)
                    value = source.Get() if source else None
                    if value is None or source.GetTypeName() != attr.GetTypeName():
                        reason = f"missing or incompatible {name}"
                        break
                    if value != attr.Get():
                        changed.setdefault(name, {})[i] = value
            if reason:
                warnings.append(f"{path} at {time:g}: {reason}. Using frame {frame:g} {kind}.")
                del groups[key]
        del sample

    for camera in cameras:
        camera.CreateShutterOpenAttr().Set(-half)
        camera.CreateShutterCloseAttr().Set(half)
    for attrs, changed in groups.values():
        for name, values in changed.items():
            attr = attrs[name]
            default = attr.Get()
            for i, time in enumerate(times):
                attr.Set(values.get(i, default), time)
