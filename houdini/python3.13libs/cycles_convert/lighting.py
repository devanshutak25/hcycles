# SPDX-License-Identifier: Apache-2.0
"""Author portable light overrides in the current edit target of a composed stage."""

import re


def _key(name):
    return re.sub("[^a-z0-9]", "", name.lower())


_TYPES = {
    "DomeLight": "ArnoldSkydomeLight PxrDomeLight RSDomeLight RedshiftDomeLight "
                 "VRayLightDome VRayDomeLight OctaneTextureEnvironment MoonrayEnvLight",
    "RectLight": "ArnoldQuadLight PxrRectLight RSRectLight RedshiftRectLight "
                 "VRayLightRect VRayRectLight MoonrayRectLight",
    "DiskLight": "ArnoldDiskLight PxrDiskLight RSDiskLight RedshiftDiskLight MoonrayDiskLight",
    "CylinderLight": "ArnoldCylinderLight PxrCylinderLight MoonrayCylinderLight",
    "DistantLight": "ArnoldDistantLight PxrDistantLight RSDistantLight RedshiftDistantLight "
                    "VRaySunLight MoonrayDistantLight",
    "SphereLight": "ArnoldPointLight ArnoldSpotLight PxrSphereLight RSPointLight "
                   "RedshiftPointLight VRayLightSphere VRaySphereLight MoonraySphereLight",
}
_TARGET = {_key(alias): target for target, names in _TYPES.items() for alias in names.split()}
_TARGET.update({"redshiftrslightdome": "DomeLight", "rslightdome": "DomeLight",
                "redshiftrsdomelight": "DomeLight", "rslightphysical": "physical",
                "redshiftrslightphysical": "physical", "rsphysicallight": "physical",
                "redshiftphysicallight": "physical"})
_PREFIXES = {"arnold", "ai", "ri", "light", "redshift", "rs", "vray", "octane", "moonray"}
_COMMON = {
    "intensity": "intensity intensitymult multiplier",
    "exposure": "exposure",
    "color": "color lightcolor tint",
    "diffuse": "diffuse diffusescale",
    "specular": "specular specularscale",
    "normalize": "normalize normalizepower",
    "colorTemperature": "colortemperature temperature",
    "enableColorTemperature": "enablecolortemperature usetemperature",
}
_EXTRA = {
    "DomeLight": {"texture:file": "texturefile lightcolormap domeTex texture map file filename",
                  "texture:format": "textureformat"},
    "RectLight": {"width": "width sizex", "height": "height sizey",
                  "texture:file": "texturefile texture map"},
    "DiskLight": {"radius": "radius"},
    "SphereLight": {"radius": "radius"},
    "CylinderLight": {"radius": "radius", "length": "length"},
    "DistantLight": {"angle": "angle angularextent"},
}


def _inputs(prim):
    for attr in prim.GetAuthoredAttributes():
        parts = attr.GetName().split(":")
        if parts[0] == "inputs":
            parts.pop(0)
        qualified = parts[0].lower() in _PREFIXES
        if qualified:
            parts.pop(0)
            if parts and parts[0].lower() == "light":
                parts.pop(0)
        yield _key("".join(parts)), qualified, attr


def _value(attr, time, field, warn):
    from pxr import Gf, Sdf

    value = attr.Get(time)
    if value is None:
        raise ValueError("missing value")
    if field == "texture:file":
        if not isinstance(value, (str, Sdf.AssetPath)):
            raise ValueError("expected a texture path")
        path = value.path if isinstance(value, Sdf.AssetPath) else value
        if path:
            stack = attr.GetPropertyStack(time)
            if stack:
                path = Sdf.ComputeAssetPathRelativeToLayer(stack[0].layer, path)
            if not path.startswith(("/", "\\")) and ":" not in path:
                warn("relative texture could not be anchored, check " + path)
        return Sdf.AssetPath(path)
    if field == "texture:format":
        if value not in ("automatic", "latlong", "mirroredBall", "angular", "cubeMapVerticalCross"):
            raise ValueError("unknown dome mapping")
        return value
    if field == "color":
        if isinstance(value, str) or len(value) != 3:
            raise ValueError("expected RGB")
        return Gf.Vec3f(*value)
    if field in ("normalize", "enableColorTemperature"):
        if value not in (0, 1):
            raise ValueError("expected boolean")
        return bool(value)
    if field == "shaping:cone:angle":
        return float(value) / 2
    return float(value)


