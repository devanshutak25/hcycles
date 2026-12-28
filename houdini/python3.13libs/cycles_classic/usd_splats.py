# SPDX-License-Identifier: Apache-2.0
"""Classic Bake GSplats point clouds for HdCyclesPoints::PopulateGaussianSplats."""

import math

import numpy as np
from pxr import Gf, Sdf, UsdGeom, Vt

from . import lights, mesh, special


def _values(geo, name, width):
    import hou

    attr = geo.findPointAttrib(name)
    if (attr is None or attr.dataType() != hou.attribData.Float or attr.isArrayType()
            or attr.size() != width):
        raise ValueError(f"expected {width} floats per point for {name}")
    data = np.frombuffer(geo.pointFloatAttribValuesAsString(name), dtype=np.float32)
    if data.size != geo.intrinsicValue("pointcount") * width or not np.isfinite(data).all():
        raise ValueError(f"invalid {name} values")
    return data if width == 1 else data.reshape(-1, width)


def _harmonics(geo):
    names = ("GS_SPH_R", "GS_SPH_G", "GS_SPH_B")
    attrs = [geo.findPointAttrib(name) for name in names]
    if not any(attrs):
        return None
    width = attrs[0].size() if attrs[0] else 0
    if width not in (1, 4, 9, 16):
        raise ValueError("expected 1, 4, 9 or 16 coefficients per GS_SPH channel")
    # Each point owns a contiguous run of RGB triples, starting with DC.
    rgb = np.empty((geo.intrinsicValue("pointcount") * width, 3), dtype=np.float32)
    for channel, name in enumerate(names):
        rgb[:, channel] = _values(geo, name, width).reshape(-1)
    return math.isqrt(width) - 1, Vt.Vec3fArray.FromNumpy(rgb)


def author(stage, obj, frame, path, bind, warnings):
    """Return False before authoring anything if the normal points path should handle this."""
    import hou

    _, geo = special._geometry(obj, frame)
    if (geo is None or geo.intrinsicValue("primitivecount") or not geo.intrinsicValue("pointcount")
            or geo.findPointAttrib("GS_Alpha") is None):
        return False

    try:
        positions = Vt.Vec3fArray.FromNumpy(_values(geo, "P", 3))
        opacity = Vt.FloatArray.FromNumpy(_values(geo, "GS_Alpha", 1))
        scales = Vt.Vec3fArray.FromNumpy(_values(geo, "scale", 3))
        # GfQuatf's buffer stores imaginary xyz then real w, like Houdini orient.
        orientations = Vt.QuatfArray.FromNumpy(_values(geo, "orient", 4))
    except (hou.Error, ValueError) as exc:
        warnings.append(f"{obj.path()} using ordinary points for invalid splats ({exc})")
        return False

    try:
        sh = _harmonics(geo)
    except (hou.Error, ValueError) as exc:
        warnings.append(f"{obj.path()} ignored spherical harmonics ({exc})")
        sh = None

    prim = stage.DefinePrim(path + "/splats", "ParticleField3DGaussianSplat")
    UsdGeom.Xformable(prim).AddTransformOp().Set(Gf.Matrix4d(*lights._transform(obj, frame).asTuple()))
    types = Sdf.ValueTypeNames
    identity = geo.findPointAttrib("id")
    if identity and identity.size() == 1 and identity.dataType() == hou.attribData.Int:
        prim.CreateAttribute("ids", types.Int64Array).Set(geo.pointIntAttribValues("id"))
    prim.CreateAttribute("positions", types.Point3fArray, custom=False).Set(positions)
    prim.CreateAttribute("orientations", types.QuatfArray, custom=False).Set(orientations)
    prim.CreateAttribute("scales", types.Float3Array, custom=False).Set(scales)
    prim.CreateAttribute("opacities", types.FloatArray, custom=False).Set(opacity)
    if sh is not None:
        degree, coefficients = sh
        prim.CreateAttribute("radiance:sphericalHarmonicsDegree", types.Int, custom=False,
                             variability=Sdf.VariabilityUniform).Set(degree)
        prim.CreateAttribute("radiance:sphericalHarmonicsCoefficients", types.Float3Array,
                             custom=False).Set(coefficients)

    primvars = UsdGeom.PrimvarsAPI(prim)
    for source, target, width, usd_type, array in (
        ("Cd", "displayColor", 3, types.Color3fArray, Vt.Vec3fArray),
        ("restorient", "restorient", 4, types.Float4Array, Vt.Vec4fArray),
        ("age", "age", 1, types.FloatArray, Vt.FloatArray),
        ("life", "life", 1, types.FloatArray, Vt.FloatArray),
    ):
        if geo.findPointAttrib(source) is None:
            continue
        try:
            values = _values(geo, source, width)
        except (hou.Error, ValueError) as exc:
            warnings.append(f"{obj.path()} ignored {source} ({exc})")
            continue
        primvars.CreatePrimvar(target, usd_type, "vertex").Set(array.FromNumpy(values))
    bind(prim, mesh.object_material(obj, frame))
    return True
