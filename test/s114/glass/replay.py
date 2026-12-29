# SPDX-License-Identifier: Apache-2.0
"""Exercise Cycles' finite-light replay and path classification with deterministic geometry."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def section(text, start, end="\n}"):
    i = text.index(start)
    return text[i:text.index(end, i) + len(end)]


here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("cycles", type=Path, nargs="?", default=here.parents[2] / "cycles")
kernel = parser.parse_args().cycles / "src/kernel"
if not (kernel / "types.h").is_file():
    parser.error("Initialize the cycles submodule or pass the Cycles source root.")

types = (kernel / "types.h").read_text(encoding="utf8")
flags = [section(types, f"enum {name} {{", "\n};") for name in ("ClosureLabel", "PathRayMNEE")]
flags += ["constexpr uint " + line.strip().rstrip(",") + ";" for line in types.splitlines()
          if line.strip().startswith(("SD_OBJECT_CAUSTICS_CASTER =", "SD_OBJECT_CAUSTICS_RECEIVER ="))]
integrator = kernel / "integrator"
solver = (integrator / "mnee.h").read_text(encoding="utf8")
limits = [line for line in solver.splitlines() if line.startswith("#define MNEE_")]
methods = [section((integrator / filename).read_text(encoding="utf8"), signature) for filename, signature in (
    ("path_state.h", "ccl_device_inline uint8_t path_state_mnee_next("),
    ("shade_surface.h", "ccl_device_inline void integrate_surface_mnee_record("),
    ("intersect_mnee.h", "ccl_device_inline float mnee_forward_coverage("),
    ("intersect_closest.h", "template<DeviceKernel current_kernel>\nccl_device_forceinline void integrator_intersect_next_light("),
)]
intersect = (integrator / "intersect_mnee.h").read_text(encoding="utf8")
dispatch = section(intersect, "if (INTEGRATOR_STATE(state, isect, type) & PRIMITIVE_LAMP)", "\n  }")
shade = (integrator / "shade_light.h").read_text(encoding="utf8")
emission = [section(shade, condition, "\n  }") for condition in
            ("if (isect.u == 1.0f)", "if (isect.u > 0.0f)")]
guard = section(solver, "float transfer_limit =", "const float G = fminf(dw0_dx1 * dx1_dxlight, transfer_limit);")
light = (kernel / "light/light.h").read_text(encoding="utf8")
skip = section(light, "if ((path_mnee & PATH_MNEE_CULL_LIGHT_CONNECTION)", "\n      }")

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    (work / "flags.h").write_text("\n".join([*flags, *limits]), encoding="utf8")
    (work / "replay.h").write_text("\n".join(methods), encoding="utf8")
    (work / "guard.h").write_text(guard, encoding="utf8")
    (work / "skip.h").write_text(skip, encoding="utf8")
    (work / "dispatch.h").write_text(dispatch, encoding="utf8")
    (work / "emission.h").write_text("\n".join(emission), encoding="utf8")
    shutil.copyfile(here / "replay.cpp", work / "replay.cpp")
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
        (work / "build.cmd").write_text(setup + "@cl /nologo /std:c++17 replay.cpp\n")
        command = ["cmd", "/d", "/c", r".\build.cmd"]
    else:
        command = ["c++", "-std=c++17", "replay.cpp", "-o", "replay"]
    subprocess.run(command, check=True, cwd=work, timeout=45)
    subprocess.run([work / ("replay.exe" if os.name == "nt" else "replay")],
                   check=True, cwd=work, timeout=10)
