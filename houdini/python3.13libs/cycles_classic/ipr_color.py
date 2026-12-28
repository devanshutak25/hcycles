# SPDX-License-Identifier: Apache-2.0
"""Scene-linear display conversion for the live IPR. No Qt or HOM imports."""


def load_config(hou):
    """The Houdini config can differ from OCIO's process-wide environment."""
    import PyOpenColorIO as ocio

    path = hou.Color.ocio_configPath()
    config = ocio.Config.CreateFromFile(path) if path else ocio.GetCurrentConfig()
    if config.getColorSpace("scene_linear") is None:
        raise ValueError("The OCIO configuration has no scene_linear role.")
    return config


def processor(config, display, view):
    import PyOpenColorIO as ocio

    transform = ocio.DisplayViewTransform()
    transform.setSrc("scene_linear")
    transform.setDisplay(display)
    transform.setView(view)
    return config.getProcessor(transform).getDefaultCPUProcessor()


def display_pixels(linear, stops, cpu=None, *, raw=False):
    """Convert an H x W x 4 scene-linear array to a display-referred RGBA8 copy."""
    import numpy as np

    if linear.ndim != 3 or linear.shape[-1] != 4:
        raise ValueError("Expected an RGBA image")
    # The GL readback is vertically flipped by a negative stride. Copy once
    # into packed, writable floats for OCIO, retaining the source for regrading.
    pixels = np.array(linear, dtype=np.float32, order="C", copy=True)
    if not raw:
        rgb = pixels[..., :3]
        if stops:
            rgb *= 2.0 ** stops
        if cpu is None:
            np.maximum(rgb, 0., out=rgb)
            np.power(rgb, 1. / 2.2, out=rgb)
        else:
            cpu.applyRGBA(pixels.reshape(-1))
            pixels[..., 3] = linear[..., 3]
    np.nan_to_num(pixels, copy=False, nan=0., posinf=1., neginf=0.)
    np.clip(pixels, 0., 1., out=pixels)
    pixels *= 255.
    np.rint(pixels, out=pixels)
    return pixels.astype(np.uint8)
