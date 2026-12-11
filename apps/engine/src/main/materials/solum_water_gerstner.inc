// SOLUM implementation of bounded directional Gerstner waves. SI;the coefficient
// table,dispersion,chop bound and inverse-query convention match MatterFluid.
// This is NOT imported UE code or the Dynamic Wave Trains algorithm.
#define SOLUM_WET_INLINE
#define SOLUM_WET_REAL highp float
#define SOLUM_WET_OUT out highp float
#include "../cpp/matter/SolumWaterWetDepth.inc"
#undef SOLUM_WET_OUT
#undef SOLUM_WET_REAL
#undef SOLUM_WET_INLINE
highp float bedHeightAndGradient(highp float2 p,out highp float available,out highp float2 gradient) {
    highp float2 size=materialParams.bedBounds.yw-materialParams.bedBounds.xz;
    highp float2 uv=(p-materialParams.bedBounds.xz)/max(size,float2(.001));
    available=materialParams.bedEnabled*step(0.0,uv.x)*step(uv.x,1.0)*step(0.0,uv.y)*step(uv.y,1.0);
    // Same four grid vertices/weights/analytic slopes as native sample_bed.
    // Differentiate DATA,not quantized hardware interpolation or pixel steps.
    int2 dimensions=textureSize(materialParams_bedHeight,0);
    highp float2 grid=clamp(uv,float2(0),float2(1))*float2(dimensions-1);
    int2 cell=min(int2(floor(grid)),dimensions-2);
    highp float2 f=grid-float2(cell);
    highp float h00=texelFetch(materialParams_bedHeight,cell,0).r;
    highp float h10=texelFetch(materialParams_bedHeight,cell+int2(1,0),0).r;
    highp float h01=texelFetch(materialParams_bedHeight,cell+int2(0,1),0).r;
    highp float h11=texelFetch(materialParams_bedHeight,cell+int2(1,1),0).r;
    gradient=float2(mix(h10-h00,h11-h01,f.y),mix(h01-h00,h11-h10,f.x))
        *float2(dimensions-1)/max(size,float2(.001))*available;
    return mix(mix(h00,h10,f.x),mix(h01,h11,f.x),f.y);
}
highp float bedHeightAt(highp float2 p,out highp float available) {
    highp float2 gradient;return bedHeightAndGradient(p,available,gradient);
}
highp float waterDepthMaskAndSlope(highp float depth,out highp float maskSlope) {
    highp float depthSlope;
    highp float wetDepth=solumWaterWetDepth(depth,materialParams.bedRunupWidth,depthSlope);
    highp float width=max(materialParams.bedMaskDepth*.5,.005);
    highp float e=exp(-wetDepth/width);
    maskSlope=(e/width)*depthSlope;
    return 1.0-e;
}
highp float waterDepthMask(highp float depth) {
    highp float slope;
    return waterDepthMaskAndSlope(depth,slope);
}
highp float waterWaveFoam(highp float phase,highp float sn,highp float cs,
        highp float speed,highp float amp,highp float depth,highp float band) {
#if defined(WATER_SHORE_GROUP_FOAM) || defined(WATER_LAKE_STABLE_REVIEW)
    // The spectral contribution peaks at its moving crest and becomes a
    // decaying tail. Both sides of the phase wrap go to zero; no hard pop.
    if(abs(speed)<.05)return 0.0;
    highp float halfCycle=3.14159265/abs(speed);
    highp float age=-atan(sn,cs)/speed;
    highp float start=smoothstep(-min(.22,.40*halfCycle),0.0,age);
    highp float end=1.0-smoothstep(.55*halfCycle,.95*halfCycle,age);
    return (.5*amp*amp*band*band)*start*exp(-max(age,0.0)/1.35)*end;
#else
    highp float age=fract(-phase/6.283185307)*6.283185307/max(abs(speed),.05);
    highp float breaking=smoothstep(.35,.44,2.0*amp*waterDepthMask(depth)/max(depth,.03));
    return breaking*exp(-age/1.35)*band;
#endif
}
void choppyField(highp float2 q,highp float2 footprint,highp float depth,highp float filmDepth,
        out highp float3 offset,out highp float3 jacobian,out highp float2 gradient,
        out highp float foam,out highp float lostVariance) {
    highp float2 extent=materialParams.waveBounds.yw-materialParams.waveBounds.xz;
    highp float base=6.283185307*sqrt(materialParams.waveShape.y*materialParams.waveShape.z/(extent.x*extent.y));
    highp float omega=sqrt(9.80665*base),h=materialParams.waveShape.x;
    highp float sumSlope=0.0;
#define SOLUM_WAVE(DX,DZ,F,R,W,P,M) sumSlope+=h*float(W)*base*float(F);
#include "../cpp/matter/SolumWaterSpectrum.inc"
#undef SOLUM_WAVE
    highp float chop=.65/max(1.0,sumSlope);
    highp float cs=cos(materialParams.waveWind),sn=sin(materialParams.waveWind);
    highp float2 local=q-(materialParams.waveBounds.xz+materialParams.waveBounds.yw)*.5;
    offset=float3(0);jacobian=float3(1,0,1);gradient=float2(0);foam=0.0;lostVariance=0.0;
    highp float resolvedEnergy=0.0;
#define SOLUM_WAVE(DX,DZ,F,R,W,P,M) { \
    highp float2 direction=float2(cs*float(DX)-sn*float(DZ),sn*float(DX)+cs*float(DZ)); \
    highp float k=base*float(F),amp=h*float(W); \
    highp float speed=omega*float(R)*mix(materialParams.waveSpeed.x,materialParams.waveSpeed.y,float(M)); \
    highp float phase=dot(local,direction)*k-materialParams.simulationTime*speed+float(P); \
    highp float si=sin(phase),co=cos(phase); \
    highp float band=1.0-smoothstep(1.570796327,3.141592654,dot(abs(direction*k),footprint)); \
    offset+=float3(-chop*amp*si*direction.x,amp*co,-chop*amp*si*direction.y)*band; \
    highp float j=-chop*amp*k*co*band; \
    jacobian+=j*float3(direction.x*direction.x,direction.x*direction.y,direction.y*direction.y); \
    gradient-=amp*k*si*direction*band; \
    lostVariance+=.5*amp*amp*k*k*(1.0-band*band); \
    resolvedEnergy+=.5*amp*amp*band*band; \
    foam+=waterWaveFoam(phase,si,co,speed,amp,depth,band); }
