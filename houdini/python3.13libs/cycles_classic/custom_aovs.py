# SPDX-License-Identifier: Apache-2.0
"""Parse custom Classic render variables without importing USD or Houdini."""
import re


def add_passes(spec, add_var):
    """Request existing AOV Output channels, using Solaris raw source semantics."""
    types = {"float": "float", "color": "color3f", "rgba": "color4f", "vector": "float3"}
    channels = {}
    for item in spec.split(","):
        if not item.strip():
            continue
        name, sep, kind = item.strip().partition(":")
        name = name.strip()
        kind = kind.strip().lower() if sep else "color"
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or kind not in types:
            raise ValueError(f"Invalid shader AOV {item!r}. Use name:color, name:float, name:rgba or name:vector.")
        if name in channels and channels[name] != types[kind]:
            raise ValueError(f"Conflicting types for shader AOV {name}")
        channels[name] = types[kind]
    for name, dtype in channels.items():
        add_var(name, name, dtype, "raw")
