"""Helpers for the Cycles HDA build scripts.

Each lop_cycles_*.py script runs standalone (`hython <script>.py <install_dir>`)
and builds one HDA into install_dir.
"""

import atexit
import os
import shutil
import sys
import tempfile

import hou

TOOLS_SHELF = """<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument>
  <tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">
    <toolMenuContext name="network">
      <contextNetType>LOP</contextNetType>
    </toolMenuContext>
    <toolSubmenu>Rendering/Cycles</toolSubmenu>
    <script scriptType="python"><![CDATA[
import loptoolutils
loptoolutils.genericTool(kwargs, "$HDA_NAME")
    ]]></script>
  </tool>
</shelfDocument>
"""


def run(create_hda):
    """Entry point for a build script: create_hda(install_dir) from the command line."""
    if len(sys.argv) != 2:
        sys.exit(f"usage: {os.path.basename(sys.argv[0])} <install_dir>")
    create_hda(sys.argv[1])


def python_script_node(subnet, function):
    """Create a Python Script LOP that calls cycles.core.<module>.<function>(hda, stage).

    function is given as "<module>.<function>", e.g. "products.products_from_node".
    """
    module, name = function.rsplit(".", 1)
    python = subnet.createNode("pythonscript", "pythonscript")
    python.parm("python").set(
        f"from cycles.core.{module} import {name}\n"
        "node = hou.pwd()\n"
        f"{name}(node.parent(), node.editableStage())\n"
    )
    return python


def python_script_subnet(name, function):
    """Create a /stage subnet that just runs python_script_node(function) on its input."""
    subnet = hou.node("/stage").createNode("subnet", name)
    python = python_script_node(subnet, function)
    python.setInput(0, subnet.indirectInputs()[0])
    subnet.node("output0").setInput(0, python)
    subnet.layoutChildren()
    return subnet


def build_hda(install, subnet, file_name, type_name, description, comment, icon, create_ptg,
              sections=None, link_parameters=None):
    """Turn subnet into an HDA and save it to install/file_name.

    Args:
        install: Directory to save the HDA library in.
        subnet: The /stage subnet holding the HDA's contents.
        file_name: Library file name, e.g. "lop_cycles_renderproducts.hda".
        type_name: Node type name, e.g. "cycles::cyclesrenderproducts::1.0".
        description: Node type label shown in the Tab menu.
        comment: Node type comment.
        icon: Icon file in $CYCLES_ROOT/icons.
        create_ptg: Called with the HDA node, returns its hou.ParmTemplateGroup.
        sections: Extra definition sections, as {name: contents}.
        link_parameters: Called with the HDA node to edit its contents (e.g. link
            internal parms to the HDA's parms) before they are saved.
    """
    os.makedirs(install, exist_ok=True)
    hda_path = os.path.join(install, file_name)
    print(f"-- Installing: {hda_path}")

    hda = subnet.createDigitalAsset(
        name=type_name,
        hda_file_name=_staging_hda_path(hda_path),
        description=description,
        min_num_inputs=0,
        max_num_inputs=1,
        comment=comment,
        create_backup=False,
    )

    definition = hda.type().definition()
    definition.setIcon(f"$CYCLES_ROOT/icons/{icon}")
    definition.setParmTemplateGroup(create_ptg(hda))
    definition.addSection("Tools.shelf", TOOLS_SHELF)
    for name, contents in (sections or {}).items():
        definition.addSection(name, contents)

    if link_parameters:
        # The definition captured the contents when the asset was created, so
        # unlock them, edit them, then write the edited contents back.
        hda.allowEditingOfContents()
        link_parameters(hda)

    definition.updateFromNode(hda)
    definition.save(hda_path, create_backup=False)


def link_parm(node, parm_name, expression):
    """Drive an internal node's parm with an HScript expression, enabling its Edit Properties control."""
    parm = node.parm(parm_name)
    if parm is None:
        print(f"-- Warning: {node.path()} has no parameter '{parm_name}', skipping")
        return

    parm.setExpression(expression, language=hou.exprLanguage.Hscript)

    control = node.parm(f"{parm_name}_control")
    if control is not None:
        control.set("set")


def _staging_hda_path(hda_path):
    """Return a temporary path to build an HDA at before saving it to hda_path.

    Every edit to an HDA definition (icon, parm templates, sections, contents)
    rewrites its library file and leaves a numbered copy in a backup/ folder
    next to it. Building in a temporary folder keeps those copies out of the
    install directory; the folder is removed when the script exits.
    """
    staging = tempfile.mkdtemp(prefix="hcycles_hda_")
    atexit.register(shutil.rmtree, staging, ignore_errors=True)
    return os.path.join(staging, os.path.basename(hda_path))
