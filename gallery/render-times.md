# Render times and GPU memory

Measurements of the [gallery](../README.md#gallery) images at the full resolution they were rendered in (the files here are
scaled to 1920 pixels wide).

| Image | Resolution | Max. samples | Render time | Total time | GPU memory, Cycles | GPU memory, process | RAM | Runs |
|---|---|---|---|---|---|---|---|---|
| [Jungle temple](jungle_temple.jpg) | 3840 x 2160 | 2,048 | 7 min 4 s | 7 min 33 s | 12.8 GiB | 13.3 GiB | 14.6 GiB | 1 |
| [Ink outline](ink_outline.jpg) | 2560 x 1440 | 1,024 | 15 s | 21 s | 1.6 GiB | not measured | 1.6 GiB | 1 |
| [Brushed metal](brushed_metal.jpg) | 2560 x 1440 | 2,048 | 46 s | 51 s | 1.4 GiB | 4.2 GiB | 1.2 GiB | 1 |
| [Explosion](explosion.jpg) | 2880 x 1620 | 2,048 | 7 min 32 s | 7 min 52 s | 7.7 GiB | 8.6 GiB | 8.3 GiB | 1 |
| [Courtyard](sponza.jpg) | 2560 x 1440 | 2,048 | 3 min 22 s | 3 min 37 s | 8.2 GiB | 11.1 GiB | 9.2 GiB | 1 |
| [Above the clouds](clouds_dusk.jpg) | 2880 x 1620 | 144 | 11 min 27 s | 14 min 1 s | 14.8 GiB | 15.6 GiB | 50.1 GiB | 1 |
| [Living room](living_room.jpg) | 2880 x 1800 | 2,048 | 2 min 40 s | 2 min 56 s | 8.9 GiB | 11.1 GiB | 9.5 GiB | 3 |
| [Gemstones](gemstones.jpg) | 2880 x 1800 | 24,576 | 14 min 10 s | 14 min 18 s | 2.6 GiB | 3.4 GiB | 2.5 GiB | 1 |
| [Chess](chess_macro.jpg) | 2560 x 1440 | 2,048 | 50 s | 1 min 19 s | 11.3 GiB | 14.0 GiB | 16.4 GiB | 3 |
| [Creature](fluffy_creature.jpg) | 2560 x 1440 | 2,048 | 4 min 17 s | 4 min 43 s | 14.4 GiB | 17.1 GiB | 12.2 GiB | 1 |
| [Iridescent folds](iridescent_folds.jpg) | 2560 x 1440 | 2,048 | 1 min 3 s | 1 min 11 s | 3.4 GiB | 6.0 GiB | 4.7 GiB | 1 |
| [Candlelight](candlelight.jpg) | 2700 x 2160 | 2,048 | 1 min 39 s | 1 min 55 s | 6.6 GiB | 8.7 GiB | 6.9 GiB | 3 |

## How to read the table

- **Max. samples:** the limit per pixel. Adaptive sampling stops most pixels earlier.
- **Render time:** the time Cycles reports for rendering, without loading the scene.
- **Total time:** the whole husk process, from start to exit.
- **GPU memory, Cycles:** the peak of Cycles' own allocations, from its log.
- **GPU memory, process:** the peak dedicated GPU memory of the husk process in the Windows counters, read about every 2 seconds.
- **RAM:** the peak of the husk process.
- **Runs:** the times are the median of this many runs. Those of three runs lay within 0.6 s of each other in render time.

## Setup

| | |
|---|---|
| GPU | NVIDIA GeForce RTX 4090 (24 GB), driver 621.47, OptiX |
| CPU, RAM | AMD Ryzen 9 5950X, 128 GB |
| Houdini | 22.0.429, rendered with husk |
| hCycles | Builds of December 2026. Brushed metal and Iridescent folds: the current version. The others: slightly older development builds, so times of the current version can differ by a few percent |
| Denoiser | OpenImageDenoise |

One render ran at a time on an otherwise idle GPU, after a warm-up render of the same scene, so shader compilation on the
first render is not included. Ink outline, Brushed metal and Iridescent folds had no warm-up render. Above the clouds uses the ray marching volume method instead of the default one.
