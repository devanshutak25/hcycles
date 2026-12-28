# Cycles node audit for Houdini 22

The S108 internal package contains **115 HDA files**. Seven are LOPs, 106 are VOPs, one is a COP and one is a ROP. S96 has the same LOP and VOP files. The new HDA is the Classic output driver. This inventory compares installed filenames, generator sources, the [shader reference](nodes.md) and shelf definitions. No live Houdini inspection was performed.

## Solaris

The generator edits in this pass leave **Render Settings** at the Cycles root and move six direct entries under three task groups. Tab search terms, operator names, inputs, parameters and USD paths stay unchanged. The installed HDAs retain the previous layout until regenerated. The two environment tools also retain their Lighting entries.

| LOP | Cycles menu after regeneration | Decision |
|---|---|---|
| `cyclesrendersettings` | Render Settings | Keep as the single output node. Put quality presets, products, AOVs and bake configuration here. Keep setup commands as shortcuts to the same node. |
| `cyclesworld` | Environment / World | Keep as the editable environment graph. Use its existing HDRI, sky, gradient and camera background presets as the primary entry. |
| `cyclessky` | Environment / Sun & Sky | Keep for geographic and animated sun controls. Offer this rig from World alongside the simple sky preset. Preserve distinct rigs and editable graphs when switching. |
| `cycleswater` | Materials / Water | Offer as a material browser preset with an optional assignment. Preserve depth, deep-water mode, foam and primvar controls on existing nodes. |
| `cyclesbrushedmetal` | Materials / Brushed Metal | Offer alongside Water in the material browser. Reuse the existing UV and brush direction logic. Preserve optional binding. |
| `cyclesdecal` | Effects / Decal | Keep independent. Each projection has its own transform, window and clipping range. A scene may need many. |
| `cyclescameraglass` | Effects / Camera Glass | Keep independent. This authors a camera-relative pane with visibility and ray behavior that a lens preset alone cannot represent. |

Cycles → Presets → Cycles Scene Presets now groups 11 choices across World, Sun & Sky, Water and Brushed Metal. Browser integration and shortcuts inside World remain recommendations. Existing generators still author each original type. Avoid replacing a live graph when applying a preset. Give the user an explicit create-copy action and keep assignments unchanged by default.

## VOPs

Each name below has the `cycles_` prefix in Houdini. Each row's decision applies to **every** name in that row. The current shader menu follows Blender categories from [blender_layout.py](../houdini/src/blender_layout.py). Preserve socket signatures for loaded HIP files, converted networks and authored USD. The 105 names in [nodes.md](nodes.md) plus the separately built [Script VOP](../houdini/src/script2hda.py) account for all 106 files.

