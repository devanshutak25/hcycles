# Classic USD world

Use an absolute Houdini node path such as `/mat/world` for a native Cycles material
builder, or `/stage/cyclesworld1` for a Cycles World LOP. Selecting the LOP also
copies its Rotation. Classic reads its editable world nodes without cooking the
LOP stage. A direct Background, Mix Shader, Add Shader or volume VOP also works.

Connect Background to the builder output. For an HDRI, wire Environment Texture
Color into Background Color and set Strength on Background. An `op:/...` filename
uses the Classic COP resolver at the requested frame. A native Sky Texture uses
the same degree controls as Solaris. The Gradient preset uses 256 samples for
each RGB and alpha ramp.

Connect Volume Scatter, Volume Absorption, Principled Volume or Volume Coefficients
to a second output socket, or select a volume alone. Keep surface and volume
branches separate when mixing closures. A world volume extends to infinity.
Even weak absorption can black out the sky and distant lights. Use a local light
inside the volume, or a bounded fog mesh for sky lighting. See
[World volumes](../world.md#world-volumes).

Each fresh snapshot gets a dome at `/ClassicWorld/Dome` pointing to
`/ClassicWorld/Material`. Other visible domes add to the world. An empty path
leaves the stage alone. Missing paths, ambiguous outputs, mixed-renderer shader
inputs, unsupported ramps (including HSV and HSL) and failed COP resolution
return false with a warning and leave no partial dome or material. Use native
Cycles VOPs directly inside the builder. Nested subnet inputs and promoted
VOP connectors are unsupported.

The [manual hython fixture](../../test/s110/world/world_fixture.py) requires
the hCycles HDAs and Python modules in a disposable Houdini session. It checks
USD authoring for all five presets. The [render comparison](../../test/s111/classic/world_parity.py)
checks Color and Gradient in Classic and a cooked Solaris World LOP with the
same camera, geometry and converted Principled materials. The Solaris side uses
an independently authored USD point light. Both pairs matched pixel for pixel
in the 96 x 64 CPU test on Houdini 22.0.508.
