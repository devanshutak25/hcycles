"""Build Cycles cryptomatte RenderVars, and wire them into render products.

cryptomattes_from_node() is called from the Python Script LOP inside the
cycles::cyclescryptomatte HDA:

    cryptomattes_from_node(node.parent(), node.editableStage())
"""

import hou
from pxr import Sdf, Tf, UsdRender

from cycles.core.products import create_cycles_product, metadata_from_node
from cycles.core.rendervars import create_cycles_rendervar

# Parm prefix on the HDA -> Cycles cryptomatte type (cycles/src/scene/film.cpp).
CRYPTOMATTES = {
    "cryptoobjects": "object",
    "cryptomaterials": "material",
    "cryptoassets": "asset",
}

VARS_PATH = Sdf.Path("/Render/Products/Vars")


def create_cryptomatte_rendervars(node, stage, parent_path):
    """Define the RenderVars under parent_path for each enabled cryptomatte on node.

    Returns the render var paths.

    Raises:
        ValueError: If a cryptomatte name isn't a valid primitive name.
    """
    paths = []
    for prefix, kind in CRYPTOMATTES.items():
        if not node.evalParm(f"{prefix}_enable"):
            continue

        name = node.evalParm(f"{prefix}_name").strip()
        if not Tf.IsValidIdentifier(name):
            raise ValueError(
                f"'{name}' is not a valid cryptomatte name. "
                f"Try '{Tf.MakeValidIdentifier(name or 'crypto')}'."
            )

        # Each var holds two ID/coverage ranks (RGBA), named <name>00, <name>01, ... as in Blender.
        for i in range((node.evalParm(f"{prefix}_levels") + 1) // 2):
            var = create_cycles_rendervar(
                stage,
                parent_path.AppendChild(f"{name}{i:02d}"),
                f"cryptomatte_{kind}{i:02d}",
                "color4f",
                aov_format="color4f",  # IDs are float hashes, so they can't be stored as half.
            )
            paths.append(var.GetPath())
    return paths


def cryptomattes_from_node(node, stage):
    """Define the RenderVars for each enabled cryptomatte and add them to products."""
    try:
        var_paths = create_cryptomatte_rendervars(node, stage, VARS_PATH)

        mode = node.evalParm("renderproductmode")
        if mode == 0:
            for prim in _expand(node, stage, node.evalParm("renderproducts"), UsdRender.Product):
                _add_targets(UsdRender.Product(prim).CreateOrderedVarsRel(), var_paths)
        elif mode == 1:
            product = create_cycles_product(
                stage,
                node.evalParm("renderproductpath"),
                product_name=node.evalParm("cryptopicture").strip(),
                ordered_vars=var_paths,
            )
            metadata_from_node(node, product.GetPrim())
            for prim in _expand(node, stage, node.evalParm("rendersettings"), UsdRender.Settings):
                _add_targets(UsdRender.Settings(prim).CreateProductsRel(), [product.GetPath()])
        else:
            raise ValueError("Create Render Product for Each ID isn't supported yet.")
    except ValueError as e:
        raise hou.NodeError(str(e))


def _expand(node, stage, pattern, schema):
    """Prims matching a prim pattern that are of the given schema type."""
    prims = (stage.GetPrimAtPath(p) for p in hou.LopSelectionRule(pattern).expandedPaths(lopnode=node, stage=stage))
    return [prim for prim in prims if prim.IsA(schema)]


def _add_targets(rel, paths):
    """Append paths to a relationship's targets, skipping ones already there."""
    targets = rel.GetTargets()
    rel.SetTargets(targets + [p for p in paths if p not in targets])
