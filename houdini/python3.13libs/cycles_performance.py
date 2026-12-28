"""Artist-facing rows for HdCyclesDelegate.GetRenderStats and husk snapshots."""
from collections.abc import Mapping
from sys import float_info


def _number(value):
    if type(value) in (int, float) and 0 <= value <= float_info.max:
        return value
    return None


def _clock(stats, key, group):
    value = _number(stats.get(key))
    nested = stats.get(group)
    if value is None and isinstance(nested, Mapping):
        return _number(nested.get("wallclock"))
    return value


def _memory(value):
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.3g} {unit}"
        value /= 1024


def performance_rows(snapshot, format_time=lambda seconds: f"{seconds:.4g} s",
                     format_memory=_memory):
    """Return ordered (label, text) pairs without querying the renderer."""
    stats = snapshot.get("render_stats", snapshot) if isinstance(snapshot, Mapping) else {}
    if not isinstance(stats, Mapping):
        stats = {}

    def show(value, formatter):
        return "not reported" if value is None else formatter(value)

    total = _clock(stats, "totalClockTime", "system_time")
    load = _clock(stats, "loadClockTime", "load_time")
    render = total - load if total is not None and load is not None and total >= load else None
    current = show(_number(stats.get("totalMemory")), format_memory)
    peak = show(_number(stats.get("peakMemory")), format_memory)
    return (
        ("Total Time", show(total, format_time)),
        ("Load Time", show(load, format_time)),
        ("Synchronization", "not timed separately"),
        ("Render Time", show(render, format_time)),
        ("Path Tracing", "not timed separately"),
        ("Denoising", "not timed separately"),
        ("Cycles Memory", f"current {current}, peak {peak}"),
        ("Display", "not timed separately"),
        ("Time to First Pixel", show(_number(stats.get("ttfp")), format_time)),
    )
