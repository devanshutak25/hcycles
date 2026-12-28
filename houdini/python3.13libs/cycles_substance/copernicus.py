# SPDX-License-Identifier: Apache-2.0
"""Import rendered Substance maps into an existing Houdini 22 Copernicus network."""

import os
import re

from .usage import resolve

_GROUP = "cycles_substance_group"
_USAGE = "cycles_substance_usage"


def _prepare(maps):
    result = {}
    for usage, path in maps.items():
        if not isinstance(usage, str) or not usage.strip():
            raise ValueError("Expected a nonempty Substance usage")
        filename = os.fspath(path)
        if not isinstance(filename, str) or not filename.strip():
            raise ValueError(f"Expected a filename for {usage}")
        if not os.path.isfile(filename):
            raise FileNotFoundError(filename)
        match = resolve(usage)
        result[usage] = (os.path.abspath(filename).replace("\\", "/"),
                         "ocio" if match and match.kind == "color" else "raw")
    return result


def refresh(parent, maps, name="Substance"):
    """Upsert File COPs by group and exact usage. Return usage -> hou.Node.

    Reuse renamed nodes and their existing outputs. Leave omitted usages alone.
    Pass a distinct group name for each material in the same network.
    """
    if parent.childTypeCategory().name() != "Cop":
        raise ValueError("Expected a Copernicus network, e.g. /img/copnet1")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Expected a nonempty group name")
    files = _prepare(maps)
    nodes = {}
    for node in parent.children():
        if node.type().name() != "file" or node.userData(_GROUP) != name:
            continue
        usage = node.userData(_USAGE)
        if usage in files:
            if usage in nodes:
                raise ValueError(f"Duplicate File COPs for {name} / {usage}")
            nodes[usage] = node

    for usage, (filename, space) in files.items():
        node = nodes.get(usage)
        new = node is None
        if new:
            label = re.sub("[^a-zA-Z0-9_]+", "_", f"sub_{name}_{usage}")
            node = parent.createNode("file", label)
        try:
            node.setParms({"source": "file", "filename": filename, "colorspace": space})
            node.parm("reload").pressButton()
            if not node.outputNames():
                node.parm("addaovs").pressButton()
                if not node.outputNames():
                    raise ValueError(f"No image outputs found for {filename}")
            if new:
                node.setUserData(_GROUP, name)
                node.setUserData(_USAGE, usage)
                node.moveToGoodPosition()
                nodes[usage] = node
        except Exception:
            if new:
                node.destroy()
            raise
    return nodes


create = refresh
