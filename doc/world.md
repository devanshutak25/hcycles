# World and environment shaders

In Blender, the *world* is a shader for everything a ray hits when it leaves the scene: the sky,
an HDRI, a color gradient. In USD and Houdini, the environment is a dome light. hCycles joins
the two: a dome light can use any material as its **World Material**, and that material is then
the Cycles world. The material's surface is the background (lighting and what the camera sees),
its volume fills the whole scene.

This gives you everything a Blender world can do: Cycles' **Sky Texture** (physical sky with sun
disc), procedural backgrounds, mixed HDRIs, gradients by direction, light-path tricks (a different
background for the camera than for lighting), and world volumes.

For a Blender-like world with nodes you edit, use the **Cycles World** LOP; for a ready-made
physical sun and sky, the **Cycles Sun & Sky** LOP (both below). Karma's **Physical Sky** LOP also
renders, approximately: its Dome Light mode as Cycles' Hosek-Wilkie sky, its Atmospheric mode as the
multiple scattering sky lit by its sun (haze on objects only when asked for, no ground sphere); unsupported
inputs warn.
See [Karma Physical Sky](#karma-physical-sky).

## Using a material as the world

1. Build the material in a Material Library LOP with a **USD Cycles Material Builder**. Inside it,
   connect a **Background** shader (Tab menu: Cycles > Shader > Background) to the surface output.
   Feed its Color with a Sky Texture, an Environment Texture, or any other nodes. For a world
   volume, connect a volume shader (Volume Scatter, Volume Absorption, Principled Volume) to the
   volume output.
2. Create a Dome Light LOP. On its **Cycles** tab, open **World**, turn on **World Material** and
   pick the material's prim (the arrow button opens the prim picker), for example
   `/materials/world`.
3. Render. The dome light's own Color, Intensity, Exposure and Texture are not used while the world
   material is found; set the strength on the Background shader instead. Hiding the dome light, or
   an Intensity of 0, turns the whole world off, its volume too. If the path is empty or no material
   exists at that path, or the material has no Cycles network (a Karma or preview material), the
   dome light renders as usual.

To keep the dome light's own look in a world material, use the **Dome Texture** node (Cycles >
Input): its Color is the dome light's texture times its Color, Intensity and Exposure (its color
alone without a texture), oriented like the dome. Mix it with a sky, blur it, or show a different
background to the camera with a Light Path node, while the dome's HDRI keeps lighting the scene.
The Cycles tab's Exposure, Saturation and Rotation apply to the world material, not again to the
Dome Texture. In a material that is not a world, the node is black.

The **Exposure**, **Saturation** and **Rotation** settings in the same World folder adjust the
world quickly, for the dome's own texture or for its world material: see [lights.md](lights.md#world)
(Saturation and Rotation are *untested*).

