# SPDX-License-Identifier: Apache-2.0
"""Classic strand meshes and optional object-space VDB sidecars."""

import math
import os
import posixpath
from xml.etree import ElementTree as ET

_SIDES = 6
_CIRCLE = tuple((math.cos(math.tau*i/_SIDES), math.sin(math.tau*i/_SIDES))
                for i in range(_SIDES))


def _cross(a, b):
    x, y, z = a
    i, j, k = b
    return y*k-z*j, z*i-x*k, x*j-y*i


def _unit(v):
    length = math.hypot(*v)
    return tuple(x / length for x in v) if length > 1e-12 else None


def _numbers(values):
    return " ".join(format(x, ".9g") for x in values)


def _tube(samples, closed, positions, faces):
    """Append a tube with a transported frame, collapsing zero-width tips."""
    points = []
    for p, r in samples:
        if not all(map(math.isfinite, (*p, r))) or r < 0:
            return False
        if not points or math.dist(p, points[-1][0]) > 1e-12:
            points.append((p, r))
    if closed and len(points) > 1 and math.dist(points[0][0], points[-1][0]) <= 1e-12:
        points.pop()
    if len(points) < (3 if closed else 2) or not any(r for _, r in points):
        return False

    rings = []
    normal = None
    for i, (p, radius) in enumerate(points):
        prev = points[i-1][0] if i or closed else p
        nxt = points[(i+1) % len(points)][0] if closed or i+1 < len(points) else p
        tangent = (_unit(tuple(b-a for a, b in zip(prev, nxt))) or
                   _unit(tuple(b-a for a, b in zip(p, nxt))))
        side = _unit(_cross(tangent, normal)) if normal else None
        if side is None:
            axis = (1, 0, 0) if abs(tangent[0]) < 0.9 else (0, 1, 0)
            side = _unit(_cross(tangent, axis))
        normal = _cross(side, tangent)
        base = len(positions)
        if radius == 0:
            positions.append(_numbers(p))
            rings.append([base] * _SIDES)
        else:
            for c, s in _CIRCLE:
                positions.append(_numbers(x + radius*(c*n + s*b)
                                          for x, n, b in zip(p, normal, side)))
            rings.append(list(range(base, base + _SIDES)))

    if closed:
        rings.append(rings[0])
    for a, b in zip(rings, rings[1:]):
        for j in range(_SIDES):
            face = tuple(dict.fromkeys((a[j-1], a[j], b[j], b[j-1])))
            if len(face) >= 3:
                faces.append(face)
    return True


def _binding(geo):
    for name, scale in (("width", 0.5), ("pscale", 1.0)):
        for owner in ("Vertex", "Point", "Prim", "Global"):
            attr = getattr(geo, "find" + owner + "Attrib")(name)
            if attr is not None and attr.size() == 1:
                return owner, attr, scale
    return None


def _samples(prim, geo, binding, polygon):
    owner, attr, scale = binding or ("", None, 1)
    radius = 0.005
    if owner in ("Prim", "Global"):
        radius = float((prim if owner == "Prim" else geo).attribValue(attr)) * scale
    if polygon:
        for vertex in prim.vertices():
            point = vertex.point()
            if owner in ("Point", "Vertex"):
                radius = float((point if owner == "Point" else vertex).attribValue(attr)) * scale
            yield tuple(point.position()), radius
    else:
        steps = max(8, 4 * prim.numVertices())
        for i in range(steps + int(not prim.isClosed())):
            u = i / steps
            if owner in ("Point", "Vertex"):
                radius = float(prim.attribValueAt(attr, u)) * scale
            yield tuple(prim.positionAt(u)), radius


def _geometry(obj, frame):
    sop = obj.renderNode() or obj.displayNode()
    return sop, sop.geometryAtFrame(frame) if sop is not None else None


