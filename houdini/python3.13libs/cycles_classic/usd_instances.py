# SPDX-License-Identifier: Apache-2.0
"""Author repeated, single-level embedded polygon packs on a Classic stage."""

from xml.etree import ElementTree as ET

import numpy as np
from pxr import Gf, Sdf, Tf, UsdGeom

from . import lights, mesh, special


def _decompose(matrices):
    # Houdini and USD use row vectors. fullTransform already includes P,
    # pivot, orient and scale. Keep the OBJ matrix on the instancer itself.
    m = np.asarray([matrix.asTuple() for matrix in matrices], dtype=np.float64).reshape(-1, 4, 4)
    if not np.isfinite(m).all() or not (m[:, :, 3] == [0, 0, 0, 1]).all():
        raise ValueError("invalid affine transform")
    axes, positions = m[:, :3, :3], m[:, 3, :3]
    scale = np.linalg.norm(axes, axis=2)
    limit = np.finfo(np.float32).max
    if (scale < 1e-12).any() or (scale > limit).any() or (np.abs(positions) > limit).any():
        raise ValueError("singular or out-of-range transform")
    rotation = axes / scale[:, :, None]
    if not np.allclose(rotation @ rotation.transpose(0, 2, 1), np.eye(3), atol=1e-6, rtol=0):
        raise ValueError("sheared packed transform")
    mirrored = np.linalg.det(rotation) < 0
    rotation[mirrored, 0] *= -1
    scale[mirrored, 0] *= -1

    transforms = []
    previous = None
    for pos, rot, size in zip(positions.tolist(), rotation.reshape(-1, 9).tolist(), scale.tolist()):
        # Copy to Points often changes only position. Reuse exact rotations within this batch.
        if rot != previous:
            quat = Gf.Quatf(Gf.Matrix3d(*rot).ExtractRotation().GetQuat().GetNormalized())
            previous = rot
        transforms.append((Gf.Vec3f(*pos), quat, Gf.Vec3f(*size)))
    return transforms


def _prototype(hou, prim, base, default, override):
    child = prim.getEmbeddedGeometry()
    if child is None or any(p.type() != hou.primType.Polygon or not p.isClosed()
                            or p.numVertices() < 3 for p in child.iterPrims()):
        raise ValueError("requires a flat pack of closed polygons")
    groups = tuple((source, xml, tuple(notes)) for _, source, xml, notes in
                   mesh.polygon_groups(child, hou.hmath.identityTransform(), base, default, override))
    if not groups:
        raise ValueError("empty packed geometry")
    return groups


def _attributes(instancer, geo, copies):
    # Primitive values take precedence over point values, as for bindings.
    api = UsdGeom.PrimvarsAPI(instancer)
    types = Sdf.ValueTypeNames
    arrays = {("Float", 1): types.FloatArray, ("Float", 2): types.Float2Array,
              ("Float", 3): types.Float3Array, ("Float", 4): types.Float4Array,
              ("Int", 1): types.Int64Array, ("String", 1): types.StringArray}
    vectors = {2: Gf.Vec2f, 3: Gf.Vec3f, 4: Gf.Vec4f}
    seen = {"P", "shop_materialpath", "protoIndices"}
    for owner, attrs in enumerate((geo.primAttribs(), geo.pointAttribs())):
        for attr in attrs:
            name = attr.name()
            if name in seen or not Sdf.Path.IsValidIdentifier(name) or attr.isArrayType():
                continue
            kind = attr.dataType().name(), attr.size()
            array = arrays.get(kind)
            if array is None:
                continue
            seen.add(name)
            values = [pair[owner].attribValue(attr) for pair in copies]
            if kind[1] > 1:
                vector = vectors[kind[1]]
                values = [vector(*value) for value in values]
            if name == "id" and kind == ("Int", 1) and len(set(values)) == len(values):
                instancer.CreateIdsAttr(values)
            if name == "Cd" and kind == ("Float", 3):
                array = types.Color3fArray
                api.CreatePrimvar("displayColor", array, "vertex").Set(values)
                seen.add("displayColor")
            if name == "Alpha" and kind == ("Float", 1):
                api.CreatePrimvar("displayOpacity", array, "vertex").Set(values)
                seen.add("displayOpacity")
            api.CreatePrimvar(name, array, "vertex").Set(values)


