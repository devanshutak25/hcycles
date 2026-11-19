"""Parameter templates shared by the Cycles HDA build scripts."""

import hou

from cycles.core.cryptomatte import CRYPTOMATTES
from cycles.core.rendervars import DATA_PASSES, LIGHT_PASSES

# Tags for a collapsible folder that starts open / closed.
OPEN = {"group_default": "1", "group_type": "collapsible"}
CLOSED = {"group_default": "0", "group_type": "collapsible"}


def folder_parm_template(name, label, folder_type, templates, tags=None, disable_when=None, hide_when=None):
    """Create a folder parameter template with optional tags and conditionals.

    None entries in templates are skipped, so parms that only exist in some Houdini
    versions (see copy_parm_template) can be listed unconditionally.
    """
    templates = [t for t in templates if t is not None]
    folder = hou.FolderParmTemplate(name, label, folder_type=folder_type, parm_templates=templates)
    if tags:
        folder.setTags(tags)
    if disable_when:
        folder.setConditional(hou.parmCondType.DisableWhen, disable_when)
    if hide_when:
        folder.setConditional(hou.parmCondType.HideWhen, hide_when)
    return folder


def primpath_parm_template(name, label, default_value, pathtype="prim"):
    """A string parm for a prim path ("prim") or prim pattern ("primlist") with the LOP picker."""
    multiple = pathtype == "primlist"
    return hou.StringParmTemplate(
        name=name,
        label=label,
        num_components=1,
        default_value=(default_value,),
        item_generator_script="import loputils\nreturn loputils.createPrimPathMenu()",
        item_generator_script_language=hou.scriptLanguage.Python,
        menu_type=hou.menuType.StringReplace,
        tags={
            "sidefx::usdpathtype": pathtype,
            "script_action": f"import loputils\nloputils.selectPrimsInParm(kwargs, {multiple})",
            "script_action_icon": "BUTTONS_reselect",
            "script_action_help": "Select primitives in the scene graph." if multiple else "Select a primitive in the scene graph.",
        },
    )


def copy_parm_template(node, name):
    """Copy a parameter template from an internal node.

    Conditionals that refer to the internal node's `<name>_control` menus are
    dropped, because those menus don't exist on the HDA.
    """
    parm_tuple = node.parmTuple(name)
    if parm_tuple is None:
        print(f"-- Warning: {node.path()} has no parameter '{name}', skipping")
        return None

    template = parm_tuple.parmTemplate()
    for cond_type, expr in template.conditionals().items():
        if "_control" in expr:
            template.setConditional(cond_type, "")
    return template


def passes_parm_template():
    """The Passes folder: a toggle per Cycles pass, laid out like Blender's View Layer > Passes."""
    def toggles(passes):
        # Blender enables Combined and Z by default.
        return [
            hou.ToggleParmTemplate(name, label, default_value=name in ("color", "depth"))
            for name, (label, _) in passes.items()
        ]

    alpha_threshold = hou.FloatParmTemplate(
        name="cycles_alpha_threshold",
        label="Alpha Threshold",
        num_components=1,
        default_value=(0.5,),
        min=0.0,
        max=1.0,
        min_is_strict=True,
        max_is_strict=True,
    )

    return folder_parm_template("passes_folder", "Passes", hou.folderType.Collapsible, [
        folder_parm_template("passes_data_folder", "Data", hou.folderType.Collapsible,
                             toggles(DATA_PASSES) + [alpha_threshold], OPEN),
        folder_parm_template("passes_light_folder", "Light", hou.folderType.Collapsible,
                             toggles(LIGHT_PASSES), OPEN),
    ], OPEN)


