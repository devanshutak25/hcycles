# SPDX-License-Identifier: Apache-2.0
"""Per-frame entry point for the Cycles Classic output driver."""


def frame_inputs(node, frame):
    """Houdini schedules frames and dependencies. Evaluate animated settings here."""
    from .camera import is_camera

    if frame is None:
        import hou
        frame = hou.frame()

    def value(name):
        return node.parm(name).evalAtFrame(frame)

    def resolve(name):
        path = value(name)
        target = node.node(path) if path else None
        if target is None:
            raise ValueError(f"{node.path()}: invalid {name} path {path!r}")
        return target

    root, camera = resolve("root"), resolve("camera")
    if not is_camera(camera):
        raise ValueError(f"{node.path()}: expected an OBJ camera at {camera.path()!r}")
    output = value("output")
    if not output.strip():
        raise ValueError(f"{node.path()}: specify an output image")
    options = {key: value(key) for key in ("device", "samples", "width", "height", "threads")}
    # Older embedded definitions have no backend selector.
    if node.parm("backend") is not None and value("backend") == "hydra":
        if node.parm("world") is not None and value("world").strip():
            options["world"] = resolve("world").path()
        for key in ("motion_blur", "shutter", "motion_steps", "custom_aovs"):
            if node.parm(key) is not None:
                options[key] = value(key)
        options.update({key: value(key) for key in ("passes", "adaptive", "denoise")})
        # Embedded Classic drivers can predate these optional outputs.
        if node.parm("aov_cryptomatte_object") is not None:
            from cycles_rendervars import CRYPTOMATTE
            for toggle, _, levels in CRYPTOMATTE:
                if node.parm(toggle) is not None and value(toggle):
                    options[toggle] = True
                    if node.parm(levels) is not None:
                        options[levels] = value(levels)
        for key in ("lightgroups_auto", "lightgroups_denoise"):
            if node.parm(key) is not None:
                options[key] = value(key)
        return root, camera, output, "hydra", options
    executable = value("executable")
    if executable.strip():
        options["executable"] = executable
    return root, camera, output, "standalone", options


def render_frame(node, frame=None):
    if frame is None:
        import hou
        frame = hou.frame()
    root, camera, output, backend, options = frame_inputs(node, frame)
    if backend == "hydra":
        from .hydra_output import render
    else:
        from cycles_classic import render
    return render(root, camera, output, frame=frame, **options)
