# Triangle light sampling and strict fog parity

The `visibility_edit` scene includes an emissive floor. A sampled direction
from a triangle on that floor can affect visibility through the fog.
The differing computation was in the spherical triangle sampler inlined
into the emitter overload of `light_sample<false>`.

MSVC AVX2 with `/fp:fast` can fuse either multiplication in
`v * sin_phi + u * cos_phi`. In S96 it rounded `u * cos_phi` first.
In S112 it rounded `v * sin_phi` first. Replacing only the three
instructions that form this sum and its input `u` in a diagnostic S112
object restored both S96 frames. The unmodified S112 object changed
318 and 334 RGB pixels. An S113 source rebuild with the explicit
contraction also matched both frames under the same host.

On an AVX2 machine, run from the hcycles root in an x64 MSVC developer
prompt. Pass the Cycles checkout as an argument if it is outside the
submodule.

```powershell
python -B test/s114/fog/triangle.py
```

The probe compiles the actual denominator with two argument orders.
The chosen inputs distinguish the two possible contractions from rounding
both products. The test checks AVX2 fast, AVX2 precise and the default
MSVC x64 target with fast math. The unmodified expression reproduced both
contractions with MSVC 2022. The precise and fallback cases keep their
original arithmetic.

For the full render comparison, follow [the two-frame procedure](../../s112/visibility_cpu.py).
Use independent output directories for each build and CPU mode. Both
default and fallback must agree with their respective S96 frames.

On Houdini 22.0.508 the complete S114 build matched both S96 frames
exactly for default AVX2 fast math and for the fallback CPU kernel.
The default S113 comparison had 318 and 334 changed RGB pixels. The
test used the original four threads, 16 samples and unchanged references.
