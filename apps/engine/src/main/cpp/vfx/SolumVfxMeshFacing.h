#pragma once
#include <cmath>

namespace solum::vfx {
// Renderer-space primitive, no clock, particle storage or renderer owner.
// UE5.1 NiagaraMeshParticleUtils234-326. Inputs use C=(UE.Y,UE.Z,-UE.X).
inline bool cameraPositionFacing(float* rotation, float cx,float cy,float cz,
        float px,float py,float pz, const float* ownerRotation) {
    float f[3]={cx-px,cy-py,cz-pz};
    float length=std::sqrt(f[0]*f[0]+f[1]*f[1]+f[2]*f[2]);
    if(!std::isfinite(length)||length<1e-6f)return false;
    for(float& v:f)v/=length;
    auto inverseRotate=[&](float* v) {
        if(!ownerRotation)return;
        float input[3]={v[0],v[1],v[2]};
        for(int a=0;a<3;a++)v[a]=input[0]*ownerRotation[a*3]
            +input[1]*ownerRotation[a*3+1]+input[2]*ownerRotation[a*3+2];
    };
    inverseRotate(f);
    float up[3]={0,1,0};
    if(std::abs(f[1])>.99f){up[1]=0;up[2]=f[1]<0?-1.f:1.f;}
    inverseRotate(up);
    float y[3]={up[2]*f[1]-up[1]*f[2],up[0]*f[2]-up[2]*f[0],up[1]*f[0]-up[0]*f[1]};
    length=std::sqrt(y[0]*y[0]+y[1]*y[1]+y[2]*y[2]);
    if(!std::isfinite(length)||length<1e-6f)return false;
    for(float& v:y)v/=length;
    float z[3]={f[2]*y[1]-f[1]*y[2],f[0]*y[2]-f[2]*y[0],f[1]*y[0]-f[0]*y[1]};
    float result[9];
    for(int a=0;a<3;a++)for(int c=0;c<3;c++) {
        result[a*3+c]=y[c]*rotation[a*3]+z[c]*rotation[a*3+1]-f[c]*rotation[a*3+2];
        if(!std::isfinite(result[a*3+c]))return false;
    }
    for(int i=0;i<9;i++)rotation[i]=result[i];
    return true;
}
}
