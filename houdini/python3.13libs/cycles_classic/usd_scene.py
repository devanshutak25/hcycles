# SPDX-License-Identifier: Apache-2.0
"""Translate a Classic snapshot to an anonymous stage without editing the HIP."""
from collections import Counter
from functools import partial
import math
from pathlib import Path

import numpy as np
from pxr import Gf, Sdf, Tf, Usd, UsdGeom, UsdLux, UsdShade, UsdVol, Vt

from . import camera as camera_io
from . import lights, materials, mesh as mesh_io, scene
from cycles_convert.cycles import write_plan


def _path(root, path):
    # Escape invalid names and the escape prefix itself. Stable across HIP reloads.
    def encode(part):
        if part.startswith("_hex_") or not Sdf.Path.IsValidIdentifier(part):
            return "_hex_" + part.encode("utf8").hex()
        return part
    return root + "/" + "/".join(encode(part) for part in path.strip("/").split("/"))


def _mesh(stage, path, transform, attrs):
    # The exporter already splits vertices at normal seams and reverses
    # Houdini faces. UV coordinates are still indexed by face corner.
    mesh = UsdGeom.Mesh.Define(stage, path)
    mesh.CreateSubdivisionSchemeAttr("none")
    points = np.fromstring(attrs["P"], dtype=np.float32, sep=" ").reshape(-1, 3)
    mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(points))
    mesh.CreateExtentAttr([Gf.Vec3f(*points.min(axis=0).tolist()),
                           Gf.Vec3f(*points.max(axis=0).tolist())])
    for key, create in (("verts", mesh.CreateFaceVertexIndicesAttr),
                        ("nverts", mesh.CreateFaceVertexCountsAttr)):
        create(Vt.IntArray.FromNumpy(np.fromstring(attrs[key], dtype=np.int32, sep=" ")))
    mesh.AddTransformOp().Set(Gf.Matrix4d(*map(float, transform.get("matrix").split())))
    if "N" in attrs:
        normals = np.fromstring(attrs["N"], dtype=np.float32, sep=" ").reshape(-1, 3)
        mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(normals))
        mesh.SetNormalsInterpolation("vertex")
    if "UV" in attrs:
        uv = np.fromstring(attrs["UV"], dtype=np.float32, sep=" ").reshape(-1, 2)
        UsdGeom.PrimvarsAPI(mesh).CreatePrimvar(
            "st", Sdf.ValueTypeNames.TexCoord2fArray, "faceVarying"
        ).Set(Vt.Vec2fArray.FromNumpy(uv))
    return mesh


def _material(stage, source, path, warnings, frame):
    try:
        plan = materials._assigned(source, frame)
        for label, reason in plan.not_carried + plan.approximated:
            warnings.append(f"{source} / {label}: {reason}")
        return write_plan(plan, stage, path)
    except (ImportError, ValueError, RuntimeError, LookupError, TypeError, Tf.ErrorException) as exc:
        if stage.GetPrimAtPath(path):
            stage.RemovePrim(path)
        warnings.append(f"{source} uses fallback shading ({exc})")
        return None