| Purpose | VOP suffixes | Decision |
|---|---|---|
| Color transforms | `blackbody`, `brightness_contrast`, `gamma`, `hsv`, `invert`, `rgb_curves`, `rgb_ramp`, `rgb_to_bw`, `wavelength` | Keep individually searchable. Temperature, spectral color and tone operations take different inputs. |
| Color channels | `combine_color`, `separate_color` | Keep both directions for packed textures and channel routing. |
| Color blending | `mix_color` | Prefer for new editable color blends. |
| Legacy blending | `mix` | Retain for compatibility. Prefer a legacy label after checking saved graphs. Factor defaults, clamp behavior, socket names and output names differ from Mix Color. |
| Illumination controls | `light_falloff` | Keep under Color for Blender parity. Link from light shader help. |
| Displacement | `bump`, `normal_map`, `displacement`, `vector_displacement` | Keep. Bump, normal decoding, scalar displacement and vector displacement have different units and evaluation. |
| Scene inputs | `attribute`, `camera_info`, `geometry`, `hair_info`, `light_path`, `object_info`, `particle_info`, `point_info`, `scene_time`, `volume_info` | Keep. Group by data source in help and favorites. |
| Coordinates | `tangent`, `texture_coordinate`, `uvmap`, `vertex_color` | Keep. Named layer selection and tangent construction have distinct semantics. |
| Shading queries | `ambient_occlusion`, `bevel`, `fresnel`, `layer_weight`, `outline`, `raycast`, `wireframe` | Keep. Flag expensive ray queries in help. |
| Environment input | `dome_texture` | Keep for dome-bound texture access. Surface it in world workflows. |
| Constants | `color`, `value` | Keep both typed outputs. |
| AOVs | `aov_output` | Keep. Shader writes and render product declarations serve separate purposes. |
| Surface entry points | `principled_bsdf`, `open_pbr_bsdf` | Feature both in starter graphs. Preserve each model's input conventions. |
| Specialist shading | `diffuse_bsdf`, `glass_bsdf`, `glint_bsdf`, `glossy_bsdf`, `metallic_bsdf`, `refraction_bsdf`, `sheen_bsdf`, `subsurface_scattering`, `toon_bsdf`, `translucent_bsdf`, `transparent_bsdf` | Keep under Shader. These lobes are useful independently in layered graphs. |
| Hair | `hair_bsdf`, `principled_hair_bsdf` | Keep both. Offer Principled Hair first in starter graphs. |
| Closures | `add_closure`, `mix_closure`, `layered_bsdf` | Keep addition, interpolation and layering separate. |
| Closure weights | `mix_closure_weight` | Keep as an advanced utility. It outputs two scalar weights. Mixing closures outputs a shader. |
| World and ray behavior | `background_shader`, `emission`, `holdout`, `ray_portal_bsdf` | Keep distinct closures. |
| Volumes | `absorption_volume`, `principled_volume`, `scatter_volume`, `volume_coefficients` | Feature Principled Volume in presets. Keep explicit coefficients and lobes available. |
| File and environment textures | `environment_texture`, `ies_light`, `image_texture`, `sky_texture` | Keep. Different projections, files and lighting models. |
| Procedurals | `brick_texture`, `checker_texture`, `gabor_texture`, `gradient_texture`, `magic_texture`, `noise_texture`, `voronoi_texture`, `wave_texture`, `white_noise_texture` | Keep each algorithm. Group with Texture. |
| Scalar utilities | `boolean_math`, `clamp`, `float_curve`, `integer_math`, `map_range`, `math`, `mix_float` | Keep typed operations for arithmetic and conversion graphs. |
| Vector utilities | `combine_xyz`, `get_vector_component`, `mapping`, `normal`, `radial_tiling`, `separate_xyz`, `set_normal`, `vector_curves`, `vector_map_range`, `vector_math`, `vector_rotate`, `vector_transform` | Keep. Distinguish vector, direction and normal workflows in examples. |
| Vector interpolation | `mix_vector`, `mix_vector_non_uniform` | Present together in the browser. Retain separate scalar and per-axis factor sockets. |
| Surface depth | `parallax_occlusion` | Retain the translator expansion. Move the single-item Vector category into Utilities / Vector when regenerating the Blender menu reference. |
| OSL | `script` | Keep separate. Script signatures depend on the loaded shader. |

## Other entries

- Keep `cycles_classic` as the single Classic ROP. The shared dockable panel should read its settings without creating LOP nodes in the artist's network.
- Keep `cyclescryptomatteproperties` in COPs. It exposes live-render manifest metadata for the picker.
- The [13 shelf tools](../houdini/toolbar/cycles.shelf) include setup actions, material building, importing, light operations, presets and experimental utilities. Count them as commands. The USD Cycles Material Builder creates a Houdini subnet. Render and Bake setup both use the same Render Settings asset.

## Follow-up before hiding any operator

1. Check a pre-change HIP containing each of the seven LOPs, old Mix and current Mix Color. Verify exact node type, animation, connections, material bindings and authored USD paths.
2. Confirm Tab search by old label and by type ID in the right network context. Verify Lighting aliases, submenu order and F1 help.
3. Compare output for transformed decals, animated geographic skies, underwater cameras, brushed UV seams and camera panes. Confirm saved material assignments survive browser preset edits and undo.
4. Only after the replacement commands cover these cases, consider hiding duplicate shortcuts. Retain their factories and definitions for scripts and existing HIP files.
