// SPDX-License-Identifier: Apache-2.0
// Run via bounce.py. Each ray travels one unit along the same axis.
#include <cmath>
#include <cstdint>
#include <cstdio>

#define ccl_device_inline inline
#define ccl_private
#define INTEGRATOR_STATE(s, group, field) ((s)->field)
#define INTEGRATOR_STATE_WRITE INTEGRATOR_STATE
#define kernel_data_fetch(table, index) (index)
constexpr int SR_CACHE_MISS = 1, OBJECT_NONE = -1, PATH_RAY_VISIBILITY_TRANSMIT = 2,
              PATH_RAY_VISIBILITY_DIFFUSE = 4, PATH_RAY_FLAG_NONE = 0,
              KERNEL_FEATURE_NODE_MASK_SURFACE_SHADOW = 1;
constexpr float MNEE_MIN_DISTANCE = 0.001f;
enum ShaderEvalResult { SHADER_EVAL_OK, SHADER_EVAL_EMPTY, SHADER_EVAL_CACHE_MISS };
struct State {
  int bounce = 9, diffuse_bounce = 3, transmission_bounce = 5, flag = 0;
  bool matches(int total, int diffuse, int transmission) const {
    return bounce == total && diffuse_bounce == diffuse && transmission_bounce == transmission;
  }
};
using IntegratorState = State *;
using KernelGlobals = int;
using float3 = float;
using Spectrum = float;
struct ShaderData { int runtime_flag, object, prim; float P, dP, time; };
struct ShaderClosure {};
struct ManifoldVertex {
  float p, n = 1;
  int object = 7, prim = 0, shader = 0;
  struct { float x, y; } uv = {};
};
constexpr int LIGHT_AREA = 2;
constexpr float M_2PI_F = 6.283185307f;
struct LightSample {
  float P = 3, D = 1, eval_fac = 1, pdf = 1, pdf_selection = 1;
  int object = 8, prim = 0, type = 0;
};
struct Ray {
  struct { int light_object, light_prim, object, prim; } self;
  float tmin, tmax, time, P, D, dP, dD;
};
struct Intersection { int object, prim; float t; };

enum Event { InitialMiss, Singular, WrongObject, EarlyHit, ShaderMiss, NoClosure, Clear };
struct Case {
  const char *name;
  Event event;
  int vertex;
  ShaderEvalResult expected;
  int evaluations;
};
static Case test;
static int probes, evaluations;
static bool shader_depth_ok;

float normalize_len(float x, float *len) { *len = fabsf(x); return x / *len; }
float one_spectrum() { return 1; }
float sqr(float x) { return x * x; }
float dot(float x, float y) { return x * y; }
float differential_make_compact(float x) { return x; }
float differential_zero_compact() { return 0; }
void light_sample_update(...) {}
void shader_setup_from_sample(...) {}
float mnee_eval_bsdf_contribution(...) { return 1; }
bool mnee_compute_transfer_matrix(ShaderData *, LightSample *, bool, int, ManifoldVertex *,
                                  float *transfer, float *dh) {
  *transfer = *dh = 1;
  return test.event != Singular;
}
bool scene_intersect(int, const Ray *ray, int, Intersection *hit) {
  const int vi = probes++;
  *hit = {7, 0, ray->tmax};
  if (vi == test.vertex && test.event == WrongObject) hit->object = 42;
  if (vi == test.vertex && test.event == EarlyHit) hit->t -= 0.25f;
  return true;
}
template<int> void surface_shader_eval(int, State *state, ShaderData *sd, ...) {
  const int vi = evaluations++;
  shader_depth_ok &= state->matches(10 + vi, 4, 5 + vi);
  sd->runtime_flag = test.event == ShaderMiss && vi == test.vertex ? SR_CACHE_MISS : 0;
}
ShaderClosure *mnee_refractive_closure(ShaderData *) {
  static ShaderClosure closure;
  return test.event == NoClosure && evaluations - 1 == test.vertex ? nullptr : &closure;
}

#include "contribution.h"
#include "projection.h"
#include "area_pdf.h"

int main() {
  const Case cases[] = {
      {"initial cache miss", InitialMiss, -1, SHADER_EVAL_CACHE_MISS, 0},
      {"transfer failure", Singular, -1, SHADER_EVAL_EMPTY, 0},
      {"first object mismatch", WrongObject, 0, SHADER_EVAL_EMPTY, 0},
      {"second object mismatch", WrongObject, 1, SHADER_EVAL_EMPTY, 1},
      {"second segment early hit", EarlyHit, 1, SHADER_EVAL_EMPTY, 1},
      {"second shader cache miss", ShaderMiss, 1, SHADER_EVAL_CACHE_MISS, 2},
      {"missing second closure", NoClosure, 1, SHADER_EVAL_EMPTY, 2},
      {"success", Clear, -1, SHADER_EVAL_OK, 2},
  };
  int failed = 0;
  for (const Case &c : cases) {
    test = c;
    probes = evaluations = 0;
    shader_depth_ok = true;
    State state;
    ShaderData receiver{}, shader{};
    if (test.event == InitialMiss) shader.runtime_flag = SR_CACHE_MISS;
    ManifoldVertex vertices[] = {{1}, {2}};
    LightSample light;
    float throughput, wo;
    const auto result = mnee_path_contribution(
        0, &state, &receiver, &shader, &light, false, 2, vertices, &throughput, &wo);
    if (result != c.expected || evaluations != c.evaluations || !shader_depth_ok ||
        !state.matches(9, 3, 5)) {
      std::printf("FAIL %s result=%d evaluations=%d shader_depth_ok=%d final=%d/%d/%d\n",
                  c.name, result, evaluations, shader_depth_ok, state.bounce,
                  state.diffuse_bounce, state.transmission_bounce);
      ++failed;
    }
  }
  std::printf("MNEE bounce counters: %zu cases, %d failed\n", sizeof(cases) / sizeof(Case), failed);
  failed += projection::run();
  failed += area_pdf::run();
  return failed != 0;
}
