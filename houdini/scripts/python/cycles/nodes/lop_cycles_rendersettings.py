import os
import sys

import hou
import loputils

# This file runs as a standalone script (`hython cycles/nodes/<name>.py <install_dir>`),
# so put scripts/python on the path to import the cycles package.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from cycles.nodes import add_tools_shelf, primpath_parm_template, folder_parm_template, copy_parm_template, link_parm, staging_hda_path  # noqa: E402
from cycles.nodes.lop_cycles_standardrendervars import cycles_rendervars_parm_template
from cycles.nodes.lop_cycles_cryptomatte import metadata_parm_template, cryptomattes_parm_template

def create_internal_nodes(subnet):
    subnet_input = subnet.indirectInputs()[0]
    subnet_output = subnet.node("output0")
    
    input_null = subnet.createNode("null", "input")
    input_null.setInput(0, subnet_input)

    warn = subnet.createNode("error", "warning")
    warn.parm("numerror").set(2)
    warn.parm("severity1").set("warn")
    warn.parm("errormsg1").set(
        'An existing Render Settings prim has been found at `chs("../primpath")` and its properties will be overridden by this node. For selective edits, use a RenderSettings Edit instead.'
    )
    
    warn.parm("severity2").set("warn")
    warn.parm("errormsg2").set(
        '`chs("../camera")` missing from input, unable to compute resolution from camera.'
    )
    
    warn.setInput(0, input_null)

    rendersettings = subnet.createNode("rendersettings", "rendersettings")
    rendersettings.parm("res_mode").set("manual")
    loputils.updateResolutionParameters(rendersettings)

    rendersettings.setInput(0, warn)
    
    python = subnet.createNode("pythonscript", "pythonscript")
    python.parm("python").set(
        "from cycles.core.settings import settings_from_node\n"
        "node = hou.pwd()\n"
        "settings_from_node(node.parent(), node.editableStage())\n"
    )

    python.setInput(0, rendersettings)
    
    configure = subnet.createNode("configurelayer", "configurelayer")
    configure.parm("setrendersettings").set(True)
    configure.setInput(0, python)
    
    subnet_output.setInput(0, configure)

    subnet.layoutChildren()


def create_ptg(hda):
    rendersettings = hda.node("rendersettings")
    ptg = hou.ParmTemplateGroup()

    # Render Settings Prims
    ptg.append(
        folder_parm_template(
            "rendersettings_prims_folder",
            "Render Settings Prims",
            hou.folderType.Collapsible,
            [
                primpath_parm_template(
                    "primpath",
                    "RenderSettings Primitive Path",
                    "/Render/$OS",
                ),
                primpath_parm_template(
                    "renderproductsparent_primpath",
                    "RenderProducts Parent Primitive Path",
                    "/Render/$OS/Products",
                ),
                primpath_parm_template(
                    "rendervarsparent_primpath",
                    "RenderVars Parent Primitive Path",
                    "/Render/$OS/Vars",
                ),
            ],
            {
                "group_default": "0",
                "group_type": "collapsible",
                "sidefx::header_parm": "primpath",
            },
        )
    )

    # Output Picture
    picture = hou.StringParmTemplate(
        name="picture",
        label="Output Picture",
        num_components=1,
        default_value=("$HIP/render/$HIPNAME.$OS.$F4.exr",),
        string_type=hou.stringParmType.FileReference,
    )
    picture.setTags({"filechooser_mode": "write"})
    ptg.append(picture)

    # Camera
    ptg.append(copy_parm_template(rendersettings, "camera"))

    # Resolution
    ptg.append(copy_parm_template(rendersettings, "res_mode"))
    ptg.append(copy_parm_template(rendersettings, "resolution"))
    ptg.append(copy_parm_template(rendersettings, "resolutionMenu"))

    ptg.append(hou.SeparatorParmTemplate("spacer_01"))

    # Rendering > Camera Effects
    cameraeffects_folder = folder_parm_template(
        "cameraeffects_folder",
        "Camera Effects",
        hou.folderType.Tabs,
        [
            hou.ToggleParmTemplate(
                "cycles_dof_enable",
                "Depth of Field",
                default_value=True,
            ),
            hou.ToggleParmTemplate(
                "cycles_motionblur_enable",
                "Enable Motion Blur",
                default_value=False,
            ),
            folder_parm_template(
                "cycles_motionblur_folder",
                "Motion Blur",
                hou.folderType.Collapsible,
                [],
                {
                    "group_default": "0",
                    "group_type": "collapsible",
                    "sidefx::header_toggle": "cycles_motionblur_enable",
                },
                disable_when="{ cycles_motionblur_enable == 0 }",
            ),
        ],
    )

    ptg.append(
        folder_parm_template(
            "rendering_folder",
            "Rendering",
            hou.folderType.Tabs,
            [cameraeffects_folder],
        )
    )
    
    rendervars_folder = folder_parm_template(
        "rendervars_folder",
        "AOVs (Passes / RenderVars)",
        hou.folderType.Tabs,
        [cycles_rendervars_parm_template(), folder_parm_template(
            "cryptomatte_folder",
            "Cryptomattes", 
            hou.folderType.Collapsible,
            cryptomattes_parm_template(),
            {
                "group_default": "1",
                "group_type": "collapsible",
            },
        )]
    )

    # Image Output > Aspect Ratio
    aspectratio_folder = folder_parm_template(
        "aspectratio_folder",
        "Aspect Ratio",
        hou.folderType.Tabs,
        [
            copy_parm_template(rendersettings, "aspectRatioConformPolicy"),
            copy_parm_template(rendersettings, "dataWindowNDC"),
            copy_parm_template(rendersettings, "dataWindowNDCmenu"),
            copy_parm_template(rendersettings, "pixelAspectRatio"),
        ],
    )
    
    metadata_folder = folder_parm_template(
        "metadata_folder",
        "Meta Data",
        hou.folderType.Tabs,
        metadata_parm_template()
    )

    ptg.append(
        folder_parm_template(
            "imageoutput_folder",
            "Image Output",
            hou.folderType.Tabs,
            [rendervars_folder, aspectratio_folder, metadata_folder],
        )
    )

    return ptg

