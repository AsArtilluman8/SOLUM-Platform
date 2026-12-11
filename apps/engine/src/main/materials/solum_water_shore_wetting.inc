// Analytic wet-sand memory for the bounded surf profile. Reconstruct recent
// crest contact using the shared spectrum/clock; no feedback pass or texture
// upload. Discrete history and undisplaced labels are a visual approximation,
// NOT authoritative submersion, mass transport, or a terrain simulation.
float solumShoreWetness(highp float2 p,highp float depth,highp float time,
        highp float4 bounds,highp float3 shape,highp float2 speeds,
        highp float wind,highp float maskDepth,highp float runupWidth) {
    if(depth>.18)return 1.0;
    if(depth<-.15||shape.x<=0.0)return depth>0.0?1.0:0.0;
    highp float ds;
    highp float mask=1.0-exp(-solumWaterWetDepth(depth,runupWidth,ds)/max(.005,.5*maskDepth));
    highp float2 extent=bounds.yw-bounds.xz;
    highp float base=6.283185307*sqrt(shape.y*shape.z/(extent.x*extent.y));
    highp float omega=sqrt(9.80665*base),cs=cos(wind),sn=sin(wind);
    highp float2 local=p-(bounds.xz+bounds.yw)*.5;
    highp float4 times=max(float4(time)-float4(0.0,.19,.43,.78),float4(0.0)),heights=float4(0.0);
#define SOLUM_WAVE(DX,DZ,F,R,W,P,M) { \
    highp float2 dir=float2(cs*float(DX)-sn*float(DZ),sn*float(DX)+cs*float(DZ)); \
    highp float speed=omega*float(R)*mix(speeds.x,speeds.y,float(M)); \
    highp float phase=dot(local,dir)*(base*float(F))+float(P); \
    heights+=shape.x*float(W)*cos(phase-times*speed); }
#include "../cpp/matter/SolumWaterSpectrum.inc"
#undef SOLUM_WAVE
    highp float4 film=depth+mask*heights;
    highp float4 wet=smoothstep(float4(.001),float4(.022),film)*float4(1.0,.86,.64,.35);
    return max(max(wet.x,wet.y),max(wet.z,wet.w));
}
