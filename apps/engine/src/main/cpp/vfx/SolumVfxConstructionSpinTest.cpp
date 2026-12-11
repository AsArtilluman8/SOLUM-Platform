#include "SolumVfxConstructionParticles.h"
#include <cassert>
#include <iostream>
using namespace solum::vfx::construction;
static bool near(double a,double b){return std::abs(a-b)<1e-5;}
int main() {
    ParticleBirth birth{0,4,2,0,{3,2,-7},{1,0,0},{0,-2,0}};
    birth.angularVelocity=1.5707963267948966192;
    float mesh[]={-.5,.5,0,0,0,0,0,1,.5,.5,0,1,0,0,0,1,
                   .5,-.5,0,1,1,0,0,1,-.5,-.5,0,0,1,0,0,1};
    uint16_t indices[]={0,2,1,0,3,2};uint32_t owners[]={0,0,0,0};
    PhaseState phase{};phase.active=true;phase.radius=1;phase.visibility=1;
    float view[]={0,0,-1,0,1,0};
    for(bool camera:{false,true}) {
        ParticleGeometry p;
        assert(p.prepare(&birth,1,mesh,4,indices,6,owners,true,{nullptr,0},nullptr,0,nullptr,0,{},camera)==GeometryError::OK);
        assert(p.evaluateView(phase,1,camera?view:nullptr)==GeometryError::OK);
        const auto first=p.vertices(),frame=p.tangentFrames();
        assert(near(first[0],3)&&near(first[1],0)&&near(first[2],-7)); //centre(4,1,-7)+(-1,-1,0)
        assert(near(frame[0],0)&&near(frame[1],1)&&near(frame[2],0));
        for(int i=0;i<100;i++) {
            assert(p.evaluateView(phase,.25,camera?view:nullptr)==GeometryError::OK);
            assert(p.evaluateView(phase,1,camera?view:nullptr)==GeometryError::OK);
            assert(p.vertices()==first&&p.tangentFrames()==frame); // no accumulated rotation/frame drift
        }
    }
    // Non-XY authored plane:normal -Y,UV right X/up Z. The same local spin
    // must rotate the offset and tangent,never orbit the particle centre.
    for(int v=0;v<4;v++){mesh[v*8+2]=mesh[v*8+1];mesh[v*8+1]=0;mesh[v*8+6]=-1;mesh[v*8+7]=0;}
    ParticleGeometry p;
    assert(p.prepare(&birth,1,mesh,4,indices,6,owners,true,{nullptr,0},nullptr,0,nullptr,0)==GeometryError::OK);
    assert(p.evaluate(phase,1)==GeometryError::OK);
    assert(near(p.vertices()[0],3)&&near(p.vertices()[1],1)&&near(p.vertices()[2],-8));
    assert(near(p.tangentFrames()[0],0)&&near(p.tangentFrames()[1],0)&&near(p.tangentFrames()[2],1));
    auto previous=p.vertices();birth.angularVelocity=NAN;
    assert(p.prepare(&birth,1,mesh,4,indices,6,owners,true,{nullptr,0},nullptr,0,nullptr,0)==GeometryError::INPUT);
    assert(p.vertices()==previous);
    std::cout<<"NATIVE_SPRITE_SPIN=PASS PER_PARTICLE_AGE=PASS CENTRES=PASS ARBITRARY_PLANE=PASS CAMERA=PASS TANGENTS=PASS SEEK=PASS TRANSACTIONAL_REJECT=PASS GPU=NOT_RUN\n";
}
