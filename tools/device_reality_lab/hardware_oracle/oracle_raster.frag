#version 450

layout(constant_id = 0) const uint TEST_MODE = 0u;
layout(push_constant) uniform RasterPush {
    float alphaCutoff;
} pc;
layout(location = 0) out vec4 outColor;

void main() {
    vec3 color = vec3(0.31, 0.57, 0.83);
    if (TEST_MODE == 1u) {
        float checker = mod(floor(gl_FragCoord.x) + floor(gl_FragCoord.y), 2.0);
        float alpha = mix(0.25, 0.75, checker);
        if (alpha < pc.alphaCutoff) discard;
        color *= 0.75 + 0.25 * alpha;
    } else if (TEST_MODE == 2u) {
        vec3 normal = normalize(vec3(
            fract(gl_FragCoord.x * 0.013) - 0.5,
            fract(gl_FragCoord.y * 0.017) - 0.5,
            1.0));
        vec3 view = normalize(vec3(0.17, 0.31, 1.0));
        vec3 light = normalize(vec3(0.41, 0.72, 0.55));
        float roughness = 0.43;
        float accumulator = 0.0;
        for (uint i = 0u; i < 24u; ++i) {
            vec3 halfVector = normalize(view + light + vec3(float(i) * 0.0003));
            float ndotl = max(dot(normal, light), 0.0);
            float ndoth = max(dot(normal, halfVector), 0.0);
            float distribution = roughness / max(0.02,
                3.14159265 * pow(ndoth * ndoth * (roughness - 1.0) + 1.0, 2.0));
            accumulator += ndotl * distribution * 0.013;
            light = normalize(light.zxy + vec3(0.0007, 0.0003, 0.0005));
        }
        color *= 0.2 + accumulator;
    }
    outColor = vec4(color, 1.0);
}
