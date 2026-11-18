import os
import sys

import hou

# This file runs as a standalone script (`hython cycles/nodes/<name>.py <install_dir>`),
# so put scripts/python on the path to import the cycles package.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from cycles.nodes import build_hda, python_script_subnet, run  # noqa: E402
from cycles.nodes.parms import folder_parm_template, primpath_parm_template  # noqa: E402

RENDERVAR_MENU = """import loputils
lop = kwargs['node']
if len(lop.inputs()) > 0:
    lop = lop.inputs()[0]
stage = lop.stage() if lop else None
return loputils.createRenderVarPrimMenu(stage)"""

CAMERA_MENU = 'kwargs.get("node").hm().getCameras(kwargs)'

def render_vars_parm_template(name, label, default="", conditionals=None):
    return hou.StringParmTemplate(
        name=name,
        label=label,
        num_components=1,
        default_value=(default,),
        item_generator_script=RENDERVAR_MENU,
        item_generator_script_language=hou.scriptLanguage.Python,
        menu_type=hou.menuType.StringToggle,
        conditionals=conditionals or {},
        tags={
            "script_action": "import loputils;loputils.selectPrimsInParm(kwargs, True)",
            "script_action_icon": "BUTTONS_reselect",
        },
    )


def camera_parm_template(name, label, default="", conditionals=None):
    return hou.StringParmTemplate(
        name=name,
        label=label,
        num_components=1,
        default_value=(default,),
        item_generator_script=CAMERA_MENU,
        item_generator_script_language=hou.scriptLanguage.Python,
        menu_type=hou.menuType.StringToggle,
        conditionals=conditionals or {},
        tags={
            "sidefx::usdpathtype": "prim",
            "script_action": "import loputils;loputils.selectPrimsInParm(kwargs, False)",
            "script_action_icon": "BUTTONS_reselect",
        },
    )


def colorspace_parm_template(name, conditionals=None):
    return hou.StringParmTemplate(
        name=name,
        label="Output Colorspace",
        num_components=1,
        default_value=("",),
        menu_type=hou.menuType.StringReplace,
        item_generator_script="import toolutils\nreturn toolutils.ocioColorSpaceMenuList()",
        item_generator_script_language=hou.scriptLanguage.Python,
        conditionals=conditionals or {},
    )


def create_ptg(hda):
    ptg = hou.ParmTemplateGroup()

    ptg.append(primpath_parm_template("parentprimpath", "Parent Primitive Path", "/Render/Products"))

    ptg.append(folder_parm_template("common", "Common Settings", hou.folderType.Simple, [
        render_vars_parm_template("orderedVars", "Default Ordered Render Vars", "/Render/Products/Vars/*"),
        camera_parm_template("camera", "Default Camera", "/cameras/camera1"),
        hou.ToggleParmTemplate(
            name="dooutputcs",
            label="Enable Output Colorspace",
            default_value=False,
            is_label_hidden=True,
            join_with_next=True,
        ),
        colorspace_parm_template("outputcs", {hou.parmCondType.DisableWhen: "{ dooutputcs == 0 }"}),
    ]))

    def disabled(extra=""):
        return {hou.parmCondType.DisableWhen: "{ enable_# == 0 }" + extra}

    ptg.append(folder_parm_template("render_products_folder", "Render Products", hou.folderType.Simple, [
        hou.FolderParmTemplate(
            name="products",
            label="Render Products",
            default_value=1,
            folder_type=hou.folderType.MultiparmBlock,
            parm_templates=(
                hou.ToggleParmTemplate(name="enable_#", label="Enable", default_value=True),
                hou.StringParmTemplate(
                    name="primname_#",
                    label="Name",
                    num_components=1,
                    default_value=("customproduct_#",),
                    conditionals=disabled(),
                ),
                hou.StringParmTemplate(
                    name="productName_#",
                    label="Product Name",
                    num_components=1,
                    default_value=('$HIP/render/$HIPNAME.`chs("primname_#")`.$F4.exr',),
                    conditionals=disabled(),
                ),
                hou.ToggleParmTemplate(
                    name="doorderedVars_#",
                    label="Enable Ordered Render Vars",
                    default_value=False,
                    is_label_hidden=True,
                    join_with_next=True,
                    conditionals=disabled(),
                ),
                render_vars_parm_template("orderedVars_#", "Ordered Render Vars",
                                          conditionals=disabled(" { doorderedVars_# == 0 }")),
                hou.ToggleParmTemplate(
                    name="docamera_#",
                    label="Enable Camera",
                    default_value=False,
                    is_label_hidden=True,
                    join_with_next=True,
                    conditionals=disabled(),
                ),
                camera_parm_template("camera_#", "Camera", conditionals=disabled(" { docamera_# == 0 }")),
                hou.StringParmTemplate(
                    name="dooutputcs_#",
                    label="Enable Output Colorspace",
                    default_value=("none",),
                    num_components=1,
                    is_label_hidden=True,
                    join_with_next=True,
                    item_generator_script="import loputils\n"
                                          "return loputils.createEditPropertiesControlMenu(kwargs, 'string')",
                    menu_type=hou.menuType.ControlNextParameter,
                    item_generator_script_language=hou.scriptLanguage.Python,
                    conditionals=disabled(),
                    tags={"sidefx::look": "icon"},
                ),
                colorspace_parm_template("outputcs_#", disabled(
                    " { dooutputcs_# == none } { dooutputcs_# == block } { dooutputcs_# == animationblock }"
                    " { dooutputcs_# == setexisting dooutputcs == 0 }"
                )),
                hou.SeparatorParmTemplate(name="sep_#"),
            ),
            tags={"multistartoffset": "0"},
        ),
    ]))

    return ptg


def create_hda(install):
    build_hda(
        install,
        python_script_subnet("cyclesrenderproducts", "products.products_from_node"),
        file_name="lop_cycles_renderproducts.hda",
        type_name="cycles::cyclesrenderproducts::1.0",
        description="Cycles Render Products",
        comment="Configure Cycles render products for the USD render delegate in Solaris.",
        icon="cycles_renderproducts.png",
        create_ptg=create_ptg,
    )


if __name__ == "__main__":
    run(create_hda)
