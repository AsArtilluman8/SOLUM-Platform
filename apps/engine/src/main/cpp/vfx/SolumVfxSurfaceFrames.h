#pragma once
// Ordinary indexed surface execution. Does not own simulation clocks, source
// provenance, Filament policy, or a second renderer. Authored frames stay distinct.
#include <math/mat3.h>
#include <math/vec3.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace solum::vfx {
using filament::math::float3;
using filament::math::mat3f;
enum class SurfaceError : int { OK=0, STORAGE=1, UV_FRAME=2, TRANSFORM=3, CAPACITY=4, VALUES=5 };

// Cold derived fallback, NOT MikkTSpace/UE authored-tangent equivalence.
inline SurfaceError deriveSurfaceTangents(const float* mesh,size_t count,const uint16_t* indices,
        size_t indexCount,std::vector<float>& result) {
    result.clear();
    if(!mesh || !indices || count<3 || count>65535 || indexCount<3 || indexCount%3)
        return SurfaceError::STORAGE;
    std::vector<std::array<double,3>> sums(count);
    std::vector<int8_t> signs(count);
    for(size_t v=0;v<count;v++)for(size_t k=0;k<8;k++)
        if(!std::isfinite(mesh[v*8+k]))return SurfaceError::VALUES;
    for(size_t t=0;t<indexCount;t+=3) {
        const size_t a=indices[t],b=indices[t+1],c=indices[t+2];
        if(a>=count || b>=count || c>=count)return SurfaceError::STORAGE;
        const float* p=mesh+a*8;const float* q=mesh+b*8;const float* r=mesh+c*8;
        const double du1=q[3]-p[3],dv1=q[4]-p[4],du2=r[3]-p[3],dv2=r[4]-p[4];
        const double det=du1*dv2-du2*dv1;
        if(std::abs(det)<1e-12)continue;
        double tangent[3],bitangent[3];
        for(size_t k=0;k<3;k++) {
            tangent[k]=((q[k]-p[k])*dv2-(r[k]-p[k])*dv1)/det;
            bitangent[k]=((r[k]-p[k])*du1-(q[k]-p[k])*du2)/det;
        }
        for(size_t corner=0;corner<3;corner++) {
            const size_t v=indices[t+corner];const float* n=mesh+v*8+5;
            const double side=(n[1]*tangent[2]-n[2]*tangent[1])*bitangent[0]
                +(n[2]*tangent[0]-n[0]*tangent[2])*bitangent[1]
                +(n[0]*tangent[1]-n[1]*tangent[0])*bitangent[2];
            if(!std::isfinite(side) || std::abs(side)<1e-12)return SurfaceError::UV_FRAME;
            const int8_t sign=side<0?-1:1;
            if(signs[v] && signs[v]!=sign)return SurfaceError::UV_FRAME; // split mirrored seam
            signs[v]=sign;
            for(size_t k=0;k<3;k++)sums[v][k]+=tangent[k];
        }
    }
    std::vector<float> frames(count*4);
    for(size_t v=0;v<count;v++) {
        const float* n=mesh+v*8+5;
        const double n2=double(n[0])*n[0]+double(n[1])*n[1]+double(n[2])*n[2];
        if(n2<1e-12 || !signs[v])return SurfaceError::UV_FRAME;
        const double dot=(n[0]*sums[v][0]+n[1]*sums[v][1]+n[2]*sums[v][2])/n2;
        std::array<double,3> tangent;double length=0;
        for(size_t k=0;k<3;k++){tangent[k]=sums[v][k]-n[k]*dot;length+=tangent[k]*tangent[k];}
        length=std::sqrt(length);
        if(!std::isfinite(length) || length<1e-12)return SurfaceError::UV_FRAME;
        for(size_t k=0;k<3;k++)frames[v*4+k]=float(tangent[k]/length);
        frames[v*4+3]=float(signs[v]);
    }
    result.swap(frames);return SurfaceError::OK;
}

