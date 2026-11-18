"""Build USD RenderProduct prims from a Cycles Render Products LOP.

Called from the Python Script LOP inside the cycles::cyclesrenderproducts HDA:

    products_from_node(node.parent(), node.editableStage())
"""

import hou
from pxr import Sdf, Tf, UsdGeom, UsdRender

# Attribute husk reads the output colorspace from (same as SideFX's Render Product LOP).
OUTPUT_COLORSPACE_ATTR = "driver:parameters:husk:output_colorspace"


def products_from_node(node, stage):
    """Define one RenderProduct per enabled entry in the node's multiparm."""
    parent_path = _prim_path(node.evalParm("parentprimpath"), "Parent Primitive Path")
    _define_parent(stage, parent_path)

    default_vars = node.evalParm("orderedVars")
    default_camera = node.evalParm("camera")
    default_cs = node.evalParm("outputcs") if node.evalParm("dooutputcs") else None

    seen = set()
    for i in _instance_indices(node):
        if not node.evalParm(f"enable_{i}"):
            continue

        name = node.evalParm(f"primname_{i}").strip()
        if not name or not Tf.IsValidIdentifier(name):
            raise hou.NodeError(
                f"Render product {i}: '{name}' is not a valid primitive name. "
                f"Try '{Tf.MakeValidIdentifier(name or 'product')}'."
            )
        if name in seen:
            raise hou.NodeError(f"Render product {i}: the name '{name}' is used more than once.")
        seen.add(name)

        product = UsdRender.Product.Define(stage, parent_path.AppendChild(name))
        product.CreateProductTypeAttr(UsdRender.Tokens.raster)

        product_name = node.evalParm(f"productName_{i}").strip()
        if product_name:
            product.CreateProductNameAttr(product_name)

        vars_pattern = node.evalParm(f"orderedVars_{i}") if node.evalParm(f"doorderedVars_{i}") else default_vars
        product.CreateOrderedVarsRel().SetTargets(_render_var_paths(node, stage, vars_pattern))

        camera = node.evalParm(f"camera_{i}") if node.evalParm(f"docamera_{i}") else default_camera
        camera = camera.strip()
        if camera:
            product.CreateCameraRel().SetTargets([_prim_path(camera, f"Render product {i} camera")])

        _apply_output_colorspace(
            product.GetPrim(),
            node.evalParm(f"dooutputcs_{i}"),
            node.evalParm(f"outputcs_{i}"),
            default_cs,
        )


def _instance_indices(node):
    """Indices of the multiparm instances, honouring the multistartoffset tag."""
    products = node.parm("products")
    offset = int(products.parmTemplate().tags().get("multistartoffset", "1"))
    return range(offset, offset + products.evalAsInt())


def _prim_path(value, label):
    value = value.strip()
    if not Sdf.Path.IsValidPathString(value) or not Sdf.Path(value).IsAbsolutePath():
        raise hou.NodeError(f"{label}: '{value}' is not a valid absolute primitive path.")
    return Sdf.Path(value)


def _define_parent(stage, path):
    """Make sure the products' parent exists, as a Scope if this node creates it."""
    if path == Sdf.Path.absoluteRootPath:
        return
    if not stage.GetPrimAtPath(path).IsValid():
        UsdGeom.Scope.Define(stage, path)


def _render_var_paths(node, stage, pattern):
    """Expand a prim pattern to RenderVar paths, keeping the order they were written in.

    Each space-separated term is expanded on its own so explicit lists such as
    "/Render/Vars/beauty /Render/Vars/depth" keep their order, which is the
    channel order in the output image. Paths that don't exist yet are kept
    (they may be defined downstream); existing prims that aren't RenderVars
    are skipped so wildcards don't pick up scopes.
    """
    pattern = pattern.strip()
    if not pattern:
        return []

    # Terms joined by pattern operators must be expanded together.
    terms = [pattern] if any(op in pattern for op in "&|^()") else pattern.split()

    paths = []
    for term in terms:
        rule = hou.LopSelectionRule(term)
        for path in rule.expandedPaths(lopnode=node, stage=stage, fallback_to_new_paths=True):
            prim = stage.GetPrimAtPath(path)
            if prim.IsValid() and not prim.IsA(UsdRender.Var):
                continue
            if path not in paths:
                paths.append(path)
    return paths


def _apply_output_colorspace(prim, control, value, default):
    """Author the husk output colorspace using the Edit Properties control modes.

    "none" (Do Nothing) falls back to the Common Settings colorspace when that
    is enabled.
    """
    attr = prim.GetAttribute(OUTPUT_COLORSPACE_ATTR)

    if control == "none":
        if default:
            _colorspace_attr(prim).Set(default)
    elif control == "set":
        _colorspace_attr(prim).Set(value)
    elif control == "setnotauthored":
        if not (attr and attr.HasAuthoredValue()):
            _colorspace_attr(prim).Set(value)
    elif control == "setexisting":
        if attr and attr.HasAuthoredValue():
            attr.Set(value)
    elif control == "block":
        _colorspace_attr(prim).Block()


def _colorspace_attr(prim):
    return prim.CreateAttribute(OUTPUT_COLORSPACE_ATTR, Sdf.ValueTypeNames.String, custom=False)
