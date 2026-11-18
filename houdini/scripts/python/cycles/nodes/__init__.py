import atexit
import os
import shutil
import tempfile

import hou


def staging_hda_path(hda_path):
    """Return a temporary path to build an HDA at before saving it to hda_path.

    Every edit to an HDA definition (icon, parm templates, sections, contents)
    rewrites its library file and leaves a numbered copy in a backup/ folder
    next to it. Building in a temporary folder keeps those copies out of the
    install directory; the folder is removed when the script exits.
    """
    staging = tempfile.mkdtemp(prefix="hcycles_hda_")
    atexit.register(shutil.rmtree, staging, ignore_errors=True)
    return os.path.join(staging, os.path.basename(hda_path))

def add_tools_shelf(definition):
    tools_xml = (
       '<?xml version="1.0" encoding="UTF-8"?>\n'
       '<shelfDocument>\n'
       '  <tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">\n'
       '    <toolMenuContext name="network">\n'
       '      <contextNetType>LOP</contextNetType>\n'
       '    </toolMenuContext>\n'
       '    <toolSubmenu>Rendering/Cycles</toolSubmenu>\n'
       '    <script scriptType="python"><![CDATA[\n'
       'import loptoolutils\n'
       'loptoolutils.genericTool(kwargs, "$HDA_NAME")\n'
       '    ]]></script>\n'
       '  </tool>\n'
       '</shelfDocument>\n'
    )
    definition.addSection("Tools.shelf", tools_xml)
    
def primpath_parm_template(name, label, default_value, pathtype="prim"):
    tmpl = hou.StringParmTemplate(
        name=name,
        label=label,
        num_components=1,
        default_value=(default_value,),
        string_type=hou.stringParmType.Regular,
    )

    tmpl.setTags({
        "sidefx::usdpathtype": pathtype,
        "script_action": f"import loputils\nloputils.selectPrimsInParm(kwargs, {'True' if pathtype == 'primlist' else 'False'})",
        "script_action_icon": "BUTTONS_reselect",
        "script_action_help": "Select a primitive in the scene graph." if pathtype == "prim" else "Select primitives in the scene graph.",
    })

    tmpl.setItemGeneratorScript(
        "import loputils\n"
        "return loputils.createPrimPathMenu()"
    )

    tmpl.setItemGeneratorScriptLanguage(hou.scriptLanguage.Python)
    tmpl.setMenuType(hou.menuType.StringReplace)

    return tmpl

def folder_parm_template(
    name, label, folder_type, templates, tags=None, disable_when=None, hide_when=None
):
    """Create a folder parameter template with optional tags and conditionals."""
    folder = hou.FolderParmTemplate(
        name, label, folder_type=folder_type, parm_templates=templates
    )
    if tags:
        folder.setTags(tags)
    if disable_when:
        folder.setConditional(hou.parmCondType.DisableWhen, disable_when)
    if hide_when:
        folder.setConditional(hou.parmCondType.HideWhen, hide_when)
    return folder


def copy_parm_template(node, name):
    """Copy a parameter template from the internal node.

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

def link_parm(node, parm_name, expression):
    parm = node.parm(parm_name)
    if parm is None:
        print(f"-- Warning: {node.path()} has no parameter '{parm_name}', skipping")
        return None
    
    parm.setExpression(expression, language=hou.exprLanguage.Hscript)
    
    control = node.parm(f"{parm_name}_control")
    if control is not None:
        control.set("set")