def link_parameters(hda):
    
    # Link Warn Node
    warn = hda.node("warning")
    
    warn.parm("enable1").setExpression("""node = hou.pwd()
rendersettingsprim = node.evalParm("../primpath")
stage = node.inputs()[0].stage()
return stage.GetPrimAtPath(rendersettingsprim).IsValid()""", language=hou.exprLanguage.Python)

    warn.parm("enable2").setExpression("""node = hou.pwd()
cameraprim = node.evalParm("../camera")
stage = node.inputs()[0].stage()
return not stage.GetPrimAtPath(cameraprim).IsValid()""", language=hou.exprLanguage.Python)
    
    # Link Render Settings Parameters
    rendersettings = hda.node("rendersettings")

    link_parm(rendersettings, "primpath", 'chs("../primpath")')
    link_parm(rendersettings, "camera", 'chs("../camera")')
    
    for i in range(2):
        idx = i + 1
        link_parm(rendersettings, f"resolution{idx}", f'ch("../resolution{idx}")')
        
    link_parm(rendersettings, "aspectRatioConformPolicy", 'ch("../aspectRatioConformPolicy")')
    
    for i in range(4):
        idx = i + 1
        link_parm(rendersettings, f"dataWindowNDC{idx}", f'ch("../dataWindowNDC{idx}")')
    
    link_parm(rendersettings, "dataWindowNDCmenu", 'ch("../dataWindowNDCmenu")')
    link_parm(rendersettings, "pixelAspectRatio", 'ch("../pixelAspectRatio")')
    
    link_parm(rendersettings, "disableDepthOfField", '!ch("../cycles_dof_enable")')
    link_parm(rendersettings, "disableMotionBlur", '!ch("../cycles_motionblur_enable")')
    
    # Link Configure Node
    configure = hda.node("configurelayer")
    link_parm(configure, "rendersettings", 'chs("../primpath")')
    


def create_hda(install):
    os.makedirs(install, exist_ok=True)

    hda_path = os.path.join(install, "lop_cycles_rendersettings.hda")

    print(f"-- Installing: {hda_path}")

    stage = hou.node("/stage")
    subnet = stage.createNode("subnet", "cyclesrendersettings")

    create_internal_nodes(subnet)

    hda = subnet.createDigitalAsset(
        name="cycles::cyclesrendersettings::1.0",
        hda_file_name=staging_hda_path(hda_path),
        description="Cycles Render Settings",
        min_num_inputs=0,
        max_num_inputs=1,
        comment="Configure core Cycles render settings for the USD render delegate in Solaris.",
        create_backup=False,
    )

    definition = hda.type().definition()
    definition.setIcon("$CYCLES_ROOT/icons/cycles_rendersettings.png")
    definition.setParmTemplateGroup(create_ptg(hda))
    definition.addSection("MessageNodes", "warning")
    add_tools_shelf(definition)

    # The definition captured the contents when the asset was created, so unlock
    # them, link the parameters, then write the edited contents back.
    hda.allowEditingOfContents()
    link_parameters(hda)
    definition.updateFromNode(hda)

    definition.save(hda_path, create_backup=False)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: lop_cycles_rendersettings.py <install_dir>")
    create_hda(sys.argv[1])


if __name__ == "__main__":
    main()
