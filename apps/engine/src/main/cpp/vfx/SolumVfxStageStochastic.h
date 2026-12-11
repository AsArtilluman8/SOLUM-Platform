#pragma once
// Cold GLSL library for existing StageSource/GpuProgramme,not another runtime.
// Authority:UE5.1.1 bd14f12b NiagaraEmitterInstanceShader.usf218-453;
// VectorVM.cpp1463-1581 for the EXPLICIT UE51_VECTOR_VM noise profile.
// Integer operations preserve32-bit patterns;no floating hash approximation.
namespace solum::vfx {
inline constexpr char STAGE_STOCHASTIC_GLSL[]=R"glsl(
vec4 sourceSeed4(uint a,uint b,uint c,uint d){
    uvec4 v=uvec4(d,a,b,c)*1664525u+1013904223u;
    v.x+=v.y*v.w;v.y+=v.z*v.x;v.z+=v.x*v.y;v.w+=v.y*v.z;
    v.x+=v.y*v.w;v.y+=v.z*v.x;v.z+=v.x*v.y;v.w+=v.y*v.z;
    return vec4(v>>8u)/16777216.0;
}
vec3 sourceSeed3(uint a,uint b,uint c,uint d){
    uvec3 v=uvec3(a,b,d|(c<<16u))*1664525u+1013904223u;
    v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;
    v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;
    return vec3(v>>8u)/16777216.0;
}
uint sourceHashSingle(uint x){
    x=(x^61u)^uint(int(x)>>16);x+=x<<3u;
    x^=uint(int(x)>>4);x*=0x27d4eb2du;x^=uint(int(x)>>15);
    return x;
}
int sourceHash(int a,int b){return int(sourceHashSingle(uint(a))^sourceHashSingle(uint(b)*31u));}
float sourceHashFloat(int a,int b){return float(uint(sourceHash(a,b))&0x00ffffffu)/16777216.0;}
float sourceHashFloat(float a,int b){return sourceHashFloat(int(a*16777216.0),b);}
)glsl";
inline constexpr char STAGE_VM_NOISE_GLSL[]=R"glsl(
const int sourceNoiseP[256]=int[256](151,160,137,91,90,15,131,13,201,95,96,53,194,233,7,225,140,36,103,30,69,142,8,99,37,240,21,10,23,190,6,148,247,120,234,75,0,26,197,62,94,252,219,203,117,35,11,32,57,177,33,88,237,149,56,87,174,20,125,136,171,168,68,175,74,165,71,134,139,48,27,166,77,146,158,231,83,111,229,122,60,211,133,230,220,105,92,41,55,46,245,40,244,102,143,54,65,25,63,161,1,216,80,73,209,76,132,187,208,89,18,169,200,196,135,130,116,188,159,86,164,100,109,198,173,186,3,64,52,217,226,250,124,123,5,202,38,147,118,126,255,82,85,212,207,206,59,227,47,16,58,17,182,189,28,42,223,183,170,213,119,248,152,2,44,154,163,70,221,153,101,155,167,43,172,9,129,22,39,253,19,98,108,110,79,113,224,232,178,185,112,104,218,246,97,228,251,34,242,193,238,210,144,12,191,179,162,241,81,51,145,235,249,14,239,107,49,192,214,31,181,199,106,157,184,84,204,176,115,121,50,45,127,4,150,254,138,236,205,93,222,114,67,29,24,72,243,141,128,195,78,66,215,61,156,180);
int sourcePerm(int x){return sourceNoiseP[x&255];}
float sourceNoiseLerp(float t,float a,float b){return a+t*(b-a);}
float sourceNoiseFade(float x){return x*x*x*(x*(x*6.0-15.0)+10.0);}
float sourceNoiseGrad(int h,vec3 p){
    h&=15;float u=h<8?p.x:p.y;
    float v=h<4?p.y:((h==12||h==14)?p.x:p.z);
    return ((h&1)==0?u:-u)+((h&2)==0?v:-v);
}
float sourceVmNoise(vec3 p){
    vec3 f=floor(p);ivec3 q=ivec3(f)&ivec3(255);p-=f;
    int a=sourcePerm(q.x)+q.y,b=sourcePerm(q.x+1)+q.y;
    int aa=sourcePerm(a)+q.z,ab=sourcePerm(a+1)+q.z;
    int ba=sourcePerm(b)+q.z,bb=sourcePerm(b+1)+q.z;
    vec3 s=vec3(sourceNoiseFade(p.x),sourceNoiseFade(p.y),sourceNoiseFade(p.z));
    return sourceNoiseLerp(s.z,
        sourceNoiseLerp(s.y,
            sourceNoiseLerp(s.x,sourceNoiseGrad(sourcePerm(aa),p),sourceNoiseGrad(sourcePerm(ba),p-vec3(1,0,0))),
            sourceNoiseLerp(s.x,sourceNoiseGrad(sourcePerm(ab),p-vec3(0,1,0)),sourceNoiseGrad(sourcePerm(bb),p-vec3(1,1,0)))),
        sourceNoiseLerp(s.y,
            sourceNoiseLerp(s.x,sourceNoiseGrad(sourcePerm(aa+1),p-vec3(0,0,1)),sourceNoiseGrad(sourcePerm(ba+1),p-vec3(1,0,1))),
            sourceNoiseLerp(s.x,sourceNoiseGrad(sourcePerm(ab+1),p-vec3(0,1,1)),sourceNoiseGrad(sourcePerm(bb+1),p-vec3(1,1,1)))));
}
)glsl";
} // namespace solum::vfx
