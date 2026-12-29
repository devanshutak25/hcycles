// SPDX-License-Identifier: Apache-2.0
// Scalar projection tests for the actual Newton loop. The constraint and scene
// stubs exercise ray intervals, not optical convergence or final visibility.
namespace projection {
constexpr int PRIM_NONE = -1;
struct float2 { float x, y; };
struct ShaderData { int object = 1, prim = 0; float P = 0, Ng = 1, dP = 0, time = 0; };
struct ManifoldVertex {
  float p, dp_du = 1, dp_dv = 0, n = 1, eta = 1, n_offset = 0, constraint = 1;
  int object = 7, prim = 0;
};
static bool retry;
static int hits, skipped;
float len(float x) { return fabsf(x); }
float min(float x, float y) { return fminf(x, y); }
float intersection_t_offset(float t) { return t + 0.001f; }
bool mnee_compute_constraint_derivatives(int count, ManifoldVertex *v, float, bool, float) {
  if (hits == count) {
    for (int i = 0; i < count; ++i) v[i].constraint = 0;
  }
  return true;
}
bool mnee_solve_matrix_h_to_x(int count, ManifoldVertex *, float2 *dx) {
  for (int i = 0; i < count; ++i) dx[i] = {retry ? -3.f : -0.1f, 0};
  return true;
}
bool scene_intersect(int, Ray *ray, int, Intersection *hit) {
  // Skip an unrelated object two units from the first origin. In the retry
  // test the first projection then misses the caster and the damped ray hits
  // a nearer patch. Otherwise the second interface is just 0.51 units away.
  if (ray->P == 0 && ray->tmin <= 2 && (!retry || skipped == 0)) {
    ++skipped;
    *hit = {42, 1, 2};
    return true;
  }
  if (retry && ray->tmax > 4) return false;
  const float t = retry ? 1.95f : (ray->P == 0 ? 3.01f : 0.51f);
  if (t < ray->tmin || t > ray->tmax) return false;
  ++hits;
  *hit = {7, 0, t};
  return true;
}
void mnee_setup_manifold_vertex(int, ManifoldVertex *v, float, float, Ray *ray,
                                Intersection *hit, ShaderData *) {
  v->p = ray->P + ray->D * hit->t;
}

#include "solver.h"

int run() {
  int failed = 0;
  for (int count = 1; count <= 2; ++count) {
    retry = count == 1;
    skipped = hits = 0;
    ShaderData receiver, shader;
    LightSample light;
    light.P = 5;
    ManifoldVertex vertices[] = {{retry ? 1.8f : 3.f}, {3.5f}};
    const bool solved = mnee_newton_solver(0, &receiver, &shader, &light, false, count, vertices);
    if (!solved || hits != count || skipped != 1) {
      std::printf("FAIL projection %s hits=%d skipped=%d\n", retry ? "retry" : "vertex",
                  hits, skipped);
      ++failed;
    }
  }
  std::printf("MNEE projection intervals: 2 cases, %d failed\n", failed);
  return failed;
}
}  // namespace projection
