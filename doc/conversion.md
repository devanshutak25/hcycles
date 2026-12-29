# Converting materials

Use **Convert Materials** to create editable MaterialX and Cycles builders from a
shader network. For a USD scene, the command-line converter can add both render
contexts to a material. See [Materials](materials.md) for the order Cycles uses
when several contexts are available.

## Automatic translation and editable conversion

Classic attempts to translate assigned shaders during export. It leaves the
source networks unchanged. For editable copies, explicitly run the command
below. The converter detects supported inputs. Review diagnostics for each
material, including suggested fixes for unsupported nodes or approximations.
A copied material needs an assignment before it changes the rendered surface.

## In Houdini

1. Select the source materials or a Material Library. Right-click a selected node
   and choose **Convert Materials → Analyze Materials...**. Expand the details to
   review the affected paths and warnings.
2. Choose **Convert to MaterialX**, **Convert to Cycles**, or **Convert to MaterialX
   and Cycles** in the same submenu. These commands keep the originals and their
   assignments. Check the result dialog for the paths to the new builders.
3. Compare the copies before changing assignments. **Conversion Options...** can
   update assignments for one destination. **Convert All Scene Materials...**
   includes unselected networks. Review the material count, destination and
   assignment changes in **Preview Scene Conversion**. Expand **Details** to check
   source paths and compatibility warnings. **Cancel** leaves the scene unchanged.
   **Convert** creates the copies in one undo step.

A successful conversion means the requested builders were created. The dialog
shows how many materials have **compatibility warnings** and lists **scene
assignment warnings** separately. Open **Details** to find the affected node or parameter. If a locked
Geometry object still renders the old material, check its Material parameter
and assign the new builder there when editable.

Automatic reassignment updates exact, static Houdini material references.
Animated parameters, expressions, patterns and locked assignments can stay on
the source. In Solaris, check the Material Library node selector and the USD
material path separately. The Houdini command leaves USD prim bindings intact.

The **Convert Materials → Convert with Original Converter** action uses the original converter
for Principled Shader and MaterialX materials.

For a scripted conversion in Houdini, select the material nodes and run

```python
import hou
from cycles_convert import api

for result in api.convert_nodes(hou.selectedNodes(), target="both", assign=False):
    print(result.source, result.message)
    for target, builder in result.materials.items():
        print(target, builder.path())
```

Use `analyze=True` for a dry run. Check each result for the requested targets
before consuming it downstream. Writers can discover additional limitations
when building their networks.

## From a shell

Use a Python environment that can import `cycles_convert`. Houdini's `hython` with
the Cycles package loaded also supplies the USD Python bindings. Start with an
analysis, then write to a fresh output path.

```text
hython -m cycles_convert look.usda --analyze --report analysis.json
hython -m cycles_convert look.usda converted.usda --target both --report conversion.json
```

Choose `--target mtlx` or `--target cycles` for a single render context. The USD
output contains UsdShade networks. An `mtlx` context in USD is different from a
standalone MaterialX XML document. Keep the source scene and its dependencies
available when opening the result.

The output layer sublayers the original USD file by absolute path. It keeps
bindings at their original material paths. Existing target terminals are
protected. For example, use `--target cycles` on a MaterialX source. When a
material publishes both a native renderer and a universal preview, the default
prefers a recognized native context. Pass `--context arnold` or
`--context Redshift` to choose an exact USD output namespace. An error on any
material prevents scene export. Check the JSON report for individual failures.

The command also accepts a directory of maps for one PBR texture set or a
serialized shader graph. Use a fresh path for each output and report.

```text
python -m cycles_convert ./paint_maps paint.json --check-files
hython -m cycles_convert paint.json paint.usda --target both
```

Python can analyze and convert graphs without loading Houdini. USD input and
output require the USD Python bindings. Optional `--bake-dir DIR --resolution 512`
writes supported procedural noise approximations as linear PNGs over UV0.
Bake files are independent of Houdini undo. Graphs with unsupported dependencies
produce warnings. Houdini scripts can pass `bake_dir`, `resolution` and
`check_files` to `api.convert_nodes`. Mapped VOPs inherit source positions and
colors where available. The converter restores supported keyframes and internal
channel references. Review skipped expressions in the report.

