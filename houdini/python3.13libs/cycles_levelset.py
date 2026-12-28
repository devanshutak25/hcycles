"""Surface a named FloatGrid on a separate Houdini SOP branch for Cycles."""

import math


def _options(grid, adaptivity):
    if not isinstance(grid, str) or not grid.strip():
        raise ValueError("Specify an exact, nonempty VDB name")
    if not math.isfinite(adaptivity) or not 0 <= adaptivity <= 1:
        raise ValueError("Adaptivity must be between 0 and 1")
    return grid, float(adaptivity)


def surface(source, grid="surface", adaptivity=0.0):
    """Return only the selected zero surface. Never write to the input geometry."""
    import hou

    grid, adaptivity = _options(grid, adaptivity)
    if source.findPrimAttrib("name") is None:
        raise ValueError("Missing primitive name attribute")
    matches = [p for p in source.iterPrimsOfType(hou.primType.VDB)
               if p.stringAttribValue("name") == grid]
    if len(matches) != 1:
        raise ValueError(f"Expected one VDB named {grid!r}, found {len(matches)}")
    field = matches[0]
    if field.vdbType() != hou.vdbType.Float or not field.isSDF():
        raise ValueError(f"{grid!r} must be a float32 signed distance VDB")

    isolated = hou.Geometry()
    isolated.merge(source, prims=hou.Selection(tuple(matches)))
    convert = hou.sopNodeTypeCategory().nodeVerb("convertvdb")
    if convert is None:
        raise RuntimeError("Convert VDB SOP verb is unavailable")
    # Convert To menu order is Volume, VDB, Polygons, Polygon Soup.
    convert.setParms({"conversion": 2, "isovalue": 0.0, "adaptivity": adaptivity})
    mesh = hou.Geometry()
    convert.execute(mesh, [isolated])
    if not mesh.intrinsicValue("primitivecount"):
        raise ValueError(f"No zero surface found in {grid!r}")
    if mesh.countPrimType(hou.primType.Polygon) != mesh.intrinsicValue("primitivecount"):
        raise RuntimeError("Convert VDB did not produce a polygon mesh")
    return mesh


def cook(node, grid="surface", adaptivity=0.0):
    """Python SOP entry point. Replace the output only after successful conversion."""
    import hou

    try:
        result = surface(node.inputGeometry(0), grid, adaptivity)
    except (ValueError, RuntimeError, hou.Error) as exc:
        raise hou.NodeError(str(exc)) from exc
    output = node.geometry()
    output.clear()
    output.merge(result)


def create(source, grid="surface", adaptivity=0.0):
    """Append a Python SOP alongside existing consumers. Leave output flags alone."""
    import hou

    grid, adaptivity = _options(grid, adaptivity)
    if not isinstance(source, hou.SopNode):
        raise TypeError("Select a File SOP or another SOP containing a VDB")
    with hou.undos.group("Create Cycles level set surface"):
        node = source.parent().createNode("python", "cycles_levelset")
        try:
            node.setInput(0, source)
            code = ("import hou, cycles_levelset\n"
                    f"cycles_levelset.cook(hou.pwd(), {grid!r}, {adaptivity!r})")
            node.parm("python").set(code)
            node.moveToGoodPosition()
        except Exception:
            node.destroy()
            raise
    return node
