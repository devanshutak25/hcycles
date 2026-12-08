#!/usr/bin/env hython
"""
Generate the Cycles Cryptomatte Properties COP.

Usage:
    hython cyclescryptomatte2hda.py --hda-install-dir <output_dir>

A Live Render (File COP with Source Live Render) gives the Cryptomatte layers of a Cycles render,
but their Cryptomatte metadata (cryptomatte/<key>/name, hash, conversion, manifest) is only
inside the "OpenEXR:husk:render_stats" layer property, a JSON string of the delegate's render
stats. The Cryptomatte COP's picker reads the manifest from top-level layer properties. This node
copies the cryptomatte/* entries of the render stats into layer properties: wire it between a
Cryptomatte layer (CryptoObject00, ...) and the first input of the Cryptomatte COP.
"""

import argparse
import json
import os
import re
import sys

import hou

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import node_help  # noqa: E402

NODE_TYPE = "cyclescryptomatteproperties"
LABEL = "Cycles Cryptomatte Properties"
STATS = "OpenEXR:husk:render_stats"


def log(message):
    print("[cyclescryptomatte2hda] " + message)


TOOL_XML = """<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument>
  <tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">
    <toolMenuContext name="viewer">
      <contextNetType>COP</contextNetType>
    </toolMenuContext>
    <toolMenuContext name="network">
      <contextOpType>$HDA_TABLE_AND_NAME</contextOpType>
    </toolMenuContext>
    <toolSubmenu>Cycles</toolSubmenu>
    <script scriptType="python"><![CDATA[import coptoolutils

coptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script>
  </tool>
</shelfDocument>
"""

# Python Snippet COP kernel (a function body: kwargs in, a dictionary of outputs returned).
KERNEL = """#bind layer src float4
#bind layer &!dst float4

import json

layer = kwargs["src"].freeze()
stats = layer.properties().get("%s")
if isinstance(stats, str):
    stats = json.loads(stats)
if isinstance(stats, dict):
    layer.updateProperties({k: v for k, v in stats.items() if k.startswith("cryptomatte/")})
return {"dst": layer}
""" % STATS

# The HDA's ports: one RGBA layer in and out (the DialogScript form of SideFX's COP HDAs).
SIGNATURE = "    input\tsrc\tsrc\n    output\tdst\tdst\n    signature\tdefault\tRGBA\t{ RGBA }\t{ RGBA }\n"


def set_menu(node, name, label):
    """Set a menu parameter by its label (the tokens of the type menus are not documented)."""
    parm = node.parm(name)
    labels = [l.lower() for l in parm.menuLabels()]
    if label.lower() not in labels:
        raise RuntimeError("%s: no %r in %s" % (parm.path(), label, parm.menuLabels()))
    parm.set(parm.menuItems()[labels.index(label.lower())])


def build(copnet):
    """The subnet: Input -> Python Snippet -> Output."""
    subnet = copnet.createNode("subnet", NODE_TYPE)
    for prefix in ("input", "output"):
        if subnet.parm(prefix + "s") is not None:
            subnet.parm(prefix + "s").set(1)
            set_menu(subnet, prefix + "type1", "RGBA")
    snippet = subnet.createNode("pythonsnippet", "copy_cryptomatte")
    snippet.parm("pythoncode").set(KERNEL)
    snippet.parm("inputs").set(1)
    snippet.parm("input1_name").set("src")
    set_menu(snippet, "input1_type", "RGBA")
    snippet.parm("outputs").set(1)
    snippet.parm("output1_name").set("dst")
    set_menu(snippet, "output1_type", "RGBA")
    if snippet.parm("bindings") is not None:
        snippet.parm("bindings").set(0)

    def child(type_name):
        found = [c for c in subnet.children() if c.type().name() == type_name]
        return found[0] if found else subnet.createNode(type_name)

    snippet.setInput(0, child("input"), 0)
    child("output").setInput(0, snippet, 0)
    subnet.layoutChildren()
    return subnet


def set_signature(definition):
    """Write the ports into the DialogScript, whatever createDigitalAsset made of the subnet's."""
    section = definition.sections()["DialogScript"]
    text = re.sub(r"^[ \t]*(input|output|signature)\t.*\n", "", section.contents(), flags=re.M)
    text, count = re.subn(r"^([ \t]*label\t.*\n)", lambda m: m.group(1) + "\n" + SIGNATURE, text,
                          count=1, flags=re.M)
    if not count:
        raise RuntimeError("No label line in the DialogScript:\n" + section.contents())
    section.setContents(text)


