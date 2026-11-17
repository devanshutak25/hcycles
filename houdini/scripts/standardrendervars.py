import hou
import os
import sys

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

def create_hda(install):
    os.makedirs(install, exist_ok=True)

    hda_path = os.path.join(install, "lop_cycles_standardrendervars.hda")

    print(f"-- Installing: {hda_path}")

    stage = hou.node("/stage")
    subnet = stage.createNode("subnet", "cyclesstandardrendervars")

    hda = subnet.createDigitalAsset(
        name="cycles::cyclesstandardrendervars::1.0",
        hda_file_name=hda_path,
        description="Cycles Standard Render Vars",
        min_num_inputs=0,
        max_num_inputs=1,
        comment="Configure Cycles render vars (AOVs) for the USD render delegate in Solaris.",
    )

    definition = hda.type().definition()
    definition.setIcon("$CYCLES_ROOT/icons/cycles_rendervars.png")
    add_tools_shelf(definition)
    definition.save(hda_path)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: standardrendervars.py <install_dir>")
    create_hda(sys.argv[1])


if __name__ == "__main__":
    main()