# Houdini Cycles Plugin

A Hydra render delegate that brings Blender's **Cycles** path tracer directly into Houdini Solaris, giving artists a production-ready alternative to Karma and Mantra.

https://www.cycles-renderer.org

## Prerequisites

- Git
- Git LFS
- SideFX Houdini 21+
- CMake

## Building

Get the source code:

```bash
git clone https://projects.blender.org/cjhosken/hcycles.git --recurse-submodules
cd hcycles
```

Build the plugin:

```bash
cmake -B build -DHOUDINI_ROOT="<path to Houdini>"
cmake --build build --config Release
cmake --install build
```

The path to Houdini depends on the operating system, typically:

- Linux `/opt/hfsX.Y`
- macOS: `/Applications/Houdini/HoudiniX.Y.ZZZ`
- Windows: `C:/Program Files/Side Effects Software/Houdini X.Y.ZZZ`

Copy `install/houdini/packages/cycles.json` to the Houdini packages directory to make it available. The packages directory can be found (or needs to be created) under: 

- Linux: `/home/[username]/houdini.X.Y`
- macOS: `/Users/[username]/Library/Preferences/houdini/X.Y`
- Windows: `C:/Users/[username]/Documents/houdini.X.Y`

**Note:** If you move the Cycles installation folder to another place you need to adjust the path in `cycles.json`.

## Contact

For help building or running Cycles, see the channels listed here:

https://www.cycles-renderer.org/development/