def check(copnet):
    """A layer with Cycles' render stats through the node into a Cryptomatte COP: the picker of its
    viewer state finds the manifest, and a layer without render stats passes unchanged."""
    import cop.stateutils

    names = {"/World/sphere": "5c1c5c2e"}
    stats = {"__delegate": "HdCyclesPlugin", "cryptomatte/3ae39a5/name": "CryptoObject",
             "cryptomatte/3ae39a5/hash": "MurmurHash3_32",
             "cryptomatte/3ae39a5/conversion": "uint32_to_float32",
             "cryptomatte/3ae39a5/manifest": json.dumps(names)}
    constant = copnet.createNode("constant")
    set_menu(constant, "signature", "RGBA")
    source = copnet.createNode("pythonsnippet", "render_stats")
    # The JSON is built inside the snippet: Houdini evaluates the code parameter and would strip
    # the backslashes of the manifest's escaped quotes.
    source.parm("pythoncode").set(
        "import json\n"
        "stats = %r\n"
        "stats['cryptomatte/3ae39a5/manifest'] = json.dumps(%r)\n"
        "layer = kwargs['src'].freeze()\n"
        "layer.updateProperties({%r: json.dumps(stats), 'currentframe': 1})\n"
        "return {'dst': layer}\n"
        % (dict(stats, **{"cryptomatte/3ae39a5/manifest": ""}), names, STATS))
    for prefix in ("input", "output"):
        source.parm(prefix + "s").set(1)
        source.parm(prefix + "1_name").set("src" if prefix == "input" else "dst")
        set_menu(source, prefix + "1_type", "RGBA")
    source.setInput(0, constant)
    node = copnet.createNode(NODE_TYPE)
    node.setInput(0, source)
    matte = copnet.createNode("cryptomatte")
    matte.setInput(0, node)

    props = node.layer().properties()
    if node.errors() or props.get("cryptomatte/3ae39a5/manifest") != json.dumps(names):
        raise RuntimeError("No manifest copied: errors %s, properties %s" % (node.errors(), props))
    if props.get(STATS) is None or props.get("currentframe") != 1:
        raise RuntimeError("Other properties not kept: %s" % props)
    picker = cop.stateutils.CopCryptomattePicker(matte.layer().properties())
    if picker.manifest != {int(h, 16): n for n, h in names.items()}:
        raise RuntimeError("Cryptomatte COP picker manifest %s" % picker.manifest)

    node.setInput(0, constant)
    if node.errors() or any(k.startswith("cryptomatte/") for k in node.layer().properties()):
        raise RuntimeError("Layer without render stats: errors %s, properties %s"
                           % (node.errors(), node.layer().properties()))


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hda-install-dir", required=True, help="Directory to write the HDA to")
    args = parser.parse_args()

    os.makedirs(args.hda_install_dir, exist_ok=True)
    hda_path = os.path.join(args.hda_install_dir, "cycles-cryptomatte.hda").replace("\\", "/")

    # Start from scratch, also when an earlier install of the node is loaded.
    cop_type = hou.copNodeTypeCategory().nodeTypes().get(NODE_TYPE)
    if cop_type:
        for definition in cop_type.allInstalledDefinitions():
            hou.hda.uninstallFile(definition.libraryFilePath(), change_oplibraries_file=False)
    if os.path.exists(hda_path):
        os.remove(hda_path)

    copnet = hou.node("/obj").createNode("copnet")
    hda_node = build(copnet).createDigitalAsset(
        name=NODE_TYPE, hda_file_name=hda_path, description=LABEL,
        min_num_inputs=1, max_num_inputs=1, ignore_external_references=True)
    definition = hda_node.type().definition()
    definition.setIcon("$CYCLES_ICON")
    definition.addSection("Tools.shelf", TOOL_XML)
    definition.setExtraFileOption("UnlockOnCreate", False)
    node_help.add_help(definition, lambda: node_help.hda_wiki(
        definition, LABEL, "cop", "Makes the Cryptomatte COP's picker work on a Cycles Live Render.",
        ["A Live Render (File COP, Source Live Render) gives the Cryptomatte layers of a Cycles "
         "render (`CryptoObject00`, ...), but their Cryptomatte metadata is only inside the "
         "`%s` layer property. This node copies its `cryptomatte/*` entries (name, hash, "
         "conversion and the manifest of names) into layer properties, where the Cryptomatte COP "
         "looks for them." % STATS, "",
         "Wire it between the first Cryptomatte layer (`CryptoObject00`, `CryptoMaterial00` or "
         "`CryptoAsset00`) and the first input of the Cryptomatte COP, then press Enter over the "
         "viewer to pick. EXR files written by husk already have these properties.", "",
         "See %s." % node_help.manual_link("Cryptomatte", "aovs.md#cryptomatte")]), log)
    set_signature(definition)
    definition.save(hda_path)

    hou.hda.installFile(hda_path, change_oplibraries_file=False)
    check(copnet)
    copnet.destroy()
    log("Wrote %s" % hda_path)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        import traceback
        traceback.print_exc()
        log("Error: %s" % e)
        sys.exit(1)
