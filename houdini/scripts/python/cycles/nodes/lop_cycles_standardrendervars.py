import os
import sys

import hou

# This file runs as a standalone script (`hython cycles/nodes/<name>.py <install_dir>`),
# so put scripts/python on the path to import the cycles package.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from cycles.core.rendervars import DATA_PASSES, LIGHT_PASSES  # noqa: E402
from cycles.nodes import add_tools_shelf, folder_parm_template, primpath_parm_template, staging_hda_path  # noqa: E402

def pass_toggles(passes):
    # Auto enable combined and depth
    return [
        hou.ToggleParmTemplate(name, label, default_value=name in ("combined", "depth"))
        for name, (label, _) in passes.items()
    ]


def cycles_rendervars_parm_template():
    return folder_parm_template(
        "passes_folder",
        "Passes",
        hou.folderType.Collapsible,
        [
            folder_parm_template(
                "passes_data_folder",
                "Data",
                hou.folderType.Collapsible,
                pass_toggles(DATA_PASSES) + [
                    hou.FloatParmTemplate(
                        name="cycles_alpha_threshold",
                        label="Alpha Threshold",
                        num_components=1,
                        default_value=(0.5,), 
                        min=0.0,
                        max=1.0,
                        min_is_strict=True,
                        max_is_strict=True
                    )
                ],
                tags={
                    "group_default": "1",
                    "group_type": "collapsible",
                }
            ),
            folder_parm_template(
                "passes_light_folder",
                "Light",
                hou.folderType.Collapsible,
                pass_toggles(LIGHT_PASSES),
                tags={
                    "group_default": "1",
                    "group_type": "collapsible",
                }
            ),
        ],
        tags={
            "group_default": "1",
            "group_type": "collapsible",
        }
    )
    

def create_ptg(hda):
    ptg = hou.ParmTemplateGroup()
    
    ptg.append(primpath_parm_template(
        "parentprimpath",
        "Parent Primitive Path",
        "/Render/Products/Vars"
    ))
    
    ptg.append(cycles_rendervars_parm_template())

    return ptg

def create_hda(install):
    os.makedirs(install, exist_ok=True)

    hda_path = os.path.join(install, "lop_cycles_standardrendervars.hda")

    print(f"-- Installing: {hda_path}")

    stage = hou.node("/stage")
    subnet = stage.createNode("subnet", "cyclesstandardrendervars")
    subnet_input = subnet.indirectInputs()[0]
    subnet_output = subnet.node("output0")
    
    python = subnet.createNode("pythonscript", "pythonscript")
    python.parm("python").set(
        "from cycles.core.rendervars import rendervars_from_node\n"
        "node = hou.pwd()\n"
        "rendervars_from_node(node.parent(), node.editableStage())\n"
    )
    
    python.setInput(0, subnet_input)
    
    subnet_output.setInput(0, python)
    subnet.layoutChildren()
    
    hda = subnet.createDigitalAsset(
        name="cycles::cyclesstandardrendervars::1.0",
        hda_file_name=staging_hda_path(hda_path),
        description="Cycles Standard Render Vars",
        min_num_inputs=0,
        max_num_inputs=1,
        comment="Configure Cycles render vars (AOVs) for the USD render delegate in Solaris.",
        create_backup=False,
    )

    definition = hda.type().definition()
    definition.setIcon("$CYCLES_ROOT/icons/cycles_rendervars.png")
    definition.setParmTemplateGroup(create_ptg(hda))
    add_tools_shelf(definition)
    definition.updateFromNode(hda)
    definition.save(hda_path, create_backup=False)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: lop_cycles_standardrendervars.py <install_dir>")
    create_hda(sys.argv[1])


if __name__ == "__main__":
    main()