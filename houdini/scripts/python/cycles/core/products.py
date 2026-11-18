"""Build USD RenderProduct prims for Cycles.

products_from_node() is called from the Python Script LOP inside the
cycles::cyclesrenderproducts HDA:

    products_from_node(node.parent(), node.editableStage())

create_cycles_product() authors a single product and doesn't depend on any
node, so it can be used from other tools.
"""

import hou
from pxr import Sdf, Tf, UsdGeom, UsdRender


def create_cycles_product(
    stage,
    path,
    product_name="",
    ordered_vars=(),
    camera=None,
    output_colorspace=None,
    colorspace_mode="set",
):
    """Define (or update) a raster RenderProduct at path and return it.

    Args:
        stage: The Usd.Stage to author on.
        path: Absolute prim path of the product. A missing parent is created as a Scope.
        product_name: Output file the product writes, e.g. "$HIP/render/beauty.$F4.exr".
            Left unauthored when empty.
        ordered_vars: RenderVar paths, in channel order.
        camera: Camera prim path. Left unauthored when empty.
        output_colorspace: Colorspace husk writes the image in. Left alone when None.
        colorspace_mode: How to author output_colorspace, using the Edit Properties
            modes: "set", "setnotauthored", "setexisting" or "block".

    Raises:
        ValueError: If path or camera isn't a valid absolute prim path, or
            colorspace_mode isn't recognised.
    """
    path = _prim_path(path, "Render product path")
    _define_parent(stage, path.GetParentPath())

    product = UsdRender.Product.Define(stage, path)
    product.GetPrim().AddAppliedSchema("HuskRenderProductAPI")
    product.CreateProductTypeAttr(UsdRender.Tokens.raster)

    if product_name:
        product.CreateProductNameAttr(product_name)

    product.CreateOrderedVarsRel().SetTargets([Sdf.Path(str(p)) for p in ordered_vars])

    if camera:
        product.CreateCameraRel().SetTargets([_prim_path(camera, f"{path} camera")])

    if output_colorspace is not None or colorspace_mode == "block":
        _apply_output_colorspace(product.GetPrim(), colorspace_mode, output_colorspace)

    return product

def products_from_node(node, stage):
    """Define one RenderProduct per enabled entry in the node's multiparm."""
    try:
        parent_path = _prim_path(node.evalParm("parentprimpath"), "Parent Primitive Path")

        default_vars = node.evalParm("orderedVars")
        default_camera = node.evalParm("camera")
        default_cs = node.evalParm("outputcs") if node.evalParm("dooutputcs") else None

        seen = set()
        for i in _instance_indices(node):
            if not node.evalParm(f"enable_{i}"):
                continue

            name = node.evalParm(f"primname_{i}").strip()
            if not name or not Tf.IsValidIdentifier(name):
                raise ValueError(
                    f"Render product {i}: '{name}' is not a valid primitive name. "
                    f"Try '{Tf.MakeValidIdentifier(name or 'product')}'."
                )
            if name in seen:
                raise ValueError(f"Render product {i}: the name '{name}' is used more than once.")
            seen.add(name)

            vars_pattern = node.evalParm(f"orderedVars_{i}") if node.evalParm(f"doorderedVars_{i}") else default_vars
            camera = node.evalParm(f"camera_{i}") if node.evalParm(f"docamera_{i}") else default_camera

            # "none" (Do Nothing) falls back to the Common Settings colorspace when that is enabled.
            cs_mode = node.evalParm(f"dooutputcs_{i}")
            cs_value = node.evalParm(f"outputcs_{i}")
            if cs_mode == "none":
                cs_mode, cs_value = "set", default_cs

            create_cycles_product(
                stage,
                parent_path.AppendChild(name),
                product_name=node.evalParm(f"productName_{i}").strip(),
                ordered_vars=_render_var_paths(node, stage, vars_pattern),
                camera=camera.strip(),
                output_colorspace=cs_value,
                colorspace_mode=cs_mode,
            )
    except ValueError as e:
        raise hou.NodeError(str(e))


def metadata_from_node(node, prim):
    """Author the EXR metadata parms (see metadata_parm_template) on a RenderProduct prim.

    Uses the same driver:parameters:husk:* attributes as Karma's render products.
    """
    for name in ("artist", "comment", "hostname"):
        value = node.evalParm(name).strip()
        if value:
            _set_attr(prim, f"driver:parameters:husk:{name}", Sdf.ValueTypeNames.String, value)

    compression = node.evalParm("compression")
    _set_attr(prim, "driver:parameters:husk:OpenEXR:compression", Sdf.ValueTypeNames.String, compression)
    if compression in ("dwaa", "dwab"):
        _set_attr(prim, "driver:parameters:husk:OpenEXR:dwa_compression", Sdf.ValueTypeNames.Int,
                  int(node.evalParm("dwa_cmpression")))

    value_types = {
        "string": Sdf.ValueTypeNames.String,
        "int": Sdf.ValueTypeNames.Int,
        "float": Sdf.ValueTypeNames.Float,
        "color": Sdf.ValueTypeNames.Color3f,
    }
    for i in range(1, node.evalParm("custom_metadata") + 1):
        key = node.evalParm(f"metadata_key{i}").strip()
        if not key:
            continue
        kind = node.evalParm(f"metadata_type{i}")
        value = node.evalParmTuple(f"metadata_{kind}{i}")
        _set_attr(prim, f"driver:parameters:husk:{key}", value_types[kind],
                  value if kind == "color" else value[0])


def _set_attr(prim, name, type_name, value):
    prim.CreateAttribute(name, type_name, custom=False).Set(value)


def _instance_indices(node):
    """Indices of the multiparm instances, honouring the multistartoffset tag."""
    products = node.parm("products")
    offset = int(products.parmTemplate().tags().get("multistartoffset", "1"))
    return range(offset, offset + products.evalAsInt())


def _prim_path(value, label):
    value = str(value).strip()
    if not Sdf.Path.IsValidPathString(value) or not Sdf.Path(value).IsAbsolutePath():
        raise ValueError(f"{label}: '{value}' is not a valid absolute primitive path.")
    return Sdf.Path(value)


def _define_parent(stage, path):
    """Make sure the products' parent exists, as a Scope if it has to be created."""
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


def _apply_output_colorspace(prim, mode, value):
    """Author the husk output colorspace using the Edit Properties control modes."""
    attr = prim.GetAttribute("driver:parameters:husk:output_colorspace")

    if mode == "set":
        _colorspace_attr(prim).Set(value)
    elif mode == "setnotauthored":
        if not (attr and attr.HasAuthoredValue()):
            _colorspace_attr(prim).Set(value)
    elif mode == "setexisting":
        if attr and attr.HasAuthoredValue():
            attr.Set(value)
    elif mode == "block":
        _colorspace_attr(prim).Block()
    else:
        raise ValueError(f"{prim.GetPath()}: unknown colorspace mode '{mode}'.")


def _colorspace_attr(prim):
    return prim.CreateAttribute("driver:parameters:husk:output_colorspace", Sdf.ValueTypeNames.String, custom=False)
