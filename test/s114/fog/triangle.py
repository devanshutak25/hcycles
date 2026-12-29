# SPDX-License-Identifier: Apache-2.0
"""Run the triangle sampler denominator on an AVX2 host from an x64 MSVC prompt."""
import argparse
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("cycles", type=Path, nargs="?", default=Path(__file__).resolve().parents[3] / "cycles")
kernel = parser.parse_args().cycles / "src/kernel/light/triangle.h"
source = kernel.read_text(encoding="utf8")
begin = source.index("\n", source.index("const float num = (v * cos_phi")) + 1
end = source.index("const float q =", begin)
denominator = source[begin:end]
program = r"""
#include <immintrin.h>
#include <cstdio>

// The two possible contractions and an unfused sum give three distinct answers.
// Keep the probe inputs at run time so constant folding cannot supply an answer.
// Vary register allocation by passing sin_alpha or sin_phi on the stack.
__declspec(noinline) float sample(float v, float sin_phi, float u, float cos_phi, float sin_alpha)
{
#include "denominator.h"
  return den;
}

__declspec(noinline) float reordered(float cos_phi, float u, float sin_alpha, float v, float sin_phi)
{
#include "denominator.h"
  return den;
}

int main()
{
  volatile float inputs[] = {
      0x1.ae5dfep-3f, -0x1.8eb5p-2f, 0x1.f98aep-4f, 0x1.d79868p-1f, 0x1.34ca48p-1f};
  const float got = sample(inputs[0], inputs[1], inputs[2], inputs[3], inputs[4]);
  const float other = reordered(inputs[3], inputs[2], inputs[4], inputs[0], inputs[1]);
#if defined(__KERNEL_AVX2__) && defined(_M_FP_FAST)
  constexpr float expected = 0x1.3ad854p-6f; // fma(v, sin_phi, rounded(u * cos_phi))
#else
  constexpr float expected = 0x1.3ad856p-6f; // both products rounded
#endif
  std::printf("original %a, reordered %a, expected %a\n", got, other, expected);
  return got != expected || other != expected;
}
"""

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    (work / "denominator.h").write_text(denominator, encoding="utf8")
    (work / "probe.cpp").write_text(program, encoding="utf8")
    avx2 = ["/arch:AVX2", "/D__KERNEL_AVX2__"]
    for flags in [avx2 + ["/fp:fast"], avx2 + ["/fp:precise"], ["/fp:fast"]]:
        print(" ".join(flags), flush=True)
        subprocess.run(["cl", "/nologo", "/std:c++20", "/O2", *flags, "probe.cpp"],
                       cwd=work, check=True, timeout=60)
        subprocess.run([work / "probe.exe"], check=True, timeout=10)
