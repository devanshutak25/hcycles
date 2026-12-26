# AOVs and render passes

Every image Cycles writes besides the beauty is a USD **render var**: a prim under the render
settings that names its source (a Cycles pass, a light path expression, a primvar, ...). The
**Cycles Render Settings LOP** creates these render vars for you from toggles laid out like the
AOVs of Karma's Render Settings LOP. You can also author render vars yourself, or render the AOVs of a
Karma Render Settings LOP with Cycles.

All render vars of a render product go into one multi-layer EXR by default, or into one image per
render var with **Split Render Product by Render Var**.

## Passes on the Cycles Render Settings LOP

The **AOVs** tab of the Cycles Render Settings LOP is laid out like the AOVs of Karma's Render
Settings LOP: one AOV per row with Karma's label (the Cycles name is in the parameter help), in
Karma's sections, and Karma's **Split per LPE Tag** toggle beside each AOV Karma splits. Each toggle
adds one or more render vars to the render product; the beauty (`color`, RGBA) is always rendered.

At the top of the tab:

- **AOVs Enabled**: how many AOV toggles, Cryptomatte layers, Extra Render Vars and light groups
  are on (not the beauty nor the split render vars). Each is a render pass the viewport renders
  too; above 24 a note says so.
- **Quick Select** replaces the selection of AOV toggles (sections, Cryptomatte, Advanced > Debug
  AOVs and Cycles Passes; Extra Render Vars and light groups stay):

  | Button | Turns on |
  |---|---|
  | None | nothing (every toggle off) |
  | Beauty Breakdown | Direct / Indirect Diffuse, Direct / Indirect Glossy Reflection, Glossy Transmission, SSS, Combined Volume, Combined Emission, Visible Lights: together the beauty |
  | Utility | Depth, Position, Normal, UV, Motion Vector, Object ID, Material ID, Albedo, Cryptomatte Object and Material |
  | All Common | Beauty Breakdown + Utility + Shadow, Environment, Ambient Occlusion |

