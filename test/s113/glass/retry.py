# SPDX-License-Identifier: Apache-2.0
"""Compile actual MNEE retry and transfer limits in a tiny host harness."""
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


header = (kernel / "integrator/mnee.h").read_text(encoding="utf8")
retry = "\n".join(section(header, signature, "\n}") for signature in (
    "ccl_device_inline int mnee_planar_end(",
    "ccl_device_inline bool mnee_solve_chain(",
))
guard = section(header, "float transfer_limit =", "const float G = fminf(dw0_dx1 * dx1_dxlight, transfer_limit);")
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    (work / "retry.h").write_text(retry, encoding="utf8")
    (work / "guard.h").write_text(guard, encoding="utf8")
    shutil.copyfile(here / "retry.cpp", work / "retry.cpp")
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
        (work / "build.cmd").write_text(setup + "@cl /nologo /std:c++17 retry.cpp\n")
        command = ["cmd", "/d", "/c", r".\build.cmd"]
    else:
        command = ["c++", "-std=c++17", "retry.cpp", "-o", "retry"]
    subprocess.run(command, check=True, cwd=work, timeout=45)
    subprocess.run([work / ("retry.exe" if os.name == "nt" else "retry")],
                   check=True, cwd=work, timeout=10)
