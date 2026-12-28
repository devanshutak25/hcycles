# SPDX-License-Identifier: Apache-2.0
"""Keep source VOP positions and colors while allowing new helper nodes to layout."""
def finish(graph, builder, nodes):
    import hou
    from .animation import apply

    builder.layoutChildren()
    if any(node.meta.get("animation") for node in graph.nodes.values()):
        apply(graph, nodes)
    placed = set()
    for key, node in nodes.items():
        if node in placed:
            continue
        meta = graph.nodes[key].meta
        if "position" in meta:
            node.setPosition(hou.Vector2(meta["position"]))
        if "color" in meta:
            node.setColor(hou.Color(tuple(meta["color"])))
        placed.add(node)
    if any("position" in graph.nodes[k].meta for k in nodes):
        additions = [n for n in builder.children() if n not in placed]
        if additions:
            builder.layoutChildren(items=additions)