def _volume(stage, obj, frame, path, warnings):
    """Reference a File SOP directly. Never bypass a grid-changing SOP."""
    import hou

    output = obj.renderNode()
    source = output
    while source is not None and source.type().nameComponents()[2] == "null":
        if source.isHardLocked():
            return None
        source = next(iter(source.inputs()), None)
    if (source is None or source.type().nameComponents()[2] != "file"
            or source.isBypassed() or source.isHardLocked()):
        return None
    filename = lights._value(source, frame, "file", "")
    if not filename.lower().endswith(".vdb"):
        return None
    disk = Path(filename)
    if not disk.is_file():
        warnings.append(f"{obj.path()} cannot access VDB file {filename}")
        return None
    geo = output.geometryAtFrame(frame)
    name = geo.findPrimAttrib("name")
    if name is None or any(geo.iterPrimsOfType(hou.primType.Volume)):
        return None
    grids = [prim.stringAttribValue(name) for prim in geo.iterPrimsOfType(hou.primType.VDB)]
    names = Counter(Tf.MakeValidIdentifier(grid) for grid in grids)
    fields = {}
    for grid in grids:
        key = Tf.MakeValidIdentifier(grid)
        if not grid or names[key] != 1:
            warnings.append(f"{obj.path()} skipped unnamed or ambiguous grid {grid!r}")
            continue
        fields[key] = grid
    if not fields:
        return None
    volume = UsdVol.Volume.Define(stage, path)
    volume.AddTransformOp().Set(Gf.Matrix4d(*lights._transform(obj, frame).asTuple()))
    asset = Sdf.AssetPath(disk.absolute().as_posix())
    for key, grid in fields.items():
        field = UsdVol.OpenVDBAsset.Define(stage, f"{path}/{key}")
        field.CreateFilePathAttr(asset)
        field.CreateFieldNameAttr(grid)
        volume.CreateFieldRelationship(key, field.GetPath())
    return volume


def _strands_and_points(stage, obj, frame, path, bind, warnings):
    import hou
    from . import special, usd_curves, usd_splats

    sop, geo = special._geometry(obj, frame)
    if geo is None:
        return 0
    types = hou.primType
    world = Gf.Matrix4d(*lights._transform(obj, frame).asTuple())
    default = mesh_io.object_material(obj, frame)
    count = usd_curves.author(stage, obj, frame, path, bind, warnings)
    # A pure point cloud needs no Python traversal of individual point objects.
    if geo.intrinsicValue("primitivecount") == 0 and geo.intrinsicValue("pointcount"):
        if usd_splats.author(stage, obj, frame, path, bind, warnings):
            return 1
        points = UsdGeom.Points.Define(stage, path + "/points")
        points.AddTransformOp().Set(world)
        identity = geo.findPointAttrib("id")
        if identity and identity.size() == 1 and identity.dataType() == hou.attribData.Int:
            points.CreateIdsAttr(geo.pointIntAttribValues("id"))
        points.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(
            np.asarray(geo.pointFloatAttribValues("P"), dtype=np.float32).reshape(-1, 3)))
        for name, scale in (("width", 1.), ("pscale", 2.)):
            attr = geo.findPointAttrib(name)
            if attr and attr.size() == 1 and attr.dataType() == hou.attribData.Float:
                values = np.asarray(geo.pointFloatAttribValues(name), dtype=np.float32)
                points.CreateWidthsAttr(Vt.FloatArray.FromNumpy(values * scale))
                points.SetWidthsInterpolation("vertex")
                break
        else:
            points.CreateWidthsAttr([.01])
            points.SetWidthsInterpolation("constant")
        bind(points.GetPrim(), default)
        return 1
    if any(next(iter(geo.iterPrimsOfType(kind)), None) is not None
           for kind in (types.Volume, types.VDB)):
        volume = _volume(stage, obj, frame, path + "/volume", warnings)
        if volume:
            bind(volume.GetPrim(), default, volume=True)
            count += 1
        else:
            warnings.append(f"{obj.path()} requires named VDB grids from a File SOP.")
    return count


