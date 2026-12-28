# Importing Blender files

The **Import Blender File** Tab tool (LOP network, Cycles submenu) loads a `.blend` file into
Solaris. Your own Blender converts the file to USD in the background; the file itself does not
change. Tested with Blender 5.3.

1. Run the tool and choose the `.blend` file.
2. Choose **Whole File**, or one of its collections to use it as an asset.
3. Choose the current frame or the animation (the frame range of the file).

The whole file becomes a Sublayer LOP, a collection a Reference LOP. The USD file is written to
`$HIP/usd`, with a `_textures` folder for images packed into the `.blend` file. Every import makes
a new file, so older ones stay as they are. The node comment lists what was not carried over.

The tool takes the newest Blender from its usual folder (`C:\Program Files\Blender Foundation`). For
another one, set the environment variable `CYCLES_BLENDER` to its program file.

## What is imported

- Meshes with their modifiers and geometry nodes, instances, curves, hair and volumes.
- Materials, light nodes and the world as Cycles nodes. They are USD shaders, not editable VOPs.
- Point, spot, area and sun lights with Blender's strength, spread, visibility, light group and
  other Cycles settings.
- Perspective cameras with focus, F-stop and the shape of the aperture.
- Animation of objects, cameras and lights, and deformation as animated points. Animated shader
  values, light spread, spot blend, ellipse size, ray visibility, light nodes and the shape of the
  aperture have the value of the current frame.

Not imported: render settings, light linking, orthographic and panoramic cameras, the nodes of spot
lights, OSL nodes and the compositor. Python scripts and scripted drivers in the file do not run.

A collection comes without the world, and lights and cameras outside of it stay out. It is turned
from Blender's Z up to Houdini's Y up; a whole file keeps Z up.

## Scatter an animated asset with a frame per instance

1. Import the collection with **Import Blender File** and choose its animation.
2. Add an **Instancer LOP** with the asset in its second input, and the points to scatter on as its
   target points. Give the points a float attribute `frameoffset`: the instance shows the frame
   `$F` + `frameoffset`. The Instancer copies the attribute.
3. Add a **Retime Instances LOP** below it, with the instancer's path in **Instances** and
   **Retime Using** set to *Primitive Properties*.

Each different offset is one more copy of the geometry in memory, shared by all instances that have
it: use a few whole-number offsets, not a random value per point. Motion blur works, as the file
has the animation.

## Without Houdini

`cycles_blend_import.py` in the package's `python3.13libs` folder also runs from a command line:

```
python cycles_blend_import.py scene.blend -o scene.usdc --collection Tree --frames 1 48
```

## License

`blender/cycles_blend_export.py`, the script that runs inside Blender, is under the GNU General Public License,
version 3 or later (`LICENSE.txt` next to it). The plugin's other code is under the Apache License 2.0.
