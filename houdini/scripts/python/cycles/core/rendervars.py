"""Build USD RenderVar prims for Cycles.

rendervars_from_node() is called from the Python Script LOP inside the
cycles::cyclesstandardrendervars HDA:

    rendervars_from_node(node.parent(), node.editableStage())

create_cycles_rendervar() authors a single render var and doesn't depend on any
node, so it can be used from other tools.
"""

from pxr import Sdf, UsdRender

from cycles.core.utils import define_parent, node_errors, prim_path, set_attr

# Blender's View Layer > Passes, keyed by Cycles pass type (cycles/src/scene/pass.cpp),
# as (label, RenderVar dataType). Combined is keyed by its Hydra AOV name, color, because
# that's the name the Hydra delegate knows it by (kAovToPass in cycles/src/hydra/session.cpp).
DATA_PASSES = {
    "color": ("color (Combined)", "color4f"),
    "depth": ("Z", "float"),
    "mist": ("Mist", "float"),
    "position": ("Position", "float3"),
    "normal": ("Normal", "float3"),
    "motion": ("Vector", "float4"),
    "uv": ("UV", "float3"),
    "denoising": ("Denoising Data", None),  # Writes DENOISING_PASSES.
    "object_id": ("Object Index", "float"),
    "material_id": ("Material Index", "float"),
    "sample_count": ("Sample Count", "float"),
}

LIGHT_PASSES = {
    "diffuse_direct": ("Diffuse Direct", "color3f"),
    "diffuse_indirect": ("Diffuse Indirect", "color3f"),
    "diffuse_color": ("Diffuse Color", "color3f"),
    "glossy_direct": ("Glossy Direct", "color3f"),
    "glossy_indirect": ("Glossy Indirect", "color3f"),
    "glossy_color": ("Glossy Color", "color3f"),
    "transmission_direct": ("Transmission Direct", "color3f"),
    "transmission_indirect": ("Transmission Indirect", "color3f"),
    "transmission_color": ("Transmission Color", "color3f"),
    "volume_direct": ("Volume Direct", "color3f"),
    "volume_indirect": ("Volume Indirect", "color3f"),
    "emission": ("Emission", "color3f"),
    "background": ("Environment", "color3f"),
    "ao": ("Ambient Occlusion", "color3f"),
    "shadow_catcher": ("Shadow Catcher", "color3f"),
}

# The Denoising Data toggle writes all of these, as {Cycles pass type: dataType}.
DENOISING_PASSES = {
    "denoising_normal": "normal3f",
    "denoising_albedo": "color3f",
    "denoising_depth": "float",
}

# Colour passes are written as half float by default, like Karma.
HALF_FORMATS = {"color3f": "color3h", "color4f": "color4h"}


def create_cycles_rendervar(stage, path, source_name, data_type="color3f", aov_name=None, aov_format=None):
    """Define (or update) a RenderVar at path reading a Cycles pass and return it.

    Args:
        stage: The Usd.Stage to author on.
        path: Absolute prim path of the render var. A missing parent is created as a Scope.
        source_name: Cycles pass type, e.g. "diffuse_direct" (see cycles/src/scene/pass.cpp).
        data_type: RenderVar dataType, e.g. "color3f" or "float".
        aov_name: Name husk writes the AOV as. Defaults to the prim name.
        aov_format: Format husk writes the AOV in, e.g. "color3h" or "float".
            Defaults to data_type, with colours as half float.

    Raises:
        ValueError: If path isn't a valid absolute prim path.
    """
    path = prim_path(path, "Render var path")
    define_parent(stage, path.GetParentPath())

    var = UsdRender.Var.Define(stage, path)
    var.CreateSourceNameAttr(source_name)
    var.CreateSourceTypeAttr(UsdRender.Tokens.raw)
    var.CreateDataTypeAttr(data_type)

    prim = var.GetPrim()
    prim.AddAppliedSchema("HuskRenderVarAPI")
    set_attr(prim, "driver:parameters:aov:husk:name", Sdf.ValueTypeNames.String, aov_name or path.name)
    set_attr(prim, "driver:parameters:aov:husk:format", Sdf.ValueTypeNames.Token,
             aov_format or HALF_FORMATS.get(data_type, data_type))
    return var


def create_pass_rendervars(node, stage, parent_path):
    """Define a RenderVar under parent_path for each enabled pass toggle on node.

    Each var gets cycles:alpha_threshold from the node's Alpha Threshold parm.

    Returns the render var paths, in the order the toggles appear on the node.
    """
    alpha_threshold = node.evalParm("cycles_alpha_threshold")
    paths = []
    for name, (_, data_type) in {**DATA_PASSES, **LIGHT_PASSES}.items():
        if not node.evalParm(name):
            continue
        passes = DENOISING_PASSES if name == "denoising" else {name: data_type}
        for source, source_type in passes.items():
            var = create_cycles_rendervar(stage, parent_path.AppendChild(source), source, source_type)
            set_attr(var.GetPrim(), "cycles:alpha_threshold", Sdf.ValueTypeNames.Float, alpha_threshold)
            paths.append(var.GetPath())
    return paths


@node_errors
def rendervars_from_node(node, stage):
    """Define one RenderVar per enabled pass toggle on the node."""
    parent_path = prim_path(node.evalParm("parentprimpath"), "Parent Primitive Path")
    create_pass_rendervars(node, stage, parent_path)