- **Split Render Product by Render Var** (see [below](#split-render-product-by-render-var)), then
  the film settings of the tab: Alpha Threshold, Mist Pass, Refracted Cryptomatte, Viewport Light Mix.

### AOV sections

| Section | Toggle | Render var | Source |
|---|---|---|---|
| Beauty | Beauty Unshadowed, Shadow | `beautyunshadowed`, `shadow` | `unoccluded;C.*[LO]`, `shadow;C.*[LO]` |
| Diffuse | Combined / Direct / Indirect Diffuse | `combineddiffuse`, `directdiffuse`, `indirectdiffuse` | `C<RD>.*L`, `C<RD>L`, `C<RD>.+L` |
| Diffuse > Unshadowed | Combined / Direct / Indirect Diffuse Unshadowed | `combineddiffuseunshadowed`, `directdiffuseunshadowed`, `indirectdiffuseunshadowed` | `unoccluded;C<RD>.*L`, `unoccluded;C<RD>L`, `unoccluded;C<RD>.+L` |
| Diffuse > Shadow | Combined / Direct / Indirect Diffuse Shadow | `combineddiffuseshadow`, `directdiffuseshadow`, `indirectdiffuseshadow` | `shadow;C<RD>.*L`, `shadow;C<RD>L`, `shadow;C<RD>.+L` |
| Glossy Reflection | Combined / Direct / Indirect Glossy Reflection | `combinedglossyreflection`, `directglossyreflection`, `indirectglossyreflection` | `C<RG>.*L`, `C<RG>L`, `C<RG>.+L` |
| Glossy Transmission | Glossy Transmission, Alpha Transmission | `glossytransmission`, `alphatransmission` | `C<TG>.*L`, `!C<TG>*B` |
| Volume | Combined / Direct / Indirect Volume | `combinedvolume`, `directvolume`, `indirectvolume` | `CV.*L`, `CVL`, `CV.+L` |
| Emission | Combined / Direct / Indirect Emission | `combinedemission`, `directemission`, `indirectemission` | `C.*O`, `CO`, `C.+O` |
| Albedo | Albedo, Albedo Glossy Reflection, Albedo Glossy Transmission, Albedo Transmitted Diffuse | `albedo`, `albedoglossyreflection`, `albedoglossytransmission`, `albedotransmitteddiffuse` | `CDA`, `C<RG>A`, `C<TG>A`, `C<TG>*DA` |
| Other | Visible Lights, SSS, Coat, Holdout | `visiblelights`, `sss`, `coat`, `holdout` | `CL`, `C<TD>.*L`, `C<...'coat'>.*L`, `holdout;C.*[LO]` |
| Other | Environment | `Env` | Cycles pass `background`: the world background seen directly |
| Other | Ambient Occlusion | `AO` | Cycles pass `ao` |
| Other | Shadow Catcher | `Shadow Catcher` | Cycles pass `shadow_catcher`: shadows and reflections on shadow catcher objects (see [objects.md](objects.md)). Like in Blender, without this pass final renders composite the shadows into the beauty (approximate shadow catcher: into its alpha with a transparent background, over the background otherwise); with it the beauty leaves them out. The viewport always composites them. An authored `cycles:film:use_approximate_shadow_catcher` is ignored. A shadow catcher the camera does not see catches nothing: when it is the only one, the Shadow Catcher pass (and `shadow_catcher_matte`) stays 0, where Blender gives the matte the beauty |

The names and expressions are the Karma Render Settings LOP's (`husd/karmautils.py`), and for
Holdout, Alpha and the albedos, Karma's Additional Render Vars presets and its LPE documentation.
The albedo AOVs are Blender's color passes: Albedo is Diffuse Color (`diffuse_color`), Albedo
Glossy Reflection is Glossy Color and Albedo Glossy Transmission is Transmission Color, pixel for
pixel (checked in session 70), so the LOP has no toggles for the color passes.

| Ray / Data toggle | Render var | Cycles pass | Contents |
|---|---|---|---|
| Depth | `Depth` | `depth` | Distance from the camera, in stage units |
| Position | `Position` | `position` | World position, in stage units |
| Normal | `Normal` | `normal` | World space shading normal |
| UV | `UV` | `uv` | The default UV map |
| Motion Vector | `Vector` | `motion` | Motion vectors in pixels, to the previous and next frame (see [motion-blur.md](motion-blur.md#the-vector-pass)). In the viewport, like Blender's, it is the interactive motion pass: the motion since the previous viewport update, so authored motion and velocities are ignored and a still scene reads 0 |
| Mist | `Mist` | `mist` | Mist factor 0..1, shaped by Mist Pass on this tab |
| Object ID | `IndexOB` | `object_id` | The object's **Pass Index** (Render Geometry Settings LOP, see [objects.md](objects.md#relations)), 0 when not set |
| Material ID | `IndexMA` | `material_id` | The material's **Pass Index** (`config:cycles:pass_id`, see [materials.md](materials.md)), 0 when not set |
| Denoising Data | `Denoising Normal`, `Denoising Albedo`, `Denoising Depth` | `denoising_normal`, `denoising_albedo`, `denoising_depth` | The guiding passes used by denoisers, for denoising in compositing |

The Depth, ID, Normal, UV and Motion Vector passes only see surfaces whose alpha is at least the
**Alpha Threshold** (this tab, default 0.5).

**Split per LPE Tag** (beside an AOV, Karma's parameter name `<aov>perlpe`, for example
`combineddiffuseperlpe`) works like Karma's: the AOV gets a render var per light tag,
`<AOV>_<tag>`, with the light event `L` (or `[LO]`) replaced by `<L.'tag'>`, and for all but the
Diffuse Shadow rows and Visible Lights also `<AOV>_emission`, with `O` for the light (the emissive
objects). The tags are the Karma LPE Tags (`inputs:karma:light:lpetag`) of the visible lights above
the node, geometry lights included, sorted by name. A light in a Cycles Light Group is in that group
instead of its tag, and the image of a tag holds the lights whose group or tag has its name. A tag
that no light is in gets no image. **Advanced > LPE Tag Options** has **Split All
per LPE Tag** (every enabled AOV with the toggle), **Split Beauty per LPE Tag** (`beautyperlpe`:
Karma's `C_<tag>`, `C.*<L.'tag'>`, and `C_emission`, `C.*O`), **LPE Tag AOV Limit** (default 100, as
Karma's; 0 = all: keeps the first tags and warns on the node about the rest, which Karma drops
silently) and **Omit LPE Tags** (leaves out the tags matching the pattern).

### Light Path Expressions

The light path AOVs of the sections above have the names and expressions of Karma's AOVs, so
comps built for Karma find the images they expect. Cycles renders any light path expression
(source type `lpe`, or an `lpe:` render var name) in Karma's syntax: the events `C`, `R`/`T` with
`D`/`G`, `V`, `L` (lights, geometry lights, the dome), `O` (other emissive objects), `B` and `A`
(see below), tags (`<L.'key'>`, `C<RD>'wall'.*L`: the Karma LPE tag or Cycles Light Group of
lights and objects), the BSDF labels `coat` and `sss`, `.`, `*`, `+`, `[...]`, `<...>`, `!`, and
the `unoccluded;`, `shadow;` and `holdout;` prefixes. Unlike Blender's light passes, these include
the surface color (albedo), like Karma's. `C.*[LO]` is the beauty; `CL` and `CO` are Cycles
passes, see below.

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
- Expressions that do not parse render black, with a warning. So do empty ones, also after a prefix
  (`shadow;`), empty groups, 0 or more than 1024 repetitions of an event, and more than 256 groups in
  one expression.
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

### Extra Render Vars

**Extra Render Vars** (open by default) adds render vars of your own, one per row, like Karma's
list of the same name, with the fields Cycles uses:

| Field | Description |
|---|---|
| (toggle) | The row is rendered only when on |
| Name | Render var (AOV) name. Filled from the Source when empty |
| Source Type | **Light Path Expression** (any expression in Karma's syntax, see [Light Path Expressions](#light-path-expressions)), **Shader AOV** (the value of the AOV Output shader nodes of that name, see [materials.md](materials.md#aov-output-node); materials without it write black or 0), **Primvar** (a primvar of the geometry, for example `Cd` or a custom attribute, written by every material and the default shader without changing any material; names as in shaders, see [objects.md](objects.md#primvars-in-shaders); adding, removing or changing one updates the render without a restart), or **Cycles Pass** (any pass by its Cycles name, for example `diffuse_color`, `glossy_color`, `roughness`, `denoising_albedo`) |
| Source | What the render var holds. The menu follows the Source Type: the preset expressions (picking one also sets the name when empty, the data type and the split), the AOV Output names of the input stage, its primvars, or the Cycles passes (picking one sets its data type) |
| Data Type | Color, Color with Alpha (adds the beauty's coverage, inverted for `!` expressions), Float, or Vector (three floats that are never color converted: positions, normals, UVs) |
| Split per LPE Tag | Light path expressions only: `<name>_<tag>` with `[LO]` (or a last `L`) as `<L.'tag'>`, and with `[LO]` also `<name>_emission` with `O`, using the tags of Advanced > LPE Tag Options. These add up to the row when every visible light has a tag (as in Karma, light without a tag is in none of them) |
| Status | Light path expressions only, read only: the check of the delegate's own parser and compiler (the ones the render uses): OK, or why the render var would be black ("parse error: ...", "it can never match a light path", an unknown prefix) |

The rows come last, after every other render var of the node (the AOV toggles and their splits,
Cryptomatte, light groups, the bake render var): a row, or one of its split render vars, whose name
(or prim name) another render var took is skipped with a node warning, and the other render var
stays. An expression the delegate cannot render is also a node warning when the node cooks. The
check names two expressions that OSL's parser compiles, but not as they read: `|` joins only the two
elements next to it (`C[LO]|C.[LO]` is `C([LO]|C).[LO]`, black), and an expression that starts with
a group ends with it (`(C<RD>L)|(C<RG>L)` is `C<RD>L`). Write a choice of single events in a group
(`C(<RD>|<RG>)L`) or a repetition (`C.{0,1}[LO]`). The render warns about them too.

**Presets** + **Add** appends a preset's rows (names the list has are skipped), **Replace** makes the
list the preset's rows, **Save as Preset...** writes the enabled rows to
`$HOUDINI_USER_PREF_DIR/lpe_presets/<name>.json`. The list's own **Clear** button removes every row.

Packs are JSON files in the `lpe_presets` folder of any `HOUDINI_PATH` entry; a pack found earlier
on the path replaces a later one of the same name, so a studio can replace a shipped pack. A
malformed file is skipped with a message in the console:

```json
{"name": "My Pack", "description": "...",
 "lpes": [{"name": "diffuse_direct", "expr": "C<RD>[LO]", "type": "color3f", "split": false},
          {"name": "mask_cd", "expr": "Cd", "source_type": "primvar"}]}
```

`type` (`color3f`, `color4f`, `float`, `float3`), `split` and `source_type` (`lpe`, `aov`,
`primvar`, `pass`; `expr` is then the AOV, primvar or pass name) are optional.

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
| Object | Off | Cryptomatte of objects, named after their prim paths |
| Material | Off | Cryptomatte of materials, named after the material prim paths |
| Asset | Off | Cryptomatte of assets: the parent prim path of each object |
| Levels | 6 | Number of objects, materials or assets per pixel that can be separated |

Each render var holds two levels, so the default of 6 levels writes three render vars per layer:
`CryptoObject00`, `CryptoObject01`, `CryptoObject02` (and the same for `CryptoMaterial` and
`CryptoAsset`). This is the standard Cryptomatte layout; compositing tools read all of them
together. Raise Levels when many small objects overlap in a pixel (hair, foliage, motion blur).

The Cryptomatte metadata (layer names, hash type, conversion and the manifest of names) is written
into the EXR header by `husk`, so Nuke's and other Cryptomatte tools can pick objects by name.
Write Cryptomatte to EXR; other formats cannot hold the metadata.

**Custom names:** Cryptomatte Name and Cryptomatte Asset on the Render Geometry Settings LOP (Cycles tab,
Visibility > Relations, `primvars:cycles:object:cryptomatte_name` and `cryptomatte_asset`) and
Cryptomatte Name in the Settings tab of a material (`config:cycles:cryptomatte_name`) replace the
paths. Prims with the same name share one matte and one manifest entry. An array of names on a point
instancer names its points one by one. Light linking, baking and picking keep using the prim paths.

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

#### Refracted Cryptomatte

The **Refracted** section of the Cryptomatte folder adds a second set of layers,
`CryptoObjectRefract`, `CryptoMaterialRefract` and `CryptoAssetRefract` (render vars
`CryptoObjectRefract00`, ...), where glass and transparent surfaces are replaced by what is seen
through them: the bottle in a product shot, the car seats behind a windscreen, the objects in a
glass of water. The normal layers stay as they are (the glass covers what is behind it), and a
render without Refract render vars is the same as before.

| Parameter | Default | Description |
|---|---|---|
| Object, Material, Asset | Off | Render the Refracted layer of that type |
| Levels | 8 | IDs per pixel, two per render var. A pixel sees more objects through glass than in front of it |
| Reflections (AOVs tab, Refracted Cryptomatte) | Off | Also see through the outside reflections of glass: the reflected objects get the Fresnel share. Off, the glass keeps that share |
| Throughput Weight (AOVs tab, Refracted Cryptomatte) | On | Weight each sample by the brightness of the light path where it ends, so mattes behind tinted or absorbing glass follow the beauty. Off, every sample counts the same |

How a sample finds its ID: the camera path goes on through a surface when the surface's material
has **Cryptomatte Pass Through** on (Material Settings, on by default, see
[materials.md](materials.md#the-settings-tab)), the surface has transmission or transparency, and
the path goes through it: a refraction (any roughness, so frosted glass passes like clear glass), a
Transparent BSDF, or a reflection inside the object (total internal reflection). Any other surface
takes the sample: an opaque object, a diffuse bounce, and the outside reflection of glass unless
Reflections is on. A path that ends inside glass (bounce limits, Russian roulette, a volume that
scatters it) or leaves to the background through glass gives its sample to the last glass surface
it went through, so the coverage of a pixel always adds up to 1 where the camera sees geometry
(the background seen directly has no ID, as in the normal layers).

- Raise the **Transmission** and **Glossy** bounces when the Refract layers show glass where
  objects are behind it: paths stopped by the limits go to the glass.
- Turn **Cryptomatte Pass Through** off on a material to key it as itself in the Refract layers
  (frosted glass, a light diffuser).
- The render warns (`CryptoObjectRefract: some pixels fill all 8 ranks ...`) when a pixel uses
  every level: IDs past them are merged into the last one. Raise Levels.
- Memory is that of a second Cryptomatte: 2 x Levels floats per pixel and type, plus one float per
  pixel (the sum of the sample weights). Object only at 8 levels in 4K UHD is about 0.55 GB.
- The layers carry their own Cryptomatte metadata (`cryptomatte/<key>/name` =
  `CryptoObjectRefract`, ...) with the manifests of the normal layers, so Nuke's Cryptomatte gizmo
  and the Houdini Cryptomatte COP pick them by layer name like any Cryptomatte.
- Not in the Refract layers: deep output (deep samples keep the first-hit IDs), and Gaussian
  splats composited by depth peeling for camera rays (seen directly they are not in the Refract
  layers; through glass they are).
- Karma's Utility Path Expression attribute (`driver:parameters:aov:karma:utilitypathexpression`,
  for example `C<TG>O`) is not read: use the Refract render vars.

The Cryptomatte, Position, Normal, UV, Vector and denoising normal render vars are authored with
float data types (not color types). This keeps `husk` from converting them from the OpenColorIO
`scene_linear` role to the output color space, which would break the IDs with ACEScg
configurations.

### Light Groups

The **Light Groups** list renders one image per light group, with Blender's name
`Combined_<name>`: the light of all lights, emissive objects and the dome light whose
**Light Group** is `<name>`. Set the light group on the Cycles tab of the Light LOP (lights and the
dome light, see [lights.md](lights.md#light-group)) or of the Render Geometry Settings LOP
(emissive objects, see [objects.md](objects.md#shading--light-group)), then add the same name
here. Lights and objects without a light group (or Karma LPE tag, see
[Karma's AOVs](#karmas-aovs)) are in none of these images. Of names that only differ in characters
USD does not allow in a prim name (`key light` and `key-light`), the later ones get a number, as in
`Combined_key-light_2`, and a warning names both. The same goes for the images of LPE tags.

**Light Group per Light** (toggle above the list) sets up a light mix in one click, like V-Ray's
or Corona's LightMix: every light without a Light Group or Karma LPE tag gets its own
group named after the light prim, dome lights go into `Environment`, and every other object
without a group (the emissive ones are the ones that matter) into `Rest`, with a
`Combined_<name>` render var for each group. Lights and objects that already have a group keep it
and get its render var. A Karma LPE tag counts as the group: lights and
objects that share a tag share one `Combined_<tag>` image. The images of all groups then add up to
the beauty. Notes:

- Only lights above the Cycles Render Settings LOP in the network are found.
- Lights inside instanceable prims are found; those without a group cannot get one (instance
  proxies cannot be edited) and a warning names them. Their light is in no group.
- Lights with the same name under different parents share one group; a warning names them.
- Objects inside instanceable prims keep their Karma LPE tag. The objects without a tag in such an
  instance are in no group; a warning names them.
- A point instancer's Light Group or Karma LPE tag, also one per point, is the group of its
  instances. Its prototypes get no `Rest` group, which would win over it. An object that is in a group
  in some instances only can be in no group in the others, for example a prototype that also renders by
  itself; a warning names it.
- An empty Light Group on an object is no group: it goes into `Rest`. Empty values of a point
  instancer do too, at every time sample.
- Lights and objects that only show as instances of a hidden point instancer give no group.
- Groups, tags and prototype indices can be animated. The images are the same for all frames: every group
  that a light is in at some time gets one. A group on a prim that is empty at some times only stays as it
  is; a warning names the prim.
- The warnings show on the LOP and on the node inside it (`aovs`).

Light group images are written noisy unless **Denoise Light Groups** (toggle above the list) is
on: with Denoise on, each light group image is then denoised like the beauty (see
[Denoising and passes](#denoising-and-passes)). Lights and objects without a Light Group use their
Karma LPE tag as their light group (see [Karma's AOVs](#karmas-aovs)).

### Advanced

**LPE Tag Options**: see Split per LPE Tag under [AOV sections](#aov-sections).

**Debug AOVs**: Blender's debug passes. The toggle in the section header renders them; off, none of
them is rendered and they are hidden (they keep their state).

| Toggle | Render var | Cycles pass | Contents |
|---|---|---|---|
| Sample Count | `Debug Sample Count` | `sample_count` | Samples taken per pixel as a fraction of the render's samples, 0..1 (useful with adaptive sampling) |
| Render Time | `Debug Render Time` | `render_time` | Render time per pixel in milliseconds. CPU only, like Blender's: 0 where the GPU renders (with `HD_CYCLES_DEBUG_WARNINGS=1` Cycles warns once) |
| Ray Count | `Debug Ray Count` | `ray_count` | Rays traced for the pixel: camera, bounce and transparent rays, and the shadow and AO rays of light sampling. A cost heatmap that works on the CPU and the GPU |
| Indirect Ray Count | `Debug Indirect Ray Count` | `indirect_ray_count` | Bounce rays traced for the pixel: every ray after the camera ray and its transparent continuations, without shadow rays |
| Volume Scatter, Volume Transmit, Volume Majorant | `VolumeScatter`, `VolumeTransmit`, `VolumeMajorant` | `volume_scatter`, `volume_transmit`, `volume_majorant` | Volume rendering: guiding scatter and transmit estimates, the majorant of null scattering, one float each |

The render time and ray counts are sums over the pixel's samples, not averages (like Blender's
render time pass): with adaptive sampling they show where the samples went. Divide by the
samples of the pixel (Sample Count times the render's samples) for a value per sample, or use
Karma's sources below, which are per sample. The ray
counts leave out the steps of subsurface random walks, the AO, Bevel and Raycast
shader nodes, shadow linking's extra light rays, and the repeated intersections of a shadow ray
through many transparent surfaces.

**Cycles Passes**: Blender's light passes, with Blender's EXR names. They are not the light of
Karma's AOVs above (session 70 check, CPU and OptiX, one render with both):

- As in Blender, the Direct and Indirect passes hold the light without the surface color; multiply
  them with the color pass (an Extra Render Var with Cycles Pass `diffuse_color`, ..., or the
  albedo AOV) to rebuild the contribution. husk converts every color render var to the output
  color space on its own, so (Direct + Indirect) x Color adds up exactly only in scene linear: to
  recombine the passes from the file, author the light and color render vars as Vector (`float3`).
- Diffuse is Blender's: diffuse reflection and transmission (`C<.D>`, with translucency and
  subsurface scattering), where Karma's Diffuse AOVs are reflection only (`C<RD>`).
- Every row includes the light of emissive objects (`[LO]`); Karma's AOVs end at the lights (`L`).
  Emission is the emission seen directly (`CO`), not Combined Emission (`C.*O`).

| Toggle | Render var | Cycles pass |
|---|---|---|
| Diffuse Direct, Diffuse Indirect | `DiffDir`, `DiffInd` | `diffuse_direct`, `diffuse_indirect` |
| Glossy Direct, Glossy Indirect | `GlossDir`, `GlossInd` | `glossy_direct`, `glossy_indirect` |
| Transmission Direct, Transmission Indirect | `TransDir`, `TransInd` | `transmission_direct`, `transmission_indirect` |
| Volume Direct, Volume Indirect | `VolumeDir`, `VolumeInd` | `volume_direct`, `volume_indirect` |
| Emission | `Emit` | `emission`: light emitted by surfaces seen directly |

### Outlines

With **Outlines** on (Cycles Render Settings LOP, see
[render-settings.md](render-settings.md#outlines), or Karma's Outlines settings), every material
writes the lines to shader AOVs. Add an [Extra Render Var](#extra-render-vars) for each one you want, Source Type Shader AOV with
the AOV name as its source (or author a render var with source type `raw`, see
[Authoring render vars yourself](#authoring-render-vars-yourself)):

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

### Split Render Product by Render Var

With **Split Render Product by Render Var** on, the LOP creates one render product per render var,
named `renderproduct_<AOV>`, and each writes its own image: the Output Picture with `_<AOV>` added
before the extension, for example `shot.0001_DiffDir.exr`. In the prim name, characters that USD
does not allow become `_`; the file name keeps them (`shot.0001_Shadow Catcher.exr`). This works
like the same option of the Karma Render Settings LOP.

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
| `CryptoObjectRefract00`, `CryptoMaterialRefract00`, `CryptoAssetRefract00`, ... | `raw` | [Refracted Cryptomatte](#refracted-cryptomatte) ranks |
| `lightgroup:<name>` | `raw` | The light group `<name>` |
| A primvar name, or `primvars:<name>` | `primvar` | Primvar AOV |
| Any other name | `raw` | Shader AOV written by AOV Output nodes of that name |

Data passes should use float data types (`float`, `float3`, `float4`) rather than color types, for
the color conversion reason given under [Cryptomatte](#cryptomatte). When writing with `husk`, set
`driver:parameters:aov:husk:name` on the render var for the layer name; the Cycles Render
Settings LOP does this for you.

The 8-bit and 16-bit integer formats (`color3u8`, `color3i8`, `color3u16` and the like) hold 0 to 1; values
outside are clamped. For depth, IDs and values above 1 use `half`, `float` or `int`. An `int` render var
holds the ID, or the value without its fraction (depth 4.8 is 4), and above 10000 the nearest integer.

The same shader AOV can be bound more than once, also as `float` and as a color: the `float` render var then
reads the first channel of the color. An AOV Output node with only a value gives gray in a color render var.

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
| `ray:objectid` | Object index (Hydra's per-gprim `primId`), -1 for the background. Karma's values are its own IDs, so they differ. In render vars with several channels, `ray:primid`, `ray:element` and `ray:objectid` hold the ID in the first channel and 0 in the others, like Karma |
| `ray:motionvector` | Motion vectors from the Cycles Vector pass: the screen displacement in pixels (y up, z 0) from shutter open to close of the camera, like Karma. With Cycles Motion Blur off (when not set, it is on while the shutter is open: turn off Karma's Enable Motion Blur, `disableMotionBlur`) the image renders sharp like Karma's Image Blur off and Cycles takes the motion from the previous and next frame, so motion that changes speed within a frame differs from Karma's. With motion blur on, the motion over the shutter. Pixels on an edge hold the whole vector of the surface (Karma's hold it times the coverage) |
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
- On a dome light with a [world material](world.md) the weight scales the Background and
  Emission shaders, like the World Exposure. Weight 0 keeps the world volume.
- Viewport only. The settings are also on the Render Settings LOP's Cycles tab and the Cycles
  Render Settings LOP, where they only affect the viewport; `husk` ignores them.
- Set `HD_CYCLES_DEBUG_RESTART=1` to print every render restart: one per edit burst.
- *Untested in the Houdini viewer.*

### Cycles Light Mixer panel

The **Cycles Light Mixer** pane tab (**New Pane Tab Type > Cycles Light Mixer**) lists the light
groups of the stage the Solaris viewport shows, again whenever the stage changes (or with
**Refresh**). Each group has a weight slider (0 to 4, the number field goes higher), **M**
(mute: weight 0) and **S** (solo: only the soloed groups light the image). **Light Mix** turns
the mix on, **Reset** sets every weight back to 1. A group that leaves the stage gets its weight,
Mute and Solo back when it returns. The viewport keeps the mix when you close the panel; opening it
again in the same scene shows the same settings and, with **Light Mix** on, applies them.

Houdini cannot set display options from Python, so the panel sets the mix of the Cycles viewport
renders directly. The display options keep their own values: changing **Light Mix** or
**Weights** there replaces what the panel set, until the next edit in the panel. A viewport render
that starts again, for example after you switch to another renderer and back, begins without the mix
of the panel: change a weight, or turn **Light Mix** off and on. The panel needs
a Cycles viewport render in the session (it never loads the plugin itself). Groups whose names
hold spaces, commas or `=` cannot be weighted and are greyed out. *Untested in the Houdini
viewer.*

### Bake Light Mix

**Bake Light Mix** (Cycles > Lighting, in the Tab menu of LOPs and the viewer) writes the weights
onto the lights: it asks for the weights (paste them from the display options; they are prefilled
when a render settings prim authors them) and adds a Python LOP below the selected LOP that adds
*log2(weight)* to the **Exposure** of every light of each weighted group, dome lights included.
Exposure scales the light exactly for every light type and keeps the authored intensity. A dome
light with a [world material](world.md) gets it on the **Exposure** of its World folder instead,
the one that scales the material. A weight of 0 deactivates the lights of its group (no exposure
gives 0). Geometry lights, and lights with other prims below them, get an **Intensity** of 0
instead, so that the geometry stays, and so does one light when no other light would be left
(a stage without lights gets the default light of husk and the viewport). Both remove the
volume of a world material, which the viewport mix keeps at weight 0. The weights stay on the LOP (**Light Mix Weights**) for later
edits; bypass or delete the LOP to undo the bake. Groups that also hold objects (emissive objects,
by their Light Group or Karma LPE tag, `Rest`), groups with
[geometry lights](lights.md#geometry-lights) that shine with their own material, negative weights,
groups with a geometry light that is in another group in some of its instances
and groups with lights inside instanceable prims cannot be baked and are named in a warning. Then set
the viewport weights back to 1 (clear **Weights**): the lights carry them now.

## Slap comps

- **husk:** put image filter list prims (made with the **Image Filter LOP**) into the **Image
  Filters** parameter of the Cycles Render Settings LOP. `husk` applies them to the rendered AOVs,
  like Karma's slap comps.
- **Copernicus:** the **Slap Comp Import** COP can read the render outputs of the Cycles viewport,
  including the color.

Image effects are Houdini's own COPs, for example Glow, Star Glow, Streak Blur, Pixelate, Vignette,
Chromatic Aberration, Lens Distort and Tonemap.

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
one light group or light pass, one denoised and one not, get one image each.<!--dlss--> Light groups and light
passes stay noisy with DLSS or the denoiser upscale.<!--/dlss--> Render vars that ask for denoising but are
neither the beauty, a light group nor a light pass (the data passes: depth, normal, position, UV,
IDs, Cryptomatte, motion vectors, the color passes, AO and shader AOVs) are written noisy, with a
warning in the husk output and the render stats (`cyclesWarnings`). The beauty is always denoised
with Denoise on, also when the Karma list leaves it out, except with Karma's **Create Separate Denoised
AOVs**: the list names `C_denoise`, which is denoised, and `C` stays noisy, as in Karma.
