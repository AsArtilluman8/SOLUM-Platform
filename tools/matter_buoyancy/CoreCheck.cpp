#include "../../apps/engine/src/main/cpp/matter/SolumMatterFluid.h"
#include <iostream>
using namespace solum::matter;
int main(){
    int checks=0;
    auto check=[&](bool ok,const char* name){if(!ok)throw std::runtime_error(name);++checks;};
    auto wood=box_construction(.5f,.5f,.5f,700,0,false,1000);
    auto steel=box_construction(.5f,.5f,.5f,7850,0,false,1000);
    auto shell=box_construction(.5f,.5f,.5f,7850,.005f,false,1000);
    auto filled=box_construction(.5f,.5f,.5f,7850,.005f,true,1000);
    check(wood.mass_kg==700&&wood.outer_volume_m3==1,"wood_mass_SI");
    check(steel.mass_kg==7850,"steel_mass_SI");
    check(shell.mass_kg>230&&shell.mass_kg<235,"shell_mass");
    check(filled.mass_kg>1200&&filled.mass_kg<1210,"filled_mass");
    check(buoyancy_factor(1000,1,wood.mass_kg)>1,"wood_floats");
    check(buoyancy_factor(1000,1,steel.mass_kg)<1,"steel_sinks");
    check(buoyancy_factor(1000,1,shell.mass_kg)>1,"shell_floats");
    check(buoyancy_factor(1000,1,filled.mass_kg)<1,"filled_sinks");
    check(std::abs(wood.inertia_kg_m2[0]-700.0/6)<1e-10,"solid_inertia");
    check(shell.inertia_kg_m2[0]>shell.mass_kg/6,"shell_not_solid_inertia");
    check(filled.inertia_kg_m2[0]>shell.inertia_kg_m2[0],"contents_inertia");
    for(float wall:{-1.f,.5f,1.f,std::numeric_limits<float>::quiet_NaN()}){
        bool rejected=false;try{box_construction(.5f,.5f,.5f,7850,wall,false,1000);}catch(const std::invalid_argument&){rejected=true;}
        check(rejected,"invalid_wall_rejected");
    }
    bool rejected=false;try{box_construction(.5f,.5f,.5f,700,0,true,1000);}catch(const std::invalid_argument&){rejected=true;}
    check(rejected,"solid_contents_rejected");
    validate(FluidPlane{});
    for(double rho:{0.0,-1.0,std::numeric_limits<double>::infinity()}){
        rejected=false;try{validate(FluidPlane{0,rho,.5f,.05f});}catch(const std::invalid_argument&){rejected=true;}
        check(rejected,"bad_fluid_rejected");
    }
    std::cout<<"CORE_BUOYANCY_PASS checks="<<checks<<"\n";
}
