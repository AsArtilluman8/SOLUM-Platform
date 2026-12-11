// Shared authored bed colour. Both visible terrain and water's declared
// disocclusion fallback use this resource/function;not a replacement colour.
float solumLegacyBedWetness(float height,float waterLevel) {
    return 1.0-smoothstep(waterLevel-.12,waterLevel+.40,height);
}
float3 solumWetBedColour(sampler2D baseMap,float2 uv,float wet) {
    return texture(baseMap,uv).rgb*mix(1.0,.52,wet);
}
#ifdef WATER_POND_REVIEW
float3 solumPondBedColour(sampler2D baseMap, highp float2 uv,
                          highp float2 p, highp float aboveLevel, float wet) {
    // Separate the weathered bank from the submerged mineral bed. Two
    // world-stable orientations break the long bands from the beach texture.
    highp float2 uvB=vec2(.8*uv.x+.6*uv.y,-.6*uv.x+.8*uv.y)*2.47+vec2(.17,.41);
    float terrace=.5+.5*sin(p.x*.53+sin(p.y*.61)) * sin(p.y*.41+p.x*.19);
    float3 albedo=mix(texture(baseMap,uv*1.65).rgb,texture(baseMap,uvB).rgb,.47);
    float bank=smoothstep(.01,.35,aboveLevel+(.026*(terrace-.5)));
    float3 mineral=mix(vec3(.39,.45,.39),vec3(.55,.56,.45),terrace);
    float3 dry=mix(vec3(.19,.29,.12),vec3(.37,.41,.22),terrace);
    return albedo*mix(mineral,dry,bank)*mix(1.0,.64,wet);
}
#endif
