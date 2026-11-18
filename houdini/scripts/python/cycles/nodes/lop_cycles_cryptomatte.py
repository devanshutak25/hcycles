import os
import sys

import hou

# This file runs as a standalone script (`hython cycles/nodes/<name>.py <install_dir>`),
# so put scripts/python on the path to import the cycles package.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from cycles.nodes import build_hda, python_script_subnet, run  # noqa: E402
from cycles.nodes.parms import (  # noqa: E402
    CLOSED,
    OPEN,
    cryptomatte_parm_templates,
    folder_parm_template,
    metadata_parm_templates,
)

PRIM_PATTERN_TAGS = {
    "script_action_help": "Select primitives in the Scene Viewer or Scene Graph Tree pane. "
                          "Ctrl-click to select using the primitive picker dialog.",
    "sidefx::usdpathtype": "primlist",
    "script_action": "import loputils;loputils.selectPrimsInParm(kwargs, True)",
    "script_action_icon": "BUTTONS_reselect",
}


def create_ptg(hda):
    ptg = hou.ParmTemplateGroup()

    mode = hou.IntParmTemplate(
        name="renderproductmode",
        label="Mode",
        num_components=1,
        default_value=(0,),
        menu_items=("0", "1", "2"),
        menu_labels=(
            "Add to Existing Render Product",
            "Create Render Product",
            "Create Render Product for Each ID",
        ),
        menu_type=hou.menuType.Normal,
    )

    # Add to Existing Render Product
    renderproducts = hou.StringParmTemplate(
        name="renderproducts",
        label="Product Primitives",
        num_components=1,
        default_value=("%renderproducts(/Render/rendersettings)",),
        item_generator_script="import loputils\nreturn loputils.createPrimPatternMenu(kwargs['node'], 0)",
        item_generator_script_language=hou.scriptLanguage.Python,
        menu_type=hou.menuType.StringReplace,
        conditionals={hou.parmCondType.HideWhen: "{ renderproductmode != 0 }"},
        tags=PRIM_PATTERN_TAGS,
    )

    # Create Render Product
    renderproductpath = hou.StringParmTemplate(
        name="renderproductpath",
        label="Primitive Path",
        num_components=1,
        default_value=("/Render/Products/$OS",),
        item_generator_script="import loputils\nreturn loputils.createPrimPathMenu()",
        item_generator_script_language=hou.scriptLanguage.Python,
        menu_type=hou.menuType.StringReplace,
        conditionals={hou.parmCondType.HideWhen: "{ renderproductmode != 1 }"},
        tags={
            "script_action_help": "Select a primitive using the primitive picker dialog.",
            "editor": "0",
            "sidefx::usdpathtype": "prim",
            "script_action": "import loputils;kwargs['ctrl'] = True;loputils.selectPrimsInParm(kwargs, False)",
            "script_action_icon": "BUTTONS_reselect",
        },
    )

    rendersettings = hou.StringParmTemplate(
        name="rendersettings",
        label="Render Settings",
        num_components=1,
        default_value=("/Render/rendersettings",),
        item_generator_script="opmenu -l -a add_rendervars_to_product primpattern",
        item_generator_script_language=hou.scriptLanguage.Hscript,
        menu_type=hou.menuType.StringReplace,
        conditionals={hou.parmCondType.HideWhen: "{ renderproductmode == 0 }"},
        tags=PRIM_PATTERN_TAGS,
    )

    cryptopicture = hou.StringParmTemplate(
        name="cryptopicture",
        label="Output Picture",
        num_components=1,
        default_value=("$HIP/render/$HIPNAME.$OS.$F4.exr",),
        conditionals={hou.parmCondType.HideWhen: "{ renderproductmode != 1 }"},
        string_type=hou.stringParmType.FileReference,
        file_type=hou.fileType.Image,
    )

    metadata_folder = folder_parm_template(
        "metadata_folder", "Meta Data", hou.folderType.Collapsible, metadata_parm_templates(), CLOSED,
        hide_when="{ renderproductmode != 1 }",
    )

    ptg.append(folder_parm_template("renderproduct_folder", "Render Product", hou.folderType.Collapsible, [
        mode,
        renderproducts,
        renderproductpath,
        rendersettings,
        cryptopicture,
        metadata_folder,
    ], OPEN))

    ptg.append(folder_parm_template(
        "cryptomatte_folder", "Cryptomatte IDs", hou.folderType.Collapsible, cryptomatte_parm_templates(), OPEN,
    ))

    return ptg


def create_hda(install):
    build_hda(
        install,
        python_script_subnet("cyclescryptomatte", "cryptomatte.cryptomattes_from_node"),
        file_name="lop_cycles_cryptomatte.hda",
        type_name="cycles::cyclescryptomatte::1.0",
        description="Cycles Cryptomatte",
        comment="Configure Cycles Cryptomattes for the USD render delegate in Solaris.",
        icon="cycles_cryptomatte.png",
        create_ptg=create_ptg,
    )


if __name__ == "__main__":
    run(create_hda)
