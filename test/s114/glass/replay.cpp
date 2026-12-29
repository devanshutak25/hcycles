// SPDX-License-Identifier: Apache-2.0
// Collinear receiver, glass entry, glass exit and light at 0, 1, 2 and 3 world units.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <initializer_list>

using uint = unsigned int;
#include "flags.h"
#define ccl_device_inline inline
#define ccl_device_forceinline inline
#define __MNEE__
#define ccl_global
#define ccl_private
#define ccl_optional_struct_init {}
#define INTEGRATOR_STATE(s, group, field) ((s)->group.field)
#define INTEGRATOR_STATE_WRITE INTEGRATOR_STATE
#define kernel_data_fetch(table, index) table[index]
#define AS_SHADER_DATA(p) (p)
using KernelGlobals = int;
using float3 = float;
struct float2 { float x = 0, y = 0; };
struct packed_normal {
  uint value = 1;
  packed_normal() = default;
  packed_normal(float n) : value(n > 0) {}
  float decode() const { return value ? 1.0f : -1.0f; }
};
float len(float3 v) { return fabsf(v); }
float len(float2 v) { return hypotf(v.x, v.y); }
float sqr(float v) { return v * v; }
float dot(float3 a, float3 b) { return a * b; }
float3 normalize_len(float3 x, float *l) { *l = len(x); return x / *l; }
float3 safe_normalize_len(float3 x, float *l) { return normalize_len(x, l); }
float differential_zero_compact() { return 0; }
float2 zero_float2() { return {}; }
float intersection_t_offset(float t) { return t + .0001f; }

constexpr int PRIMITIVE_TRIANGLE = 1, SHADER_SMOOTH_NORMAL = 4, SD_HAS_BUMP = 8;
constexpr int SR_BSDF_HAS_DISPERSION = 1, SR_BACKFACING = 2;
constexpr int LIGHT_AREA = 2, PATH_RAY_VISIBILITY_TRANSMIT = 4;
constexpr float M_2PI_F = 6.283185307f;
struct Path {
  uint8_t mnee = 0;
  uint mnee_receiver_Ng = 0;
  int mnee_receiver_object, mnee_receiver_prim, mnee_caster_object, mnee_caster_shader;
  float mnee_receiver_P, mnee_entry_P, mnee_caster_ior;
};
struct Ray {
  struct { int object, prim, light_object, light_prim; } self;
  float P = 2, D = 1, time = 4, dP, dD, tmin, tmax;
};
struct Intersection { int object = 9, prim = 0, type = 1; float t = 1, u = 0; };
enum DeviceKernel {
  closest, DEVICE_KERNEL_INTEGRATOR_INTERSECT_MNEE, DEVICE_KERNEL_INTEGRATOR_SHADE_LIGHT_FORWARD
};
struct State { Path path; Ray ray; Intersection isect; DeviceKernel queued = closest; };
using IntegratorState = State *;
using ConstIntegratorState = const State *;
struct ShaderData {
  float P = 0, Ng = 1, time, dP;
  int object = 5, prim = 7, type = 1, shader = 4, shader_flag = 0, runtime_flag = 0;
};
using ShaderDataCausticsStorage = ShaderData;
struct LightSample { float P, D, t, Ng, pdf, pdf_selection; int type = LIGHT_AREA; };
struct LightEval { float pdf; };
struct KernelLight {
  struct { float dir = -1, tan_half_spread = 1; } area;
  int type = LIGHT_AREA, object_id = 8;
  bool use_caustics = true;
};
struct ManifoldVertex { float p, n = 1; };
KernelLight lights[1];
int tri_shader[] = {4, 4, 4};

