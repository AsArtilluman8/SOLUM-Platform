#include "../../apps/engine/src/main/cpp/matter/SolumMatterFracture.h"
#include <iostream>
using namespace solum::matter::fracture;
int main(){
    unsigned checks=0;auto check=[&](bool v){if(!v)throw std::runtime_error("FRACTURE_CORE_INVARIANT");++checks;};
    for(auto profile:examples)for(unsigned seed:{1u,42u,90210u})for(Point hit:{Point{0,0},Point{.42,.31},Point{-.79,-.79}}){
        auto pieces=generate(profile,1.6,1.6,hit,seed);double mass=0;unsigned dynamic=0;
        for(auto &p:pieces){mass+=p.mass;dynamic+=!p.supported;check(contains(p.polygon,p.centroid));}
        check(std::abs(mass-1.6*1.6*profile.thickness*profile.density)<1e-5);check(dynamic>0);
        auto again=generate(profile,1.6,1.6,hit,seed);check(again.size()==pieces.size());
    }
    for(auto profile:examples){auto a=generate(profile,1.6,1.6,{0,0},7),b=generate(profile,1.6,1.6,{.2,.1},7);
        check(std::hypot(a[0].centroid.x-b[0].centroid.x,a[0].centroid.y-b[0].centroid.y)>.01);}
    bool reject=false;try{generate(examples[0],1.6,1.6,{2,0},1);}catch(const std::invalid_argument&){reject=true;}check(reject);
    std::cout<<"FRACTURE_CORE_PASS checks="<<checks<<"\n";
}
