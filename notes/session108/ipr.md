# S108 #16 · Classic IPR scene events

The opt-in adapter lives in `cycles_classic.events`. The stock viewer and default polling behavior are unchanged. For a controlled scene with known dependency coverage, construct one adapter per controller on the main thread.

```python
from cycles_classic import scene
from cycles_classic.events import SceneEvents
from cycles_classic.ipr import Controller

events = SceneEvents(hou, roots, context=external_revision,
                     view=selected_camera_path, complete=True)

def snapshot():
    return scene.export(hou.node("/obj"), hou.node(selected_camera_path()),
                        hou.frame(), tracker=events.tracker)

controller = Controller(snapshot, render, publish, events=events)
```

Pass disjoint network roots covering all inputs, including materials and upstream networks. Supply immutable context tokens covering external files, settings, diagnostics and anything outside the observed node events. Return None for unknown coverage. Use view only for choices that cannot affect geometry extraction. Leave complete false when event coverage cannot be guaranteed. A changed external asset requiring a render even with identical XML needs `controller.update(force=True)`.

Continue calling update and pump on the main thread. Node edits invalidate all geometry conservatively because an arbitrary SOP or expression can depend on another node. Multiple edits coalesce before the next update. Hierarchy and HIP events defer subscription rebuilding to that update. Missing APIs or failed subscriptions disable reuse and release partial registrations. Recreate the adapter with fresh roots after a scene replacement if the previous handles became invalid. Call controller.close() on shutdown, or events.close() if setup is abandoned. Failed removals leave inert weak callbacks.

Single-thread check from the worktree root was `python -B -S test/s108/ipr/test_events.py`. Five tests passed with fake HOM, tiny XML fragments and a mocked Thread. Coverage includes idle polls, view reuse, edit bursts, frame changes, unknown context, force, hierarchy changes, HIP events, registration failures, deleted nodes and repeated close. No live host validation, worker execution, rendering, compilation or benchmarking.