def _geometry(stage, root, camera, frame, warnings):
    from . import usd_instances

    bindings = {}

    def bind(prim, source, *, volume=False):
        if not source and (volume or prim.GetTypeName() == "ParticleField3DGaussianSplat"):
            return
        if not source:
            if None not in bindings:
                bindings[None] = write_plan(materials.default_plan(), stage, "/ClassicDefault")
            UsdShade.MaterialBindingAPI.Apply(prim).Bind(bindings[None])
            return
        if source not in bindings:
            bindings[source] = _material(stage, source, _path("/Materials", source), warnings, frame)
        material = bindings[source]
        if not material:
            return
        if volume and not material.GetOutput("cycles:volume"):
            warnings.append(f"{source} has no volume output. Using the default volume shader.")
            return
        UsdShade.MaterialBindingAPI.Apply(prim).Bind(material)

    for obj in scene._objects(root, camera):
        obj_path = _path("/Objects", obj.path())
        index = 0
        special_count = _strands_and_points(stage, obj, frame, obj_path, bind, warnings)
        instanced = usd_instances.author(stage, obj, frame, obj_path, bind, warnings)
        for data, path, notes in scene._geometry(obj, frame, include_special=False,
                                                 include_instances=not instanced):
            warnings.extend(f"{obj.path()} / {note}" for note in notes)
            for transform in data.iter("transform"):
                for node in transform.findall("./state/mesh"):
                    index += 1
                    mesh = _mesh(stage, f"{obj_path}/mesh_{index}", transform, node.attrib)
                    bind(mesh.GetPrim(), path)
        if not index and not special_count and not instanced:
            warnings.append(f"{obj.path()} has no supported render geometry")


def _camera(stage, hou, camera, frame, width, height):
    if not camera_io.is_camera(camera):
        raise ValueError("Select an OBJ camera for Classic IPR")
    get = partial(lights._value, camera, frame)
    width = camera_io._size(get("resx", 1280) if width is None else width, "width")
    height = camera_io._size(get("resy", 720) if height is None else height, "height")
    pixel = camera_io._positive(get("aspect", 1.), "pixel aspect")
    near = camera_io._positive(get("near", .001), "near")
    far = camera_io._positive(get("far", 10000.), "far")
    if far <= near:
        raise ValueError("The far clip must exceed the near clip")
    cam = UsdGeom.Camera.Define(stage, "/Camera")
    # Reuse scale removal, undo the standalone reader's +Z camera convention.
    matrix = camera_io._matrix(camera, frame, hou.frameToTime, 1., 1.)
    matrix[8:11] = [-v for v in matrix[8:11]]
    cam.AddTransformOp().Set(Gf.Matrix4d(*matrix))
    projection = get("projection", "perspective")
    if projection in ("ortho", "orthographic"):
        cam.CreateProjectionAttr("orthographic")
        aperture = camera_io._positive(get("orthowidth", 2.), "orthowidth") * 10
    elif projection == "perspective":
        aperture = camera_io._positive(get("aperture", 41.4214), "aperture")
        cam.CreateFocalLengthAttr(camera_io._positive(get("focal", 50.), "focal length"))
    else:
        raise ValueError(f"Unsupported camera projection {projection!r}")
    cam.CreateHorizontalApertureAttr(aperture)
    cam.CreateVerticalApertureAttr(aperture * height / (width * pixel))
    cam.CreateClippingRangeAttr(Gf.Vec2f(near, far))
    return width, height


