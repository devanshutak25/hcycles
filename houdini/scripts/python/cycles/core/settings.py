"""Author the Cycles render vars, product and settings for the Cycles Render Settings HDA.

settings_from_node() is called from the Python Script LOP inside the
cycles::cyclesrendersettings HDA, after the internal Render Settings LOP has
defined the settings prim (camera, resolution, aspect ratio, ...):

    settings_from_node(node.parent(), node.editableStage())
"""

import hou
from pxr import Sdf, UsdRender

from cycles.core.cryptomatte import create_cryptomatte_rendervars
from cycles.core.products import _prim_path, create_cycles_product, metadata_from_node
from cycles.core.rendervars import create_pass_rendervars


def settings_from_node(node, stage):
    """Write the node's passes and cryptomattes to one product and point the settings at it."""
    try:
        settings_path = _prim_path(node.evalParm("primpath"), "RenderSettings Primitive Path")
        products_path = _prim_path(node.evalParm("renderproductsparent_primpath"), "RenderProducts Parent Primitive Path")
        vars_path = _prim_path(node.evalParm("rendervarsparent_primpath"), "RenderVars Parent Primitive Path")

        var_paths = create_pass_rendervars(node, stage, vars_path)
        var_paths += create_cryptomatte_rendervars(node, stage, vars_path)

        product = create_cycles_product(
            stage,
            products_path.AppendChild("renderproduct"),
            product_name=node.evalParm("picture").strip(),
            ordered_vars=var_paths,
        )
        metadata_from_node(node, product.GetPrim())

        settings = UsdRender.Settings.Define(stage, settings_path)
        settings.CreateProductsRel().SetTargets([product.GetPath()])
        settings.GetPrim().CreateAttribute(
            "cycles:pass_alpha_threshold", Sdf.ValueTypeNames.Float, custom=False
        ).Set(node.evalParm("cycles_alpha_threshold"))
    except ValueError as e:
        raise hou.NodeError(str(e))
