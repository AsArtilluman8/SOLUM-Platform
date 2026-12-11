#include "SolumVfxConstructionParticles.h"
#include <cassert>
#include <iostream>
using namespace solum::vfx::construction;
static bool near(double a,double b){return std::abs(a-b)<1e-5;}
int main() {
    ParticleBirth birth{0,4,2,0,{3,2,-7},{1,0,0},{0,-2,0}};
    float mesh[]={-.5,.5,0,0,0,0,0,1,.5,.5,0,1,0,0,0,1,
                   .5,-.5,0,1,1,0,0,1,-.5,-.5,0,0,1,0,0,1};
    uint16_t indices[]={0,2,1,0,3,2};uint32_t owners[]={0,0,0,0};
    ParticleGeometry camera,plane;
    auto prepare=[&](ParticleGeometry& p,bool facing){return p.prepare(&birth,1,mesh,4,indices,6,owners,true,
        {nullptr,0},nullptr,0,nullptr,0,{},facing);};
    assert(prepare(camera,true)==GeometryError::OK&&camera.requiresView());
    assert(prepare(plane,false)==GeometryError::OK&&!plane.requiresView());
    PhaseState phase{};phase.active=true;phase.radius=1;phase.visibility=1;
    assert(camera.evaluate(phase,1)==GeometryError::INPUT);
    assert(plane.evaluate(phase,1)==GeometryError::OK);
    const auto old=plane.vertices();
    float views[][6]={{0,0,-1,0,1,0},{1,0,0,0,1,0},{0,-1,0,0,0,-1},{0,0,-1,1,0,0}};
    const float* storage=nullptr;
    for(int repetition=0;repetition<100;repetition++)for(auto& view:views) {
        assert(camera.evaluateView(phase,1,view)==GeometryError::OK);
        const auto& v=camera.vertices();
        // Nonzero centre, velocity and gravity stay in simulation space for
        // every camera,including an overhead view and camera roll.
        for(int d=0;d<3;d++) {
            double center=0;for(int k=0;k<4;k++)center+=v[k*8+d]/4.;
            assert(near(center,d==0?4:d==1?1:-7));
        }
        for(int k=0;k<4;k++)for(int d=0;d<3;d++)assert(near(v[k*8+5+d],-view[d]));
        double width2=0;for(int d=0;d<3;d++){double x=v[8+d]-v[d];width2+=x*x;}assert(near(width2,4));
        assert(camera.liveParticles()==1);
        assert(plane.evaluateView(phase,1,view)==GeometryError::OK&&plane.vertices()==old);
        // Double buffering is preallocated; evaluating views must not grow it.
        if(repetition==0)storage=camera.tangentFrames().data();
        assert(camera.tangentFrames().data()==storage);
    }
    auto valid=camera.vertices();float bad[6]={0,0,-1,0,0,-1};
    assert(camera.evaluateView(phase,1,bad)==GeometryError::VALUES&&camera.vertices()==valid);
    bad[0]=NAN;assert(camera.evaluateView(phase,1,bad)==GeometryError::VALUES&&camera.vertices()==valid);
    assert(camera.evaluateView(phase,4,views[0])==GeometryError::HIDDEN);
    mesh[2]=.1f;ParticleGeometry rejected;assert(prepare(rejected,true)==GeometryError::INPUT);
    std::cout<<"CONSTRUCTION_VIEW=PASS CENTRES=PASS MOTION=PASS MULTIVIEW=PASS ROLL=PASS NORMALS=PASS LEGACY=PASS REJECTS=PASS GPU=NOT_RUN\n";
}
