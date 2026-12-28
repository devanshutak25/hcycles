# S108 #19 — Reading Cycles performance stats

The existing husk verbose callback shows the breakdown at verbosity 2 and
above. Verbosity 9 still dumps the raw stats. For saved data, pass a decoded
delegate dictionary or a husk dictionary containing render_stats to
cycles_performance.performance_rows(). The result is an ordered sequence
of label and text pairs.

The schema comes from HdCyclesDelegate::GetRenderStats in
cycles/src/hydra/render_delegate.cpp at the pinned revision 9c82b3fc.

- Total Time and Load Time use totalClockTime and loadClockTime in seconds.
  Their husk aliases are system_time.wallclock and load_time.wallclock.
  Render Time is total minus load when both are available and consistent.
- Synchronization, path tracing, denoising and display have no individual
  timers in this schema. “Not timed separately” leaves their costs unknown.
  Load can include other work, and the render interval cannot isolate tracing.
  A progress message identifies a stage without measuring its duration.
- Cycles Memory uses totalMemory for current allocations and peakMemory for
  the high-water mark, both in bytes. Process memory and AOV buffer sizes
  are separate figures. This is not a measure of free GPU memory.
- Time to First Pixel uses ttfp in seconds. It can be absent before pixels
  arrive and does not measure display latency.
- “Not reported” marks missing or invalid values. A measured zero stays zero.

Run the small fake checks from the worktree root with
`python -B -S test/s108/diagnostics/test_performance.py`.
All four passed, including a stub of the husk callback. No host or render
validation was performed during the pause.
