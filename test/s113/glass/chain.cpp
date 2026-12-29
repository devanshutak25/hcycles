// SPDX-License-Identifier: Apache-2.0
#include <cstdint>
#include <cstdio>

using uint = unsigned int;
#define ccl_device_inline inline
#include "state.h"

constexpr uint caster = SD_OBJECT_CAUSTICS_CASTER, receiver = SD_OBJECT_CAUSTICS_RECEIVER;
constexpr int bounce = LABEL_REFLECT | LABEL_DIFFUSE;
constexpr int reflect = LABEL_REFLECT | LABEL_SINGULAR;
constexpr int transmit = LABEL_TRANSMIT | LABEL_SINGULAR;
constexpr int chain = PATH_MNEE_RECEIVER_ANCESTOR;
constexpr int covered = chain | PATH_MNEE_CULL_LIGHT_CONNECTION;

// Evaluate the actual transmission NEE early return with a synthetic light and surface.
bool suppress_nee(uint8_t state, bool is_transmission = true, uint flags = caster,
                  bool caustic = true, bool triangle = false, int mnee_vertex_count = 0)
{
  constexpr int LIGHT_TRIANGLE = 1;
  constexpr bool SHADER_EVAL_EMPTY = true;
  struct Surface { uint object_flag; } shading{flags};
  const auto *sd = &shading;
  struct Light { int type; bool use_caustics; } ls{triangle, caustic};
#define INTEGRATOR_STATE(s, path, field) (s)
#define kernel_data_fetch(table, key) ls
#include "nee.h"
  return false;
}

int main()
{
  int checks = 0, failed = 0;
  auto check = [&](const char *name, bool ok) {
    ++checks;
    if (!ok) {
      ++failed;
      std::printf("FAIL %s\n", name);
    }
  };
  const auto start = path_state_mnee_next(0, bounce, receiver, false);
  const auto enter = path_state_mnee_next(start, transmit, caster, true);
  const auto exit = path_state_mnee_next(enter, transmit, caster, true);
  check("receiver only", start == chain);
  check("transmission NEE on entry", suppress_nee(start));
  check("first interface", enter == covered && suppress_nee(enter));
  check("second interface", exit == covered);
  const auto tir = path_state_mnee_next(enter, reflect, caster, true);
  check("internal reflection", tir == 0 && !suppress_nee(tir));
  check("transmission after internal reflection", path_state_mnee_next(tir, transmit, caster, true) == 0);
  check("reflection at first interface", path_state_mnee_next(start, reflect, caster, true) == 0);
  check("camera through glass", path_state_mnee_next(0, transmit, caster, true) == 0 && !suppress_nee(0));
  check("singular receiver", path_state_mnee_next(0, reflect, receiver, true) == 0);
  check("unmarked bounce", path_state_mnee_next(enter, bounce, 0, false) == 0);
  check("volume scattering", path_state_mnee_next(enter, LABEL_VOLUME_SCATTER, 0, false) == 0);
  check("ray portal", path_state_mnee_next(enter, LABEL_RAY_PORTAL | LABEL_TRANSMIT, 0, false) == 0);
  check("transparent traversal", path_state_mnee_next(enter, LABEL_TRANSPARENT, 0, false) == enter);
  check("non-refractive transmission", path_state_mnee_next(start, transmit, caster, false) == 0);
  check("new receiver", path_state_mnee_next(enter, bounce, receiver, false) == chain);
  check("unrelated flags", path_state_mnee_next(covered | PATH_MNEE_VALID | PATH_MNEE_SAMPLED,
        reflect, caster, true) == (PATH_MNEE_VALID | PATH_MNEE_SAMPLED));
  check("reflection NEE", !suppress_nee(start, false));
  check("non-caster NEE", !suppress_nee(start, true, 0));
  check("other lights", !suppress_nee(start, true, caster, false));
  check("triangle light", !suppress_nee(start, true, caster, true, true));
  check("MNEE already sampled", !suppress_nee(start, true, caster, true, false, 2));
  std::printf("MNEE forward paths and NEE: %d checks, %d failed\n", checks, failed);
  return failed > 0;
}
