import os
import sys

import hou

# This file runs as a standalone script (`hython cycles/nodes/<name>.py <install_dir>`),
# so put scripts/python on the path to import the cycles package.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from cycles.nodes import add_tools_shelf, primpath_parm_template, folder_parm_template, staging_hda_path  # noqa: E402

def create_ptg(hda):
    ptg = hou.ParmTemplateGroup()
    
    ptg.append(primpath_parm_template(
        "parentprimpath",
        "Parent Primitive Path",
        "/Render/Products"
    ))
        
    ptg.append(
        folder_parm_template(
            "common",
            "Common Settings",
            hou.folderType.Simple,
            [
                hou.StringParmTemplate(
                    name="orderedVars",
                    label="Default Ordered Render Vars",
                    num_components=1,
                    default_value=(f"/Render/Products/Vars/*",),
                    item_generator_script="""import loputils
lop = kwargs['node']
if len(lop.inputs()) > 0:
    lop = lop.inputs()[0]
stage = lop.stage() if lop else None
return loputils.createRenderVarPrimMenu(stage)""",
                    menu_type=hou.menuType.StringToggle,
                    item_generator_script_language=hou.scriptLanguage.Python,
                    tags={
                        "script_action":"import loputils;loputils.selectPrimsInParm(kwargs, True)",
                        "script_action_icon": "BUTTONS_reselect"
                    }
                ),
                hou.StringParmTemplate(
                    name="camera",
                    label="Default Camera",
                    num_components=1,
                    default_value=("/cameras/camera1",),
                    item_generator_script='kwargs.get("node").hm().getCameras(kwargs)',
                    menu_type=hou.menuType.StringToggle,
                    item_generator_script_language=hou.scriptLanguage.Python,
                    tags={
                        "sidefx::usdpathtype": "prim",
                        "script_action":"import loputils;loputils.selectPrimsInParm(kwargs, False)",
                        "script_action_icon": "BUTTONS_reselect"
                    }
                ),
                hou.ToggleParmTemplate(
                    name="dooutputcs",
                    label="Enable Output Colorspace",
                    default_value=False,
                    is_label_hidden=True,
                    join_with_next=True
                ),
                hou.StringParmTemplate(
                    name="outputcs",
                    label="Output Colorspace",
                    num_components=1,
                    default_value=("",),
                    menu_type=hou.menuType.StringReplace,
                    item_generator_script="import toolutils\nreturn toolutils.ocioColorSpaceMenuList()",
                    item_generator_script_language=hou.scriptLanguage.Python,
                    conditionals={
                        hou.parmCondType.DisableWhen: "{ dooutputcs == 0 }"
                    },
                ),
            ]
        )
    )
    
    ptg.append(folder_parm_template(
        "render_products_folder",
        "Render Products",
        hou.folderType.Simple,
        [
            hou.FolderParmTemplate(
                name="products",
                label="Render Products",
                default_value=1,
                folder_type=hou.folderType.MultiparmBlock,
                parm_templates=(
                    hou.ToggleParmTemplate(
                        name="enable_#",
                        label="Enable",
                        default_value=True,
                    ),
                    hou.StringParmTemplate(
                        name="primname_#",
                        label="Name",
                        num_components=1,
                        default_value=("customproduct_#",),
                        conditionals={
                            hou.parmCondType.DisableWhen: "{ enable_# == 0 }"
                        },
                    ),
                    hou.StringParmTemplate(
                        name="productName_#",
                        label="Product Name",
                        num_components=1,
                        default_value=('$HIP/render/$HIPNAME.`chs("primname_#")`.$F4.exr',),
                        conditionals={
                            hou.parmCondType.DisableWhen: "{ enable_# == 0 }"
                        },
                    ),
                    hou.ToggleParmTemplate(
                        name="doorderedVars_#",
                        label="Enable Ordered Render Vars",
                        default_value=False,
                        is_label_hidden=True,
                        join_with_next=True,
                        conditionals={
                            hou.parmCondType.DisableWhen: "{ enable_# == 0 }"
                        },
                    ),
                    hou.StringParmTemplate(
                        name="orderedVars_#",
                        label="Ordered Render Vars",
                        num_components=1,
                        default_value=("",),
                        item_generator_script="""import loputils
lop = kwargs['node']
if len(lop.inputs()) > 0:
    lop = lop.inputs()[0]
stage = lop.stage() if lop else None
return loputils.createRenderVarPrimMenu(stage)""",
                        menu_type=hou.menuType.StringToggle,
                        item_generator_script_language=hou.scriptLanguage.Python,
                        conditionals={
                            hou.parmCondType.DisableWhen: "{ enable_# == 0 } { doorderedVars_# == 0 }"
                        },
                    ),
                    hou.ToggleParmTemplate(
                        name="docamera_#",
                        label="Enable Camera",
                        default_value=False,
                        is_label_hidden=True,
                        join_with_next=True,
                        conditionals={
                            hou.parmCondType.DisableWhen: "{ enable_# == 0 }"
                        },
                    ),
                    hou.StringParmTemplate(
                        name="camera_#",
                        label="Camera",
                        num_components=1,
                        default_value=("",),
                        item_generator_script='kwargs.get("node").hm().getCameras(kwargs)',
                        menu_type=hou.menuType.StringToggle,
                        item_generator_script_language=hou.scriptLanguage.Python,
                        conditionals={
                            hou.parmCondType.DisableWhen: "{ enable_# == 0 } { docamera_# == 0 } "
                        },
                        tags={
                            "sidefx::usdpathtype": "prim",
                            "script_action":"import loputils;loputils.selectPrimsInParm(kwargs, False)",
                            "script_action_icon": "BUTTONS_reselect"
                        }
                    ),
                    hou.StringParmTemplate(
                        name="dooutputcs_#",
                        label="Enable Output Colorspace",
                        default_value=("none",),
                        num_components=1,
                        is_label_hidden=True,
                        join_with_next=True,   
                        item_generator_script="import loputils\nreturn loputils.createEditPropertiesControlMenu(kwargs, 'string')",
                        menu_type=hou.menuType.ControlNextParameter,
                        item_generator_script_language=hou.scriptLanguage.Python,            
                        conditionals={
                            hou.parmCondType.DisableWhen: "{ enable_# == 0 }"
                        },
                        tags={
                            "sidefx::look":"icon"
                        }
                    ),
                    hou.StringParmTemplate(
                        name="outputcs_#",
                        label="Output Colorspace",
                        num_components=1,
                        default_value=("",),
                        menu_type=hou.menuType.StringReplace,
                        item_generator_script="import toolutils\nreturn toolutils.ocioColorSpaceMenuList()",
                        item_generator_script_language=hou.scriptLanguage.Python,
                        conditionals={
                            hou.parmCondType.DisableWhen: "{ enable_# == 0 } { dooutputcs_# == none } { dooutputcs_# == block } { dooutputcs_# == animationblock } { dooutputcs_# == setexisting dooutputcs == 0 }"
                        },
                    ),
                    hou.SeparatorParmTemplate(name="sep_#")
                ),
                tags={"multistartoffset": "0"},
            )
        ],
    ))
    
    return ptg