def author(stage, obj, frame, obj_path, bind, warnings):
    """Return False to let the caller expand the entire packed subset once."""
    import hou
    from .usd_scene import _mesh

    path = f"{obj_path}/instances"
    if stage.GetPrimAtPath(path):
        return False
    created = False
    try:
        sop, geo = special._geometry(obj, frame)
        if geo is None:
            return False
        packs = [p for p in geo.iterPrims() if isinstance(p, hou.PackedPrim)]
        if len(packs) < 2 or not all(isinstance(p, hou.PackedGeometry) for p in packs):
            return False

        base = sop.path()
        default = mesh.object_material(obj, frame)
        prim_attr = geo.findPrimAttrib("shop_materialpath")
        point_attr = geo.findPointAttrib("shop_materialpath")
        cache, prototypes = {}, {}
        copies, indices, transforms = [], [], []
        for prim in packs:
            point = prim.vertex(0).point()
            override = mesh._material(prim, prim_attr, base) or mesh._material(point, point_attr, base)
            copies.append((prim, point))
            # A geometry ID is local to this cook. Without one compare the
            # actual exported groups, never a name, topology count or bounds.
            uid = prim.intrinsicValue("geometryid") if "geometryid" in prim.intrinsicNames() else None
            key = uid, override
            if not isinstance(uid, int) or uid <= 0:
                groups = _prototype(hou, prim, base, default, override)
            else:
                if key not in cache:
                    cache[key] = _prototype(hou, prim, base, default, override)
                groups = cache[key]
            indices.append(prototypes.setdefault(groups, len(prototypes)))
        if len(prototypes) == len(copies):
            return False

        # Bound temporary matrix storage even for large scatters. Validate all
        # copies before creating USD prims so a bad batch can still fall back.
        batch = 1024
        for start in range(0, len(packs), batch):
            transforms.extend(_decompose(p.fullTransform() for p in packs[start:start + batch]))

        created = True
        instancer = UsdGeom.PointInstancer.Define(stage, path)
        instancer.AddTransformOp().Set(Gf.Matrix4d(*lights._transform(obj, frame).asTuple()))
        positions, orientations, scales = zip(*transforms)
        instancer.CreatePositionsAttr(list(positions))
        instancer.CreateScalesAttr(list(scales))
        if hasattr(instancer, "CreateOrientationsfAttr"):
            instancer.CreateOrientationsfAttr(list(orientations))
        else:
            instancer.CreateOrientationsAttr([Gf.Quath(q) for q in orientations])
        instancer.CreateProtoIndicesAttr(indices)
        _attributes(instancer, geo, copies)

        targets, bindings, notes = [], [], []
        for groups, index in prototypes.items():
            root = UsdGeom.Xform.Define(stage, f"{path}/prototype_{index}")
            targets.append(root.GetPath())
            for part, (source, xml, messages) in enumerate(groups):
                transform = ET.fromstring(xml)
                node = transform.find("./state/mesh")
                shape = _mesh(stage, f"{root.GetPath()}/mesh_{part}", transform, node.attrib)
                bindings.append((shape.GetPrim(), source))
                notes.extend(f"{base} / {message}" for message in messages)
        instancer.CreatePrototypesRel().SetTargets(targets)
        for prim, source in bindings:
            bind(prim, source)
        warnings.extend(notes)
        return True
    except (hou.Error, Tf.ErrorException, ValueError, TypeError, RuntimeError,
            AttributeError, OverflowError, ET.ParseError) as error:
        if created:
            stage.RemovePrim(path)
        warnings.append(f"{obj.path()} expanding packed geometry ({error})")
        return False