### Source selection

Automatic detection uses shader identifiers. Use `--engine` to select a reader
when the source is ambiguous. A reader recognizes particular operators and
parameters, so test a representative asset from your renderer and version.

| Reader | Example input |
| --- | --- |
| `redshift` | Redshift Standard Material |
| `arnold` | Arnold Standard Surface or OpenPBR |
| `octane` | Octane for Houdini shader VOPs |
| `renderman` | PxrSurface and PxrTexture |
| `lama` | RenderMan LamaSurface with mixed closures |
| `vray` | BRDFVRayMtl and TexBitmap, with provisional Houdini aliases |
| `moonray` | MoonRay BaseMaterial and Dwa materials |
| `houdini` | Houdini shaders and Karma MaterialX networks |
| `blender` | Blender or Cycles shader graph identifiers |
| `preview` | UsdPreviewSurface or generic PBR maps |

The converter needs access to the graph. Native project files such as
`.blend` and compiled shader binaries require a separate export or extraction
step. An installed source renderer may be needed for Houdini to expose its VOPs.

## External material files

Open **Cycles Material Browser** in a Python Panel to search local libraries
and preview available thumbnail files. For scripts, use
`cycles_convert.api.load_material(path, engine="auto")`. Only load trusted
assets. Material libraries and texture references can point outside the input
directory.

| Input | Reader or option |
| --- | --- |
| glTF / GLB | `gltf`, use `--index` for a material and `--extract-dir` for embedded images |
| MaterialX XML | `mtlx_xml`, single material, static values |
| OBJ / MTL, ASCII FBX 7400 and 7500 | `legacy`, external maps |
| LuxCore scene properties | `luxcore` |
| Unreal and Unity exported JSON | `--engine unreal` or `--engine unity` |
| Megascans metadata, Painter, Poly Haven and ambientCG folders | `--engine megascans` or `--engine painter` |
| Corona Physical and legacy, 3Delight, selected NVIDIA MDL templates | `corona`, `delight` and `mdl` using accessible shader data |
| Additional Mantra VEX materials | `houdini` |
| [Substance archive](substance.md) | Add `--cache-dir` and configure sbsrender |

For a single material, a .mtlx output path selects standalone MaterialX XML.
Arbitrary MDL programs, binary FBX and native game project files require
separate extraction or baking.

```text
python -m cycles_convert chair.glb paint.mtlx --index 0 --extract-dir ./textures
hython -m cycles_convert paint.mtlx paint.usda --target cycles
hython -m cycles_convert.migration scene.usda
hython -m cycles_convert.migration scene.usda converted.usdc --target both
```

Migration previews the active USD scene in memory when the output path is
omitted. It authors a separate overlay with supported material and light
conversions, retaining source bindings, camera animation and other scene data.
Review the report for skipped prims and approximations.

## Check the result

- Read the warnings for unsupported operations, approximations and baked values.
  Coverage counts reachable nodes in the translated graph. A dropped source
  branch can leave coverage at 100% while still changing the image.
- In USD, inspect `outputs:mtlx:surface` and `outputs:cycles:surface` on the same
  material. Confirm each connection resolves to a shader. Verify that the
  intended geometry still binds to that material. To test MaterialX in Cycles,
  generate a MaterialX-only copy of a source without a Cycles context.
- Check texture paths, UDIM tiles, color spaces, packed channels, normal-map
  orientation and displacement scale. Inspect animated parameters on multiple
  frames. USD input discovery reads default values and can omit time samples.
- Render the same camera under the same lights, exposure and color management.
  Compare linear images, including highlights and silhouettes. Renderer-specific
  closures, layered materials and procedural textures may need manual tuning.
  Graph validity alone cannot establish an image error threshold.
