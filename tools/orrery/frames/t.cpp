#include "glsl.h"
using namespace glsl; int main(){ vec3 a(1,2,3); vec4 b(a,1.0f); vec2 c=b.zx(); vec3 d=mix(a,vec3(0.0f),0.5f)*b.rgb(); return int(c.x+d.y+max3(a)+smoothstep(0.0f,1.0f,0.5f)); }
