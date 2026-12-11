#include "cloud_density_shader.h"
#include "cloud_lighting_shader.h"
int main(){ glsl::CloudDensityShader a; glsl::CloudLightingShader b; glsl::MaterialInputs m; a.material(m); b.material(m); }