#include "../cpp/matter/SolumWaterSpectrum.inc"
#undef SOLUM_WAVE
#if defined(WATER_SHORE_GROUP_FOAM) || defined(WATER_LAKE_STABLE_REVIEW)
    // Depth-limited wave-group height, not a depth-only strip or a
    // per-component threshold that sees at most the dominant wave.
    highp float significantWaveHeight=4.0*sqrt(resolvedEnergy)*waterDepthMask(depth);
    highp float breaker=smoothstep(.43,.73,significantWaveHeight/max(depth,.03));
    // A moving film can cross the *mean* waterline. Gate its foam by the
    // same instantaneous surface/bed separation that controls wet coverage.
    // Without opt-in, leave the previous group-foam experiment unchanged.
    highp float wet=materialParams.bedRunupWidth>0.0
        ?smoothstep(.004,.045,filmDepth):smoothstep(.014,.085,depth);
    highp float crest=foam/max(resolvedEnergy,.00001);
#ifdef WATER_LAKE_STABLE_REVIEW
    // A weak open-water peak is possible under high compression; sheltered
    // shallows favour breaking. Neither calm nor an exposed dry bank emits.
    highp float compression=1.0-(jacobian.x*jacobian.z-jacobian.y*jacobian.y);
    highp float lakeBreaking=smoothstep(.22,.50,significantWaveHeight/max(depth,.03));
    highp float peak=smoothstep(.043,.086,compression)*.28;
    foam=crest*smoothstep(.008,.070,filmDepth)*max(lakeBreaking,peak);
#else
    foam=breaker*wet*crest;
#endif
#endif
}
