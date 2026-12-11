#include "../../apps/engine/src/main/cpp/matter/SolumMatterCore.h"
#include <iostream>
#include <cstring>
using namespace solum::matter;
static int count=0;
void check(bool v,const char* reason){if(!v)throw std::runtime_error(reason);++count;}
template<class F> void rejects(F f,const char* reason){try{f();}catch(const std::invalid_argument&){++count;return;}throw std::runtime_error(reason);}
int main(){
    for(const auto& row:kPresets){
        auto p=profile(row);
        check(p.id==row.id,"id");
        auto m=solid_mass(p,box_volume(.1f,.1f,.1f),true);
        auto big=solid_mass(p,box_volume(.2f,.2f,.2f),true);
        check(std::abs(big.mass_kg/m.mass_kg-8)<1e-9,"scale");
        validate_solid_binding(p,box_volume(.1f,.1f,.1f),m.mass_kg);
        check(explicit_mass(p,2).mass_kg==2,"override");
        rejects([&]{validate_solid_binding(p,box_volume(.2f,.2f,.2f),m.mass_kg);},"stale");
        rejects([&]{solid_mass(p,1,false);},"uncertified");
    }
    auto p=profile(kPresets[0]);
    for(double d:{0.,-1.,std::numeric_limits<double>::infinity(),std::numeric_limits<double>::quiet_NaN()}){
        auto q=p;q.density_kg_m3=d;rejects([&]{validate(q);},"density");
        rejects([&]{explicit_mass(p,d);},"mass");
    }
    for(float f:{-1.f,1.1f,std::numeric_limits<float>::infinity(),std::numeric_limits<float>::quiet_NaN()}){
        auto q=p;q.friction=f;rejects([&]{validate(q);},"friction");
        q=p;q.restitution=f;rejects([&]{validate(q);},"restitution");
    }
    rejects([&]{box_volume(0,1,1);},"dimensions");
    rejects([&]{solid_mass(p,std::numeric_limits<double>::max(),true);},"overflow");
    rejects([&]{require_editable(true);},"liveedit");require_editable(false);
    check(next_revision(1)==2,"revision");
    rejects([&]{next_revision(std::numeric_limits<std::int64_t>::max());},"revlimit");
    std::cout<<"MATTER_CPP_CORE=PASS checks="<<count<<" noJni=true noJolt=true noRenderer=true\n";
}
