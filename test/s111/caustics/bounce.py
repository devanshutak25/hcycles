# SPDX-License-Identifier: Apache-2.0
"""Compile and run the host-only MNEE test. Pass a Cycles source root if needed."""
from pathlib import Path
import argparse
import os
import shutil
import subprocess
import tempfile

here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("cycles", type=Path, nargs="?", default=here.parents[2] / "cycles",
                    help="Cycles source root (defaults to the plugin's cycles submodule)")
source = parser.parse_args().cycles / "src/kernel/integrator/mnee.h"
if not source.is_file():
    parser.error(f"Missing {source}. Initialize the cycles submodule or pass the Cycles source root.")
header = source.read_text(encoding="utf-8")
start = header.index("ccl_device_inline ShaderEvalResult mnee_path_contribution(")
end = header.index("\n}", start) + 2

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    (work / "contribution.h").write_text(header[start:end], encoding="utf-8")
    shutil.copyfile(here / "bounce.cpp", work / "bounce.cpp")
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
        (work / "build.cmd").write_text(setup + "@cl /nologo /std:c++17 bounce.cpp\n")
        command = ["cmd", "/d", "/c", r".\build.cmd"]
    else:
        command = ["c++", "-std=c++17", "bounce.cpp", "-o", "bounce"]
    subprocess.run(command, check=True, cwd=work, timeout=45)
    subprocess.run([work / ("bounce.exe" if os.name == "nt" else "bounce")],
                   check=True, cwd=work, timeout=10)
