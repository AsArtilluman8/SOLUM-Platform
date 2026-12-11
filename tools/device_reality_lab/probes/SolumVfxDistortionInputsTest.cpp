#include "SolumVfxSourceDistortionInputs.h"
#include <cmath>
#include <cstdio>

int main() {
    using namespace filament;
    using namespace filament::math;
    SolumSourceDistortionInputs out;
    mat4f perspective(1.0f);
    perspective[0][0]=2.0f; perspective[2][3]=-1.0f; perspective[3][3]=0.0f;
    mat4f view(1.0f); view[3][2]=-2.0f;
    if (!makeSolumSourceDistortionInputs(perspective,view,800,400,640,320,656,336,out)) return 1;
    if (std::abs(out.params.x-2.0f)>1e-6f || out.params.y!=2.0f || out.params.z!=800.0f) return 2;
    if (std::abs(out.viewportToBuffer.x-640.0f/656.0f)>1e-6f) return 3;
    if (out.clipW.z!=-100.0f || out.clipW.w!=200.0f) return 4;
    mat4f ortho(1.0f);
    if (!makeSolumSourceDistortionInputs(ortho,view,800,400,640,320,656,336,out)) return 5;
    if (out.clipW.z!=0.0f || out.clipW.w!=1.0f) return 6;
    if (makeSolumSourceDistortionInputs(perspective,view,0,400,640,320,656,336,out)) return 7;
    if (makeSolumSourceDistortionInputs(perspective,view,800,400,700,320,656,336,out)) return 8;
    perspective[2][3]=0.5f;
    if (makeSolumSourceDistortionInputs(perspective,view,800,400,640,320,656,336,out)) return 9;
    perspective[2][3]=-1.0f; view[0][0]=NAN;
    if (makeSolumSourceDistortionInputs(perspective,view,800,400,640,320,656,336,out)) return 10;
    view=mat4f(1.0f);view[3][2]=1e38f;
    if (makeSolumSourceDistortionInputs(perspective,view,800,400,640,320,656,336,out)) return 11;
    std::puts("SOURCE_DISTORTION_CURRENT_INPUTS_NUMERICAL_PASS perspective/ortho/cm/padded-viewport/invalid");
}
