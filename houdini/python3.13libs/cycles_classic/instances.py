# SPDX-License-Identifier: Apache-2.0
"""Expand cooked packed SOPs into standalone Cycles XML mesh records."""

from . import mesh
from .mesh import _material


def _contents(hou, prim, world):
    if isinstance(prim, hou.PackedGeometry):
        # Houdini uses row vectors. The full transform includes P and pivot.
        return prim.getEmbeddedGeometry(), prim.fullTransform() * world
    # Fragments and disk packs lack getEmbeddedGeometry. Unpack only this
    # primitive, one level, with its transform already applied to the result.
    source = hou.Geometry()
    source.merge(prim.geometry(), prims=hou.Selection((prim,)))
    result = hou.Geometry()
    unpack = hou.sopNodeTypeCategory().nodeVerb("unpack")
    unpack.setParms({"iterations": 1, "limit_iterations": 1, "dotransform": 1})
    unpack.execute(result, [source])
    return result, world


def instances(obj, frame):
    """Export packed copies only. Unpacked Copy to Points belongs to meshes()."""
    import hou

    sop = obj.renderNode() or obj.displayNode()
    if sop is None:
        return []
    geo = sop.geometryAtFrame(frame)
    if geo is None:
        return []
    base = sop.path()
    fallback = mesh.object_material(obj, frame)
    records = []

    def add(material, xml, warnings):
        records.append(dict(name=f"{obj.path()}_instance_{len(records)}",
                            material=material, xml=xml, warnings=warnings))

    def visit(source, world, inherited="", depth=0):
        prim_attr = source.findPrimAttrib("shop_materialpath")
        point_attr = source.findPointAttrib("shop_materialpath")
        for prim in source.iterPrims():
            if not isinstance(prim, hou.PackedPrim):
                continue
            override = (inherited or _material(prim, prim_attr, base)
                        or _material(prim.vertex(0).point(), point_attr, base))
            label = f"{base} packed primitive {prim.number()}"
            if depth >= 32:
                add("", "", [f"{label}: exceeded unpack depth"])
                continue
            try:
                child, matrix = _contents(hou, prim, world)
            except hou.Error as error:
                add("", "", [f"{label}: {error}"])
                continue
            start = len(records)
            if child is not None:
                for _, *record in mesh.polygon_groups(child, matrix, base, fallback, override):
                    add(*record)
                visit(child, matrix, override, depth + 1)
            if len(records) == start:
                add("", "", [f"{label}: no supported packed polygons"])

    visit(geo, obj.worldTransformAtTime(hou.frameToTime(frame)))
    return records
