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
- Perspective and orthographic cameras with focus, F-stop and aperture shape. Orthographic
  framing includes lens shift, sensor fit and pixel aspect. Match the Blender output aspect
  ratio in Solaris to keep the same framing.
- Panoramic cameras use Cycles camera settings on a USD perspective camera. Other renderers
  and the standard viewport may show the perspective view.
- Receiver and blocker collections on lights become USD light and shadow links. Links on a
  source object apply to its exported collection copies. A link on the collection instancer
  takes precedence for that copy. Check deeply nested instances and overlapping collections.
- Object, camera and light animation, and deformation as animated points. Animation export also
  samples unconnected float, color and vector inputs and Color Ramp tables (including alpha
  and moving stops) in Cycles material, world and supported light networks at each whole frame.
  It also samples area light spread, ellipse dimensions and spot blend. This can add a second
  pass through the frame range.

Shader connections, other node options, light type, ray visibility and aperture shape use the
current frame. The importer skips render settings, custom camera
scripts, links on emissive meshes, spot light nodes, OSL nodes and the compositor. Python
scripts and scripted drivers in the file do not run.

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