struct Scenario {
  int hits = 2, probes = 0;
  float transfer = 1, correction = 0, offset = 0, density = 9;
  bool solve = true, invert = true, valid = true;
} test;
LightEval area_light_eval_from_intersection(const KernelLight *, float p, float d, float t)
{
  test.valid &= p == 0 && d == 1 && t == 3;
  return {test.density};
}
bool scene_intersect(int, const Ray *ray, int, Intersection *hit)
{
  test.valid &= ray->P == 0 && ray->D == 1 && ray->tmax == 3 && ray->time == 4;
  if (!test.probes) {
    test.valid &= ray->self.object == 5 && ray->self.prim == 7 && ray->tmin == 0;
  }
  else {
    test.valid &= ray->self.object == 9 && ray->tmin > test.probes;
  }
  if (test.probes >= test.hits) return false;
  hit->prim = test.probes++;
  hit->t = float(test.probes);
  return true;
}
uint intersection_get_object_flags(int, const Intersection *) { return SD_OBJECT_CAUSTICS_CASTER; }
void mnee_setup_manifold_vertex(int, ManifoldVertex *v, float eta, float2 h, const Ray *,
                                const Intersection *hit, ShaderData *)
{
  test.valid &= eta == 1.5f && h.x == 0 && h.y == 0;
  v->p = hit->t;
}
bool mnee_solve_chain(int, ShaderData *, ShaderData *, const LightSample *ls, bool fixed,
                      int count, ManifoldVertex *v)
{
  test.valid &= !fixed && count == 2 && ls->P == 3;
  v[1].p += test.offset;
  return test.solve;
}
bool mnee_solve_matrix_h_to_x(int, ManifoldVertex *, float2 *dx)
{
  dx[1].x = test.correction;
  return test.invert;
}
bool mnee_compute_transfer_matrix(ShaderData *, LightSample *, bool, int, ManifoldVertex *,
                                 float *transfer, float *determinant)
{
  *transfer = test.transfer;
  *determinant = 1;
  return true;
}
constexpr int PRIMITIVE_LAMP = 2;
void integrator_path_next(State *state, DeviceKernel current, DeviceKernel next)
{
  test.valid &= state->queued == current;
  state->queued = next;
}
#include "replay.h"

void run_intersect_mnee(int kg, State *state)
{
  ShaderData sd{};
#include "dispatch.h"
  test.valid = false;
}
float shade_light(Intersection isect, float eval)
{
  constexpr float SHADER_EVAL_EMPTY = 0;
#include "emission.h"
  return eval;
}

