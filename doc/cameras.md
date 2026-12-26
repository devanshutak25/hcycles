# Cameras

Cycles renders USD cameras: perspective and orthographic projection, focal length, apertures and
their offsets, clipping range, depth of field (F-Stop and Focus Distance), the shutter for motion
blur and exposure. Blender's extra camera settings are on the **Cycles** tab of the Camera LOP.

## USD camera settings

| Camera LOP parameter | USD attribute | Cycles |
|---|---|---|
| Projection | `projection` | Perspective or orthographic camera (replaced by a Panorama Type, below) |
| Focal Length, Horizontal/Vertical Aperture and Offset | `focalLength`, `horizontalAperture`, ... | Field of view and view window, conformed to the image like Karma |
| Clipping Range | `clippingRange` | Near and far clipping |
| F-Stop, Focus Distance | `fStop`, `focusDistance` | Depth of field: aperture size = focal length / (2 F-Stop). F-Stop 0 turns it off, and so does the render setting `disableDepthOfField` (or Karma's `karma:global:enable_dof` off) for every camera (*untested*) |
| Focal Length, F-Stop, Focus Distance, animated | `focalLength`, `fStop`, `focusDistance` time samples | With motion blur on, sampled over the shutter at the motion steps of the camera transform (so a shutter that is not centred on the frame keeps its timing). An animated focal length gives zoom blur, and zoom vectors in the Vector pass, like Blender's animated lens (perspective cameras only). An animated F-Stop or Focus Distance blurs the depth of field, for example a focus pull |
| Apertures, Clipping Range and Cycles lens settings, animated | `horizontalAperture`, `verticalAperture`, `clippingRange` time samples and those of the settings below | Also sampled over the shutter: the apertures (the width of an orthographic camera), the clipping range, the ranges and lens of the panorama types, Blades Rotation and Ratio. Taken at the frame: the aperture offsets (they scale with the aperture inside the shutter), Panorama Type, the number of Blades, the aperture Image (its Rotation and Ratio are sampled), stereo and custom lens settings |
| Shutter Open, Shutter Close | `shutter:open`, `shutter:close` | Motion blur shutter, see [motion-blur.md](motion-blur.md) |
| Exposure (and Exposure Time, ISO, F-Stop, Responsivity) | `exposure`, `exposure:time`, `exposure:iso`, `exposure:fStop`, `exposure:responsivity` | Image brightness: 2^exposure x time x ISO / 100 / fStop^2 x responsivity, multiplied with the film Exposure render setting, like Karma |

## Cycles settings

The Camera LOP's **Cycles** tab authors `primvars:cycles:camera:<setting>` primvars on the camera
(the tables below leave out the `primvars:` prefix). Changing them updates a running render. Settings
that are not authored use the defaults below (Blender's). Angles are in degrees. `cycles:camera:*`
attributes without the prefix (from earlier builds) are still read, but do not update a running
render.

The settings are in 2 tabs: **Lens** (Lens, Depth of Field) and **Motion Blur & Stereo** (Motion
Blur, Stereoscopy).

### Lens

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Panorama Type | `cycles:camera:panorama_type` | None | Render a panoramic image with this projection instead of the camera's perspective or orthographic projection: Equirectangular (`equirectangular`), Equiangular Cubemap Face (`equiangular_cubemap_face`), Mirror Ball (`mirrorball`), Fisheye Equidistant (`fisheye_equidistant`), Fisheye Equisolid (`fisheye_equisolid`), Fisheye Lens Polynomial (`fisheye_lens_polynomial`), Central Cylindrical (`panorama_central_cylindrical`) |
| Field of View | `cycles:camera:fisheye_fov` | 180 | Fisheye types: field of view of the lens |
| Fisheye Lens | `cycles:camera:fisheye_lens` | 10.5 | Fisheye Equisolid: focal length of the lens, in the unit of the aperture (millimeters) |
| Latitude Min, Max | `cycles:camera:latitude_min`, `latitude_max` | -90, 90 | Equirectangular: vertical range of the panorama |
| Longitude Min, Max | `cycles:camera:longitude_min`, `longitude_max` | -180, 180 | Equirectangular: horizontal range of the panorama |
| K0 .. K4 | `cycles:camera:fisheye_polynomial_k0` .. `k4` | Blender's | Fisheye Lens Polynomial: coefficients of the lens polynomial (from a lens calibration) |
| Min, Max Longitude | `cycles:camera:central_cylindrical_range_u_min`, `_u_max` | -180, 180 | Central Cylindrical: horizontal range |
| Min, Max Height | `cycles:camera:central_cylindrical_range_v_min`, `_v_max` | -1, 1 | Central Cylindrical: vertical range |
| Custom Lens Script | `cycles:camera:custom_script` | (empty) | OSL camera shader (`.osl` or `.oso` file) that generates the camera rays, like Blender's Custom camera type. It replaces the projection and the panorama type. CPU and OptiX only |

**Custom lenses:** the script's parameters come from `primvars:cycles:camera:script:<parameter>`
primvars on the camera (add them with an Edit Properties or Attribute Wrangle LOP, for example a
float `primvars:cycles:camera:script:distortion`); unset parameters use the script's defaults.
Parameters of type float, int (or bool), float vectors and colors, and string work. Editing them
updates a running render. See Blender's manual for writing OSL camera shaders. Besides
`position`, `direction` and `throughput`, a script can output `vector clip_range`: the near and
far distance along each ray from its position, replacing the camera's clipping range for that ray
(for example to look through a wall). Leave it at (0, 0, 0) to use the clipping range. *Untested.*

**Karma lens shaders:** a camera with Karma's Use Lens Shader on (Camera LOP, Karma tab) renders
through a shipped OSL camera, unless it has a Cycles custom lens or panorama. CPU and OptiX only:
other devices render the camera's projection with a warning.
- Karma Physical Lens (`kma_physicallens`, as Lens Material or Lens Shader VOP): OpenCV distortion,
  curvature, tilt, shift, tint, exposure and vignetting (`hdcycles_physical_lens.osl`).
- Karma Room Lens (`kma_roomlens`, as Lens Material or Lens Shader VOP, `hdcycles_room_lens.osl`): the packed room map
  that Karma Room Map reads, in Bake Box mode (the 5 walls of the box in a 3 x 3 grid, seen from
  the camera with each ray starting at the box) and Bake Slice mode (4 depth ranges in the corner
  tiles), with each ray clipped like Karma's (the clip range output above). Matches Karma CPU
  tile by tile.
- Karma UV Lens (`kma_uvlens`) renders a UV unwrap, which an OSL camera cannot: bake with the
  Karma Texture Baker settings or the Bake render settings instead (a warning says so).

Panoramic cameras look down the camera's -Z axis like any USD camera; an equirectangular camera
sees all around it (render it at a 2:1 resolution). The fisheye types use the camera's aperture as
the sensor size, so a 36 x 24 aperture behaves like Blender's default sensor. Houdini's own camera
overlay (frustum, guides) still draws the perspective projection.

### Depth of Field > Aperture

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Blades | `cycles:camera:blades` | 0 | Number of blades in the aperture for polygonal bokeh (at least 3, 0 for a round bokeh). The aperture size comes from the camera's F-Stop |
| Rotation | `cycles:camera:blades_rotation` | 0 | Rotation of the blades or the image |
| Ratio | `cycles:camera:aperture_ratio` | 1 | Distortion to simulate an anamorphic lens bokeh |
| Image | `cycles:camera:aperture_image` | (empty) | Image that shapes the bokeh instead of the blades, see below |
| Use Image Color | `cycles:camera:aperture_image_color` | Off | Tint the light with the colors of the image |

**Aperture image:** highlights behind the plane of focus show the image upright, those in front of it turned by 180
degrees. Bright pixels let more light through, black ones none. The longer side of the image spans the diameter of the
round aperture and the image keeps its shape, so a white disc on black that touches the edges gives the round bokeh.
Only the shape of the bokeh changes, not the exposure: the brightness of the whole image does not matter. The file is
read like a color texture (8-bit images as sRGB, EXR as linear), alpha takes light away, and images are scaled to
between 256 and 1024 pixels. A file that is missing or black gives a warning and the aperture without the image. `op:` paths of
COP images work as in textures.

With **Use Image Color** the image is a color filter in the aperture. The whole render gets the average color of the
image, at the same brightness (the mean of red, green and blue); highlights out of focus show its colors. Alpha,
Cryptomatte, mist, deep output and the AO pass do not change; the color passes (Diffuse Color and so on) are tinted.
The alpha of shadows on shadow catchers can change slightly where they are out of focus.
Custom lens scripts get the position on the image from `cam:aperture_position` and must multiply their `throughput` with the
color `cam:aperture_color` themselves; Karma's Physical Lens does.

### Motion Blur

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Shutter Curve | `cycles:camera:shutter_curve` | Constant | Weight of the motion blur samples over the shutter, from Shutter Open (left) to Shutter Close (right), like Blender's Shutter Curve. A Houdini float ramp. *Untested* |

The ramp is sampled like Karma's ramps (see Materials): Constant and Linear keys are exact,
Monotone Cubic and B-Spline keys are approximations and the other spline bases are Catmull-Rom.
A camera without a curve uses Cycles' constant shutter.

### Motion Blur > Rolling Shutter

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Rolling Shutter | `cycles:camera:rolling_shutter_type` | None | Type of rolling shutter effect matching CMOS-based cameras, with motion blur: None (`none`) or Top-Bottom (`top`) |
| Rolling Shutter Duration | `cycles:camera:rolling_shutter_duration` | 0.1 | Scanline "exposure" time for the rolling shutter effect: 0 scans the image over the whole shutter, 1 exposes all scanlines over the whole shutter |

### Stereoscopy

Blender's Spherical Stereo, for VR panoramas: each pixel's ray starts from an eye turned around
the middle of the eyes. Render the left and the right eye in two renders (two cameras or two
Edit Properties of the eye). Only Panorama Types: Cycles offsets perspective rays around world +Z,
which is not up in Y-up stages, and custom (OSL) lens rays around their view axis, so perspective
cameras and custom lenses ignore the eye (an OSL camera can offset its rays itself). Perspective stereo is two cameras, like Blender's non-spherical stereo (Houdini's stereo
camera rigs). Karma has no stereo camera settings to map. *Untested*

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Spherical Stereo Eye | `cycles:camera:stereo_eye` | None | Eye to render: None (`none`), Left (`left`) or Right (`right`) |
| Interocular Distance | `cycles:camera:interocular_distance` | 0.065 | Distance between the eyes, in scene units |
| Mode | `cycles:camera:convergence_mode` | Off-Axis | Off-Axis (`offaxis`) and Toe-in (`toe`) turn the eyes towards the convergence plane (the same for spherical stereo), Parallel (`parallel`) keeps them parallel |
| Convergence Plane Distance | `cycles:camera:convergence_distance` | 1.95 | Distance of zero parallax, in scene units |
| Use Pole Merge | `cycles:camera:use_pole_merge` | Off | Fade the eye distance to 0 towards the camera's up and down poles |
| Pole Merge Start Angle, End Angle | `cycles:camera:pole_merge_angle_from`, `cycles:camera:pole_merge_angle_to` | 60, 75 | Angles above or below the horizon where the fade starts and where the eye distance is 0, in degrees |

Blender also offsets the noise pattern of each eye (seed per view): both eyes here use the same
seed unless their Seed render settings differ.

## Glass in front of the camera

The **Cycles Camera Glass LOP** (Tab > Cycles) puts a pane of glass in front of a camera, with rain
drops, frost and dirt. Connect it after the camera and set **Camera** to the camera prim. All
patterns are procedural, no image files are used. The three amounts can be mixed; with all of them at
0 the node adds nothing to the stage.

| Parameter | Default | Description |
|---|---|---|
| Camera | `/cameras/camera1` | Camera that looks through the glass. The glass is a child of it, with the name of the node |
| Distance | 0.1 | Distance of the glass from the camera, in scene units |
| Overscan | 1.5 | How far the glass continues outside the frame on each side, in widths of the frame. The default covers images up to 4 times as wide as high or as high as wide |
| Seed | 0 | Another arrangement of drops, frost and dirt |
| Rain Drops: Amount, Size | 0.5, 0.04 | How much of the glass has drops, and the width of a large drop as a part of the frame's width |
| Frost: Amount, Size | 0, 0.05 | How far the frost has grown from the edges of the frame to the middle, and the size of the ice feathers. Low amounts (0.25) are breath with a little ice at the edges, 1 is an iced window with a clearer middle |
| Dirt: Amount, Size, Color | 0, 0.05, brown | Smudges, dust and specks |

- **It follows the camera:** its movement, focal length, apertures, aperture offsets and projection,
  also when they are animated, and it stays sharp with motion blur. The drops keep their place and
  size in the frame, also during a zoom.
- **Near clipping:** the camera does not see anything closer than its Clipping Range. The Camera
  LOP's default is 1, so glass at 0.1 would be cut. The node then moves the glass just behind the
  near clipping and says so in a message. Nothing is missing in the image, only the depth of field of the
  glass depends on the distance. Lower the Clipping Range for closer glass.
- **Depth of field:** the glass blurs like any object at its distance. To focus on it, set the
  camera's Focus Distance to the distance of the glass.
- **Only camera rays see it:** it casts no shadows, blocks no light and is not in reflections. Every
  camera sees it, so another camera that looks at this one sees the pane too: use the node only for
  the camera you render, or turn the glass off for the other camera's render.
- Frost and dirt are lit by the lights of the scene, from both sides. In a dark scene they are dark.
- Sizes are relative to the camera's Horizontal Aperture. An image that is wider than the camera's
  aspect ratio shows more of the glass.
- Amounts and sizes can be animated, for example to let the frost grow. The drops do not run down
  the glass. An animated parameter leaves out the motion blur of a zoom on the glass.
- **Material Override** (clay renders): the glass is not rendered while the override is on, and comes
  back when it is turned off. The node marks the glass with `primvars:cycles:object:hide_on_material_override`.
- Karma renders nothing in place of the glass. Houdini's OpenGL viewport should not show it either: its
  purpose is `render` (*untested*).
- Panoramic cameras are not covered (the node warns). A camera inside an instance cannot have a glass.
  If the camera prim is invisible, so is the glass (the node warns).

**Render passes.** The drops and the frost bend the camera ray with a Ray Portal BSDF, which Cycles
treats like transparency. The ray stays a camera ray, so the scene behind is in the same passes as
without the glass (not in the transmission passes), and objects hidden from the camera stay hidden:

| Pass | With the glass |
|---|---|
| Alpha | The alpha of the scene, seen through the drops. Dirt, frost and the rims of the drops add the share of the light that they block |
| Depth, position, IDs (first sample) | The scene, bent by the drops. Under frost and dirt a pixel holds either the scene or the glass, by chance: the more they block, the more pixels have the glass |
| Normal, UV, vector (motion) | The scene. Where frost or dirt block more than the Alpha Threshold (0.5), the glass. Normals and UVs under frost and dirt are weaker by the share that they block |
| Cryptomatte | The scene, and the glass with the share that it blocks |
| Refracted Cryptomatte | The same, but the background seen through the glass has the ID of the glass. The normal layers see through the glass already: use those |

For clean data passes, render them separately with the three amounts at 0: that is the scene without
the glass.

**Bounce limits:** the glass uses one of the **Transparent** bounces of the render settings, whatever is
on it. With a limit of 0 or 1 the surfaces behind the glass are black. A scene that needs all of
its transparent bounces (hair cards, leaves) needs one more.

**Noise:** frost and smudges blur what is behind them with random directions. Small bright lamps behind
them need more samples or a denoiser.

## Limits

- Changing a Cycles camera setting while the viewport renders does not update the render yet:
  restart the render (viewport display options, or toggle the renderer) to see it.
- Perspective stereo is not exposed (only Spherical Stereo, above). The dicing camera is a render setting
  (Subdivision > Dicing Camera, see [render-settings.md](render-settings.md)).
- Lens distortion and split diopter (USD 26 camera schemas) are ignored.
- In the free viewport camera (not looking through a camera prim) the Cycles settings and the
  exposure do not apply.