def _image_file(color):
    paths = color.GetConnections()
    if len(paths) != 1 or paths[0].name.split(":")[-1] not in ("rgb", "out", "color"):
        return None
    node = color.GetPrim().GetStage().GetPrimAtPath(paths[0].GetPrimPath())
    if not node:
        return None
    shader = node.GetAttribute("info:id")
    if _key(str(shader.Get() if shader else node.GetTypeName())) not in (
            "arnoldimage", "uvtexture", "usduvtexture", "ndimagecolor3"):
        return None
    return node.GetAttribute("inputs:filename") or node.GetAttribute("inputs:file")


def _convert(prim, warn):
    from pxr import Usd, UsdLux

    kind = prim.GetTypeName()
    ids = [kind]
    for name in ("info:id", "light:shaderId", "ri:light:shaderId", "arnold:light:shaderId",
                 "redshift:light:shaderId", "vray:light:shaderId"):
        attr = prim.GetAttribute(name)
        if attr and attr.Get():
            ids.append(str(attr.Get()))
    keys = [_key(i) for i in ids] + [_key(i.split(":")[-1]) for i in ids]
    source = next((i for i in keys if i in _TARGET), None)
    target = _TARGET.get(source)
    standard = kind in _TYPES
    if not standard and not target:
        if any(("light" in i.lower() or "environment" in i.lower()) and
               _key(i).startswith(("arnold", "pxr", "redshift", "rs", "vray", "octane", "moonray"))
               for i in ids):
            warn("unsupported light " + ids[-1])
        return
    inputs = {key: attr for key, qualified, attr in _inputs(prim) if qualified or not standard}
    if standard:
        target = kind
    elif target == "physical":
        shape = inputs.get("lighttype") or inputs.get("type")
        target = {"point": "SphereLight", "rect": "RectLight", "rectangle": "RectLight",
                  "disk": "DiskLight", "directional": "DistantLight"}.get(
                      _key(str(shape.Get()))) if shape and not shape.ValueMightBeTimeVarying() else None
        if not target:
            warn("unsupported or ambiguous physical light type")
            return
    fields = {**_COMMON, **_EXTRA[target]}
    color = inputs.get("color")
    image_connection = None
    if target == "DomeLight" and color and color.GetConnections():
        image = _image_file(color)
        if image and not any(k in inputs for k in fields["texture:file"].lower().split()):
            inputs["texturefile"] = image
            if color.GetName() == "inputs:color":
                image_connection = color
            del inputs["color"]
            warn("using image file only, verify texture mapping and color space")
    if source == "arnoldspotlight":
        fields["shaping:cone:angle"] = "coneangle"
    if not standard:
        prim.SetTypeName(target)
        warn("converted to " + target + ", verify renderer units, defaults and orientation")
        if source == "arnoldspotlight":
            UsdLux.ShapingAPI.Apply(prim)
            if "coneangle" not in inputs:
                warn("missing spot cone angle")
        if source.endswith(("pointlight", "spotlight")) and "radius" not in inputs:
            UsdLux.SphereLight(prim).CreateTreatAsPointAttr(True)
    for field, aliases in fields.items():
        dest = "inputs:" + field
        output = prim.GetAttribute(dest)
        attr = next((inputs[a.lower()] for a in aliases.split() if a.lower() in inputs), None)
        if not attr or not output:
            continue
        if attr.GetConnections():
            warn(attr.GetName() + " connected shader requires manual translation")
            continue
        if output.HasAuthoredValueOpinion() or output.GetConnections():
            continue
        times = [Usd.TimeCode(t) for t in attr.GetTimeSamples()]
        if attr.Get() is not None or not times:
            times.insert(0, Usd.TimeCode.Default())
        try:
            values = [(t, _value(attr, t, field, warn)) for t in times]
        except (ValueError, TypeError, OverflowError) as exc:
            warn(f"{attr.GetName()} skipped ({exc})")
            continue
        for time, value in values:
            output.Set(value, time)
        if field == "texture:file" and image_connection:
            image_connection.SetConnections([])


def migrate(stage, **options) -> list[str]:
    """Migrate recognized lights in place. Caller owns the output layer and saving."""
    warnings = []
    for prim in list(stage.Traverse()):
        def warn(message):
            warnings.append(f"{prim.GetPath()}: {message}")

        _convert(prim, warn)
    return warnings