float direct_transfer(float dw0_dx1, float dx1_dxlight, LightSample *ls, bool light_fixed_direction)
{
#include "guard.h"
  return G;
}
bool light_skipped(uint8_t path_mnee, bool is_main_path, const KernelLight *klight)
{
  do {
#include "skip.h"
    return false;
  } while (false);
  return true;
}
int main()
{
  int checks = 0, failed = 0;
  auto check = [&](const char *name, bool ok) {
    ++checks;
    if (!ok) { ++failed; std::printf("FAIL %s\n", name); }
  };
  State state{};
  ShaderData surface{};
  auto bounce = [&](int label, uint object_flags, float eta, float roughness = 0) {
    auto &flags = state.path.mnee;
    const uint8_t previous = flags;
    flags = path_state_mnee_next(previous, label, object_flags, label & LABEL_TRANSMIT);
    integrate_surface_mnee_record(&state, &surface, previous, label, {roughness, roughness}, eta);
    return flags;
  };
  constexpr int transmit = LABEL_TRANSMIT | LABEL_SINGULAR;
  constexpr uint caster = SD_OBJECT_CAUSTICS_CASTER;
  check("receiver", bounce(LABEL_REFLECT | LABEL_DIFFUSE, SD_OBJECT_CAUSTICS_RECEIVER, 1) &
                        PATH_MNEE_REPLAY_RECEIVER);
  surface.P = 1;
  surface.object = 9;
  const auto receiver = state;
  check("entry", bounce(transmit, caster, 1.5f) & PATH_MNEE_REPLAY_ENTRY);
  const auto entry = state;
  check("transparent", bounce(LABEL_TRANSPARENT, 0, 1) == entry.path.mnee);
  surface.runtime_flag = SR_BACKFACING;
  surface.P = 2;
  const auto exit_flags = bounce(transmit, caster, 1.0f / 1.5f);
  check("exit", exit_flags & PATH_MNEE_REPLAY_EXIT);
  const auto exit_state = state;
  check("third interface", !(bounce(transmit, caster, 1) & PATH_MNEE_REPLAY_EXIT));
  state = entry;
  check("wrong IOR", !(bounce(transmit, caster, .5f) & PATH_MNEE_REPLAY_EXIT));
  state = entry;
  ++surface.object;
  check("wrong caster", !(bounce(transmit, caster, 1.0f / 1.5f) & PATH_MNEE_REPLAY_EXIT));
  --surface.object;
  state = entry;
  check("internal reflection", bounce(LABEL_REFLECT | LABEL_SINGULAR, caster, 1) == 0);
  state = receiver;
  surface.runtime_flag = 0;
  check("rough", !(bounce(transmit, caster, 1.5f, .001f) & PATH_MNEE_REPLAY_ENTRY));
  state = receiver;
  surface.runtime_flag = SR_BSDF_HAS_DISPERSION;
  check("dispersion", !(bounce(transmit, caster, 1.5f) & PATH_MNEE_REPLAY_ENTRY));
  state = receiver;
  surface.runtime_flag = 0;
  surface.shader_flag = SD_HAS_BUMP;
  check("bump", !(bounce(transmit, caster, 1.5f) & PATH_MNEE_REPLAY_ENTRY));
  state = receiver;
  surface.shader_flag = 0;
  surface.shader = 0;
  check("flat normals", !(bounce(transmit, caster, 1.5f) & PATH_MNEE_REPLAY_ENTRY));
  state = exit_state;
  check("scatter clears replay", bounce(LABEL_VOLUME_SCATTER, 0, 1) == 0);
  state = exit_state;
  check("glossy receiver clears replay",
        bounce(LABEL_REFLECT | LABEL_GLOSSY, SD_OBJECT_CAUSTICS_RECEIVER, 1) ==
        PATH_MNEE_RECEIVER_ANCESTOR);
  KernelLight lamp;
  check("main ray", !light_skipped(exit_flags, true, &lamp));
  check("dedicated shadow", light_skipped(exit_flags, false, &lamp));
  check("single interface", light_skipped(entry.path.mnee, true, &lamp));
  lamp.area.tan_half_spread = 0;
  check("fixed direction", light_skipped(exit_flags, true, &lamp));
  lamp.type = 1;
  lamp.area.tan_half_spread = 1;
  check("point light", light_skipped(exit_flags, true, &lamp));
  lamp.use_caustics = false;
  check("unmarked light", !light_skipped(exit_flags, true, &lamp));

  auto coverage = [&]() {
    ShaderData sd{};
    const float c = mnee_forward_coverage(0, &exit_state, &sd);
    check("receiver, seed interval, eta and endpoint", test.valid);
    test = {};
    return c;
  };
  check("same root", coverage() == 1);
  for (int hits : {0, 1, 3}) {
    test.hits = hits;
    check("missing or different seed topology", coverage() == 0);
  }
  test.solve = false;
  check("failed Newton solve", coverage() == 0);
  test.invert = false;
  check("singular transfer", coverage() == 0);
  test.offset = .2f;
  check("other root", coverage() == 0);
  test.offset = .005f;
  test.correction = .004f;
  check("same root within Newton uncertainty", coverage() == 1);
  test.density = 0;
  check("outside emitter proposal", coverage() == 0);
  tri_shader[1] = 5;
  test.solve = false;
  check("unknown material keeps legacy cull", coverage() == 1);
  tri_shader[1] = 4;
  for (float density : {.25f, 1.0f, 4.0f}) {
    for (float select : {.01f, 1.0f}) {
      LightSample ls{};
      ls.pdf = density * select;
      ls.pdf_selection = select;
      test.density = density * 9;
      test.transfer = 128;
      const float direct = direct_transfer(1, test.transfer, &ls, false);
      const float forward = 128 * (1 - coverage());
      check("guard complement", direct > 0 && forward > 0 && fabsf(direct + forward - 128) < 1e-4f);
    }
  }
  auto dispatch = [&](bool caustic, bool solved, float transfer) {
    state = exit_state;
    state.isect.type = PRIMITIVE_LAMP;
    lights[0].use_caustics = caustic;
    test.solve = solved;
    test.transfer = transfer;
    integrator_intersect_next_light<closest>(0, &state, &state.isect);
    if (state.queued == DEVICE_KERNEL_INTEGRATOR_INTERSECT_MNEE) run_intersect_mnee(0, &state);
    check("forward queue", state.queued == DEVICE_KERNEL_INTEGRATOR_SHADE_LIGHT_FORWARD && test.valid);
    check("only marked lights replay", (test.probes > 0) == caustic);
    test = {};
    return shade_light(state.isect, 8);
  };
  check("unmarked emission", dispatch(false, true, 1) == 8);
  check("covered emission", dispatch(true, true, 1) == 0);
  check("missed emission", dispatch(true, false, 1) == 8);
  check("clipped emission", dispatch(true, true, 8 * M_2PI_F) == 4);
  std::printf("MNEE forward replay: %d checks, %d failed\n", checks, failed);
  return failed != 0;
}
