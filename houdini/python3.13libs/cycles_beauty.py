# SPDX-License-Identifier: Apache-2.0
"""EXR precision for the generated Cycles beauty RenderVar."""

from pxr import Sdf


def ensure_float_beauty(prim):
    """Match the driver's storage to our RGBA beauty without changing user formats."""
    if not prim or prim.GetTypeName() != "RenderVar":
        return
    for key, expected in (("sourceType", "raw"), ("sourceName", "color"),
                          ("dataType", "color4f"), ("driver:parameters:aov:husk:format", "color4f")):
        attr = prim.GetAttribute(key)
        if not attr or attr.GetNumTimeSamples() or attr.Get() != expected:
            return
    # A physical sun disc can exceed half's finite range even at default exposure.
    # Leave existing properties alone, including blocked or animated opinions.
    key = "driver:parameters:aov:format"
    if not prim.HasProperty(key):
        prim.CreateAttribute(key, Sdf.ValueTypeNames.Token).Set("color4f")
