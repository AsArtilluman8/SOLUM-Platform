// Orrery sky atmosphere: the same model UE's SkyAtmosphere component uses (Hillaire 2020, "A Scalable and Production
// Ready Sky and Atmosphere Rendering Technique", EGSR): transmittance LUT, multiple-scattering LUT, single scattering
// ray march with up to two atmospheric lights (sun, moon). UDS drives exactly this component in Unreal with the
// coefficients P63 already decodes (udsAtmosphereRayleigh/Mie/AbsorptionColor), so evaluating it here reproduces
// what UDS displays without P63's substitutes (zenith pin, additive night floor, sun gate). Twilight, Earth shadow
// and the moonlit sky come out of the model.
//
// Coefficients per km. Values not carried by the UDS state use UE SkyAtmosphere defaults (engine defaults, labelled):
// planet radius 6360 km, atmosphere height 100 km, Rayleigh scale height 8 km, Mie scale height 1.2 km,
// Mie absorption 0.000444/km, ozone-like absorption tent 10..25..40 km, ground albedo 0.402, multi-scattering 1.0.
// CPU reference / LUT producer. Units: radiance per unit light illuminance (multiply by the light's lux * colour).
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

namespace solum::orrery::sky {

using V3 = std::array<float, 3>;
inline V3 operator+(V3 a, V3 b) { return {a[0] + b[0], a[1] + b[1], a[2] + b[2]}; }
inline V3 operator-(V3 a, V3 b) { return {a[0] - b[0], a[1] - b[1], a[2] - b[2]}; }
inline V3 operator*(V3 a, V3 b) { return {a[0] * b[0], a[1] * b[1], a[2] * b[2]}; }
inline V3 operator*(V3 a, float s) { return {a[0] * s, a[1] * s, a[2] * s}; }
inline V3 operator/(V3 a, V3 b) { return {a[0] / b[0], a[1] / b[1], a[2] / b[2]}; }
inline V3 vexp(V3 a) { return {std::exp(a[0]), std::exp(a[1]), std::exp(a[2])}; }
inline float dot3(V3 a, V3 b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
inline V3 norm3(V3 a) { const float l = std::sqrt(dot3(a, a)); return a * (1.0f / l); }

struct Params {
    float bottomKm = 6360.0f, topKm = 6460.0f;
    V3 rayleighScattering{0.005802f, 0.013558f, 0.0331f};   // replaced by the UDS values
    float rayleighScaleKm = 8.0f;
    V3 mieScattering{0.003996f, 0.003996f, 0.003996f};      // replaced by the UDS values
    V3 mieAbsorption{0.000444f, 0.000444f, 0.000444f};
    float mieScaleKm = 1.2f, mieG = 0.8f;
    V3 absorption{0.00065f, 0.001881f, 0.000085f};          // replaced by UDS colour * intensity
    V3 groundAlbedo{0.401978f, 0.401978f, 0.401978f};
    float multiScattering = 1.0f;
};

struct Medium { V3 scatR, scatM, ext; };
inline Medium medium(const Params& p, float hKm) {
    const float dR = std::exp(-hKm / p.rayleighScaleKm), dM = std::exp(-hKm / p.mieScaleKm);
    const float dO = std::max(0.0f, hKm < 25.0f ? hKm / 15.0f - 2.0f / 3.0f : 8.0f / 3.0f - hKm / 15.0f);
    Medium m;
    m.scatR = p.rayleighScattering * dR;
    m.scatM = p.mieScattering * dM;
    m.ext = m.scatR + (p.mieScattering + p.mieAbsorption) * dM + p.absorption * dO;
    return m;
}

// distance along (r, mu) to the sphere of radius R; negative if none ahead
inline float raySphere(float r, float mu, float R) {
    const float b = r * mu, c = r * r - R * R, disc = b * b - c;
    if (disc < 0) return -1.0f;
    const float s = std::sqrt(disc), t0 = -b - s, t1 = -b + s;
    return t0 > 0 ? t0 : t1;
}
inline bool hitsGround(const Params& p, float r, float mu) {
    const float b = r * mu, c = r * r - p.bottomKm * p.bottomKm;
    return mu < 0 && b * b - c >= 0;
}

struct Lut { int w = 0, h = 0; std::vector<V3> v; V3 at(int x, int y) const { return v[size_t(std::clamp(y, 0, h - 1)) * size_t(w) + size_t(std::clamp(x, 0, w - 1))]; }
    V3 sample(float u, float t) const {   // u,t in [0,1], texel centres
        const float fx = std::clamp(u, 0.f, 1.f) * (w - 1), fy = std::clamp(t, 0.f, 1.f) * (h - 1);
        const int x0 = int(fx), y0 = int(fy); const float ax = fx - x0, ay = fy - y0;
        return (at(x0, y0) * (1 - ax) + at(x0 + 1, y0) * ax) * (1 - ay) + (at(x0, y0 + 1) * (1 - ax) + at(x0 + 1, y0 + 1) * ax) * ay;
    } };

class Atmosphere {
public:
    explicit Atmosphere(const Params& p) : p_(p) { buildTransmittance(); buildMultiScattering(); }
    const Params& params() const { return p_; }

    // transmittance from radius r along mu to the top of the atmosphere (0 if the planet is in the way)
    V3 transmittanceToTop(float r, float mu) const {
        if (hitsGround(p_, r, mu)) return {0, 0, 0};
        float u, t; transUv(r, mu, u, t); return trans_.sample(u, t);
    }
    // multiple-scattering contribution Psi (Hillaire eq. 10) at radius r, light cosine-zenith mu
    V3 multiScattering(float r, float muLight) const {
        return ms_.sample(0.5f + 0.5f * muLight, (r - p_.bottomKm) / (p_.topKm - p_.bottomKm));
    }

    struct Light { V3 direction; V3 illuminance; };   // direction TOWARD the light, Y up; lux * colour
    // in-scattered radiance along a view ray from altitude hKm (Y up), integrated to the top or the ground
    V3 radiance(float hKm, V3 view, const Light* lights, int lightCount, int steps = 32, V3* viewTransmittance = nullptr) const {
        const float r = p_.bottomKm + std::max(hKm, 0.001f), mu = view[1];
        const float tTop = raySphere(r, mu, p_.topKm);
        const bool ground = hitsGround(p_, r, mu);
        const float tMax = ground ? raySphere(r, mu, p_.bottomKm) : tTop;
        V3 L{0, 0, 0}, T{1, 1, 1};
        float tPrev = 0;
        for (int i = 0; i < steps; ++i) {
            // quadratic step distribution, denser near the observer (as in Hillaire's sky-view pass)
            const float a = (i + 0.3f) / steps, t = tMax * a * a, b = (i + 1.0f) / steps, tNext = tMax * b * b;
            const float dt = tNext - tPrev; tPrev = tNext;
            const V3 pos{view[0] * t, r + view[1] * t, view[2] * t};
            const float rs = std::sqrt(dot3(pos, pos)), hs = rs - p_.bottomKm;
            const V3 up = pos * (1.0f / rs);
            const Medium m = medium(p_, hs);
            V3 S{0, 0, 0};
            for (int k = 0; k < lightCount; ++k) {
                const V3 l = lights[k].direction;
                const float muL = dot3(up, l), cosT = dot3(view, l);
                const V3 Tl = transmittanceToTop(rs, muL);
                const float phR = 3.0f / (16.0f * float(M_PI)) * (1 + cosT * cosT);
                const float g = p_.mieG, phM = (1 - g * g) / (4.0f * float(M_PI) * std::pow(std::max(1e-4f, 1 + g * g - 2 * g * cosT), 1.5f));
                const V3 psi = multiScattering(rs, muL) * p_.multiScattering;
                S = S + lights[k].illuminance * (m.scatR * (Tl * phR + psi) + m.scatM * (Tl * phM + psi));
            }
            const V3 Ts = vexp(m.ext * -dt);
            const V3 Sint = (S - S * Ts) / V3{std::max(m.ext[0], 1e-9f), std::max(m.ext[1], 1e-9f), std::max(m.ext[2], 1e-9f)};
            L = L + T * Sint; T = T * Ts;
        }
        if (viewTransmittance) *viewTransmittance = T;
        return L;
    }

private:
    Params p_;
    Lut trans_, ms_;
    float H() const { return std::sqrt(p_.topKm * p_.topKm - p_.bottomKm * p_.bottomKm); }
    void transUv(float r, float mu, float& u, float& t) const {   // Bruneton 2017 parameterisation
        const float h = H(), rho = std::sqrt(std::max(0.0f, r * r - p_.bottomKm * p_.bottomKm));
        const float d = std::max(0.0f, raySphere(r, mu, p_.topKm)), dMin = p_.topKm - r, dMax = rho + h;
        u = (d - dMin) / std::max(1e-6f, dMax - dMin); t = rho / h;
    }
    V3 opticalDepth(float r, float mu, int steps) const {
        const float tMax = raySphere(r, mu, p_.topKm); V3 od{0, 0, 0};
        if (tMax <= 0) return od;
        // quadratic spacing: the Mie layer (1.2 km) is resolved near the ground, midpoint rule per interval
        for (int i = 0; i < steps; ++i) {
            const float a0 = float(i) / steps, a1 = float(i + 1) / steps, t0 = tMax * a0 * a0, t1 = tMax * a1 * a1;
            const float t = 0.5f * (t0 + t1), rr = std::sqrt(r * r + t * t + 2 * r * t * mu);
            od = od + medium(p_, rr - p_.bottomKm).ext * (t1 - t0);
        }
        return od;
    }
    void buildTransmittance() {
        trans_.w = 256; trans_.h = 64; trans_.v.resize(size_t(trans_.w * trans_.h));
        const float h = H();
        for (int y = 0; y < trans_.h; ++y) for (int x = 0; x < trans_.w; ++x) {
            const float xu = float(x) / (trans_.w - 1), xt = float(y) / (trans_.h - 1);
            const float rho = h * xt, r = std::sqrt(rho * rho + p_.bottomKm * p_.bottomKm);
            const float dMin = p_.topKm - r, dMax = rho + h, d = dMin + xu * (dMax - dMin);
            const float mu = d == 0 ? 1.0f : std::clamp((h * h - rho * rho - d * d) / (2 * r * d), -1.0f, 1.0f);
            trans_.v[size_t(y * trans_.w + x)] = vexp(opticalDepth(r, mu, 96) * -1.0f);
        }
    }
    // Hillaire 2020 section 5.5: second-order isotropic scattering L2 and transfer f_ms over the sphere of directions
    void buildMultiScattering() {
        ms_.w = 32; ms_.h = 32; ms_.v.resize(size_t(ms_.w * ms_.h));
        constexpr int kDirs = 8, kSteps = 20;
        const float isotropic = 1.0f / (4.0f * float(M_PI));
        for (int y = 0; y < ms_.h; ++y) for (int x = 0; x < ms_.w; ++x) {
            const float muS = float(x) / (ms_.w - 1) * 2 - 1, r = p_.bottomKm + std::max(0.01f, float(y) / (ms_.h - 1) * (p_.topKm - p_.bottomKm));
            const V3 sun{std::sqrt(std::max(0.0f, 1 - muS * muS)), muS, 0};
            V3 L2{0, 0, 0}, F{0, 0, 0};
            for (int i = 0; i < kDirs; ++i) for (int j = 0; j < kDirs; ++j) {
                const float cosT = 1 - 2 * (i + 0.5f) / kDirs, sinT = std::sqrt(std::max(0.0f, 1 - cosT * cosT)), ph = 2 * float(M_PI) * (j + 0.5f) / kDirs;
                const V3 dir{sinT * std::cos(ph), cosT, sinT * std::sin(ph)};
                const bool ground = hitsGround(p_, r, dir[1]);
                const float tMax = ground ? raySphere(r, dir[1], p_.bottomKm) : raySphere(r, dir[1], p_.topKm);
                const float dt = tMax / kSteps;
                V3 T{1, 1, 1}, Ls{0, 0, 0}, f{0, 0, 0};
                for (int s = 0; s < kSteps; ++s) {
                    const float t = (s + 0.5f) * dt;
                    const V3 pos{dir[0] * t, r + dir[1] * t, dir[2] * t};
                    const float rs = std::sqrt(dot3(pos, pos)); const V3 up = pos * (1.0f / rs);
                    const Medium m = medium(p_, rs - p_.bottomKm);
                    const V3 scat = m.scatR + m.scatM, Ts = vexp(m.ext * -dt);
                    const V3 Tl = transmittanceToTop(rs, dot3(up, sun));
                    const V3 inv{1.0f / std::max(m.ext[0], 1e-9f), 1.0f / std::max(m.ext[1], 1e-9f), 1.0f / std::max(m.ext[2], 1e-9f)};
                    const V3 Sint = (scat * Tl * isotropic - scat * Tl * isotropic * Ts) * inv;
                    const V3 fint = (scat - scat * Ts) * inv;
                    Ls = Ls + T * Sint; f = f + T * fint; T = T * Ts;
                }
                if (ground) {   // Lambertian ground lit by the sun
                    const V3 gp{dir[0] * tMax, r + dir[1] * tMax, dir[2] * tMax};
                    const V3 gup = norm3(gp);
                    const float nl = std::max(0.0f, dot3(gup, sun));
                    Ls = Ls + T * transmittanceToTop(p_.bottomKm, dot3(gup, sun)) * p_.groundAlbedo * (nl / float(M_PI));
                }
                const float w = 1.0f / (kDirs * kDirs);
                L2 = L2 + Ls * w; F = F + f * (w * isotropic * 4.0f * float(M_PI)) * isotropic;   // f_ms uses the isotropic phase
            }
            // F above is the sphere average of the transfer with phase 1/(4 pi) integrated over 4 pi -> mean f * 1
            const V3 fms = F * (4.0f * float(M_PI));
            ms_.v[size_t(y * ms_.w + x)] = L2 / V3{1 - std::min(fms[0], 0.999f), 1 - std::min(fms[1], 0.999f), 1 - std::min(fms[2], 0.999f)};
        }
    }
};

}  // namespace solum::orrery::sky
