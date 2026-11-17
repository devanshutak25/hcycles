# hcycles

[Cycles](https://www.cycles-renderer.org/) Hydra render delegate (`HdCyclesPlugin`) integration for SideFX Houdini (Solaris).

## Prerequisites

- **SideFX Houdini** (e.g. `/opt/hfs22.0`)
- **CMake** (>= 3.10) and a C++ compiler toolchain
- **Git** (and `make`, which is invoked during CMake configure via `make update` in `cycles/`)

If you haven't initialized the `cycles` submodule yet:

```bash
git submodule update --init --recursive
```

## Building

Configure CMake with `HOUDINI_ROOT` pointing to your Houdini installation, then build and install:

```bash
cmake -B build -DHOUDINI_ROOT=/opt/hfs22.0
cmake --build build --config Release
cmake --install build
```

By default, `CMAKE_INSTALL_PREFIX` is set to `./install`. During installation, CMake installs the Cycles Hydra plugin, Houdini configuration files (`UsdRenderers.json`, `MainMenuCommon.xml`, icons, Python scripts), and runs `houdini/scripts/rendersettings.py` using `hython` to populate `install/houdini/otls`.

## Installation in Houdini

Copy `install/houdini/packages/cycles.json` into your Houdini `packages` directory (for example, `~/houdini22.0/packages/` on Linux):

```bash
mkdir -p ~/houdini22.0/packages
cp install/houdini/packages/cycles.json ~/houdini22.0/packages/
```

Alternatively, add the `install/houdini/packages` directory to your `HOUDINI_PACKAGE_DIR` environment variable.

The package file sets `CYCLES_ROOT`, appends `$CYCLES_ROOT/bin` to `PATH`, and registers `$CYCLES_ROOT` on Houdini's `hpath` so Solaris picks up `HdCyclesPlugin` (`Cycles` in the viewport/ROP renderer list) and the **Cycles** top menu.
