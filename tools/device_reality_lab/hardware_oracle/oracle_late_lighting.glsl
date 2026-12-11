// Shared by BOTH forward and late pipelines, bit-preserving UV transport.
// GGX/Smith/Schlick, 24 deterministic current lights. Not a Filament scene shader.
vec4 identicalLighting(vec2 uv) {
    vec3 n = normalize(vec3(uv*0.8-0.4, 1.0));
    vec3 v = normalize(vec3(0.17,0.31,1.0));
    vec3 base = vec3(0.31,0.57,0.83)*(0.8+0.2*uv.x);
    float a = 0.43*0.43, a2 = a*a;
    float nv = max(dot(n,v),0.001);
    vec3 l = normalize(vec3(0.41,0.72,0.55));
    vec3 result = base*0.05;
    for(uint i=0u;i<24u;++i) {
        vec3 h = normalize(v+l);
        float nl = max(dot(n,l),0.0), nh = max(dot(n,h),0.0);
        float vh = max(dot(v,h),0.0);
        float d = nh*nh*(a2-1.0)+1.0;
        float D = a2/(3.14159265*d*d);
        float G = 0.5/(nl*sqrt(nv*nv*(1.0-a2)+a2)
            +nv*sqrt(nl*nl*(1.0-a2)+a2)+0.00001);
        vec3 F = vec3(0.04)+vec3(0.96)*pow(1.0-vh,5.0);
        result += (base/3.14159265+D*G*F)*nl*0.065;
        l = normalize(l.zxy+vec3(0.017,0.031,0.023));
    }
    return vec4(result,1.0);
}
