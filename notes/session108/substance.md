# S108 #17 Substance controls

The existing shelf and flat controls retain manual builds by default. For a
trusted archive, opt in from Houdini Python with
`controls = tool.choose(hou.node("/obj"), dynamic=True)` after importing
`from cycles_substance import tool`. Cancel returns None. The same keyword
works on tool.create, cycles_substance.configure and parameters.configure.

Published inputgui group labels become folders in first-seen order. Ungrouped
inputs use General. Stable graph, input and type keys retain compatible channels
when regrouping. The creation tool keeps the numeric runtime filter and
reports omitted controls. Stripped metadata may leave only the preset menu.

Graph Defaults sends all active numeric controls. A named preset goes through
the existing cache and renderer with only numeric differences from authored
defaults. Slider values remain visible across preset changes. Resetting a
slider to its graph default relinquishes that override. To force that exact
value over a preset, pass it explicitly to convert. A changed graph or preset
list gets a new menu identity to avoid reusing an unrelated index.

After choosing settings and a destination, use `copies = tool.build(controls)`.
To opt in separately to live updates, retain
`watch = tool.watch(controls, copies["cycles"], delay=0.3)`. Use one watch per
pair and call `watch.close()` to cancel. Deleting either node also disconnects.
No watcher persists across sessions. A burst schedules one idle callback,
restarting the quiet interval on each relevant edit. A bulk change also
schedules a refresh. The callback reads latest values, calls cache.generate
and native.refresh, and records watch.result or watch.error. A cache miss can
block the UI during synchronous generation. MaterialX copies remain snapshots.
Use tool.refresh(controls, copies["cycles"]) for a one-shot update.

Verified with `python -B test/s108/substance/test_controls.py -v` using tiny
single-thread fakes for metadata extraction, HOM, cache, refresh and time.
No host or renderer was launched. Real callback signatures, channel retention
and archive behavior remain unverified under the pause.
