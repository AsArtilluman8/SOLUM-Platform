#version 450

layout(set = 0, binding = 0) uniform sampler2D sourceColor;
layout(location = 0) out vec4 outColor;

void main() {
    vec2 uv = gl_FragCoord.xy / vec2(540.0, 1176.0);
    outColor = textureLod(sourceColor, uv, 0.0);
}
