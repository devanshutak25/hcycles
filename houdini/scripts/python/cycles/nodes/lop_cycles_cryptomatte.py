import os
import sys

import hou

# This file runs as a standalone script (`hython cycles/nodes/<name>.py <install_dir>`),
# so put scripts/python on the path to import the cycles package.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from cycles.nodes import add_tools_shelf, primpath_parm_template, folder_parm_template, staging_hda_path  # noqa: E402


def metadata_parm_template():
    return [
        hou.StringParmTemplate(
            name="artist",
            label="Artist",
            num_components=1,
            default_value=("",)
        ),
        hou.StringParmTemplate(
            name="comment",
            label="Comment",
            num_components=1,
            default_value=("",)
        ),
        hou.StringParmTemplate(
            name="hostname",
            label="Hostname",
            num_components=1,
            default_value=("",)
        ),
        hou.StringParmTemplate(
            name="compression",
            label="EXR Compression",
            num_components=1,
            default_value=("zip",),
            menu_items=("none", "dwab", "dwaa", "piz", "rle", "zips", "zip", "pix", "b44", "b44a"),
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
                "B44A (4x4 block extra compression, lossy)"
            ), 
            menu_type=hou.menuType.Normal,
        ),
        hou.FloatParmTemplate(
            name="dwa_cmpression",
            label="DWA Compression Level",
            num_components=1,
            default_value=(85.0,), 
            min=1.0,
            max=200.0,
            conditionals={
                hou.parmCondType.HideWhen: "{ compression != dwaa compression != dwab }"
            },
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
                hou.StringParmTemplate(
                    name="metadata_key#",
                    label="Key",
                    num_components=1,
                    default_value=("",),
                ),
                hou.StringParmTemplate(
                    name="metadata_string#",
                    label="Value",
                    num_components=1,
                    default_value=("",),
                    conditionals={
                        hou.parmCondType.HideWhen: "{ metadata_type# != string }"
                    },
                ),
                hou.IntParmTemplate(
                    name="metadata_int#",
                    label="Value",
                    num_components=1,
                    default_value=(0,),
                    conditionals={
                        hou.parmCondType.HideWhen: "{ metadata_type# != int }"
                    },
                ),
                hou.FloatParmTemplate(
                    name="metadata_float#",
                    label="Value",
                    num_components=1,
                    default_value=(0.0,),
                    conditionals={
                        hou.parmCondType.HideWhen: "{ metadata_type# != float }"
                    },
                ),
                hou.FloatParmTemplate(
                    name="metadata_color#",
                    label="Value",
                    num_components=3,
                    default_value=(1.0, 1.0, 1.0),
                    naming_scheme=hou.parmNamingScheme.RGBA,
                    conditionals={
                        hou.parmCondType.HideWhen: "{ metadata_type# != color }"
                    },
                )
            )
        )
    ]


def cryptomattes_parm_template():
    cryptomatte_folders = []

    for crypto in ["CryptoObjects", "CryptoMaterials", "CryptoAssets"]:
        crypto_lower = crypto.lower()
        crypto_label = crypto.replace("Crypto", "")
        
        # Toggle to enable/disable the section
        enable_parm = hou.ToggleParmTemplate(
            name=f"{crypto_lower}_enable",
            label=f"Enable {crypto}",
            default_value=False,
            is_label_hidden=True,
            join_with_next=True
        )
        
        # Folder containing the string and int parms, controlled by the toggle
        crypto_sub_folder = folder_parm_template(
            f"{crypto_lower}_subfolder",
            crypto_label,
            hou.folderType.Collapsible,
            [
                hou.StringParmTemplate(
                    name=f"{crypto_lower}_name",
                    label="Crypto Name",
                    num_components=1,
                    default_value=(crypto,),
                    conditionals={
                        hou.parmCondType.DisableWhen: f"{{ {crypto_lower}_enable == 0 }}"
                    },
                ),
                hou.IntParmTemplate(
                    name=f"{crypto_lower}_levels",
                    label="Levels",
                    num_components=1,
                    default_value=(6,),
                    min=2,
                    max=16,
                    conditionals={
                        hou.parmCondType.DisableWhen: f"{{ {crypto_lower}_enable == 0 }}"
                    },
                ),
            ],
            {
                "group_default": "0",
                "group_type": "collapsible",
                "sidefx::header_toggle": f"{crypto_lower}_enable",
                "sidefx::header_parm": f"{crypto_lower}_name",
            },
        )
    
        cryptomatte_folders.extend([enable_parm, crypto_sub_folder])
        
    return cryptomatte_folders

