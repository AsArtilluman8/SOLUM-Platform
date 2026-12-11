#include "SolumVfxMeshFacing.h"
#include <cassert>
#include <cstdio>

int main() {
    float identity[9]={1,0,0,0,1,0,0,0,1};
    for(int axis=0;axis<3;axis++)for(int sign=-1;sign<=1;sign+=2) {
        float r[9]={1,0,0,0,1,0,0,0,1};
        float camera[3]={0,0,0};camera[axis]=float(sign);
        assert(solum::vfx::cameraPositionFacing(r,camera[0],camera[1],camera[2],0,0,0,nullptr));
        for(int col=0;col<3;col++) {
            float norm=0;for(int row=0;row<3;row++)norm+=r[col*3+row]*r[col*3+row];
            assert(std::abs(norm-1)<1e-5f);
        }
        for(int row=0;row<3;row++)assert(std::abs(r[6+row]+camera[row])<1e-5f);
    }
    float r[9]={1,0,0,0,1,0,0,0,1};
    assert(!solum::vfx::cameraPositionFacing(r,0,0,0,0,0,0,nullptr));
    for(int i=0;i<9;i++)assert(r[i]==identity[i]);
    float owner[9]={0,0,-1,0,1,0,1,0,0};
    assert(solum::vfx::cameraPositionFacing(r,1,0,0,0,0,0,owner));
    assert(std::abs(r[8]+1)<1e-5f);
    std::puts("CAMERA_POSITION_NATIVE_NUMERIC=PASS");
}
