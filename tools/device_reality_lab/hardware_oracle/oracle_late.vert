#version 450
// PROBE only. Identical geometry for forward and attribute pipelines.
layout(push_constant) uniform Fixture { uint dense; uint resolve; } pc;
layout(location=0) out vec2 surfaceUv;
void main() {
    const vec2 p[3] = vec2[3](vec2(0,0), vec2(2,0), vec2(0,2));
    uint corner = uint(gl_VertexIndex) % 3u;
    surfaceUv = p[corner];
    if (pc.resolve != 0u || pc.dense == 0u) {
        gl_Position = vec4(p[corner]*2.0-1.0, 0.5, 1.0);
    } else {
        // 360*196 thin triangles per layer, 2 overlapping CURRENT layers.
        // Width1.25px / height12px, separated1.5px /6px. No degenerate triangles.
        uint tri = uint(gl_VertexIndex)/3u;
        uint layer = tri/(360u*196u);
        uint cell = tri%(360u*196u);
        vec2 origin = vec2(float(cell%360u)*1.5, float(cell/360u)*6.0);
        origin += vec2(float(layer)*0.35, float(layer)*0.25);
        vec2 pixel = origin + p[corner]*vec2(0.625, 6.0);
        gl_Position = vec4(pixel/vec2(540,1176)*2.0-1.0,
            0.7-float(layer)*0.3, 1.0);
    }
}
