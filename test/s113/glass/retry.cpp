// SPDX-License-Identifier: Apache-2.0
// Exercise real MNEE retry dispatch with deterministic Newton and intersection stubs.
#include <cmath>
#include <cfloat>
#include <cstdio>
#define ccl_device_inline inline
#define ccl_private
#define kernel_data_fetch(table, index) hit_shader

constexpr float MNEE_MIN_DISTANCE = .001f, M_2PI_F = 6.283185307f;
constexpr int LIGHT_AREA = 2, OBJECT_NONE = -1, PRIM_NONE = -1;
constexpr int PATH_RAY_VISIBILITY_TRANSMIT = 2, PRIMITIVE_TRIANGLE = 1;
using KernelGlobals = int;
struct float2 {float x=0, y=0;};
struct float3 {float x=0, y=0, z=0;};
float3 operator-(float3 a, float3 b) {return {a.x-b.x, a.y-b.y, a.z-b.z};}
float3 operator*(float s, float3 a) {return {s*a.x, s*a.y, s*a.z};}
float sqr(float a) {return a*a;}
float dot(float3 a, float3 b) {return a.x*b.x+a.y*b.y+a.z*b.z;}
float3 normalize(float3 a) {return (1.0f/sqrtf(dot(a,a)))*a;}
float2 zero_float2() {return {};}
float differential_make_compact(float v) {return v;}
float differential_zero_compact() {return 0;}
struct ShaderData {float time=3, dP=4;};
struct LightSample {int type=LIGHT_AREA; float pdf=1, pdf_selection=1;};
struct Ray {
  struct {int object,prim,light_object,light_prim;} self;
  float3 P,D;
  float tmin,tmax,time,dP,dD;
};
struct Intersection {int object=9, prim=42, type=1; float t=2;};
struct ManifoldVertex {
  float3 p, ng, dn_du, dn_dv;
  float2 n_offset;
  int object=9, prim=0, shader=12;
  float eta=1.5f;
};

int hit_shader=12, steps=0, found=2, end_index=0;
bool valid=true;
Intersection target;
bool mnee_newton_solver(int, const ShaderData *, ShaderData *, const LightSample *, bool,
                        int, ManifoldVertex *v)
{
  if (++steps == 2) {
    const auto &end = v[end_index];
    const auto &side = v[1-end_index];
    valid &= end.prim==42 && side.prim==5 && end.eta==1.5f && side.eta==1.5f;
  }
  // A failed walk can overwrite both original vertices.
  v[0].prim=v[1].prim=999;
  return steps==found;
}
bool scene_intersect(int, const Ray *r, int, Intersection *i)
{
  valid &= r->D.x == -1 && r->D.y == 0 && r->self.prim==5 && r->time==3 &&
           r->tmin==0 && r->self.object==9 && r->P.x==1;
  *i=target;
  return true;
}
void mnee_setup_manifold_vertex(int, ManifoldVertex *v, float eta, float2,
                                const Ray *, const Intersection *i, ShaderData *)
{
  v->prim=i->prim;
  v->ng={-1,0,0};
  v->eta=eta;
}

#include "retry.h"
float transfer(float dw0_dx1, float dx1_dxlight, LightSample *ls, bool light_fixed_direction)
{
#include "guard.h"
  return G;
}

int main()
{
  int checks=0, failures=0;
  auto check=[&](const char *name,bool ok) {
    ++checks;
    if(!ok) { ++failures; std::printf("FAIL %s\n",name); }
  };
  ManifoldVertex cap, side;
  cap.p={.5f,1,0}; cap.ng={0,1,0};
  side.p={1,.5f,0}; side.ng={1,0,0}; side.dn_du={0,0,1}; side.prim=5;
  auto run=[&](ManifoldVertex first, ManifoldVertex second, int expected_steps,
               bool expected_success, int count=2) {
    steps=0;
    valid=true;
    ManifoldVertex v[2]={first,second};
    ShaderData sd;
    LightSample ls;
    bool ok=mnee_solve_chain(0,&sd,&sd,&ls,false,count,v);
    return valid && ok==expected_success && steps==expected_steps;
  };
  check("cap to side",run(cap,side,2,true));
  end_index=1;
  check("side to cap",run(side,cap,2,true));
  end_index=0;
  found=1;
  check("keep first solution",run(cap,side,1,true));
  found=3;
  check("retry bound",run(cap,side,2,false));
  found=2;
  check("one interface",run(cap,side,1,false,1));
  check("slab",run(cap,cap,1,false));
  check("round",run(side,side,1,false));
  auto modified=cap;
  modified.n_offset.y=.05f;
  check("rough",run(modified,side,1,false));
  modified=cap; modified.object++;
  check("different objects",run(modified,side,1,false));
  modified=cap; modified.shader++;
  check("different shaders",run(modified,side,1,false));
  target.object++;
  check("unexpected object",run(cap,side,1,false));
  target.object--;
  hit_shader++;
  check("unexpected material",run(cap,side,1,false));
  auto weight=[](float g,float scale,float select, int light=LIGHT_AREA, bool fixed=false){
    LightSample ls;
    ls.type=light; ls.pdf_selection=select; ls.pdf=select/(2*sqr(scale));
    return transfer(g/sqr(scale),1,&ls,fixed)/ls.pdf*select;
  };
  auto near=[](float a,float b){return fabsf(a-b)<1.e-4f;};
  check("low transfer",near(weight(1,1,1),2));
  check("scale down",near(weight(4,.01f,1),8));
  check("scale up",near(weight(4,100,1),8));
  check("selection",near(weight(100,.01f,.05f),4*M_2PI_F));
  check("finite guard",near(weight(100,100,1),4*M_2PI_F));
  check("point",near(weight(10,1,1,1),4));
  check("zero spread",near(weight(10,1,1,LIGHT_AREA,true),4));
  std::printf("MNEE mixed-interface retry and transfer: %d checks, %d failed\n",checks,failures);
  return failures>0;
}
