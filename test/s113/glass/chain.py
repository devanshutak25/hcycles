# SPDX-License-Identifier: Apache-2.0
"""Compile actual MNEE path classification and direct-light culling in a tiny host harness."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("cycles", type=Path, nargs="?", default=here.parents[2] / "cycles")
kernel = parser.parse_args().cycles / "src/kernel"
if not (kernel / "types.h").is_file():
    parser.error("Initialize the cycles submodule or pass the Cycles source root.")


def section(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i) + len(end)]


types = (kernel / "types.h").read_text(encoding="utf8")
path = (kernel / "integrator/path_state.h").read_text(encoding="utf8")
surface = (kernel / "integrator/shade_surface.h").read_text(encoding="utf8")
state = section(path, "ccl_device_inline uint8_t path_state_mnee_next(", "\n}")
nee = section(surface, "if (mnee_vertex_count == 0 && is_transmission", "\n    }")
flags = [section(types, "enum " + name + " {", "\n};") for name in ("ClosureLabel", "PathRayMNEE")]
flags += [line.strip().rstrip(",") + ";" for line in types.splitlines()
          if line.strip().startswith(("SD_OBJECT_CAUSTICS_CASTER =", "SD_OBJECT_CAUSTICS_RECEIVER ="))]
flags[2:] = ["constexpr uint " + line for line in flags[2:]]
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    (work / "state.h").write_text("\n".join([*flags, state]), encoding="utf8")
    (work / "nee.h").write_text(nee, encoding="utf8")
    shutil.copyfile(here / "chain.cpp", work / "chain.cpp")
    if os.name == "nt":
        setup = ""
        if not shutil.which("cl"):
            root = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio"
            os.environ["PATH"] = str(root / "Installer") + os.pathsep + os.environ["PATH"]
            install = subprocess.check_output(
                [root / "Installer/vswhere.exe", "-latest", "-products", "*",
                 "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                 "-property", "installationPath"], text=True).strip()
            setup = f'@call "{install}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\n'
        (work / "build.cmd").write_text(setup + "@cl /nologo /std:c++17 chain.cpp\n")
        command = ["cmd", "/d", "/c", r".\build.cmd"]
    else:
        command = ["c++", "-std=c++17", "chain.cpp", "-o", "chain"]
    subprocess.run(command, check=True, cwd=work, timeout=45)
    subprocess.run([work / ("chain.exe" if os.name == "nt" else "chain")],
                   check=True, cwd=work, timeout=10)
