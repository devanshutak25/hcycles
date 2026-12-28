# SPDX-License-Identifier: Apache-2.0
"""Direct OBJ/SOP rendering with the standalone Cycles executable."""


def render(root, camera, output, frame=None, **options):
    """Snapshot on Houdini's main thread and restore the playhead before launching."""
    import hou
    from . import scene
    from .output import output_path

    def resolve(node):
        if isinstance(node, str):
            path = node
            node = hou.node(path)
            if node is None:
                raise ValueError(f"Missing Houdini node {path}")
        return node

    root, camera = resolve(root), resolve(camera)
    previous = hou.frame()
    frame = previous if frame is None else frame
    warnings = options.setdefault("warnings", [])
    try:
        if previous != frame:
            hou.setFrame(frame)
        path = hou.text.expandStringAtFrame(output_path(output, frame), frame)
        xml = scene.export(root, camera, frame, **options)
    finally:
        if frame != previous:
            hou.setFrame(previous)
    for message in dict.fromkeys(warnings):
        print(f"Cycles Classic: {message}")
    return scene.render_snapshot(xml, path, **options)