def _light(stage, obj, kind, frame, warnings):
    get = partial(lights._value, obj, frame)
    if not get("light_enable", True):
        return
    path = _path("/Lights", obj.path())
    shape = get("light_type", "point")
    if kind in ("envlight", "ambient"):
        light = UsdLux.DomeLight.Define(stage, path)
        filename = get("env_map", "")
        if filename.startswith("op:"):
            from .cop_textures import resolve
            try:
                filename = resolve(filename, frame)
            except (ValueError, RuntimeError, OSError) as exc:
                warnings.append(f"{obj.path()} cannot resolve COP texture ({exc})")
                filename = ""
        if get("skymap_enable", False):
            warnings.append(f"{obj.path()} needs a baked environment map. Using constant color.")
        elif filename:
            light.CreateTextureFileAttr(Sdf.AssetPath(filename))
    elif shape in ("distant", "sun"):
        light = UsdLux.DistantLight.Define(stage, path)
        light.CreateAngleAttr(get("vm_envangle", 0.) if shape == "sun" else 0.)
    elif shape in ("grid", "rect"):
        light = UsdLux.RectLight.Define(stage, path)
        light.CreateWidthAttr(get("areasize1", 1.))
        light.CreateHeightAttr(get("areasize2", 1.))
    elif shape == "disk":
        light = UsdLux.DiskLight.Define(stage, path)
        width = get("areasize1", 1.)
        light.CreateRadiusAttr(width / 2)
        if get("areasize2", width) != width:
            warnings.append(f"{obj.path()} uses the horizontal diameter for both disk axes")
    else:
        light = UsdLux.SphereLight.Define(stage, path)
        if shape == "sphere":
            light.CreateRadiusAttr(get("areasize1", 1.) / 2)
        else:
            light.CreateTreatAsPointAttr(True)
            light.CreateRadiusAttr(0.)
            if shape not in ("point", "spot"):
                warnings.append(f"{obj.path()} approximated as a point light")
        if get("coneenable", False) or shape == "spot":
            cone = UsdLux.ShapingAPI.Apply(light.GetPrim())
            angle = max(.001, min(180., get("coneangle", 45.))) / 2
            cone.CreateShapingConeAngleAttr(angle)
            cone.CreateShapingConeSoftnessAttr(min(1., max(0., get("conedelta", 0.) / angle)))
    if shape in ("grid", "rect", "disk", "sphere"):
        light.CreateNormalizeAttr(bool(get("normalizearea", True)))
    if get("shadow_type", "raytrace") in ("off", "0"):
        UsdLux.ShadowAPI.Apply(light.GetPrim()).CreateShadowEnableAttr(False)
    light.AddTransformOp().Set(Gf.Matrix4d(*lights._transform(obj, frame).asTuple()))
    intensity = get("light_intensity", 1.)
    # Classic XML takes radiant flux. Hydra converts UsdLux intensity to
    # flux with pi, and a zero-radius XML point additionally divides by 4.
    if kind not in ("envlight", "ambient"):
        if shape in ("sun", "distant"):
            light.CreateNormalizeAttr(True)
        elif shape in ("grid", "rect", "disk", "sphere"):
            intensity /= math.pi
        else:
            intensity /= 4 * math.pi
    light.CreateIntensityAttr(intensity)
    light.CreateExposureAttr(get("light_exposure", 0.))
    light.CreateColorAttr(Gf.Vec3f(*(get("light_color" + c, 1.) for c in "rgb")))


def classic_stage(hou, camera, frame, warnings, *, root=None, width=None, height=None,
                  world="", motion_blur=False, shutter=.5, motion_steps=3):
    """Capture current OBJ/SOP state on the Houdini main thread."""
    if root is None:
        root = hou.node("/obj")
    elif isinstance(root, str):
        root = hou.node(root)
    if root is None or root.childTypeCategory() not in (hou.objNodeTypeCategory(), hou.sopNodeTypeCategory()):
        raise ValueError("Choose an OBJ network or geometry object as the Classic scene root")
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    stage.SetTimeCodesPerSecond(hou.fps())
    # The direct viewport supplies its own camera after scene capture.
    if camera is not None or width is None or height is None:
        width, height = _camera(stage, hou, camera, frame, width, height)
    _geometry(stage, root, camera, frame, warnings)
    if root.childTypeCategory() == hou.sopNodeTypeCategory():
        warnings.append(f"{root.path()} limits rendering to this object and excludes scene lights")
    use_world = False
    if world:
        from . import usd_world
        use_world = usd_world.author(stage, world, frame, warnings)
    for obj, kind in lights._objects(root):
        if use_world and kind in ("ambient", "envlight"):
            continue
        _light(stage, obj, kind, frame, warnings)
    if motion_blur and shutter > 0:
        from . import usd_motion

        previous = hou.frame()

        def snapshot(time):
            # Material discovery and visibility can depend on the host playhead.
            hou.setFrame(time)
            return classic_stage(hou, camera, time, warnings, root=root, width=width,
                                 height=height, world=world)[0]

        try:
            usd_motion.author(stage, frame, shutter, motion_steps, snapshot, warnings)
        finally:
            if hou.frame() != previous:
                hou.setFrame(previous)
    return stage, "/Camera", width, height
