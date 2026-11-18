"""Build Cycles cryptomatte RenderVars, and wire them into render products.

cryptomattes_from_node() is called from the Python Script LOP inside the
cycles::cyclescryptomatte HDA:

    cryptomattes_from_node(node.parent(), node.editableStage())
"""

from pxr import Sdf, Tf, UsdRender

from cycles.core.products import create_cycles_product, metadata_from_node
from cycles.core.rendervars import create_cycles_rendervar
from cycles.core.utils import add_targets, expand_prims, node_errors

# Default cryptomatte name -> Cycles cryptomatte type (cycles/src/scene/film.cpp).
# The lowercased name prefixes the cryptomatte's parms on the HDAs, e.g. "cryptoobjects_enable".
CRYPTOMATTES = {
    "CryptoObjects": "object",
    "CryptoMaterials": "material",
    "CryptoAssets": "asset",
}

VARS_PATH = Sdf.Path("/Render/Products/Vars")


def create_cryptomatte_rendervars(node, stage, parent_path):
    """Define the RenderVars under parent_path for each enabled cryptomatte on node.

    Returns the render var paths.

    Raises:
        ValueError: If a cryptomatte name isn't a valid primitive name.
    """
    paths = []
    for crypto, kind in CRYPTOMATTES.items():
        prefix = crypto.lower()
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


@node_errors
def cryptomattes_from_node(node, stage):
    """Define the RenderVars for each enabled cryptomatte and add them to products."""
    var_paths = create_cryptomatte_rendervars(node, stage, VARS_PATH)

    mode = node.evalParm("renderproductmode")
    if mode == 0:
        for prim in expand_prims(node, stage, node.evalParm("renderproducts"), UsdRender.Product):
            add_targets(UsdRender.Product(prim).CreateOrderedVarsRel(), var_paths)
    elif mode == 1:
        product = create_cycles_product(
            stage,
            node.evalParm("renderproductpath"),
            product_name=node.evalParm("cryptopicture").strip(),
            ordered_vars=var_paths,
        )
        metadata_from_node(node, product.GetPrim())
        for prim in expand_prims(node, stage, node.evalParm("rendersettings"), UsdRender.Settings):
            add_targets(UsdRender.Settings(prim).CreateProductsRel(), [product.GetPath()])
    else:
        raise ValueError("Create Render Product for Each ID isn't supported yet.")
