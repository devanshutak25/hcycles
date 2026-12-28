# SPDX-License-Identifier: Apache-2.0
"""Compose a conversion over its source and publish only the new root layer."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory


def create(original, source):
    """Return an editable in-memory overlay for the stage opened at source."""
    from pxr import Usd
    stage = Usd.Stage.CreateInMemory()
    # Root metadata such as defaultPrim does not inherit from sublayers.
    # Keep the source's own sublayers and offsets in their original layer.
    for key, value in original.GetPseudoRoot().GetAllAuthoredMetadata().items():
        if key not in ("subLayers", "subLayerOffsets"):
            if not stage.SetMetadata(key, value):
                raise ValueError(f"Could not preserve stage metadata {key}")
    stage.GetRootLayer().subLayerPaths = [source.resolve().as_posix()]
    return stage


def publish(stage, output):
    """Publish a complete USD layer under a new name, never replacing a file."""
    # Keep the suffix for USD format selection and stay on the same filesystem.
    with TemporaryDirectory(dir=output.parent) as folder:
        temp = Path(folder) / output.name
        if not stage.GetRootLayer().Export(str(temp)):
            raise OSError(f"Cannot export {output}")
        # Windows rename refuses an occupied name. POSIX rename replaces it,
        # so link the completed file before dropping its temporary name.
        if os.name == "nt":
            temp.rename(output)
        else:
            os.link(temp, output)