def cryptomatte_parm_templates():
    """An enable toggle and collapsible folder (name, levels) per cryptomatte type."""
    templates = []
    for crypto in CRYPTOMATTES:
        prefix = crypto.lower()
        disabled = {hou.parmCondType.DisableWhen: f"{{ {prefix}_enable == 0 }}"}
        templates += [
            hou.ToggleParmTemplate(
                name=f"{prefix}_enable",
                label=f"Enable {crypto}",
                default_value=False,
                is_label_hidden=True,
                join_with_next=True,
            ),
            folder_parm_template(
                f"{prefix}_subfolder",
                crypto.replace("Crypto", ""),
                hou.folderType.Collapsible,
                [
                    hou.StringParmTemplate(
                        name=f"{prefix}_name",
                        label="Crypto Name",
                        num_components=1,
                        default_value=(crypto,),
                        conditionals=disabled,
                    ),
                    hou.IntParmTemplate(
                        name=f"{prefix}_levels",
                        label="Levels",
                        num_components=1,
                        default_value=(6,),
                        min=2,
                        max=16,
                        conditionals=disabled,
                    ),
                ],
                {
                    **CLOSED,
                    "sidefx::header_toggle": f"{prefix}_enable",
                    "sidefx::header_parm": f"{prefix}_name",
                },
            ),
        ]
    return templates


def metadata_parm_templates():
    """EXR metadata parms, read by cycles.core.products.metadata_from_node."""
    def hide_unless(kind):
        return {hou.parmCondType.HideWhen: f"{{ metadata_type# != {kind} }}"}

    return [
        hou.StringParmTemplate(name="artist", label="Artist", num_components=1),
        hou.StringParmTemplate(name="comment", label="Comment", num_components=1),
        hou.StringParmTemplate(name="hostname", label="Hostname", num_components=1),
        hou.StringParmTemplate(
            name="compression",
            label="EXR Compression",
            num_components=1,
            default_value=("zip",),
            menu_items=("none", "dwab", "dwaa", "piz", "rle", "zips", "zip", "pxr24", "b44", "b44a"),
            menu_labels=(
                "No compression",
                "DWA-B, Lossy and Fast (256-scanline block)",
                "DWA-A, Lossy and Fast (32-scanline block)",
                "PIZ Wavelet",
                "Runlength Encoding",
                "ZIP (Single scanline)",
                "ZIP (Multi-scanline blocks)",
                "PXR24 (32 bit float compression, lossy)",
                "B44 (4x4) block compression, lossy",
                "B44A (4x4 block extra compression, lossy)",
            ),
            menu_type=hou.menuType.Normal,
        ),
        hou.IntParmTemplate(
            name="dwa_compression",
            label="DWA Compression Level",
            num_components=1,
            default_value=(85,),
            min=1,
            max=200,
            conditionals={hou.parmCondType.HideWhen: "{ compression != dwaa compression != dwab }"},
        ),
        hou.FolderParmTemplate(
            name="custom_metadata",
            label="Custom Metadata",
            folder_type=hou.folderType.MultiparmBlock,
            parm_templates=(
                hou.StringParmTemplate(
                    name="metadata_type#",
                    label="Type",
                    num_components=1,
                    default_value=("string",),
                    menu_items=("string", "int", "float", "color"),
                    menu_labels=("String", "Integer", "Float", "Color"),
                    menu_type=hou.menuType.Normal,
                ),
                hou.StringParmTemplate(name="metadata_key#", label="Key", num_components=1),
                hou.StringParmTemplate(name="metadata_string#", label="Value", num_components=1,
                                       conditionals=hide_unless("string")),
                hou.IntParmTemplate(name="metadata_int#", label="Value", num_components=1,
                                    conditionals=hide_unless("int")),
                hou.FloatParmTemplate(name="metadata_float#", label="Value", num_components=1,
                                      conditionals=hide_unless("float")),
                hou.FloatParmTemplate(
                    name="metadata_color#",
                    label="Value",
                    num_components=3,
                    default_value=(1.0, 1.0, 1.0),
                    naming_scheme=hou.parmNamingScheme.RGBA,
                    conditionals=hide_unless("color"),
                ),
            ),
        ),
    ]
