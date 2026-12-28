# SPDX-License-Identifier: Apache-2.0
"""Export closed SOP polygons as material-partitioned Cycles XML."""

import math
import posixpath
from xml.etree import ElementTree as ET


def _numbers(values):
    return " ".join(format(value, ".9g") for value in values)


def _attribute(geo, name, minimum):
    for owner, find in (("vertex", geo.findVertexAttrib), ("point", geo.findPointAttrib),
                        ("prim", geo.findPrimAttrib)):
        attr = find(name)
        if attr is not None and attr.size() >= minimum and attr.dataType().name() == "Float":
            return owner, attr
    return None


def _value(binding, vertex, point, prim):
    owner, attr = binding
    source = vertex if owner == "vertex" else point if owner == "point" else prim
    return source.attribValue(attr)


def _path(base, value):
    return posixpath.normpath(posixpath.join(base, value)) if value else ""


def _partition(prims, uv, normal, matrix):
    indices = {}
    positions, normals, coords, corners, counts = [], [], [], [], []
    warnings = []
    for prim in prims:
        vertices = tuple(prim.vertices())
        if len(vertices) < 3:
            continue
        counts.append(str(len(vertices)))
        # Houdini's front face is clockwise. Preserve the first corner.
        for vertex in (vertices[0], *reversed(vertices[1:])):
            point = vertex.point()
            n = None
            if normal:
                n = _value(normal, vertex, point, prim)[:3]
                length = math.hypot(*n)
                if length and math.isfinite(length):
                    n = tuple(x / length for x in n)
                else:
                    if not warnings:
                        warnings.append("Replaced invalid normals with face normals")
                    n = tuple(prim.normal())
            # The XML reader indexes N with P, but consumes UV per corner.
            key = point.number(), n
            if key not in indices:
                indices[key] = len(indices)
                positions.append(_numbers(point.position()))
                if normal:
                    normals.append(_numbers(n))
            corners.append(str(indices[key]))
            if uv:
                coords.append(_numbers(_value(uv, vertex, point, prim)[:2]))

    if not counts:
        return None, warnings
    # Cycles transposes this row-vector matrix when reading the transform.
    transform = ET.Element("transform", matrix=matrix)
    state = ET.SubElement(transform, "state", interpolation="smooth" if normal else "flat")
    mesh = ET.SubElement(state, "mesh", P=" ".join(positions), verts=" ".join(corners),
                         nverts=" ".join(counts))
    if coords:
        mesh.set("UV", " ".join(coords))
    if normals:
        mesh.set("N", " ".join(normals))
    return ET.tostring(transform, encoding="unicode"), warnings


def _material(element, attr, base):
    if attr is None or attr.dataType().name() != "String":
        return ""
    return _path(base, element.stringAttribValue(attr))


def object_material(obj, frame):
    parm = obj.parm("shop_materialpath")
    return _path(obj.path(), parm.evalAsStringAtFrame(frame)) if parm else ""


def polygon_groups(geo, world, base, fallback, override=""):
    """Yield original group index, material, XML and warnings for closed polygons.

    Resolve face paths from the render SOP. A packed binding overrides all faces.
    """
    import hou

    # Triangulate off-network so concave faces don't become overlapping fans.
    if any(p.isClosed() and p.numVertices() > 3
           for p in geo.iterPrimsOfType(hou.primType.Polygon)):
        triangles = hou.Geometry()
        divide = hou.sopNodeTypeCategory().nodeVerb("divide")
        divide.setParms({"convex": 1, "usemaxsides": 1, "numsides": 3})
        divide.execute(triangles, [geo])
        geo = triangles

    material = geo.findPrimAttrib("shop_materialpath")
    groups = {}
    for prim in geo.iterPrimsOfType(hou.primType.Polygon):
        if prim.isClosed():
            path = override or _material(prim, material, base) or fallback
            groups.setdefault(path, []).append(prim)
    uv = _attribute(geo, "uv", 2)
    normal = _attribute(geo, "N", 3)
    matrix = _numbers(world.asTuple())
    for i, (path, prims) in enumerate(groups.items()):
        xml, warnings = _partition(prims, uv, normal, matrix)
        if xml:
            yield i, path, xml, warnings


def meshes(obj, frame):
    """Return one geometry record per material in first-use order."""
    import hou

    sop = obj.renderNode() or obj.displayNode()
    if sop is None:
        return []
    geo = sop.geometryAtFrame(frame)
    if geo is None:
        return []
    world = obj.worldTransformAtTime(hou.frameToTime(frame))
    groups = polygon_groups(geo, world, sop.path(), object_material(obj, frame))
    return [dict(name=f"{obj.path()}_mesh_{i}", material=path, xml=xml, warnings=warnings)
            for i, path, xml, warnings in groups]