def special(obj, frame):
    """Export open polygons and spline strands. Report omitted volume fields."""
    import hou

    sop, geo = _geometry(obj, frame)
    if geo is None:
        return []
    types = hou.primType
    volumes = [p for t in (types.Volume, types.VDB) for p in geo.iterPrimsOfType(t)]
    material = geo.findPrimAttrib("shop_materialpath")
    parm = obj.parm("shop_materialpath")
    default = parm.evalAsStringAtFrame(frame) if parm else ""
    binding = _binding(geo)
    groups = {}
    for kind in (types.Polygon, types.BezierCurve, types.NURBSCurve):
        for prim in geo.iterPrimsOfType(kind):
            polygon = kind == types.Polygon
            if polygon and prim.isClosed():
                continue
            path = prim.stringAttribValue(material) if material else ""
            if path or default:
                path = posixpath.normpath(posixpath.join(sop.path() if path else obj.path(),
                                                        path or default))
            positions, faces, warnings = groups.setdefault(path, ([], [], []))
            try:
                if not _tube(_samples(prim, geo, binding, polygon), prim.isClosed(), positions, faces):
                    warnings.append(f"Skipped degenerate strand or invalid radius on prim {prim.number()}")
            except (hou.Error, ValueError, TypeError) as exc:
                warnings.append(f"Cannot sample strand {prim.number()}: {exc}")

    records = []
    for i, (path, (positions, faces, warnings)) in enumerate(groups.items()):
        xml = ""
        if faces:
            matrix = obj.worldTransformAtTime(hou.frameToTime(frame)).asTuple()
            root = ET.Element("transform", matrix=_numbers(matrix))
            state = ET.SubElement(root, "state", interpolation="smooth")
            ET.SubElement(state, "mesh", P=" ".join(positions),
                          nverts=" ".join(str(len(f)) for f in faces),
                          verts=" ".join(" ".join(map(str, f)) for f in faces))
            xml = ET.tostring(root, encoding="unicode")
            warnings.append("Standalone XML uses tube meshes for curves and hair. Native strand shading is unavailable.")
            if binding is None:
                warnings.append("No width or pscale found. Using diameter 0.01 in object space.")
        records.append(dict(name=f"{obj.path()}_curves_{i}", material=path, xml=xml, warnings=warnings))
    if volumes:
        name = geo.findPrimAttrib("name")
        fields = ", ".join((p.stringAttribValue(name) if name else "") or f"prim {p.number()}"
                           for p in volumes)
        records.append(dict(name=f"{obj.path()}_volumes", material="", xml="", warnings=[
            f"Standalone XML cannot load volume/VDB grids. Omitted {fields}. "
            "Use special.extract_vdb(obj, frame, path) to save them separately."]))
    return records


def extract_vdb(obj, frame, path):
    """Save only volume fields, in SOP space. Caller owns the destination."""
    import hou

    path = os.path.abspath(os.fspath(path))
    if not path.lower().endswith(".vdb"):
        raise ValueError("Expected a .vdb destination")
    _, geo = _geometry(obj, frame)
    fields = hou.Geometry()
    if geo is not None:
        for kind in (hou.primType.VDB, hou.primType.Volume):
            prims = tuple(geo.iterPrimsOfType(kind))
            if not prims:
                continue
            subset = hou.Geometry()
            subset.merge(geo, prims=hou.Selection(prims))
            if kind == hou.primType.Volume:
                convert = hou.sopNodeTypeCategory().nodeVerb("convertvdb")
                convert.setParms({"conversion": 1})
                converted = hou.Geometry()
                convert.execute(converted, [subset])
                if len(converted.prims()) != len(prims):
                    raise ValueError("Incomplete volume conversion")
                subset = converted
            fields.merge(subset)
    if not fields.prims() or any(p.type() != hou.primType.VDB for p in fields.prims()):
        raise ValueError("No usable VDB fields or conversion failed")
    fields.saveToFile(path)
    return path
