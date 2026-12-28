# SPDX-FileCopyrightText: 2026 Cycles for Houdini authors
# SPDX-FileCopyrightText: 2026 Devanshu Tak
#
# SPDX-License-Identifier: Apache-2.0
#
# Interface from Cycles for Houdini (convert/__init__.py).

"""Use cycles_convert.api for multi-renderer conversion to MaterialX and Cycles.

The legacy convert() function converts Principled Shader, MaterialX Standard Surface and OpenPBR Surface materials to editable
Cycles materials.

Every material becomes a new USD Cycles Material Builder <name>_cycles next to it. The original does
not change and nothing is assigned. Notes on what is different are in the comment of the new node.
Used by the "Convert to Cycles Material" entry of the node menu (OPmenu.xml) and from Python:

    import cycles_convert
    for result in cycles_convert.convert([hou.node("/mat/principledshader1")]):
        print(result.material.path(), result.message)
"""

from collections import namedtuple



Conversion = namedtuple("Conversion", "source material message not_carried approximated kept")


def convert(nodes):
    """Converts shaders, material builders, or all materials of Material Libraries, in one undo step."""
    from . import host  # Not at the top: the node menu imports this module for every node.

    import hou
    results, done = [], set()
    with hou.undos.group("Convert to Cycles Material"):
        for node in nodes:
            sources = host.sources(node)
            for surface, displacement, unused, anchor in sources:
                # Materials can share a surface and have different displacements.
                key = (surface.path(), displacement.path() if displacement else None)
                if key in done:
                    continue
                done.add(key)
                plan = host.make_plan(surface, displacement, unused)
                surfaces = {s.path() for s, *_, a in sources if a == anchor}
                name = anchor.name() if len(surfaces) == 1 else \
                    "%s_%s" % (anchor.name(), surface.name())
                material = host.build(plan, anchor, name + "_cycles")
                results.append(Conversion(surface.path(), material, plan.message(),
                                          plan.not_carried, plan.approximated, plan.kept))
    return results


def menu_nodes(node):
    """The nodes of the menu entry: the selection if the clicked node is in it."""
    from . import host
    import hou
    selected = hou.selectedNodes()
    return [n for n in (selected if node in selected else [node]) if n and host.sources(n)]


def convert_from_menu(node):
    import hou
    results = convert(menu_nodes(node))
    notes = [result for result in results if result.message]
    for result in notes:
        print("%s\n%s\n" % (result.material.path(), result.message))
    hou.clearAllSelected()
    for result in results:
        result.material.setSelected(True)
    message = "Converted %d material%s" % (len(results), "" if len(results) == 1 else "s")
    if notes:
        message += ", %d with notes in the node comment" % len(notes)
    hou.ui.setStatusMessage(
        message, hou.severityType.ImportantMessage if notes else hou.severityType.Message)