def create_ptg(hda):
    ptg = hou.ParmTemplateGroup()
    
    renderproductmode = hou.IntParmTemplate(
        name="renderproductmode",
        label="Mode",
        num_components=1,
        default_value=(0,),
        menu_items=("0", "1", "2"),
        menu_labels=(
            "Add to Existing Render Product", 
            "Create Render Product",
            "Create Render Product for Each ID"
        ),
        menu_type=hou.menuType.Normal,
    )
    
    # Add to existing 
    
    renderproducts = hou.StringParmTemplate(
        name="renderproducts",
        label="Product Primitives",
        num_components=1,
        default_value=(f"%renderproducts(/Render/rendersettings)",),
        item_generator_script="import loputils\nreturn loputils.createPrimPatternMenu(kwargs['node'], 0)",
        item_generator_script_language=hou.scriptLanguage.Python,
        menu_type=hou.menuType.StringReplace,
        conditionals={
            hou.parmCondType.HideWhen: "{ renderproductmode != 0 }"
        },
        tags={
            "script_action_help":"Select primitives in the Scene Viewer or Scene Graph Tree pane. Ctrl-click to select using the primitive picker dialog.",
            "sidefx::usdpathtype":"primlist",
            "script_action":"import loputils; loputils.selectPrimsInParm(kwargs, True)",
            "script_action_icon": "BUTTONS_reselect"
        }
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
        conditionals={
            hou.parmCondType.HideWhen: "{ renderproductmode != 1 }"
        },
        tags={
            "script_action_help":"Select a primitive using the primitive picker dialog.",
            "editor": "0",
            "sidefx::usdpathtype":"prim",
            "script_action":"import loputils;kwargs['ctrl'] = True;loputils.selectPrimsInParm(kwargs, False)",
            "script_action_icon": "BUTTONS_reselect"
        }
    )
    
    rendersettings = hou.StringParmTemplate(
        name="rendersettings",
        label="Render Settings",
        num_components=1,
        default_value=("/Render/rendersettings",),
        item_generator_script="opmenu -l -a add_rendervars_to_product primpattern",
        item_generator_script_language=hou.scriptLanguage.Hscript,
        menu_type=hou.menuType.StringReplace,
        conditionals={
            hou.parmCondType.HideWhen: "{ renderproductmode == 0 }"
        },
        tags={
            "script_action_help":"Select primitives in the Scene Viewer or Scene Graph Tree pane. Ctrl-click to select using the primitive picker dialog.",
            "sidefx::usdpathtype":"primlist",
            "script_action":"import loputils;loputils.selectPrimsInParm(kwargs, True)",
            "script_action_icon": "BUTTONS_reselect"
        }
    )
    
    cryptopicture = hou.StringParmTemplate(
        name="cryptopicture",
        label="Output Picture",
        num_components=1,
        default_value=("$HIP/render/$HIPNAME.$OS.$F4.exr",),
        conditionals={
            hou.parmCondType.HideWhen: "{ renderproductmode != 1 }"
        },
        string_type=hou.stringParmType.FileReference,
        file_type=hou.fileType.Image 
    )
    
    metadata_folder = folder_parm_template(
        "metadata_folder",
        "Meta Data",
        hou.folderType.Collapsible,
        metadata_parm_template(),
        {
            "group_default": "0",
            "group_type": "collapsible",
        },
        hide_when="{ renderproductmode != 1 }",
    )
    
    ptg.append(folder_parm_template(
        "renderproduct_folder",
        "Render Product",
        hou.folderType.Collapsible,
        [
            renderproductmode,
            renderproducts,
            renderproductpath,
            rendersettings,
            cryptopicture,
            metadata_folder
            
        ],
        {
            "group_default": "1",
            "group_type": "collapsible",
        },
    ))
    
    ptg.append(folder_parm_template(
        "cryptomatte_folder",
        "Cryptomatte IDs", 
        hou.folderType.Collapsible,
        cryptomattes_parm_template(),
        {
            "group_default": "1",
            "group_type": "collapsible",
        },
    ))
    
    return ptg

def create_hda(install):
    os.makedirs(install, exist_ok=True)

    hda_path = os.path.join(install, "lop_cycles_cryptomatte.hda")

    print(f"-- Installing: {hda_path}")

    stage = hou.node("/stage")
    subnet = stage.createNode("subnet", "cyclescryptomatte")
    subnet_input = subnet.indirectInputs()[0]
    subnet_output = subnet.node("output0")
    
    python = subnet.createNode("pythonscript", "pythonscript")
    python.parm("python").set(
        "from cycles.core.cryptomatte import cryptomattes_from_node\n"
        "node = hou.pwd()\n"
        "cryptomattes_from_node(node.parent(), node.editableStage())\n"
    )
    
    python.setInput(0, subnet_input)
    
    subnet_output.setInput(0, python)
    subnet.layoutChildren()
    
    hda = subnet.createDigitalAsset(
        name="cycles::cyclescryptomatte::1.0",
        hda_file_name=staging_hda_path(hda_path),
        description="Cycles Cryptomatte",
        min_num_inputs=0,
        max_num_inputs=1,
        comment="Configure Cycles Cryptomattes for the USD render delegate in Solaris.",
        create_backup=False,
    )

    definition = hda.type().definition()
    definition.setIcon("$CYCLES_ROOT/icons/cycles_cryptomatte.png")
    definition.setParmTemplateGroup(create_ptg(hda))
    add_tools_shelf(definition)
    definition.updateFromNode(hda)
    definition.save(hda_path, create_backup=False)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: lop_cycles_cryptomatte.py <install_dir>")
    create_hda(sys.argv[1])


if __name__ == "__main__":
    main()