The dome light still decides everything that is about the light: ray visibility (Diffuse,
Glossy, Transmission, Volume Scatter on its Cycles tab), Multiple Importance, Max Bounces, its
light group (which is also the world's light group), light and shadow linking (see
[Light and shadow linking](lights.md#light-and-shadow-linking)), and whether it is visible at all.
The camera sees the world unless the first visible dome turns Camera visibility off (its Cycles
tab, or Karma's Render Light Geometry set to off), like Blender's World Camera visibility: the world
then still lights the scene. Film transparency (Render Settings > Film) also hides it, with an alpha
of 0.

Instead of the World Material setting, you can also bind the material to the dome light with an
Assign Material LOP. The World Material setting wins when both are set. Only a Cycles material
bound to the dome light becomes the world: other materials (MaterialX, Karma, USD Preview
Surface), for example from an Assign Material on the whole stage, are ignored. Other lights take a bound
Cycles material too: see [Light materials](lights.md#light-materials-node-networks).

Changes update the viewport render live: editing the world material's nodes, rotating the dome,
setting or clearing the World Material, binding or unbinding a material, deleting the material
(the dome light then renders as usual).

## Orientation

Houdini is Y-up. On a stage whose up axis is Z, turn the dome light by 90 degrees around X; the Cycles Sun & Sky
LOP does that itself. Sky Texture and Environment Texture nodes in a world material are oriented like
dome light textures:

- the zenith (top of the sky, top of a latlong HDRI) is the dome light's **+Y**,
- the center of a latlong HDRI is the dome light's **+Z**, like the dome light's own texture,
- rotating the dome light rotates them.

An Environment Texture in a world material therefore looks exactly like the same file on the dome
light's Texture parameter.

The delegate does this through the nodes' Texture Mapping, so Cycles can still sample the Sky
Texture's sun directly (low noise). Texture Mapping parameters you set yourself on these two nodes
apply on top of the dome's orientation, in the texture's own space like in Blender (Z is the
zenith there: a rotation around Z turns the HDRI or the sun around the dome's +Y). The sun of a
Sky Texture with its own Texture Mapping is then sampled through the world's importance map.
Other nodes see directions in Houdini's world space: a Gradient Texture or a Separate XYZ on the
ray direction has **Y** as up.

### Sky Texture sun direction

The Sky Texture's **Sun Rotation** turns the sun around +Y: 0 degrees puts it toward **+X**,
90 degrees toward **+Z** (seen from above, clockwise from +X). **Sun Elevation** is the angle
above the horizon. The Cycles Sun & Sky LOP converts compass directions for you.

## Cycles World LOP

Tab menu: **Cycles > Lighting > Cycles World**. Like Blender's World nodes: the node creates a
dome light and a world material whose shader nodes you edit, while the node itself stays locked.
It starts with an HDRI; other setups are one preset away.

- **Edit World Nodes** opens the world nodes (a USD Cycles Material Builder inside the node) in
  the network editor. Add, remove and rewire Cycles nodes as in any material builder; connect the
  final Background (or a Mix Shader of Backgrounds) to the output. Your edits are saved with the
  scene.
- **Apply Preset** replaces the world nodes with the chosen **Preset**. If you edited the nodes,
  it asks first. One undo brings the old nodes back.

| Preset | World nodes |
|---|---|
| HDRI (default) | Environment Texture > Hue/Saturation/Value > Brightness/Contrast > Background. Adjust the HDRI's color, saturation, brightness and contrast on the two middle nodes (they start neutral) |
| Sky | Sky Texture (Multiple Scattering, sun disc, sun 15 degrees up toward the south-east) > Background |
| Color | A constant Background color (Blender's default world grey) |
| Gradient | Texture Coordinate Generated (the ray direction) > Separate XYZ (Y is up) > Map Range > Color Ramp (ground, horizon, sky) > Background |
| HDRI + Camera Background | The HDRI lights the scene, the camera sees a separate Background color: Light Path **Is Camera Ray** drives a Mix Shader of the two Backgrounds. Plug a texture into the camera Background's Color for a backplate |

| Parameter | Default | Description |
|---|---|---|
| Light Path | `/lights/$OS` | The dome light. Its Cycles World Material points at the material below |
| Material Path | `/materials/$OS` | The world material built from the world nodes |
| Preset, Apply Preset | HDRI | The setup Apply Preset builds (table above) |
| Edit World Nodes | | Shows the world nodes in the network editor |
| HDRI File | `$HFS/houdini/pic/lookdev/envmap.exr` | Latlong image of the HDRI presets. The Environment Texture's Filename refers to it |
| Strength | 1 | World strength. The presets' Background Strength refers to it |
| Rotation | 0, 0, 0 | Rotation of the dome light in degrees. Environment and Sky Textures follow it (Orientation above) |

HDRI File and Strength drive the world nodes through channel references (`chs("../../../hdrifile")`,
`ch("../../../strength")`). Type a value into a node's parameter instead and the node parameter
no longer affects it; Apply Preset restores the references.

The Sky preset's sun is set on the Sky Texture node in degrees (Sun Rotation 0 = +X, 90 = +Z).
For a sun placed by compass, location, date and time, and a fog box, use the Cycles Sun & Sky
LOP, which stays the quickest way to a physical sky.

## Cycles Sun & Sky LOP

Tab menu: **Cycles > Lighting > Cycles Sun & Sky**. It creates a dome light and a world material
with a Sky Texture through a Background shader, like Blender's default sky setup.

| Parameter | Default | Description |
|---|---|---|
| Light Path | `/lights/$OS` | The dome light. Its Cycles World Material points at the material below |
| Material Path | `/materials/$OS` | The world material (Sky Texture + Background) |
| **Sky** | | |
| Sky Type | Multiple Scattering | Multiple Scattering and Single Scattering are physically based (Nishita) skies with a sun disc; Hosek / Wilkie and Preetham are analytic models without one |
| Strength | 1 | Background strength. Physical skies are bright: lower the strength or the exposure (Render Settings > Film > Exposure) for a darker image |
| Altitude | 100 | Camera height above sea level in meters (physical skies) |
| Air, Aerosol, Ozone | 1, 1, 1 | Density of air molecules (blue sky), dust and water (haze), ozone (sunset color) |
| Turbidity | 2.2 | Haze of the analytic models |
| Ground Albedo | 0.3 | Ground color reflected into the sky (Hosek / Wilkie) |
| **Sun** | | |
| Sun Disc | On | Include the sun. It lights the scene; Cycles samples it directly. A Distant Light in the stage adds to it, like a Sun light with a Sky Texture world in Blender: turn one of them off for a single sun |
| Sun Size | 0.545 | Angular diameter in degrees (the real sun is about 0.53) |
| Sun Intensity | 1 | Strength of the sun disc |
| Sun Position | Elevation and Azimuth | Place the sun by angles, or by location, date and time |
| Elevation, Azimuth | 15, 135 | Degrees above the horizon; compass direction clockwise from north |
| Latitude, Longitude | 48.8566, 2.3522 | Location (positive north and east) |
| Date (Y M D), Local Time | 2026 6 21, 12 | Local clock time in hours (13.5 = 1:30 pm) |
| UTC Offset | 2 | Time zone of the local time, daylight saving included |
| North Offset | 0 | Rotates the compass around +Y |
| Distant Light | Off | Also creates a Distant Light shining from the sun, with Sun Size as its angle; it follows the sun position parameters. It adds to the sun disc: turn Sun Disc off for a single sun (e.g. to light link the sun or use it in a light group). Its Intensity is not normalized by the size of the sun: the default 1 gives practically no light, about 1.8 million gives the light of the sun disc (Elevation 40, Sun Size 0.545) |
| Light Path, Intensity, Color | `/lights/${OS}_sun`, 1, white | The distant light. It does not follow a transform of the dome light or its Cycles Rotation |
| **Haze** | | |
| Distance Haze | Off | Fades far objects into the color of the sky at the horizon. Only with Multiple Scattering. See [Distance haze](#distance-haze) |
| Amount | 1 | Density of the haze: 1 is the real air of the sky, 5 to 50 for smaller scenes |
| **Fog** | | |
| Fog | Off | Fills a box around the scene with a scattering volume, lit by the sky and sun through its sides |
| Fog Path | `/fog/$OS` | The fog box (its material is `<path>_material`). An existing prim at this path becomes the box, and its transform is replaced by Center |
| Size, Center | 1000, (0, 0, 0) | The fog box, in scene units. Keep the camera and the scene inside it |
| Color, Density, Anisotropy | 0.8, 0.002, 0 | The Volume Scatter shader of the fog; density per scene unit |
| Height Falloff | 0 | Thins the fog out with height: full density up to the Ground Height, 37 % one Height Falloff above it, 5 % three above it. 0 is off |
| Ground Height | 0 | World height, along the up axis of the stage, where the falloff starts |
| Noise Amount | 0 | Breaks the fog up into patches. 0 is even fog, 1 has clear gaps and patches of twice the Density; the average density stays about the same |
| Noise Size, Noise Detail | 50, 2 | Size of the patches in scene units; layers of finer noise in them |
| Wind Speed | 0 | Moves the noise, in scene units per second |
| Wind Direction | 90 | Compass direction the wind blows **toward**, like Azimuth (0 north, 90 east; North Offset turns it too) |

See [Height fog, ground mist and wind](#height-fog-ground-mist-and-wind) for settings and cost.

All values can be animated, for example Local Time for a time-lapse, except for the wind (see below).

**Compass:** north is **-Z**, east **+X**, south **+Z**, west **-X** (with North Offset 0). On a stage
whose up axis is Z, the zenith is +Z, north **+Y**, east **+X**, south **-Y** and west **-X**. In
Location and Time mode the sun position comes from NOAA's solar position equations, the same as
Blender's Sun Position add-on.

**Preserving the sun in EXR output**

A visible sun disc can exceed 65,504, the largest finite value in a half-float channel.
If the sun contains infinite pixels, render the beauty pass again with 32-bit float
storage. This keeps the original lighting and exposure. Converting a half-float EXR
afterward cannot recover lost values.

Cycles Render Settings and Classic Hydra request 32-bit storage for their generated
RGBA beauty passes. The driver format is filled in only when absent, so an explicit
half-float format still needs to be changed before rendering.

For a custom RGBA beauty RenderVar in Solaris, set these attributes on the RenderVar.
They apply to file output. The IPR framebuffer has its own precision.

```usda
uniform token dataType = "color4f"
token driver:parameters:aov:format = "color4f"
string driver:parameters:aov:husk:format = "color4f"
```

If you need half-float delivery, adjust film exposure before writing and check the
brightest pixels. You can also disable Camera visibility on the dome light's Cycles
tab and use a separate backdrop.

### Distance haze

Mountains far away look blue and pale, because the air before them scatters sunlight. The sky already has this air,
objects do not: without haze they stand out against the horizon. **Distance Haze** (Haze tab) adds it from the same
coefficients as the Multiple Scattering sky, so Air, Aerosol, Ozone, Altitude and the sun position change both together.

- **Amount 1 is the real air.** Clear air shows late: it adds 2 % of the horizon's brightness at 500 m, 6 to 7 % at
  2 km and about 28 % at 10 km. A set of 200 m looks the same with it. Raise Amount to 5 to 50 there, or Aerosol for a
  hazy day (this also changes the sky).
- **Height:** world height 0 is at the sky's Altitude. Aerosols thin out quickly with height (37 % after 730 m), air
  slowly (37 % after 9 km). Distances use the units of the stage (Meters Per Unit).
- **What it reaches:** all surfaces, hair, points and volumes, in reflections, behind glass and cutouts, in deep output,
  with motion blur. The light of lamps is dimmed over its way as well. Very far objects fade into the
  sky behind them, also peaks above the horizon and at a high Amount: haze never makes a dark peak brighter than the sky
  around it. With the sun at or just below the horizon the color can be a few percent off, in very clear air
  (Aerosol 0.2) up to a quarter.
- **Passes:** the light of the haze is in the Emission pass and in the light group of the dome light. Depth, normal,
  position, Cryptomatte, albedo and alpha do not change.
- **Cost:** a formula, no volume: no noise and no extra rays.
- **Every dome light** whose World Material is a Multiple Scattering Sky Texture through a Background shader has it as
  **Distance Haze** in its Cycles tab (`inputs:cycles:light:haze`, 0 is off). Other nodes between the two, a textured
  Strength or a Saturation other than 1 turn the haze off with a warning.

Limits:

- **Low sun:** haze on peaks high above the camera is off at medium distances. Calculated for 8 degrees up and 30 km:
  up to a fifth with the sun at 5 degrees and a quarter at 2 degrees; with Aerosol 5 a quarter and two fifths. Level
  views are within 6 % up to 30 km with the sun at 2 degrees or higher.
- **One sky:** with several dome lights the haze is that of the first dome light with Distance Haze. Its far color is that
  of this one sky, not of the sum, so the horizon shows a seam.
- Mountains cast no shadows into the haze: use the fog box for that.
- The part of a surface seen through absorbing fog gets a little too little haze.
- Depth-peeled Gaussian splats, emissive volumes (fire) and baked textures get none.
- The fog box adds to the haze when both are on.

### Height fog, ground mist and wind

The falloff and the noise belong to the world, not to the box: moving or resizing the box does not
move the fog. With Height Falloff and Noise Amount at 0 the fog is a single Volume Scatter shader
with a constant density.

Starting points for a scene in meters (box Size 1000):

| Look | Density | Height Falloff | Noise Amount, Size | Anisotropy |
|---|---|---|---|---|
| Thin haze | 0.0025 | 60 | 0 | 0.5 |
| Valley fog | 0.02 | 14, Ground Height a little above the valley floor | 0 | 0.3 |
| Drifting ground mist | 0.02 | 12 | 1, 60 (Detail 4), Wind Speed 2 to 20 | 0 |

- **Density:** light is down to 37 % after 1 / Density units, so 0.02 hides things about 100 units
  away. Raise Render Settings > Light Paths > Max Bounces > Volume above 0 for thick fog, which is
  too dark with single scattering.
- **Wind** moves the noise at a constant speed in one direction, also in husk sequences, without a
  cook per frame. The noise only slides, it does not change shape. Do not animate Wind Speed or Wind
  Direction: the noise would jump. Playback in the viewport and motion blur of the noise are
  *untested*.
- **Cost:** in a test valley (960 x 540, RTX 4090, Density 0.004, volume bounces 3) one sample took
  2.8 ms without fog, 11.6 ms with even fog, 8.9 ms with height falloff, 14.8 ms with noise and
  10 ms with both. Height falloff added no noise to the image at equal samples; Noise Amount 0.8 on
  its own had about 1.3 times the noise of even fog, so it needs about 1.6 times the samples.
  Together with Height Falloff it cost almost nothing. Jackknife Transmittance did not help here.
- **Box size:** Cycles looks up the density range of uneven fog in 128 steps along each side of the
  box. Keep the box only as large as needed, and Height Falloff and Noise Size above about 1/100 of
  its Size.
- **Biased volumes** (Render Settings > Volumes) step through uneven fog in 1/10 of the box Size,
  which is too coarse for a low fog layer: light through a layer with Height Falloff 20 in the
  default box was 5 % too bright. Volume Step Rate 0.1 is right. The default unbiased mode needs no
  such setting and had less noise at equal samples.
- In deep output, uneven fog with nothing behind it is one sample at its start, even fog is cut into
  slices.

## Karma Physical Sky

The Physical Sky LOP writes a sun (a Distant Light) and either a sky dome (Dome Light mode) or an
atmosphere (Atmospheric mode). Both render as a dome light:

- **Dome Light mode:** Cycles' Hosek-Wilkie sky with the LOP's Solar Altitude, Azimuth, Turbidity
  (1 to 10 in Cycles, clamped with a warning) and Horizon Blur. Below the horizon the ground is
  always the sky's **Ground Color** (`inputs:ground_color`), like Karma: the LOP computes the
  ground and writes it there, and Karma ignores `computegroundcolor`, so Cycles does too.
- **Atmospheric mode:** Cycles' Multiple Scattering sky, from the Rayleigh, Mie and extra
  (ozone) coefficients. It is lit by the **brightest visible Distant Light** of the scene, through
  its irradiance (intensity, exposure and color, after Normalize), in that light's direction. With
  no visible distant light the atmosphere is dark, as in Karma, whether the sun is hidden or
  deleted. Another distant light that is brighter than the sun becomes the atmosphere's sun.

Not supported: color temperature and portals on the sky, scale heights other than 8000 / 1200 m,
an ozone layer other than 25 / 30 km, Mie Phase other than 0.8, tinted coefficients (these warn);
the ground sphere, observer altitude, the sun's color through the atmosphere (the
sun stays as authored) and the quality settings (lutdim, step sizes) are ignored. The Location,
Date and Time mode is read only through the solar angles the LOP writes (*untested*).

**Haze on objects:** Karma always hazes objects in Atmospheric mode. Cycles does it when the atmosphere prim has the
float primvar `primvars:cycles:light:haze`, the Amount of the [Distance haze](#distance-haze): 1 is Karma's density.
It is off by default, so existing images stay the same.

The Dome Light mode matches Karma within 0.5 %. The Atmospheric mode is an approximation: with a
low sun (10 degrees) the sky around the sun is about half as bright as Karma's and the sky
opposite the sun about 0.67x. A sun disc seen by the camera is brighter in Cycles: Karma clamps it
(Color Limit, 20 by default) and rarely samples it.

## World volumes

A volume shader on the world material's volume output fills the whole scene, like Blender's world
Volume output. Cycles treats the sky and sun as infinitely far away: **a world volume absorbs the
world background and distant lights completely**, any density above zero makes them black. Only
lights inside the scene (sphere, rect, disk lights, emissive objects) light a world volume. This is
how Cycles 5.x works in Blender too.

For fog lit by a sky or a distant light, use a fog box instead: a closed mesh (for example a Cube
around the scene) with the volume material bound to it, the same approach as Karma's Fog Box LOP.
Light from the sky and the sun then enters the fog through the sides of the box. The Sun & Sky
LOP's Fog option creates one (see [Cycles Sun & Sky LOP](#cycles-sun--sky-lop)); keep the camera
and the scene inside the box.

## Viewport lighting buttons and studio lights

Houdini's viewport **Lighting** buttons (Disable Lighting, Headlight Only, Dome Light Only,
Normal Lighting, High Quality Lighting) work with Cycles in the viewport. They map onto
[Override Lighting](render-settings.md#override):

| Viewport lighting | Cycles |
|---|---|
| Disable Lighting | Emissive Objects: all lights off, black world |
| Headlight Only, Three Point Only | Headlight: a distant light along the camera |
| Dome Light Only, Physical Sky Only | The **studio light**: a studio HDRI as the world, lights off |
| Normal, High Quality (with shadows) | The stage's lights |

The studio light is Blender's viewport studio light with Scene World off. Set it in the Cycles
section of the viewport's display options (Override > Viewport Studio Light):

- **Studio Light**: one of Blender's 8 studio HDRIs (City, Courtyard, Forest, Interior, Night,
  Studio, Sunrise, Sunset; shipped with hCycles, CC0 by Greg Zaal for Poly Haven), **File** for
  any latitude-longitude image (Houdini's `$HFS/houdini/pic/hdri/*.rat` work too), or **White** for
  the white world of Override Lighting Dome Light.
- **Strength** and **Rotation** (degrees around the up axis; the image is oriented like a dome
  light with the same texture).
- **World Opacity**: how much the camera sees of the HDRI. 0 (the default, like Blender) leaves the
  background transparent; lighting always uses the whole image.

The background of Dome Light Only and Physical Sky Only is transparent (with World Opacity 0) also
when Film > Transparent is off on the render settings: they preview the lighting, like Karma's
viewport. An Override Lighting Dome Light authored on the render settings (finals too) follows
Film > Transparent: transparent unless it is turned off.

An Override Lighting set to a mode other than Off on the render settings prim wins over the
viewport buttons (Off, also Karma's, leaves them working). husk ignores the buttons. Changing a button or a studio light setting restarts the viewport render
once. The buttons arrive as the `lighting_mode` render setting.
Changing **Work Lights > Properties** does not adjust the Cycles preview. Houdini 22 can send
temporary lights to Hydra, but Cycles disables them along with the stage lights in these modes.
Headlight Only and Three Point Only use the same fixed headlight. For Dome Light Only and
Physical Sky Only, use the **Viewport Studio Light** controls above.

## Limits

- Only Cycles shader networks work as world materials (USD Cycles Material Builder, or
  hand-authored `cycles_*` shaders with `outputs:cycles:surface`). MaterialX and Karma materials
  have no background closure.
- Several dome lights are added into one world, like Karma adds them (their surfaces and
  volumes are summed). The first visible dome light in the stage samples it and gives its light
  settings (ray visibility, Multiple Importance, light group) to the whole world. Several dome lights
  can share one World Material, each with its own rotation, exposure and saturation.
- Karma does not read the World Material setting; for Karma the dome light renders with its own
  texture and color.
