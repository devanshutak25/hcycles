import os
import sys

import hou
import loputils

# This file runs as a standalone script (`hython cycles/nodes/<name>.py <install_dir>`),
# so put scripts/python on the path to import the cycles package.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from cycles.nodes import build_hda, link_parm, python_script_node, run  # noqa: E402
from cycles.nodes.parms import (  # noqa: E402
    CLOSED,
    OPEN,
    copy_parm_template,
    cryptomatte_parm_templates,
    folder_parm_template,
    metadata_parm_templates,
    passes_parm_template,
    primpath_parm_template,
)


def create_subnet():
    """input -> warning -> rendersettings -> pythonscript -> configurelayer -> output."""
    subnet = hou.node("/stage").createNode("subnet", "cyclesrendersettings")

    input_null = subnet.createNode("null", "input")
    input_null.setInput(0, subnet.indirectInputs()[0])

    warn = subnet.createNode("error", "warning")
    warn.parm("numerror").set(2)
    warn.parm("severity1").set("warn")
    warn.parm("errormsg1").set(
        'An existing Render Settings prim has been found at `chs("../primpath")` and its properties will be '
        'overridden by this node. For selective edits, use a RenderSettings Edit instead.'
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

    python = python_script_node(subnet, "settings.settings_from_node")
    python.setInput(0, rendersettings)

    configure = subnet.createNode("configurelayer", "configurelayer")
    configure.parm("setrendersettings").set(True)
    configure.setInput(0, python)

    subnet.node("output0").setInput(0, configure)
    subnet.layoutChildren()
    return subnet


def create_ptg(hda):
    rendersettings = hda.node("rendersettings")
    ptg = hou.ParmTemplateGroup()

    ptg.append(folder_parm_template("rendersettings_prims_folder", "Render Settings Prims", hou.folderType.Collapsible, [
        primpath_parm_template("primpath", "RenderSettings Primitive Path", "/Render/$OS"),
        primpath_parm_template("renderproductsparent_primpath", "RenderProducts Parent Primitive Path", "/Render/$OS/Products"),
        primpath_parm_template("rendervarsparent_primpath", "RenderVars Parent Primitive Path", "/Render/$OS/Vars"),
    ], {**CLOSED, "sidefx::header_parm": "primpath"}))

    ptg.append(hou.StringParmTemplate(
        name="picture",
        label="Output Picture",
        num_components=1,
        default_value=("$HIP/render/$HIPNAME.$OS.$F4.exr",),
        string_type=hou.stringParmType.FileReference,
        tags={"filechooser_mode": "write"},
    ))

    for name in ("camera", "res_mode", "resolution", "resolutionMenu"):
        template = copy_parm_template(rendersettings, name)
        if template is not None:  # Not every parm exists in every Houdini version.
            ptg.append(template)

    ptg.append(hou.SeparatorParmTemplate("spacer_01"))

    # Rendering
    cameraeffects_folder = folder_parm_template("cameraeffects_folder", "Camera Effects", hou.folderType.Tabs, [
        hou.ToggleParmTemplate("cycles_dof_enable", "Depth of Field", default_value=True),
        hou.ToggleParmTemplate("cycles_motionblur_enable", "Enable Motion Blur", default_value=False),
        folder_parm_template(
            "cycles_motionblur_folder", "Motion Blur", hou.folderType.Collapsible, [],
            {**CLOSED, "sidefx::header_toggle": "cycles_motionblur_enable"},
            disable_when="{ cycles_motionblur_enable == 0 }",
        ),
    ])
    ptg.append(folder_parm_template("rendering_folder", "Rendering", hou.folderType.Tabs, [cameraeffects_folder]))

    # Image Output
    rendervars_folder = folder_parm_template("rendervars_folder", "AOVs (Passes / RenderVars)", hou.folderType.Tabs, [
        passes_parm_template(),
        folder_parm_template("cryptomatte_folder", "Cryptomattes", hou.folderType.Collapsible,
                             cryptomatte_parm_templates(), OPEN),
    ])
    aspectratio_folder = folder_parm_template("aspectratio_folder", "Aspect Ratio", hou.folderType.Tabs, [
        copy_parm_template(rendersettings, name)
        for name in ("aspectRatioConformPolicy", "dataWindowNDC", "dataWindowNDCmenu", "pixelAspectRatio")
    ])
    metadata_folder = folder_parm_template("metadata_folder", "Meta Data", hou.folderType.Tabs,
                                           metadata_parm_templates())
    ptg.append(folder_parm_template("imageoutput_folder", "Image Output", hou.folderType.Tabs,
                                    [rendervars_folder, aspectratio_folder, metadata_folder]))

    return ptg


def link_parameters(hda):
    warn = hda.node("warning")
    warn.parm("enable1").setExpression("""node = hou.pwd()
rendersettingsprim = node.evalParm("../primpath")
stage = node.inputs()[0].stage()
return stage.GetPrimAtPath(rendersettingsprim).IsValid()""", language=hou.exprLanguage.Python)
    warn.parm("enable2").setExpression("""node = hou.pwd()
cameraprim = node.evalParm("../camera")
stage = node.inputs()[0].stage()
return not stage.GetPrimAtPath(cameraprim).IsValid()""", language=hou.exprLanguage.Python)

    rendersettings = hda.node("rendersettings")
    link_parm(rendersettings, "primpath", 'chs("../primpath")')
    link_parm(rendersettings, "camera", 'chs("../camera")')
    for i in (1, 2):
        link_parm(rendersettings, f"resolution{i}", f'ch("../resolution{i}")')
    link_parm(rendersettings, "aspectRatioConformPolicy", 'ch("../aspectRatioConformPolicy")')
    for i in (1, 2, 3, 4):
        link_parm(rendersettings, f"dataWindowNDC{i}", f'ch("../dataWindowNDC{i}")')
    link_parm(rendersettings, "dataWindowNDCmenu", 'ch("../dataWindowNDCmenu")')
    link_parm(rendersettings, "pixelAspectRatio", 'ch("../pixelAspectRatio")')
    link_parm(rendersettings, "disableDepthOfField", '!ch("../cycles_dof_enable")')
    link_parm(rendersettings, "disableMotionBlur", '!ch("../cycles_motionblur_enable")')

    link_parm(hda.node("configurelayer"), "rendersettings", 'chs("../primpath")')


def create_hda(install):
    build_hda(
        install,
        create_subnet(),
        file_name="lop_cycles_rendersettings.hda",
        type_name="cycles::cyclesrendersettings::1.0",
        description="Cycles Render Settings",
        comment="Configure core Cycles render settings for the USD render delegate in Solaris.",
        icon="cycles_rendersettings.png",
        create_ptg=create_ptg,
        sections={"MessageNodes": "warning"},
        link_parameters=link_parameters,
    )


if __name__ == "__main__":
    run(create_hda)