def create_hda(install):
    os.makedirs(install, exist_ok=True)

    hda_path = os.path.join(install, "lop_cycles_renderproducts.hda")

    print(f"-- Installing: {hda_path}")

    stage = hou.node("/stage")
    subnet = stage.createNode("subnet", "cyclesrenderproducts")
    subnet_input = subnet.indirectInputs()[0]
    subnet_output = subnet.node("output0")
    
    python = subnet.createNode("pythonscript", "pythonscript")
    python.parm("python").set(
        "from cycles.core.products import products_from_node\n"
        "node = hou.pwd()\n"
        "products_from_node(node.parent(), node.editableStage())\n"
    )
    
    python.setInput(0, subnet_input)
    
    subnet_output.setInput(0, python)
    subnet.layoutChildren()
    
    hda = subnet.createDigitalAsset(
        name="cycles::cyclesrenderproducts::1.0",
        hda_file_name=staging_hda_path(hda_path),
        description="Cycles Render Products",
        min_num_inputs=0,
        max_num_inputs=1,
        comment="Configure Cycles render products for the USD render delegate in Solaris.",
        create_backup=False,
    )

    definition = hda.type().definition()
    definition.setIcon("$CYCLES_ROOT/icons/cycles_renderproducts.png")
    definition.setParmTemplateGroup(create_ptg(hda))
    add_tools_shelf(definition)
    definition.updateFromNode(hda)
    definition.save(hda_path, create_backup=False)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: lop_cycles_renderproducts.py <install_dir>")
    create_hda(sys.argv[1])


if __name__ == "__main__":
    main()