struct SurfaceTransform {
    float3 x,y,z,c0,c1,c2;
    float determinant;
    bool prepare(const float* axes) noexcept {
        x={axes[0],axes[1],axes[2]};y={axes[3],axes[4],axes[5]};z={axes[6],axes[7],axes[8]};
        c0=cross(y,z);c1=cross(z,x);c2=cross(x,y);determinant=dot(x,c0);
        return std::isfinite(determinant) && std::abs(determinant)>=1e-12f;
    }
    bool frame(const float* normal,const float* tangent,float* out) const noexcept {
        float3 n=(c0*normal[0]+c1*normal[1]+c2*normal[2])/determinant;
        float3 t=x*tangent[0]+y*tangent[1]+z*tangent[2];
        const float nl=length(n);if(!std::isfinite(nl) || nl<1e-12f)return false;n/=nl;
        t-=n*dot(t,n);const float tl=length(t);
        if(!std::isfinite(tl) || tl<1e-12f || !std::isfinite(tangent[3])
                || std::abs(std::abs(tangent[3])-1)>1e-5f)return false;
        t/=tl;const float sign=tangent[3]*(determinant<0?-1:1);
        // Use the actual accepted Filament public math implementation.
        const auto q=mat3f::packTangentFrame(mat3f{t,cross(n,t)*sign,n},sizeof(int16_t));
        out[0]=q.x;out[1]=q.y;out[2]=q.z;out[3]=q.w;
        return true;
    }
};

// params: origin3, axes9, color4, uvPhase/frameBlend/dissolve/edge4, dynamic4.
// Existing25-float stream only. Two validation/write passes; no per-draw allocation.
inline SurfaceError appendLitSurface(const float* mesh,const float* frames,const float* colors,
        size_t count,const uint16_t* sourceIndices,size_t indexCount,const float* params,
        float* vertices,size_t vertexCapacity,void* indices,size_t indexCapacity,bool wide,
        size_t firstVertex,size_t firstIndex,const float* particleTints=nullptr) noexcept {
    if(!mesh || !frames || !sourceIndices || !params || !vertices || !indices || count<3
            || count>65535 || indexCount<3 || indexCount%3)return SurfaceError::STORAGE;
    if(firstVertex>vertexCapacity || count>vertexCapacity-firstVertex || firstIndex>indexCapacity
            || indexCount>indexCapacity-firstIndex || (!wide && firstVertex+count>65535))
        return SurfaceError::CAPACITY;
    for(size_t i=0;i<24;i++)if(!std::isfinite(params[i]))return SurfaceError::VALUES;
    SurfaceTransform transform;if(!transform.prepare(params+3))return SurfaceError::TRANSFORM;
    float quaternion[4];
    for(size_t v=0;v<count;v++) {
        for(size_t k=0;k<8;k++)if(!std::isfinite(mesh[v*8+k]))return SurfaceError::VALUES;
        if(colors)for(size_t k=0;k<4;k++)if(!std::isfinite(colors[v*4+k]))return SurfaceError::VALUES;
        if(particleTints)for(size_t k=0;k<4;k++)if(!std::isfinite(particleTints[v*4+k])
                ||!std::isfinite(params[12+k]*particleTints[v*4+k]))return SurfaceError::VALUES;
        if(!transform.frame(mesh+v*8+5,frames+v*4,quaternion))return SurfaceError::TRANSFORM;
        const float* p=mesh+v*8;
        const auto position=float3{params[0],params[1],params[2]}+transform.x*p[0]+transform.y*p[1]+transform.z*p[2];
        for(size_t k=0;k<3;k++)if(!std::isfinite(position[k]))return SurfaceError::VALUES;
    }
    for(size_t i=0;i<indexCount;i++)if(sourceIndices[i]>=count)return SurfaceError::STORAGE;
    for(size_t v=0;v<count;v++) {
        const float* p=mesh+v*8;float* out=vertices+(firstVertex+v)*25;
        const auto position=float3{params[0],params[1],params[2]}+transform.x*p[0]+transform.y*p[1]+transform.z*p[2];
        out[0]=position.x;out[1]=position.y;out[2]=position.z;out[3]=p[3];out[4]=p[4];
        std::copy(params+12,params+20,out+5);
        if(particleTints)for(size_t k=0;k<4;k++)out[5+k]*=particleTints[v*4+k];
        transform.frame(p+5,frames+v*4,out+13);
        for(size_t k=0;k<4;k++){out[17+k]=colors?colors[v*4+k]:1;out[21+k]=params[20+k];}
    }
    for(size_t i=0;i<indexCount;i++) {
        const auto value=uint32_t(firstVertex+sourceIndices[i]);
        if(wide)static_cast<uint32_t*>(indices)[firstIndex+i]=value;
        else static_cast<uint16_t*>(indices)[firstIndex+i]=uint16_t(value);
    }
    return SurfaceError::OK;
}
} // namespace solum::vfx
