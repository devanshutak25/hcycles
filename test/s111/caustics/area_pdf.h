// SPDX-License-Identifier: Apache-2.0
// Run the MNEE area update and its caller with a fixed receiver sample.
// A 2D section is sufficient for the direction cosines and distances here.
#include <algorithm>
#include <cassert>

namespace area_pdf {
#define ccl_device_forceinline inline
#define ccl_device inline
#define ccl_global
#define ccl_optional_struct_init {}
#define kernel_assert assert
#define AS_SHADER_DATA(ptr) (ptr)
#undef kernel_data_fetch
#define kernel_data_fetch(table, index) table[index]
constexpr float M_PI_F = 3.14159265f, M_1_PI_F = 1 / M_PI_F;
using std::max;
using uint = unsigned int;
struct float3 { float x, y; };
float3 operator-(float3 a) { return {-a.x, -a.y}; }
float3 operator-(float3 a, float3 b) { return {a.x - b.x, a.y - b.y}; }
float dot(float3 a, float3 b) { return a.x * b.x + a.y * b.y; }
float tan_angle(float3 a, float3 b) { return fabsf(a.x*b.y-a.y*b.x) / dot(a,b); }
float safe_divide(float a, float b) { return b ? a / b : 0; }
float3 safe_normalize_len(float3 a, float *t) {
  *t = sqrtf(dot(a, a));
  return {safe_divide(a.x, *t), safe_divide(a.y, *t)};
}
float light_pdf_area_to_solid_angle(float3 n, float3 d, float t) { return sqr(t) / dot(n,d); }
int zero_float2() { return 0; }
enum { LIGHT_AREA, LIGHT_SPOT, LIGHT_POINT, LIGHT_TRIANGLE, SD_OBJECT_CAUSTICS_RECEIVER,
       PRNG_LIGHT, DEVICE_KERNEL_INTEGRATOR_SHADOW_PATH_MNEE_PENDING };
struct KernelLight {
  struct { float local_radius = 0; } spot;
  struct { float invarea = 0.5f, normalize_spread = 0, tan_half_spread = 1; float3 dir{0,-1}; } area;
  bool use_caustics = true;
} lights[1];
struct LightSample {
  int type = LIGHT_AREA, prim = 0;
  float3 P{3,4}, D{0.6f,0.8f}, Ng{0,-1};
  float t = 5, pdf_selection = 0.25f, pdf = 2, eval_fac = 99;
};
void point_light_mnee_sample_update(...) {}
void spot_light_mnee_sample_update(...) {}
float area_light_spread_attenuation(float3, float3, float, float);
template<bool> bool area_light_eval(const KernelLight *light, float3 P, float3 *sample,
                                     LightSample *ls, int, bool sample_coord) {
  // Stand-in for position sampling. The old code also requested a new density
  // here for finite spread, which should never replace the original measure.
  if (sample_coord) {
    *sample = {P.x, 4};
    ls->pdf = 1;
    ls->eval_fac = 0.5f;
    return true;
  }
  ls->pdf = 3;
  ls->eval_fac = M_1_PI_F * fabsf(light->area.invarea);
  if (light->area.normalize_spread > 0) {
    ls->eval_fac *= area_light_spread_attenuation(
        ls->D, ls->Ng, light->area.tan_half_spread, light->area.normalize_spread);
  }
  return true;
}

struct ShaderData {
  int object_flag = SD_OBJECT_CAUSTICS_RECEIVER, runtime_flag = 0;
  float time = 0;
  float3 P{0,0}, N{0,1};
};
using ShaderDataCausticsStorage = ShaderData;
using IntegratorShadowState = int;
struct RNGState {};
struct { struct { bool use_direct_light = true; } integrator; } kernel_data;
float3 path_state_rng_3D(...) { return {}; }
int light_link_receiver_nee(...) { return 0; }
float zero_spectrum() { return 0; }
float3 zero_float3() { return {}; }
static int samples, writes;
static LightSample original, updated;
bool light_sample_from_position(int, float3, float, float3, float3, int, int, uint,
                                uint32_t, LightSample *ls) {
  *ls = original;
  ++samples;
  return true;
}
void light_sample_to_surface_shadow_ray(...) {}
int integrator_shadow_path_init(...) { return 1; }
void integrator_state_write_mnee(...) { ++writes; }
void light_sample_update(int, LightSample *, float3, float3, uint32_t);
ShaderEvalResult kernel_path_mnee_sample(int, State *, ShaderData *, ShaderData *, const RNGState *,
                                         LightSample *ls, float *, float3 *, int &count) {
  light_sample_update(0, ls, {3,2}, {}, 0);
  updated = *ls;
  count = 2;
  return samples == 1 ? SHADER_EVAL_CACHE_MISS : SHADER_EVAL_OK;
}

#include "area_functions.h"

int run() {
  int failed = 0, checks = 0;
  auto check = [&](const char *name, bool ok) {
    ++checks;
    if (!ok) { ++failed; std::printf("FAIL %s\n", name); }
  };
  auto near = [](float a, float b) { return fabsf(a-b) < 1e-6f; };
  // The original 2 sr^-1 includes selection. Its area density is 2 * 0.8 / 25.
  auto update = [](LightSample ls, float3 p) {
    light_sample_update(0, &ls, p, {}, 0);
    return ls;
  };
  auto a = update(original, {3,2});
  auto b = update(original, {2,2});
  check("receiver density", near(a.pdf, 0.064f) && near(b.pdf, a.pdf));
  check("final ray", near(a.t, 2) && near(a.D.y, 1) && near(b.t, sqrtf(5)));
  check("rect radiance", near(a.eval_fac, 0.5f * M_1_PI_F));
  lights[0].area.invarea = -0.5f;
  lights[0].area.normalize_spread = 2;
  b = update(original, {2,2.5f});
  check("ellipse spread", near(b.eval_fac, M_1_PI_F / 3) && near(b.pdf, a.pdf));
  check("outside spread", update(original, {1,3}).eval_fac == 0);
  check("back face", update(original, {3,5}).eval_fac == 0);
  auto tangent = original;
  tangent.D = {1,0};
  a = update(tangent, {3,2});
  check("tangent", a.eval_fac == 0 && a.pdf > 0);
  lights[0].area.tan_half_spread = 0;
  a = update(original, {2,2});
  check("fixed direction", a.P.x == 2 && a.pdf == 0.25f && a.eval_fac == 0.5f);
  lights[0] = KernelLight{};
  ShaderData receiver;
  State state;
  const auto first = integrate_surface_mnee(0, &state, &receiver, nullptr);
  check("cache miss", first == SHADER_EVAL_CACHE_MISS && writes == 0 && near(updated.pdf, 0.064f));
  const auto second = integrate_surface_mnee(0, &state, &receiver, nullptr);
  check("fresh sample after retry", second == SHADER_EVAL_OK && samples == 2 && writes == 1 &&
        near(updated.pdf, 0.064f) && near(updated.eval_fac, 0.5f * M_1_PI_F));
  std::printf("MNEE area light: %d checks, %d failed\n", checks, failed);
  return failed;
}
}  // namespace area_pdf
