#version 450
#extension GL_EXT_fragment_invocation_density : enable

layout(push_constant) uniform FdmPush {
    float phase;
} pc;
layout(location = 0) out vec4 outColor;

// Representative current-view fragment work. Both SOURCE and FDM use this exact
// module; the probe changes only physical invocation density.
void main() {
    if (pc.phase < 0.0) {
        outColor = vec4(float(gl_FragSizeEXT.x) / 4.0,
            float(gl_FragSizeEXT.y) / 4.0,
            float(gl_FragInvocationCountEXT) / 4.0, 1.0);
        return;
    }
    vec2 uv = gl_FragCoord.xy / vec2(540.0, 1176.0);
    vec3 normal = normalize(vec3(
        0.28 * sin((uv.x + pc.phase) * 9.0),
        0.24 * cos((uv.y - pc.phase * 0.7) * 11.0),
        1.0));
    vec3 view = normalize(vec3(0.17, 0.31, 1.0));
    vec3 light = normalize(vec3(0.41, 0.72, 0.55));
    vec3 base = vec3(0.18, 0.46, 0.78)
        + 0.08 * vec3(sin(uv.x * 5.0), cos(uv.y * 4.0), sin((uv.x + uv.y) * 3.0));
    float roughness = 0.43;
    float accumulator = 0.0;
    for (uint i = 0u; i < 48u; ++i) {
        vec3 halfVector = normalize(view + light + vec3(float(i) * 0.00031));
        float ndotl = max(dot(normal, light), 0.0);
        float ndoth = max(dot(normal, halfVector), 0.0);
        float distribution = roughness / max(0.02,
            3.14159265 * pow(ndoth * ndoth * (roughness - 1.0) + 1.0, 2.0));
        accumulator += ndotl * distribution * 0.0065;
        light = normalize(light.zxy + vec3(0.0007, 0.0003, 0.0005));
    }
    outColor = vec4(base * (0.22 + accumulator), 1.0);
}
