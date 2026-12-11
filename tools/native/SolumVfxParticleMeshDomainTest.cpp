#include "vfx/SolumVfxParticleMeshDomain.h"
#include <cstdio>
#include <cstdlib>
#include <functional>

static void check(bool pass,char const* name){std::printf("%s %s\n",pass?"PASS":"FAIL",name);if(!pass)std::exit(1);}
static bool rejects(std::function<void()> action){try{action();return false;}catch(std::invalid_argument const&){return true;}}
int main(){
    uint16_t indices[]={0,1,2,0,2,3,4,5,6,4,6,7};
    solum::vfx::ParticleMeshDomain domain(2,4,6,8,12,indices);
    check(domain.vertexCount(2)==8&&domain.indexCount(2)==12,"all_live");
    check(domain.vertexCount(1)==4&&domain.indexCount(1)==6,"death_shrinks_draw");
    check(domain.vertexCount(0)==0&&domain.indexCount(0)==0,"empty_hides_seed");
    check(rejects([&]{domain.vertexCount(3);}),"population_overflow_reject");
    check(rejects([&]{solum::vfx::ParticleMeshDomain bad(3,4,6,8,12,indices);}),"capacity_mismatch_reject");
    check(rejects([&]{solum::vfx::ParticleMeshDomain bad(2,4,5,8,10,indices);}),"non_triangle_reject");
    uint16_t cross[]={0,1,4,0,2,3,4,5,6,4,6,7};
    check(rejects([&]{solum::vfx::ParticleMeshDomain bad(2,4,6,8,12,cross);}),"cross_particle_topology_reject");
    check(rejects([&]{solum::vfx::ParticleMeshDomain bad(2,4,6,8,12,nullptr);}),"missing_indices_reject");
    // Compact dataset row is a draw slot, never used as stable particle identity here.
    check(domain.indexCount(2)==12&&domain.indexCount(0)==0&&domain.indexCount(1)==6,"respawn_after_empty");
}
