"""Material settings of USD Cycles Material Builders, like Blender's Material Properties > Settings.

The Cycles shader translator (husdplugins/shadertranslators/cycles.py) authors the parameters
tagged cycles_material_setting as config:cycles:<setting> attributes on the material when they
differ from their defaults (the Cycles defaults, which are Blender's).

Used by the USD Cycles Material Builder shelf tool and by the "Add Cycles Material Settings" entry
of the node menu (OPmenu.xml), for builders made before the settings existed.
"""

import hou


def _menu(setting, label, items, default, help):
    return hou.MenuParmTemplate(
        "cycles_" + setting, label, [i[0] for i in items], [i[1] for i in items],
        default_value=[i[0] for i in items].index(default), help=help,
        tags={"cycles_material_setting": setting})


def _toggle(setting, label, default, help):
    return hou.ToggleParmTemplate("cycles_" + setting, label, default_value=default, help=help,
                                  tags={"cycles_material_setting": setting})


def settings_folder():
    """The Settings tab with every material setting."""
    surface = hou.FolderParmTemplate("cycles_surface", "Surface",
                                     folder_type=hou.folderType.Collapsible)
    surface.setTags({"group_default": "1"})
    surface.addParmTemplate(_menu(
        "displacement_method", "Displacement",
        [("bump", "Bump Only"), ("true", "Displacement Only"), ("both", "Displacement and Bump")],
        "bump",
        "Method to use for the displacement output: bump mapping, true displacement of the "
        "surface, or both (true displacement with bump mapping for the finer details)."))
    surface.addParmTemplate(_menu(
        "emission_sampling_method", "Emission Sampling",
        [("none", "None"), ("auto", "Auto"), ("front", "Front"), ("back", "Back"),
         ("front_back", "Front and Back")],
        "auto", "Sampling strategy for emissive surfaces."))
    surface.addParmTemplate(_toggle(
        "use_transparent_shadow", "Transparent Shadows", True,
        "Use transparent shadows for this material if it contains a Transparent BSDF, disabling "
        "will render faster but not give accurate shadows."))
    surface.addParmTemplate(_toggle(
        "use_bump_map_correction", "Bump Map Correction", True,
        "Apply corrections to solve shadow terminator artifacts caused by bump mapping."))
    surface.addParmTemplate(_toggle(
        "use_cryptomatte_pass_through", "Cryptomatte Pass Through", True,
        "The Refracted Cryptomatte layers (CryptoObjectRefract, ...) see through this material's "
        "transmission and transparency, rough glass included. Turn off to keep the material's "
        "own ID there, like an opaque surface (frosted glass to be keyed as itself)."))
    surface.addParmTemplate(hou.StringParmTemplate(
        "cycles_cryptomatte_name", "Cryptomatte Name", 1,
        help="Name of this material in the Cryptomatte Material layers instead of its prim path. "
             "Materials with the same name share one matte.",
        tags={"cycles_material_setting": "cryptomatte_name"}))

    volume = hou.FolderParmTemplate("cycles_volume", "Volume",
                                    folder_type=hou.folderType.Collapsible)
    volume.addParmTemplate(_menu(
        "volume_sampling_method", "Sampling",
        [("distance", "Distance"), ("equiangular", "Equiangular"),
         ("multiple_importance", "Multiple Importance")],
        "multiple_importance", "Sampling method to use for volumes."))
    volume.addParmTemplate(_menu(
        "volume_interpolation_method", "Interpolation",
        [("linear", "Linear"), ("cubic", "Cubic")],
        "linear", "Interpolation method to use for smoke/fire volumes."))
    volume.addParmTemplate(hou.FloatParmTemplate(
        "cycles_volume_step_rate", "Step Rate", 1, default_value=(1.0,), min=0.001, max=10.0,
        min_is_strict=True,
        help="Scale the distance between volume shader samples when rendering the volume (lower "
             "values give more accurate and detailed results, but also increased render time).",
        tags={"cycles_material_setting": "volume_step_rate"}))

    settings = hou.FolderParmTemplate("cycles_settings", "Settings",
                                      folder_type=hou.folderType.Tabs)
    settings.addParmTemplate(hou.IntParmTemplate(
        "cycles_pass_id", "Pass Index", 1, default_value=(0,), min=0, max=100, min_is_strict=True,
        help="Index number for the Material Index render pass.",
        tags={"cycles_material_setting": "pass_id"}))
    settings.addParmTemplate(hou.IntParmTemplate(
        "cycles_volume_stack_priority", "Volume Stack Priority", 1, default_value=(0,), min=0,
        max=10, min_is_strict=True,
        help="Nested dielectrics, like water in a glass with ice cubes modeled with overlapping "
             "surfaces: inside a medium of higher priority, the glass, refraction and Principled "
             "BSDFs of this material are skipped, and the others refract with the IOR relative "
             "to the medium on the other side (e.g. glass 3, ice 2, water 1). 0 disables it.",
        tags={"cycles_material_setting": "volume_stack_priority"}))
    settings.addParmTemplate(surface)
    settings.addParmTemplate(volume)
    return settings


def has_settings(node):
    return any("cycles_material_setting" in p.parmTemplate().tags() for p in node.parms())


def has_cycles_surface(node):
    """True if a surface output of a material builder is a Cycles shader. The translator that authors
    the settings runs only for these."""
    # Not at the top: the node menu imports this module for every node, and husd loads USD.
    from husd import shaderutils
    wires = [shaderutils.wireToSubnetOutputNode(node, name)
             for name, data_type in zip(node.outputNames(), node.outputDataTypes())
             if data_type == "surface"]
    shaders = [wire.inputNode() for wire in wires if wire]
    return any(shader and shader.renderMask() == "cycles" for shader in shaders)


def can_add_settings(node):
    """True for a material builder (a VOP subnet) with a Cycles surface and without the settings."""
    return (isinstance(node, hou.VopNode) and node.isNetwork() and not node.isLockedHDA()
            and (not node.isInsideLockedHDA() or node.isEditableInsideLockedHDA())
            and not has_settings(node) and has_cycles_surface(node))


def add_settings(node):
    """Adds the Settings tab to a material builder, unless it has one."""
    if has_settings(node):
        return False
    group = node.parmTemplateGroup()
    group.append(settings_folder())
    node.setParmTemplateGroup(group)
    return True
