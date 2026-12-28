# OptiX edit latency in the Cycles IPR panel

The regular panel tick runs every 50 ms. A light or camera edit can finish
rendering between ticks. After a warm, asynchronous OptiX submission with
a scene update under 50 ms, the panel now checks once at 28 ms if the
regular tick is farther away. Only a converged image can pass this extra
check. The check never scans the scene. Stop, pass changes and new updates
cancel the pending timer. Before the first preview, an all-zero linear
framebuffer is ignored until it contains data or the renderer converges.

## Evidence

Houdini 22.0.508, Windows, RTX 4090, 384 × 288, 32 samples. Run
`hython -B test/s111/ipr/panel_response.py OPTIX` in the private environment.
Append `--regular` to suppress the extra timeout. The test checks the selected
device after sync and varies edit timing relative to the previous frame.
It uses real HOM edits to drive a detached sphere, mesh, camera and light
scene. The endpoint is a center-pixel check after the hidden Qt panel
accepts the image. This excludes monitor scanout and full OBJ translation.

| OptiX mode | Edits | Median | Range |
| --- | ---: | ---: | ---: |
| Regular | 12 | 102.4 ms | 66.0–114.7 ms |
| One early check | 12 | 67.1 ms | 34.4–81.0 ms |

Three runs per mode, each covering light off/on and pan/return. No center
pixel mismatches on the final runs, including a CPU control. An earlier
16 ms unconditional read produced a stale or blank preview on all eight
CPU edits. Keep CPU on the existing schedule. The measurements do not
predict large-scene throughput or establish 28 ms as a universal optimum.

## Design references

- [Khronos on presentation timing, December 2025](https://www.khronos.org/blog/vk-ext-present-timing-the-journey-to-state-of-the-art-frame-pacing-in-vulkan) informed the separation of display timing from render completion.
- [NVIDIA on Reflex pacing, January 2025](https://www.nvidia.com/en-us/geforce/news/reflex-2-even-lower-latency-gameplay-with-frame-warp/) motivated looking at queue delays. This implementation uses Qt and Hydra, with no Reflex integration or frame warping.
- [Qt timer accuracy](https://doc.qt.io/qt-6.10/qtimer.html) describes precise timers and late delivery under load.
