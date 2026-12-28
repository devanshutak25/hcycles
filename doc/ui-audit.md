# Cycles interface audit

Scope includes the S108 installed surfaces and the S109 working sources. This is a source review. No Houdini session, screenshot review, render or interaction test has run. References to controls in the revised shelf and ROP describe source changes that require packaging and, for the ROP, HDA regeneration.

## How artists enter the workflow

| Task | Entry | Finding and action |
| --- | --- | --- |
| Render OBJ and SOP scenes | Cycles panel and the Classic output driver in /out | Keep camera, device and frame information visible. Mark preview overrides explicitly. Let an artist pick the disk driver as a settings source. An OBJ workflow should never require building a /stage network. |
| Render Solaris | Cycles (Setup) from a LOP network | This already creates Render Settings and a USD Render ROP. Keep the single action and keep both independently editable. Show the active LOP and camera paths in the shared panel. |
| Convert an existing material | Right-click a shader or Material Library, then Convert Materials | Analysis is manual. Supported readers can be detected automatically. Copying and assignment replacement need distinct verbs. The original converter now appears in the same submenu. Keep bulk scene operations last and identify their wider scope. |
| Browse files | Cycles Material Browser | It searches a library, supports reader auto-detection and chooses a target. Hide the embedded-image destination for formats without embedded images. Validate the network before creating and offer a link to the created material. |
| Import Substance | Cycles Substance Material in OBJ | Normal invocation retains manual builds. The revised shelf accepts the Shift modifier through Houdini's shiftclick flag for grouped controls and published presets. This does not enable background updates. Provide a visible option in the chooser before relying on modifier discovery. |
| Relight | Cycles Light Mixer | Show A/B changes live weights. Apply and Cancel already express persistence. Keep these labels distinct from the IPR image history, which compares saved pixels. Identify the active stage and indicate when a change restarts rendering. |

## Menu and shelf inventory

The S108 package defines 13 tools. The revised shelf has 14 commands. A menu action may create multiple existing nodes or just display an image. The following groups preserve the tool identifiers, context restrictions and Tab-search labels.

| Cycles location | Tools | UI decision |
| --- | --- | --- |
| Direct | Cycles (Setup), Cycles Bake (Setup), Import Blender File | Keep common scene actions visible. Selection-sensitive actions should use the invoking network. |
| Direct in applicable contexts | USD Cycles Material Builder, Cycles Substance Material, Cycles Level Set Surface | Context already narrows these actions to the relevant networks. |
| Presets | Cycles Scene Presets, Cycles Render Presets | Create a new rig or apply settings to one selected node. The scene chooser offers 11 choices without a new HDA. |
| Lighting | Cycles Light Material, Bake Light Mix | Keep material creation separate from committing mixer weights. |
| Inspect | Wire Overlay, Cycles Raster Inspector | The viewer overlay and the separate mesh inspector have different entry contexts. Explain the inspector's mesh limits on launch. |
| Utilities | Cycles Water Caustic Map, Cycles Spectral Swatches | These generate reference data. Their names should never imply a spectral integrator or an automatic water solver. |

The revised shelf drops four duplicate placements under the generic Lighting and Rendering submenus. Existing nodes, saved networks and script identifiers are unaffected. The remaining node-level Add Cycles Material Settings action is for compatible older material builders. Keep its conditional visibility.

## Render settings and properties

The generator shares settings between Solaris and viewport interfaces. Preserve the underlying parameter names, animation, expressions, legacy values and USD opinions. Prefer a small set of linked controls over copying the same settings into multiple independent editors.

| Surface | Keep visible early | Defer or contextualize |
| --- | --- | --- |
| Sampling | Device, final sample budget, adaptive threshold, viewport override | Guiding and detailed light sampling. State which controls the preview actually honors. |
| Denoise | Enable, backend, quality | Inputs, prefilter and upscale options depend on backend and build. Indicate unavailable hardware before render. |
| Light Paths | Bounce limits, caustic mode | Explain real, approximate and material-specific controls together. Link to caster and receiver geometry properties. |
| Geometry | Subdivision, motion blur, volumes | Hide curve and simplification details until relevant. Label changes that can alter silhouettes. |
| Film | Transparency and pixel filter | Keep exposure for display separate from changes baked into files. |
| AOVs | Beauty, Quick Select and the existing active-pass count | Keep the restart and cost warning. Show extras, split products, Cryptomatte and light groups as distinct choices. Count does not cover every output product. |
| Performance | Viewport resolution and threading | Cache, acceleration structure and farm settings should identify restart costs and device scope. |
| Bake | Target, resolution and output | Open directly from Bake Setup. Keep projection controls local to selected-to-active mode. |
| Advanced and output | Overrides and explicit file destinations | Keep checkpointing and deep output tied to eligible disk renders. |
| Geometry, camera and light properties | Visibility, shading, lens, motion, light group and world | Keep object-specific attributes on their owners. Link from global settings when the global switch alone has no effect. |

## Classic disk driver

The revised generator keeps frame scheduling first. Scene and Output contains the root, camera, output path and resolution. Rendering holds device, samples and thread count. Advanced contains the standalone executable override. Help explains sequence naming, camera resolution overrides, automatic threads and HCYCLES_STANDALONE. Existing parameter tokens and defaults are preserved. Render Backend defaults to Standalone. Hydra exposes denoising, adaptive sampling and comma-separated extra AOVs. The standalone executable override is hidden in Hydra mode.

The device menu lists backend names independently of local support. Filter these only after confirming capability discovery for the selected executable. Preserve explicit paths for render farms. Standalone exports XML and combined images. Confirm Hydra pass names and EXR channel layout before advertising multilayer, light group, deep or Cryptomatte support.

## Shared panel priorities

1. Put the source, camera, Start, Stop, refresh policy and render status ahead of history. Report unsupported content and the selected fallback explicitly. Keep a usable last frame when an edit fails.
2. Separate preview size and sample overrides from disk settings. Show the rendered dimensions and frame. Keep color transforms consistent when comparing a preview with an EXR.
3. Avoid repeated scene traversal while the panel is hidden. Coalesce edits, invalidate stale publications, stop callbacks on close and never let an old frame replace a newer edit.
4. History now collapses. Disable wipe without compatible snapshots, label A and B with frame and dimensions, and announce when history evicts an image.
5. Keep prototype controls out of production presets until their renderer callbacks are connected. Distinguish driver-wide switches that need a restart from per-render options.

## Live acceptance checks after testing resumes

- Reopen an old HIP and confirm driver channels, animated expressions, custom tool shortcuts, frame dependencies and menus still resolve.
- Check Tab search, keyboard-only selection, labels and focus at narrow dock widths and high display scaling. Check light and dark themes, disabled-state contrast and long Windows paths.
- Exercise cancellation during camera motion, switching sources, opening a new HIP and closing the panel. Check idle costs, stale images and retained callbacks.
- Check conversion with a single shader, a Material Library and mixed selections. Verify originals, assignment updates, one-step undo and warning visibility.
- Check preset scope in two network panes. Confirm locked and animated values survive. Compare preview and disk output on the same frame and camera before promising parity.
