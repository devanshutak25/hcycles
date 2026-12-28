"""Opt-in cycles_raster.show(on_idle=...) bridge for sparse preview frames."""

from copy import copy
from dataclasses import dataclass, field
from threading import Event
from time import perf_counter
from weakref import ref

import numpy as np

from cycles_sparse_guides import sample_frame
from cycles_tile_priority import TileScheduler


class _Cancelled(Exception):
    pass


@dataclass(frozen=True)
class Request:
    generation: int
    vp: np.ndarray
    eye: np.ndarray
    width: int
    height: int
    _stop: Event = field(default_factory=Event, init=False, repr=False, compare=False)

    def cancelled(self):
        return self._stop.is_set()


def make_on_idle(submit, acquire, display, *, ray_budget, time_budget_ms,
                 tile_size=16, reconstruction_ms=0., radius=2, clock=perf_counter,
                 quality=None, resolution=None, speed=lambda: 0.):
    """Create one callback per viewport. No executor or renderer is started here.

    submit(work) runs work() once, serially per viewport, then calls its returned
    function on the UI thread. acquire(request) returns sample_frame keyword
    inputs (sample, depth, shadow, glossy and optional surface/history/cut flags)
    or None to skip. display(request, result) returns top-down display RGBA8
    including a fallback for unresolved pixels, or None to keep raster.
    Both renderer callbacks run inside work and must avoid UI access. Long
    callbacks can poll request.cancelled() and return early on supersession.
    Optional PreviewQuality and PreviewResolution templates are copied per view.
    speed() runs on the UI thread in viewport spans per second. Renderer inputs
    and RGBA use request dimensions. Only accepted frames inform later budgets.
    """
    feedback = quality, resolution, None, None
    scheduler = latest = None

    def on_idle(window, generation, vp, eye, width, height):
        nonlocal latest, scheduler
        if generation != window.state.generation or window.state.cycles:
            return
        q, r, previous, viewport = feedback
        q, r = copy(q), copy(r)
        if viewport != (width, height):
            previous = None
            if q is not None:
                q.reset()
        w, h = ((width, height) if r is None else
                r.size(width, height, elapsed_ms=previous))
        cap = (ray_budget if q is None else
               q.update(speed=speed(), elapsed_ms=previous or 0.,
                        frame_budget_ms=time_budget_ms, ray_budget=ray_budget))
        request = Request(generation, np.array(vp, copy=True), np.array(eye, copy=True),
                          w, h)
        if latest is not None:
            latest.set()
        latest = request._stop
        track = getattr(window.state, "track_preview", None)
        if track is not None:
            track(request._stop)
        target = ref(window, lambda _: request._stop.set())
        if scheduler is None or (scheduler.width, scheduler.height) != (w, h):
            scheduler = TileScheduler(w, h, tile_size)
        tiles = scheduler

        def finish(rgba, elapsed):
            nonlocal feedback
            view = target()
            if (rgba is None or request.cancelled() or view is None
                    or view.state.generation != generation or view.state.cycles
                    or not view.isVisible() or view.camera()[-2:] != (width, height)):
                return False
            accepted = view.present(generation, rgba)
            if accepted and latest is request._stop and view.state.generation == generation:
                feedback = q, r, elapsed, (width, height)
            return accepted

        def work():
            if request.cancelled():
                return lambda: False
            start = clock()
            inputs = acquire(request)
            if inputs is None or request.cancelled():
                return lambda: False

            def check():
                if request.cancelled():
                    raise _Cancelled

            def checked_sample(batch):
                check()
                values = inputs["sample"](batch)
                check()
                return values

            def checked_clock():
                # Reuse dispatch and reconstruction deadline checkpoints.
                check()
                return clock()

            try:
                result = sample_frame(
                    tiles, **dict(inputs, sample=checked_sample), ray_budget=cap,
                    time_budget_ms=time_budget_ms, upstream_ms=(clock() - start) * 1000,
                    reconstruction_ms=reconstruction_ms, radius=radius, clock=checked_clock)
            except _Cancelled:
                return lambda: False
            if request.cancelled() or not result.valid.any():
                return lambda: False
            rgba = display(request, result)
            if rgba is None or request.cancelled():
                return lambda: False
            rgba = np.asarray(rgba)
            if rgba.shape != (h, w, 4) or rgba.dtype != np.uint8:
                raise ValueError("Expected request size H x W x 4 uint8")
            if (w, h) == (width, height):
                owned = rgba.copy(order="C")
            else:
                rows = np.arange(height) * h // height
                cols = np.arange(width) * w // width
                owned = rgba[rows[:, None], cols]
            elapsed = (clock() - start) * 1000 if q is not None or r is not None else None
            return lambda: finish(owned, elapsed)

        submit(work)

    return on_idle
