#include "sky_shader.h"
#include "sky_uniforms.h"
int main() { solum::orrery::env::SkyUniformsPort u; glsl::SkyShader s; solum::orrery::env::SolumAnalyticSkyState st; u.applyUniforms(s, st); }
