
## Building
cmake -B build -DHOUDINI_ROOT=/opt/hfs22.0
cmake --build build --config Release 
cmake --install build

## Installation
To install cycles, copy the `packages/cycles.json` file into your houdini22.0/packages folder.