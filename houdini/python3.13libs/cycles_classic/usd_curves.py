# SPDX-License-Identifier: Apache-2.0
"""Classic SOP hair to USD BasisCurves, with evaluated linear spline fallback."""
import math

from . import lights, mesh, special


def _setting(geo, name):
    attr = geo.findPrimAttrib(name)
    if attr is not None:
        return lambda prim: str(prim.attribValue(attr))
    attr = geo.findGlobalAttrib(name)
    value = str(geo.attribValue(attr)) if attr is not None else ""
    return lambda prim: value


def _basis(prim, polygon, bezier, hint, errors):
    """Empty basis means linear. Never interpret arbitrary NURBS CVs as uniform."""
    n = prim.numVertices()
    closed = prim.isClosed()
    if polygon:
        basis = hint
    else:
        try:
            if prim.intrinsicValue("order") != 4 or any(
                    v.point().weight() != 1 for v in prim.vertices()):
                return ""
            if bezier:
                basis = "bezier"
            else:
                knots = prim.intrinsicValue("knots")
                if len(knots) < n + 2:
                    return ""
                step = knots[1] - knots[0]
                if not step > 0 or not all(math.isclose(b - a, step, rel_tol=1e-5)
                                            for a, b in zip(knots, knots[1:])):
                    return ""
                basis = "bspline"
        except errors:
            return ""
    if basis == "bezier" and n >= 4 and (n - int(not closed)) % 3 == 0:
        return basis
    if basis in ("bspline", "catmullRom") and n >= 4:
        return basis
    return ""


def _normals(prim, binding, sampled, count, errors):
    if not binding:
        return []
    vertex, attr = binding
    try:
        if sampled:
            steps = count - int(not prim.isClosed())
            values = (prim.attribValueAt(attr, i / steps) for i in range(count))
        else:
            values = ((v if vertex else v.point()).attribValue(attr) for v in prim.vertices())
        normals = []
        for value in values:
            normal = special._unit(value)
            if not normal or len(normal) != 3 or not all(map(math.isfinite, normal)):
                return []
            normals.append(normal)
        return normals
    except errors:
        return []


def author(stage, obj, frame, path, bind, warnings):
    """Return the number of authored curve prims, grouped by material and topology."""
    import hou
    from pxr import Gf, Sdf, UsdGeom

    sop, geo = special._geometry(obj, frame)
    if geo is None:
        return 0
    types = hou.primType
    material = geo.findPrimAttrib("shop_materialpath")
    default = mesh.object_material(obj, frame)
    binding = special._binding(geo)
    interpolation = {"Global": "constant", "Prim": "uniform"}.get(
        binding[0], "vertex") if binding else "constant"
    normal = next(((vertex, attr) for vertex, attr in (
        (True, geo.findVertexAttrib("N")), (False, geo.findPointAttrib("N")))
        if attr is not None and attr.size() == 3), None)
    basis_hint = _setting(geo, "usd_basis")
    shape_hint = _setting(geo, "cycles_curve_shape")
    errors = (hou.Error, ValueError, TypeError, AttributeError, OverflowError)
    groups = {}
    sampled_count = invalid_normals = invalid_settings = 0
    for kind in (types.Polygon, types.BezierCurve, types.NURBSCurve):
        polygon = kind == types.Polygon
        for prim in geo.iterPrimsOfType(kind):
            closed = prim.isClosed()
            if polygon and closed:
                continue
            source = mesh._material(prim, material, sop.path()) or default
            hint = basis_hint(prim) if polygon else ""
            basis = _basis(prim, polygon, kind == types.BezierCurve, hint, errors)
            if hint and hint != "linear" and not basis:
                invalid_settings += 1
            sampled = not polygon and not basis
            try:
                strand = list(special._samples(prim, geo, binding, not sampled))
                if len(strand) < 2 or any(
                        r < 0 or not all(map(math.isfinite, (*p, 2*r))) for p, r in strand):
                    raise ValueError("degenerate strand or invalid position/width")
            except errors as exc:
                warnings.append(f"{obj.path()} skipped strand {prim.number()} ({exc})")
                continue
            sampled_count += sampled
            shape = shape_hint(prim)
            if shape not in ("", "ribbon", "oriented", "thick", "thick_linear"):
                invalid_settings += 1
                shape = ""
            normals = []
            if shape in ("", "oriented") and normal:
                normals = _normals(prim, normal, sampled, len(strand), errors)
                if normals:
                    shape = "oriented"
                else:
                    invalid_normals += 1
            key = source, closed, basis, shape, bool(normals)
            counts, points, widths, directions = groups.setdefault(key, ([], [], [], []))
            counts.append(len(strand))
            points.extend(p for p, _ in strand)
            directions.extend(normals)
            if interpolation == "vertex":
                widths.extend(2*r for _, r in strand)
            elif interpolation == "uniform" or not widths:
                widths.append(2*strand[0][1])

    if sampled_count:
        warnings.append(f"{obj.path()} sampled {sampled_count} unsupported splines as linear curves.")
    if invalid_normals:
        warnings.append(f"{obj.path()} ignored invalid N on {invalid_normals} strands.")
    if invalid_settings:
        warnings.append(f"{obj.path()} ignored {invalid_settings} invalid curve settings.")
    if not groups:
        return 0
    world = Gf.Matrix4d(*lights._transform(obj, frame).asTuple())
    for index, (key, data) in enumerate(groups.items()):
        source, closed, basis, shape, _ = key
        counts, points, widths, directions = data
        curves = UsdGeom.BasisCurves.Define(stage, f"{path}/curves_{index}")
        curves.CreateTypeAttr("cubic" if basis else "linear")
        if basis:
            curves.CreateBasisAttr(basis)
        curves.CreateWrapAttr("periodic" if closed else "nonperiodic")
        curves.CreateCurveVertexCountsAttr(counts)
        curves.CreatePointsAttr(points)
        curves.CreateWidthsAttr(widths)
        curves.SetWidthsInterpolation(interpolation)
        if directions:
            curves.CreateNormalsAttr(directions)
            curves.SetNormalsInterpolation("vertex")
        if shape:
            UsdGeom.PrimvarsAPI(curves.GetPrim()).CreatePrimvar(
                "cycles:object:curve_shape", Sdf.ValueTypeNames.Token, "constant").Set(shape)
        curves.AddTransformOp().Set(world)
        bind(curves.GetPrim(), source)
    return len(groups)
