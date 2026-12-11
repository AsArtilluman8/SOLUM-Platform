// Minimal stand-ins for the Filament material-shader built-ins used by the P63 sky / cloud materials, for CPU
// reference frames. Camera: a pinhole camera given by the frame driver; world space = user world space.
#pragma once
#include "glsl.h"
namespace glsl {
inline const Texture2D kBlackTexture{};
struct MaterialInputs { vec4 baseColor = vec4(0.0f); vec4 emissive = vec4(0.0f); };
struct FilamentShim {
    // per pixel
    vec4 variable_eyeDirection = vec4(0.0f, 0.0f, -1.0f, 0.0f);
    vec2 fragUv = vec2(0.5f);            // normalized viewport coordinate (0,0 bottom-left)
    // per frame
    vec3 cameraPosition = vec3(0.0f, 1.6f, 0.0f);
    float userTime = 0.0f;
    vec2 resolution = vec2(1.0f);
    void prepareMaterial(MaterialInputs&) {}
    // fwidth like a GPU quad: the frame driver runs pass 0 (records the argument of every fwidth call site per pixel),
    // then pass 1 (returns |d/dx| + |d/dy| from the recorded right/up neighbours; a neighbour that did not reach the
    // call site uses the opposite neighbour, and 0 if neither did).
    struct FwidthTape { int w = 0, h = 0, sites = 0; std::vector<float> v; void reset(int w_, int h_, int s_) { w = w_; h = h_; sites = s_; v.assign(size_t(w) * size_t(h) * size_t(s_), NAN); } };
    FwidthTape* tape = nullptr; int pass = 1, px = 0, py = 0;
    float fwidthAt(int s, float x) {
        if (!tape || s >= tape->sites) return 0.0f;
        auto at = [&](int ix, int iy) -> float& { return tape->v[(size_t(iy) * size_t(tape->w) + size_t(ix)) * size_t(tape->sites) + size_t(s)]; };
        if (pass == 0) { at(px, py) = x; return 0.0f; }
        auto d = [&](int a, int b, bool horizontal) {
            for (int k : {a, b}) {
                if (k < 0 || k >= (horizontal ? tape->w : tape->h)) continue;
                const float n = horizontal ? at(k, py) : at(px, k);
                if (!std::isnan(n)) return std::fabs(n - x);
            }
            return 0.0f;
        };
        return d(px + 1, px - 1, true) + d(py + 1, py - 1, false);
    }
    // screen derivatives of the eye ray (set per pixel by the driver) and the projection used by the cloud trace
    vec3 rayDx = vec3(0.0f), rayDy = vec3(0.0f);
    vec3 dFdx(const vec3&) const { return rayDx; }
    vec3 dFdy(const vec3&) const { return rayDy; }
    mat4 clipFromView;
    mat4 getClipFromViewMatrix() const { return clipFromView; }
    vec4 getNormalizedViewportCoord() const { return vec4(fragUv.x, fragUv.y, 0.0f, 1.0f); }
    vec2 uvToRenderTargetUV(vec2 uv) const { return uv; }
    vec3 getWorldCameraPosition() const { return cameraPosition; }
    mat4 getUserWorldFromWorldMatrix() const { return mat4(); }
    vec4 getUserTime() const { return vec4(userTime, 0.0f, 0.0f, 0.0f); }
    vec4 getResolution() const { return vec4(resolution.x, resolution.y, 1.0f / resolution.x, 1.0f / resolution.y); }
};
}  // namespace glsl
