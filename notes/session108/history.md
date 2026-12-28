# S108 #14 Classic render history

Save Live captures the latest published RGBA8 preview before viewer exposure,
even while inspecting a saved image. The first capture fills both selectors.
Subsequent captures advance B and preserve A until eviction, then A becomes
the oldest retained version. Live returns to the latest preview. Clear drops
the panel's captures without reusing version numbers. The controls are
omitted if cycles_render_history is absent.

Each panel retains up to eight snapshots and 128 MiB of pixel payload,
evicting oldest first. Live images, Qt display copies and temporary buffers
are additional. Oversized captures are rejected without eviction. Wipe shows
A on the left at the selected percentage and B on the right. Difference
shows opaque absolute RGB channel deltas in preview encoding, before the
shared exposure adjustment. Both require equal dimensions. Mismatches show
a message and the live image. Comparison runs synchronously on selection
changes. Large-image responsiveness is unverified.

Four tests passed with python -B test/s108/history/test_history.py using
single-threaded fakes and at most four pixels per image. No host, Qt runtime,
render, compilation or benchmark was run.
