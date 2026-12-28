# SPDX-License-Identifier: Apache-2.0

"""Locate a locally supplied Adobe renderer without launching it."""

import os
from pathlib import Path
import shutil


def _install_paths():
    for key in ("ProgramW6432", "ProgramFiles"):
        root = os.environ.get(key)
        if root:
            for product in ("Adobe Substance 3D Designer", "Adobe Substance 3D Automation Toolkit"):
                yield Path(root) / "Adobe" / product / "sbsrender.exe"


def discover(executable=None) -> str:
    """Resolve an explicit file or command, SBSRENDER_PATH, PATH, then Windows installs."""
    configured = executable or os.environ.get("SBSRENDER_PATH")
    command = os.path.expanduser(os.fspath(configured)) if configured else (
        "sbsrender.exe" if os.name == "nt" else "sbsrender"
    )
    found = shutil.which(command)
    if found:
        return os.path.abspath(found)
    if configured:
        source = "executable" if executable else "SBSRENDER_PATH"
        raise FileNotFoundError(f"Cannot find executable sbsrender via {source}={command!r}")
    for candidate in _install_paths():
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate.absolute())
    raise FileNotFoundError(
        "sbsrender was not found. Set SBSRENDER_PATH to the executable from "
        "Adobe Substance 3D Designer or Substance 3D Automation Toolkit."
    )
