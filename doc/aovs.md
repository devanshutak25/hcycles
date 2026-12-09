# AOVs and render passes

Every image Cycles writes besides the beauty is a USD **render var**: a prim under the render
settings that names its source (a Cycles pass, a light path expression, a primvar, ...). The
**Cycles Render Settings LOP** creates these render vars for you from toggles laid out like
Blender's View Layer Passes. You can also author render vars yourself, or render the AOVs of a
Karma Render Settings LOP with Cycles.

All render vars of a render product go into one multi-layer EXR by default, or into one image per
render var with **Split Render Product by Render Var**.

## Passes on the Cycles Render Settings LOP

The **AOVs** tab of the Cycles Render Settings LOP has these sections. Each toggle adds one or
more render vars to the render product; the beauty (`color`, RGBA) is always rendered.

### Data

| Toggle | Render var | Cycles pass | Contents |
|---|---|---|---|
| Include > Z | `Depth` | `depth` | Distance from the camera, in stage units |
| Include > Mist | `Mist` | `mist` | Mist factor 0..1, shaped by Passes > Mist Pass in the render settings |
| Include > Position | `Position` | `position` | World position, in stage units |
| Include > Normal | `Normal` | `normal` | World space shading normal |
| Include > Vector | `Vector` | `motion` | Motion vectors in pixels, to the previous and next frame (see [motion-blur.md](motion-blur.md#the-vector-pass)). In the viewport, like Blender's, it is the interactive motion pass: the motion since the previous viewport update, so authored motion and velocities are ignored and a still scene reads 0 |
| Include > UV | `UV` | `uv` | The default UV map |
| Include > Denoising Data | `Denoising Normal`, `Denoising Albedo`, `Denoising Depth` | `denoising_normal`, `denoising_albedo`, `denoising_depth` | The guiding passes used by denoisers, for denoising in compositing |
| Indexes > Object Index | `IndexOB` | `object_id` | The object's **Pass Index** (Render Geometry Settings LOP, see [objects.md](objects.md#relations)), 0 when not set |
| Indexes > Material Index | `IndexMA` | `material_id` | The material's **Pass Index** (`config:cycles:pass_id`, see [materials.md](materials.md)), 0 when not set |
| Debug > Sample Count | `Debug Sample Count` | `sample_count` | Samples taken per pixel as a fraction of the render's samples, 0..1 (useful with adaptive sampling) |
| Debug > Render Time | `Debug Render Time` | `render_time` | Render time per pixel in milliseconds. CPU only, like Blender's: 0 where the GPU renders (Cycles warns once) |
| Debug > Ray Count | `Debug Ray Count` | `ray_count` | Rays traced for the pixel: camera, bounce and transparent rays, and the shadow and AO rays of light sampling. A cost heatmap that works on the CPU and the GPU |
| Debug > Indirect Ray Count | `Debug Indirect Ray Count` | `indirect_ray_count` | Bounce rays traced for the pixel: every ray after the camera ray and its transparent continuations, without shadow rays |

The render time and ray counts are sums over the pixel's samples, not averages (like Blender's
render time pass): with adaptive sampling they show where the samples went. Divide by the
samples of the pixel (Sample Count times the render's samples) for a value per sample, or use
Karma's sources below, which are per sample. The ray
counts leave out the steps of subsurface random walks, the AO, Bevel and Raycast
shader nodes, shadow linking's extra light rays, and the repeated intersections of a shadow ray
through many transparent surfaces.

The Z, Index, Normal, UV and Vector passes only see surfaces whose alpha is at least the
**Alpha Threshold** (render settings, Passes panel, default 0.5).

### Light

These are Blender's light passes, with Blender's EXR names. As in Blender, the Direct and Indirect
passes hold the light without the surface color; multiply them with the Color pass to rebuild the
contribution. husk converts every color render var to the output color space on its own, so
(Direct + Indirect) x Color adds up exactly only in scene linear: to recombine the passes from the
file, author the light and color render vars as `float3` (not `color3f`). A `CL` (visible lights)
render var takes the lights the camera sees directly out of Emission.

The Volume toggles Scatter, Transmit and Majorant (`VolumeScatter`, `VolumeTransmit`,
`VolumeMajorant`; Cycles passes `volume_scatter`, `volume_transmit`, `volume_majorant`) are
Blender's debug passes of volume rendering (guiding scatter and transmit estimates, the majorant
of null scattering), one float each.

| Row | Direct | Indirect | Color |
|---|---|---|---|
| Diffuse | `DiffDir` (`diffuse_direct`) | `DiffInd` (`diffuse_indirect`) | `DiffCol` (`diffuse_color`) |
| Glossy | `GlossDir` (`glossy_direct`) | `GlossInd` (`glossy_indirect`) | `GlossCol` (`glossy_color`) |
| Transmission | `TransDir` (`transmission_direct`) | `TransInd` (`transmission_indirect`) | `TransCol` (`transmission_color`) |
| Volume | `VolumeDir` (`volume_direct`) | `VolumeInd` (`volume_indirect`) | |

| Other | Render var | Cycles pass | Contents |
|---|---|---|---|
| Emission | `Emit` | `emission` | Light emitted by surfaces seen directly |
| Environment | `Env` | `background` | The world background seen directly |
| Ambient Occlusion | `AO` | `ao` | Ambient occlusion |
| Shadow Catcher | `Shadow Catcher` | `shadow_catcher` | Shadows and reflections on shadow catcher objects (see [objects.md](objects.md)). Like in Blender, without this pass final renders composite the shadows into the beauty (approximate shadow catcher: into its alpha with a transparent background, over the background otherwise); with it the beauty leaves them out. The viewport always composites them. An authored `cycles:film:use_approximate_shadow_catcher` is ignored. A shadow catcher the camera does not see catches nothing: when it is the only one, the Shadow Catcher pass (and `shadow_catcher_matte`) stays 0, where Blender gives the matte the beauty |

### Light Path Expressions

These toggles create render vars with the names and light path expressions of Karma's AOVs, so
comps built for Karma find the images they expect. Cycles renders any light path expression
(source type `lpe`, or an `lpe:` render var name) in Karma's syntax: the events `C`, `R`/`T` with
`D`/`G`, `V`, `L` (lights, geometry lights, the dome), `O` (other emissive objects), `B` and `A`
(see below), tags (`<L.'key'>`, `C<RD>'wall'.*L`: the Karma LPE tag or Cycles Light Group of
lights and objects), the BSDF labels `coat` and `sss`, `.`, `*`, `+`, `[...]`, `<...>`, `!`, and
the `unoccluded;`, `shadow;` and `holdout;` prefixes. Unlike Blender's light passes, these include
the surface color (albedo), like Karma's. `C.*[LO]` is the beauty; `CL` and `CO` are Cycles
passes, see below.

| Row | Toggle | Render var | Expression |
|---|---|---|---|
| Beauty | Unshadowed / Shadow | `beautyunshadowed`, `shadow` | `unoccluded;C.*[LO]`, `shadow;C.*[LO]` |
| Diffuse | Combined / Direct / Indirect | `combineddiffuse`, `directdiffuse`, `indirectdiffuse` | `C<RD>.*L`, `C<RD>L`, `C<RD>.+L` |
| Diffuse Unshadowed | Combined / Direct / Indirect | `combineddiffuseunshadowed`, `directdiffuseunshadowed`, `indirectdiffuseunshadowed` | `unoccluded;C<RD>.*L`, `unoccluded;C<RD>L`, `unoccluded;C<RD>.+L` |
| Diffuse Shadow | Combined / Direct / Indirect | `combineddiffuseshadow`, `directdiffuseshadow`, `indirectdiffuseshadow` | `shadow;C<RD>.*L`, `shadow;C<RD>L`, `shadow;C<RD>.+L` |
| Glossy Reflection | Combined / Direct / Indirect | `combinedglossyreflection`, `directglossyreflection`, `indirectglossyreflection` | `C<RG>.*L`, `C<RG>L`, `C<RG>.+L` |
| Glossy Reflection | Albedo | `albedoglossyreflection` | `C<RG>A` |
| Glossy Transmission | Combined | `glossytransmission` | `C<TG>.*L` |
| Glossy Transmission | Albedo | `albedoglossytransmission` | `C<TG>A` |
| Glossy Transmission | Alpha | `alphatransmission` | `!C<TG>*B` |
| Volume | Combined / Direct / Indirect | `combinedvolume`, `directvolume`, `indirectvolume` | `CV.*L`, `CVL`, `CV.+L` |
| Emission | Combined / Direct / Indirect | `combinedemission`, `directemission`, `indirectemission` | `C.*O`, `CO`, `C.+O` |
| Albedo | Diffuse / Transmitted Diffuse | `albedo`, `albedotransmitteddiffuse` | `CDA`, `C<TG>*DA` |
| Other | Visible Lights | `visiblelights` | `CL` |
| Other | SSS | `sss` | `C<TD>.*L` |
| Other | Coat | `coat` | `C<...'coat'>.*L` |
| Other | Holdout | `holdout` | `holdout;C.*[LO]` |

The names and expressions are the Karma Render Settings LOP's (`husd/karmautils.py`), and for
Holdout, Alpha and the albedos, Karma's Additional Render Vars presets and its LPE documentation.

**Split per LPE Tag** (a collapsible folder in this section) works like Karma's: each AOV Karma
splits has its own toggle with Karma's parameter name (`<aov>perlpe`, for example
`combineddiffuseperlpe`; all above except the albedos, emission, Alpha and Holdout), and **Split
All per LPE Tag** splits every enabled one. A split AOV gets a render var per light tag,
`<AOV>_<tag>`, with the light event `L` (or `[LO]`) replaced by `<L.'tag'>`, and for all but the
Diffuse Shadow row and Visible Lights also `<AOV>_emission`, with `O` for the light (the emissive
objects). The beauty toggle (`beautyperlpe`) gives Karma's `C_<tag>` (`C.*<L.'tag'>`) and
`C_emission` (`C.*O`). The tags are the Karma LPE Tags (`inputs:karma:light:lpetag`) of the
visible lights above the node, sorted by name, without the ones matching **Omit LPE Tags** when it
is on; **LPE Tag AOV Limit** (default 100, as Karma's; 0 = all) keeps the first ones and warns on
the node about the rest (Karma drops them silently).

`CO` is Karma's: the emission of objects seen directly, without the lights. Lights the camera sees
(Render Light Geometry on), geometry lights (Geometry Light LOP) and a dome the camera sees are
Karma's `CL` (also `C<L>`; `C<O>` is `CO`), which Cycles renders from its `visible_lights` pass:
`C` = `CL` + `CO`. A transparent film background is in neither. Blender's Emission pass (`Emit`)
still holds the lights the camera sees unless `CO` or `CL` is rendered. A `CO` render var without
`CL` adds an unwritten-to-disk visible lights pass so that `CO` leaves the lights out: one more
3-channel buffer and a write per sample where the camera sees a light.

Events and prefixes beyond the light events:
- `B` is a ray that leaves the scene, after any number of events. Its value is the path's
  throughput (the coverage), not the background color; the dome itself stays `L`. Karma's
  alpha planes use it, for example `!C<TG>*B` (Alpha, `alphatransmission`).
- `A` and `B` reach only the expressions that name them, as in Karma: `C<RD>.*` is the same as
  `C<RD>.*[LO]` and `C.*` the beauty; `C<RD>.*A` or `C.*B` take the albedos or the coverage.
- `!X` is `1 - X` per color channel, not clamped (an emissive object gives negative values). The
  alpha of a color4 render var is the beauty's coverage, inverted for `!` expressions.
- `A` (albedo) is written at every scatter event: the albedo of the lobe class (as Cycles'
  diffuse, glossy and transmission Color passes) times the path's throughput so far. `CDA`,
  `C[DV]A`, `C<RD>A`, `C<RG>A`, `C<TG>A` and `C<TG>*DA` are light path expressions like any other
  (no longer the Color passes). Volume `VA` is the scattering albedo times the volume's coverage.
  Subsurface scattering is one `TD` event; its albedo is Cycles' subsurface color, which differs
  from Karma's MaterialX subsurface albedo. Unlike Karma, the specular lobe of a UsdPreviewSurface
  does not also appear in `C<TG>A`.
- `holdout;X` is the lighting of holdout objects as if they were normal objects: Holdout Mode
  Background (Cycles shadow catcher) and Matte (Cycles holdout), camera hits only. Prefixes
  combine (`holdout;unoccluded;`, `holdout;shadow;`); `holdouts;` is the same as `holdout;`. The
  alpha of a color4 `holdout;` render var is the holdout coverage, as in Karma. Karma's holdout
  shadow (`holdouts;shadow;CDL`) is rendered by the expression engine too (no longer the Shadow
  Catcher pass); Add Holdout Shadows To Beauty is unchanged.
- BSDF labels, as in Karma 22 (also for MaterialX): `coat` (the coat of Principled, OpenPBR and
  standard_surface) and `sss` (subsurface scattering, one `TD` event). The label goes in the 4th
  slot of an event: `C<...'coat'>.*[LO]` or `C<RG.'coat'>.*[LO]`; the 3rd slot is the object or
  light tag (`<RG'key''coat'>`). Albedo works with labels too (`C<RG.'coat'>A`, `C<TD.'sss'>A`).

Limits of the expressions:
- No `S` (specular) event: sharp mirrors and glass are `G`, as in Karma, so `<TS>`, `<RS>` and
  `CSL` never match and render black, as in Karma (Cycles also warns). Subsurface scattering is
  one `TD` event, entry and exit together, as in Karma.
- Expressions that do not parse render black, with a warning.
- `unoccluded;X` is the light as if nothing cast shadows; in shadows it is noisier than X (only
  light samples see a light behind a blocker). `shadow;X` is Karma's `1 - X / unoccluded;X` per
  color channel: 0 where lit, 1 in full shadow, 0 where nothing is lit.
- Each distinct expression is one more 3-channel image in memory (12 bytes per pixel) and a little
  render time; render vars with the same expression share it (a `shadow;` render var takes two).
  The first one also takes about 120 MB of GPU memory for the path state. On a simple OptiX scene
  25 expressions cost about 13 % path tracing time and 100 about 25 %; on the CPU about 5 %.
  While husk renders, the render vars other than the beauty are updated less often (their readback
  takes at most about 5 % of the render time); the beauty updates every time, and the final image
  has all render vars. All render vars of an update are read in one pass over the render buffers,
  which NVIDIA GPUs (CUDA, OptiX) copy into page-locked host memory (about twice as fast as
  pageable memory).
- `C.*[LO]` reads the beauty's pass: with denoising on it is denoised like the beauty, also
  without a denoise request of its own (Karma writes it noisy unless it is denoised).
- Spaces in an expression are ignored outside quoted tags (Karma rejects them), so `C <RD> L` is
  `C<RD>L`.
- At most 256 distinct expressions per render (by expression, sorted): the ones above render black.
- A render var whose expression does not parse, uses an unsupported part, can never match a light
  path, or is above the limit renders black, with one warning naming the render var and the
  reason (in the render stats and the Houdini console; `husk` prints it in its log). It takes no
  memory or render time.
- In the viewport, any expression can be shown from the Render Outputs menu, and switching between
  expressions and the beauty while rendering restarts the render with the new one. On the GPU, the
  first expression shown can reload the render kernels once.

### Custom LPEs

**Custom LPEs** (a collapsible folder at the top of Light Path Expressions) adds render vars with
any light path expression, one per row: on / off, **Name**, **Expression**, **Type** (Color, Color
with Alpha, Float) and **Split per LPE Tag**. They come last, after every other render var of the
node (Karma's toggles and their splits, Cryptomatte, shader and primvar AOVs, light groups, the bake
render var): a row, or one of its split render vars, whose name (or prim name) another render var
took is skipped with a node warning, and the other render var stays.

- **Name** and **Expression** have menus of every preset row. Picking a name also sets its
  expression, type and split; picking an expression sets only the expression.
- **Expression** is checked as you edit it (status bar) and when the node cooks (node warning) by
  the delegate's own parser and compiler, the ones the render uses: an expression it cannot render
  ("parse error: ...", "it can never match a light path", an unknown prefix) would be black.
  It also names two expressions that OSL's parser compiles, but not as they read: `|` joins only
  the two elements next to it (`C[LO]|C.[LO]` is `C([LO]|C).[LO]`, black), and an expression that
  starts with a group ends with it (`(C<RD>L)|(C<RG>L)` is `C<RD>L`). Write a choice of single
  events in a group (`C(<RD>|<RG>)L`) or a repetition (`C.{0,1}[LO]`). The render warns about them
  too.
- **Split per LPE Tag** uses the tags of the Split per LPE Tag folder (the same Omit LPE Tags and
  limit): `<name>_<tag>` with `[LO]` (or a last `L`) as `<L.'tag'>`, and with `[LO]` also
  `<name>_emission` with `O`. These add up to the row when every visible light has a tag (as in
  Karma, light without a tag is in none of them).
- **Preset Pack** + **Add** appends a pack's rows (names the list has are skipped). **Save as
  Pack...** writes the enabled rows to `$HOUDINI_USER_PREF_DIR/lpe_presets/<name>.json`.

Packs are JSON files in the `lpe_presets` folder of any `HOUDINI_PATH` entry; a pack found earlier
on the path replaces a later one of the same name, so a studio can replace a shipped pack:

```json
{"name": "My Pack", "description": "...",
 "lpes": [{"name": "diffuse_direct", "expr": "C<RD>[LO]", "type": "color3f", "split": false}]}
```

| Pack | Rows |
|---|---|
| Lighting Breakdown | Arnold's names: `diffuse_`, `specular_` (without the coat), `coat_`, `transmission_`, `sss_`, `volume_` + `direct` / `indirect`, `emission` (`CO`), `background` (`CL`: the dome and the lights seen directly) |
| Lighting Breakdown per Light Tag | `diffuse`, `specular`, `coat`, `transmission`, `sss`, `volume` split per light tag, `emission`, `background` |
| RenderMan Names | `directDiffuse`, `indirectDiffuse`, `directSpecular`, `indirectSpecular`, `subsurface`, `transmissive`, `directVolume`, `indirectVolume`, `emissive` |
| Redshift Names | `DiffuseLighting`, `GI`, `SpecularLighting`, `Reflections`, `Refractions`, `SSS`, `VolumeLighting`, `Emission`, `Background` |
| V-Ray Names | `VRayLighting`, `VRayGlobalIllumination`, `VRaySpecular`, `VRayReflection`, `VRayRefraction`, `VRaySSS2`, `VRayAtmosphere`, `VRaySelfIllumination` |
| Utility | `albedo_` per lobe, `direct`, `indirect`, `shadow`, `unshadowed`, `alpha_transmission` |

Each pack but Utility adds up to the beauty (`C.*[LO]`): the first event after the camera is none
(`CO`, `CL`), a reflection or transmission, diffuse or glossy (`<RD>`, `<RG>`, `<TD>`, `<TG>`; the
coat is a glossy reflection, so `<RG.[^'coat']>` and `<RG.'coat'>` split it), or a volume (`V`).
`<TD>` is subsurface scattering and translucency. Utility's `direct` + `indirect` add up to the
beauty too.

### Cryptomatte

| Parameter | Default | Description |
|---|---|---|
| Include > Object | Off | Cryptomatte of objects, named after their prim paths |
| Include > Material | Off | Cryptomatte of materials, named after the material prim paths |
| Include > Asset | Off | Cryptomatte of assets: the parent prim path of each object |
| Levels | 6 | Number of objects, materials or assets per pixel that can be separated |

Each render var holds two levels, so the default of 6 levels writes three render vars per layer:
`CryptoObject00`, `CryptoObject01`, `CryptoObject02` (and the same for `CryptoMaterial` and
`CryptoAsset`). This is the standard Cryptomatte layout; compositing tools read all of them
together. Raise Levels when many small objects overlap in a pixel (hair, foliage, motion blur).

The Cryptomatte metadata (layer names, hash type, conversion and the manifest of names) is written
into the EXR header by `husk`, so Nuke's and other Cryptomatte tools can pick objects by name.
Write Cryptomatte to EXR; other formats cannot hold the metadata.

The manifests list only names that can appear in the image: lights and the world write no
Cryptomatte, so light prims are not in the object and asset manifests, and the material manifest
has only the materials of the rendered geometry (Cycles' `default_surface` stands for geometry
without a material).

The Cryptomatte COP's picker (its viewer state, entered with Enter over the viewer) needs the
manifest as a layer property. Houdini sets it only on layers loaded from an EXR file (File COP,
Source File). Layers from the Solaris viewport (Slap Comp Import COP) and from a Live Render LOP
carry no manifest with any renderer, Karma included, so the picker shows "Layer is not a valid
cryptomatte !" there (the Cryptomatte COP help says so). With these layers, type the prim paths
into the Cryptomatte COP's Selection (for example `/World/geo/sphere1`): the COP hashes the names
itself, so the mask works without a manifest. Wildcards, Populate Selection from Manifest and the
picker need a rendered EXR, or with a Live Render the **Cycles Cryptomatte Properties** COP (Tab
menu > Cycles): a Live Render of Cycles has the Cryptomatte layers, and their metadata inside the
`OpenEXR:husk:render_stats` layer property. Wire that COP between the first Cryptomatte layer
(`CryptoObject00`, `CryptoMaterial00` or `CryptoAsset00`) and the first input of the Cryptomatte
COP: it copies the `cryptomatte/*` entries into layer properties, and the picker works. The Slap
Comp Import COP has no render stats, so nothing can help there.

Use the Cryptomatte toggles of the Cycles Render Settings LOP. The Cryptomatte render vars of the
Karma Render Settings LOP use Karma-specific sources and do not produce Cryptomatte with Cycles.

The Cryptomatte, Position, Normal, UV, Vector and denoising normal render vars are authored with
float data types (not color types). This keeps `husk` from converting them from the OpenColorIO
`scene_linear` role to the output color space, which would break the IDs with ACEScg
configurations.

### Shader AOV

The **AOVs** list writes the values of **AOV Output** shader nodes. Add an entry per AOV, with the
same **Name** as the AOV Output node and its **Type** (Color or Value). Materials without that AOV
write black (color) or 0 (value). See [materials.md](materials.md#aov-output-node).

### Primvar AOV

The **Primvars** list writes a primvar of the geometry to an image, without changing any material:
every material and the default shader write it. Give the primvar name (for example `Cd` or a custom
attribute) and its type (Color or Value). Primvar names follow the same rules as in shaders,
including Houdini's names (see [objects.md](objects.md#primvars-in-shaders)). Adding, removing or
changing primvar AOVs updates the render without a restart.

A render var with source type `primvar` (or a source name starting with `primvars:`) does the same
when you author render vars yourself.

### Outlines

With **Outlines** on (Cycles Render Settings LOP, see
[render-settings.md](render-settings.md#outlines), or Karma's Outlines settings), every material
writes the lines to shader AOVs. Add a render var for each one you want, with the AOV name as its
source name (source type `raw`, see [Authoring render vars yourself](#authoring-render-vars-yourself)):

| AOV | Written | Contents |
|---|---|---|
| `outline` | always with Outlines on | All lines after Intensity and Fit Min / Fit Max: as a color render var the line color times the line, as a float render var the line (0..1, like Karma's: 0.5 on a straight edge) |
| `outline_contour` | with Line Types to AOVs | Contour lines (silhouettes and overlaps), 0..1 |
| `outline_crease` | with Line Types to AOVs | Crease lines (hard edges), 0..1 |
| `outline_depth` | with Line Types to AOVs | Depth lines (folds over a far surface), 0..1 |
| `export_outline_id` | with Debug AOVs | The id of the shading point (the material's `export_outline_id`, else the object's automatic id: a random value per object, like Karma's) |
| `export_outline_thickness` | with Debug AOVs | The material's `export_outline_thickness`, else the outline radius of the shading point (Karma's) |
| `export_outline_color` | with Debug AOVs | The line color of the material (`export_outline_color`, else Outlines Color) |

With Apply to Beauty off, the lines are only in these AOVs, so they can be composited later.
Materials without outlines (world, lights, volume-only materials) write 0. OSL writes 0 (Cycles' OSL
writes no AOV outputs; on the CPU the lines are still drawn in the beauty).

### Light Groups

The **Light Groups** list renders one image per light group, with Blender's name
`Combined_<name>`: the light of all lights, emissive objects and the dome light whose
**Light Group** is `<name>`. Set the light group on the Cycles tab of the Light LOP (lights and the
dome light, see [lights.md](lights.md#light-group)) or of the Render Geometry Settings LOP
(emissive objects, see [objects.md](objects.md#shading--light-group)), then add the same name
here. Lights and objects without a light group (or Karma LPE tag, see
[Karma's AOVs](#karmas-aovs)) are in none of these images.

**Light Group per Light** (toggle above the list) sets up a light mix in one click, like V-Ray's
or Corona's LightMix: every light without a Light Group gets its own group named after the light
prim, dome lights go into `Environment`, and every other object without a group (the emissive
ones are the ones that matter) into `Rest`, with a `Combined_<name>` render var for each group.
Lights and objects that already have a group keep it, and lights with a group get its render var.
The groups of all lights then add up to the beauty. Notes:

- Only lights above the Cycles Render Settings LOP in the network are found.
- Lights inside instanceable prims are found; those without a group cannot get one (instance
  proxies cannot be edited) and a warning names them. Their light is in no group.
- Lights with the same name under different parents share one group; a warning names them.
- The warnings show on the node inside the LOP (`aovs`), not on the LOP itself.

Light group images are written noisy unless **Denoise Light Groups** (toggle above the list) is
on: with Denoise on, each light group image is then denoised like the beauty (see
[Denoising and passes](#denoising-and-passes)). Lights and objects without a Light Group use their
Karma LPE tag as their light group (see [Karma's AOVs](#karmas-aovs)).

### Split Render Product by Render Var

With **Split Render Product by Render Var** on, the LOP creates one render product per render var,
named `renderproduct_<AOV>`, and each writes its own image: the Output Picture with `_<AOV>` added
before the extension, for example `shot.0001_DiffDir.exr`. This works like the same option of the
Karma Render Settings LOP.

## Render passes

USD **render pass** prims (`UsdRenderPass`, for example from Houdini's Render Pass LOP) work with
Cycles: render one with `husk --pass <name>` or pick it in the viewport's Render Pass menu. Like
for Karma, the pass's collections choose what renders:

| Pass collection | Effect in Cycles |
|---|---|
| `prune` | The prims are removed from the render |
| `renderVisibility` | Geometry and lights not in it are invisible |
| `cameraVisibility` | Geometry not in it is hidden from the camera (Camera ray visibility off), but still casts shadows and shows in reflections |
| `matte` | Geometry in it is a holdout (zero alpha), like Karma's matte objects |

The pass's `renderSource` gives the render settings, as husk always does. Collections with
`includeRoot`, include and exclude lists or membership expressions work. Checked with `husk --pass`
on OptiX and the CPU; the viewport's Render Pass menu is *untested*.

Limits: geometry inside instanceable prims (native instances) ignores the visibility, camera
visibility and matte collections; it is neither hidden nor matted per instance. Point instancer
prototypes match by their prototype path.

## Authoring render vars yourself

Render vars created with Houdini's Render Var LOP, or written into a USD file, work as long as their
source is one Cycles knows:

| Source name | Source type | Result |
|---|---|---|
| `color`, `depth`, `normal`, `primId`, `instanceId` | `raw` | Hydra's standard AOVs: beauty, depth, normal, and the Hydra prim and instance IDs (Houdini's viewport picks with them). The IDs are written by every shader, so they are not exact on anti-aliased object edges |
| A Cycles pass name, for example `diffuse_direct`, `mist`, `ao`, `shadow_catcher`, `emission`, `background`, `denoising_albedo` | `raw` | That Cycles pass, with a format that fits the pass. `denoising_backward_motion` and `denoising_specular_motion` work without a `motion` render var |
| A light path expression | `lpe` | Its light paths, with albedo (see [Light Path Expressions](#light-path-expressions)) |
| `CryptoObject00`, `CryptoMaterial01`, ... | `raw` | Cryptomatte ranks (two per render var) |
| `lightgroup:<name>` | `raw` | The light group `<name>` |
| A primvar name, or `primvars:<name>` | `primvar` | Primvar AOV |
| Any other name | `raw` | Shader AOV written by AOV Output nodes of that name |

Data passes should use float data types (`float`, `float3`, `float4`) rather than color types, for
the color conversion reason given under [Cryptomatte](#cryptomatte). When writing with `husk`, set
`driver:parameters:aov:husk:name` on the render var for the layer name; the Cycles Render
Settings LOP does this for you.

## Karma's AOVs

If a **Karma Render Settings LOP** with AOVs is the stage's render settings, Cycles renders as many
of its render vars as it can:

| Karma AOV source | Cycles pass |
|---|---|
| `ray:hitP` | Position |
| `ray:hitPz` | Depth |
| `ray:hitN` | Normal: the Cycles Normal pass, bumped and normal-mapped and flipped toward the camera, unlike Karma's smooth `N` and `ray:hitN_camera` (which can differ on back faces and bumped surfaces) |
| `ray:primid` | Polygon index of meshes, like Karma. The background, and curves and points (Karma: the curve or point index), are -1, also in float images (the Karma LOP's format for it). Karma writes 0 for the background, the same as polygon 0. Pixels on polygon edges and silhouettes hold an average of the IDs, rounded |
| `ray:element` | Polygon index of meshes and instances like `ray:primid`, 0 for curves, points and the background, like Karma |
| `ray:hituv` | Face parameters, like Karma: (s, t) over quads from corner 0 (0, 0) to corner 2 (1, 1), the weights of vertex 1 and 2 on triangles, (0, position along the whole curve) on curves, 0 on points and the background. Exact on parallelogram quads, close on other quads; polygons with more than 4 sides get their own approximate parameters |
| `ray:objectid` | Object index (Hydra's per-gprim `primId`), -1 for the background. Karma's values are its own IDs, so they differ |
| `ray:motionvector` | Motion vectors from the Cycles Vector pass: the screen displacement in pixels (y up, z 0) from shutter open to close of the camera, like Karma. With Cycles Motion Blur off (when not set, it is on while the shutter is open: turn off Karma's Enable Motion Blur, `disableMotionBlur`) the image renders sharp like Karma's Image Blur off and Cycles takes the motion from the previous and next frame, so motion that changes speed within a frame differs from Karma's. With motion blur on, the motion over the shutter (*untested*). Pixels on an edge hold the whole vector of the surface (Karma's hold it times the coverage) |
| `holdouts;shadow;CDL` (Add Holdout Shadows To Beauty) | Rendered by the light path expression engine, like `shadow;` expressions: how much of the light the shadow takes from holdout (Background and Matte) objects, for each color channel. With the Karma LOP's toggle the beauty alpha keeps the shadows too (Cycles' approximate shadow catcher, at Holdout Shadow Alpha 1). Karma's full shadow is 0.993, not 1. The per-tag form and the other `holdout;` expressions work too, see [Light Path Expressions](#light-path-expressions) |
| `ray:hitdist` | Distance (stage units) from the camera to the hit, also in front of the near clip plane where Cycles starts camera rays. Depth of field (the lens offset) is ignored |
| `ray:direction` | Camera ray direction (world space). Like the other geometry values below, it sums the transparent surfaces the ray passes (length 2 behind one): normalize it if needed |
| `st` | UV |
| `AO` | Ambient occlusion |
| `ray:pixelsamples` (Primary Samples) | Sample count, as Karma's number of samples per pixel |
| `stat:cputime` (CPU Time) | Render Time per sample, like Karma's: milliseconds, divided by the samples of the pixel. CPU only: 0 where the GPU renders |
| `stat:indirectraycount` (Indirect Ray Count) | Indirect Ray Count per sample, like Karma's: the bounce rays of the pixel divided by its samples. Karma splits its secondary rays differently, so the values differ from Karma's (at diffuse limit 2, a diffuse floor under a ceiling: Karma 1.8, Cycles 1.3) |
| Light path expressions: the component AOVs, Per LPE Tag splits (`C.*<L.'tag'>`, `C<RD>.*<L.'tag'>`, `_emission`), unshadowed and shadow | Rendered as Karma's, see [Light Path Expressions](#light-path-expressions). Lights and objects without a Cycles Light Group use their Karma LPE tag (`inputs:karma:light:lpetag`, `primvars:karma:object:lpetag`) as their tag (spaces in the tag are kept); a geometry light uses its Karma tag only when the object has no Cycles light group |
| `ray:hitNg`, `ray:hitN_facing`, `ray:hitNg_facing` | Geometric normal; shading or geometric normal flipped toward the camera |
| `ray:hitN_facingratio`, `ray:hitNg_facingratio` | Facing ratio: `abs(dot(N, I))` of the shading or geometric normal |
| `ray:hitP_camera`, `ray:hitN_camera`, `ray:hitNg_camera` | Position (stage units) and normals in camera space, -Z forward like USD cameras. Perspective and orthographic cameras only: with a panoramic camera (Cycles tab of the Camera LOP) the values are rotated |

The geometry values (`Ng`, facing ratios, camera space, `ray:primid`, `ray:element`,
`ray:hituv`, `ray:hitdist`, `ray:direction`) are not Cycles passes: every material and
the default shader compute them with shader nodes and write them to a shader AOV, like the primvar
AOVs. Like other shader AOVs they hold the sum of the surfaces the camera ray passes, up to the
first one whose alpha is at or above the Alpha Threshold: a transparent surface in front adds its
values to the opaque one behind it. The background (world) writes 0, like Karma.

Other Karma AOVs (velocity) have no Cycles pass and render black. Karma's Cryptomatte render vars do not work with Cycles.

When both a Karma and a Cycles Render Settings LOP are in the chain, the Cycles LOP's
**Set as Default Render Settings Prim** makes sure `husk`, ROPs and TOPs use the Cycles settings.

## AOVs in the viewport

Every render var of the viewport's render settings appears in the viewport's **Render Outputs**
menu (the AOV menu of the viewer), so you can look at any pass while you work. Cycles renders the
displayed AOV with every update. To keep the viewport responsive, the AOVs that are not displayed
(depth, IDs and the inputs of slap comps) are refreshed about 0.25 seconds after a change and then
once per second; final renders write all of them completely.

In the viewport the depth AOV is the camera distance in Houdini's linear depth style, like Karma's
(0 for the background): Houdini projects it to draw guides, handles and the grid over the render,
also with a dome light. Files rendered with `husk` keep the camera distance in stage units, with
1e10 for the background.

## Viewport light mix

Balance the light groups while the viewport renders, like V-Ray's or Corona's LightMix. In the
viewer's **Display Options > Cycles > AOVs > Viewport Light Mix** (also the **Light Mix** button of
the viewport toolbar), or in the [Cycles Light Mixer](#cycles-light-mixer-panel) pane tab:

- **Light Mix** turns it on. The viewport then also renders every light group of the scene (one
  noisy pass per group, at most 16) and shows the beauty plus *(weight - 1)* times each group, so
  all weights 1 is the beauty. Turning it on or off restarts the render once.
- **Weights** scales the groups, as `<group>=<weight>` separated by spaces, for example
  `key=1.5 fill=0.4 Environment=0.8`. Groups not listed keep weight 1. A change shows at once,
  also once the render has finished, by remixing the last render. Half a second after the last
  change the lights render with the weights (one restart), so the image is clean again, denoised
  too. Groups that also hold objects (emissive objects, `Rest`) stay remixed: an object's emission
  has no strength to scale. Raising a group from 0 shows after that restart (a group at 0 has no
  light to remix). Names the scene has no group of, and entries that are not
  `<group>=<number>`, are warned about in the console.

Notes:

- Only light in a group is scaled: lights and objects without a Light Group (or Karma LPE tag)
  stay as they are. The mix does not make groups by itself: turn on **Light Group per Light** on
  the Cycles Render Settings LOP (see [Light Groups](#light-groups)) to give every light a group.
- With **Denoise** on, the beauty is denoised but the light groups are not: while you edit, a
  weight other than 1 adds that group's noise back into the image (a weight of 2 adds the group's
  noise once more). The restart after the edits gives the lights the weights and a clean
  denoised image; groups that hold objects keep their noise. Bake the mix for final renders.
- The groups are read back from the render on every viewport update (twice a second with more
  than 4 groups), which costs CPU time and about 4 floats per pixel per group of memory (about
  140 MB for 4 groups at 2048 x 1080).
- Viewport only. The settings are also on the Render Settings LOP's Cycles tab and the Cycles
  Render Settings LOP, where they only affect the viewport; `husk` ignores them.
- Set `HD_CYCLES_DEBUG_RESTART=1` to print every render restart: one per edit burst.
- *Untested in the Houdini viewer.*

### Cycles Light Mixer panel

The **Cycles Light Mixer** pane tab (**New Pane Tab Type > Cycles Light Mixer**) lists the light
groups of the stage the Solaris viewport shows, again whenever the stage changes (or with
**Refresh**). Each group has a weight slider (0 to 4, the number field goes higher), **M**
(mute: weight 0) and **S** (solo: only the soloed groups light the image). **Light Mix** turns
the mix on, **Reset** sets every weight back to 1.

Houdini cannot set display options from Python, so the panel sets the mix of the Cycles viewport
renders directly. The display options keep their own values: changing **Light Mix** or
**Weights** there replaces what the panel set, until the next edit in the panel. The panel needs
a Cycles viewport render in the session (it never loads the plugin itself). Groups whose names
hold spaces, commas or `=` cannot be weighted and are greyed out. *Untested in the Houdini
viewer.*

### Bake Light Mix

**Bake Light Mix** (Cycles > Lighting, in the Tab menu of LOPs and the viewer) writes the weights
onto the lights: it asks for the weights (paste them from the display options; they are prefilled
when a render settings prim authors them) and adds a Python LOP below the selected LOP that adds
*log2(weight)* to the **Exposure** of every light of each weighted group, dome lights included.
Exposure scales the light exactly for every light type and keeps the authored intensity. A
weight of 0 deactivates the lights of its group (no exposure gives 0). The weights stay on the
LOP (**Light Mix Weights**) for later edits; bypass or delete the LOP to undo the bake. Groups
that also hold objects (emissive objects, `Rest`), negative weights and groups with lights inside
instanceable prims cannot be baked and are named in a warning. Then set the viewport weights back
to 1 (clear **Weights**): the lights carry them now.

## Slap comps

- **husk:** put image filter list prims (made with the **Image Filter LOP**) into the **Image
  Filters** parameter of the Cycles Render Settings LOP. `husk` applies them to the rendered AOVs,
  like Karma's slap comps.
- **Copernicus:** the **Slap Comp Import** COP can read the render outputs of the Cycles viewport,
  including the color.

## Denoising and passes

With Denoise on, the beauty is denoised. The other passes are written as rendered; use the
Denoising Data passes to denoise them in compositing if needed.

Light group render vars (`lightgroup:<name>`), light path expression render vars and light pass
render vars are denoised too when they ask for it, with the same denoiser
(OpenImageDenoise or OptiX) and the beauty's albedo and normal guides. The light passes are the
diffuse, glossy, transmission and volume passes (direct, indirect and both: `diffuse_direct`,
`glossy_indirect`, `volume`, ...), `emission`, `background` (the environment) and
`visible_lights`. They ask for it this way:

- **Cycles:** the **Denoise Light Groups** toggle of the Cycles Render Settings LOP, or a render
  var setting `bool driver:parameters:aov:cycles:denoise = 1` on render vars you author. The
  setting also turns denoising off for a render var (`= 0`) that the Karma list names.
- **Karma:** the light group and light pass render vars named in the **Denoise AOVs** list of the Karma Render
  Settings LOP (the `aovs` of its denoise image filter in `karma:global:imagefilter`), by render
  var name or husk AOV name. With **Separate AOVs for Denoising**, the `<name>_denoise` copy is
  denoised and the original stays noisy.

Each light group and light pass is denoised on its own, so the denoised passes add up to the
denoised beauty closely but not exactly. A light pass without the color (Blender's
`diffuse_direct`, the lighting only) is denoised with the color kept and divided afterwards, so
silhouettes do not halo; the denoised pass has the same alpha as the noisy one. Two render vars of
one light group or light pass, one denoised and one not, get one image each. Light groups and light
passes stay noisy with DLSS or the denoiser upscale. Render vars that ask for denoising but are
neither the beauty, a light group nor a light pass (the data passes: depth, normal, position, UV,
IDs, Cryptomatte, motion vectors, the color passes, AO and shader AOVs) are written noisy, with a
warning in the husk output and the render stats (`cyclesWarnings`). The beauty is always denoised
with Denoise on, also when the Karma list leaves it out.
