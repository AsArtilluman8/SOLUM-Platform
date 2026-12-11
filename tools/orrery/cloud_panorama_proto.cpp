// Orrery O2 reference prototype (CPU, host): distant clouds rendered into a direction panorama
// (octahedral map of the upper hemisphere), lit by the Orrery Sun, then sampled by any camera.
// No screen-space history => nothing can ghost when the camera moves. The panorama is a cache of
// the WORLD by direction; it is refreshed in tiles only when sun/weather/wind change.
// This is the look/logic reference for the later Filament material, not the GPU implementation.
//   clang++ -std=c++17 -O3 -Wall -Wextra -Werror -pthread tools/orrery/cloud_panorama_proto.cpp -o /tmp/cp && /tmp/cp outdir
#include "../../apps/engine/src/main/cpp/orrery/SolumOrrerySun.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <string>
#include <thread>
#include <vector>

using namespace solum::orrery;
using V = std::array<double, 3>;
static V add(V a, V b) { return {a[0] + b[0], a[1] + b[1], a[2] + b[2]}; }
static V mul(V a, double s) { return {a[0] * s, a[1] * s, a[2] * s}; }
static V hadamard(V a, V b) { return {a[0] * b[0], a[1] * b[1], a[2] * b[2]}; }
static double dot(V a, V b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
static V norm(V a) { return mul(a, 1.0 / std::sqrt(dot(a, a))); }

// ---------------------------------------------------------------- own tileable noise (no UDS assets)
struct Noise3 {
    int n;
    std::vector<float> v;
    float at(int x, int y, int z) const { return v[((z % n + n) % n * n + (y % n + n) % n) * n + (x % n + n) % n]; }
    float sample(double x, double y, double z) const {  // trilinear, tiling
        const int x0 = int(std::floor(x)), y0 = int(std::floor(y)), z0 = int(std::floor(z));
        const double fx = x - x0, fy = y - y0, fz = z - z0;
        double r = 0;
        for (int k = 0; k < 8; ++k) {
            const int dx = k & 1, dy = (k >> 1) & 1, dz = (k >> 2) & 1;
            r += at(x0 + dx, y0 + dy, z0 + dz) * (dx ? fx : 1 - fx) * (dy ? fy : 1 - fy) * (dz ? fz : 1 - fz);
        }
        return float(r);
    }
};
static uint32_t hash3(int x, int y, int z, uint32_t seed) {
    uint32_t h = uint32_t(x) * 374761393u + uint32_t(y) * 668265263u + uint32_t(z) * 2147483647u + seed * 144665u;
    h = (h ^ (h >> 13)) * 1274126177u;
    return h ^ (h >> 16);
}
// Inverted Worley (cellular) fBm, periodic in `cells`: the classic billowy cloud base shape.
static Noise3 worleyFbm(int n, int cells, uint32_t seed) {
    Noise3 out{n, std::vector<float>(size_t(n) * n * n)};
    for (int z = 0; z < n; ++z)
        for (int y = 0; y < n; ++y)
            for (int x = 0; x < n; ++x) {
                double total = 0, amp = 0.625, wsum = 0;
                for (int o = 0, c = cells; o < 3; ++o, c *= 2, amp *= 0.5) {
                    const double px = double(x) / n * c, py = double(y) / n * c, pz = double(z) / n * c;
                    const int cx = int(px), cy = int(py), cz = int(pz);
                    double best = 9;
                    for (int dz = -1; dz <= 1; ++dz)
                        for (int dy = -1; dy <= 1; ++dy)
                            for (int dx = -1; dx <= 1; ++dx) {
                                const int gx = cx + dx, gy = cy + dy, gz = cz + dz;
                                const uint32_t h = hash3((gx % c + c) % c, (gy % c + c) % c, (gz % c + c) % c, seed + o);
                                const double fx = gx + (h & 1023) / 1023.0, fy = gy + ((h >> 10) & 1023) / 1023.0,
                                             fz = gz + ((h >> 20) & 1023) / 1023.0;
                                best = std::min(best, (fx - px) * (fx - px) + (fy - py) * (fy - py) + (fz - pz) * (fz - pz));
                            }
                    total += amp * (1.0 - std::min(1.0, std::sqrt(best)));
                    wsum += amp;
                }
                out.v[(size_t(z) * n + y) * n + x] = float(total / wsum);
            }
    return out;
}

// ---------------------------------------------------------------- weather + atmosphere
struct Weather {
    double coverage = 0.45, density = 0.06, base = 1500, top = 3800;  // metres
    V wind{0, 0, 0};                                                    // offset metres
};
struct Light { V sunDir; V sunColor; V skyZenith; V skyHorizon; };
static Light lightFor(double hoursUtc, double lat, double lon) {
    const auto s = realSun({2026, 6, 21, hoursUtc}, {lat, lon});
    Light L;
    L.sunDir = {s.visualDirection.x, s.visualDirection.y, s.visualDirection.z};
    const double e = std::max(-0.1, L.sunDir[1]);
    // air-mass transmittance (simple Rayleigh-ish) -> warm low sun; documented as an approximation
    const double m = 1.0 / std::max(0.03, e + 0.15 * std::pow(std::max(0.0, 93.885 - deg(std::acos(std::max(-1.0, std::min(1.0, e))))), -1.253));
    const V beta{0.17, 0.40, 0.95};
    L.sunColor = {std::exp(-beta[0] * m * 0.35) * 8, std::exp(-beta[1] * m * 0.35) * 8, std::exp(-beta[2] * m * 0.35) * 8};
    const double day = std::max(0.0, std::min(1.0, (e + 0.08) * 4));
    L.skyZenith = mul(V{0.18, 0.36, 0.85}, 1.4 * day + 0.01);
    L.skyHorizon = add(mul(V{0.55, 0.65, 0.85}, 1.2 * day), mul(hadamard(L.sunColor, V{0.06, 0.05, 0.04}), 1.0));
    return L;
}
static V skyColor(V d, const Light& L) {
    const double h = std::max(0.0, d[1]);
    V c = add(mul(L.skyHorizon, std::pow(1 - h, 3)), mul(L.skyZenith, 1 - std::pow(1 - h, 3)));
    const double mu = std::max(0.0, dot(d, L.sunDir));
    c = add(c, mul(L.sunColor, 0.02 * std::pow(mu, 8) + (mu > 0.99995 ? 6.0 : 0.0)));
    return c;
}

// ---------------------------------------------------------------- cloud march (one panorama texel)
struct Clouds {
    const Noise3& shape;
    const Noise3& detail;
    Weather w;
    double densityAt(V p, double detailWeight = 1.0) const {
        const double h = (p[1] - w.base) / (w.top - w.base);
        if (h <= 0 || h >= 1) return 0;
        const double profile = std::min(1.0, h * 6) * std::min(1.0, (1 - h) * 2.2);
        const V q = add(p, w.wind);
        const double s = shape.sample(q[0] / 9000 * shape.n, q[1] / 9000 * shape.n, q[2] / 9000 * shape.n);
        double d = (s * profile - (1 - w.coverage)) / std::max(0.05, w.coverage);
        if (d <= 0) return 0;
        const double e = detail.sample(q[0] / 1400 * detail.n, q[1] / 1400 * detail.n, q[2] / 1400 * detail.n);
        d = std::max(0.0, d - 0.35 * detailWeight * (1 - e) * (1 - d));
        return d * w.density;
    }
};
struct Texel { V radiance; double transmittance; };
static Texel march(const Clouds& c, V d, const Light& L) {
    if (d[1] < 0.02) return {{0, 0, 0}, 1};
    const double R = 6371000.0;  // spherical shell: horizon clouds get long, thin paths as in reality
    auto shell = [&](double h) {
        const double b = R * d[1];
        return -b + std::sqrt(b * b + (R + h) * (R + h) - R * R);
    };
    const double t0 = shell(c.w.base), t1 = shell(c.w.top);
    const int steps = 40;
    const double dt = (t1 - t0) / steps;
    V acc{0, 0, 0};
    double T = 1;
    const double mu = dot(d, L.sunDir);
    auto hg = [](double g, double m) { return (1 - g * g) / (4 * kPi * std::pow(1 + g * g - 2 * g * m, 1.5)); };
    const double phase = 0.7 * hg(0.6, mu) + 0.3 * hg(-0.25, mu);
    const double detailW = std::clamp(1.0 - (t0 - 8000.0) / 30000.0, 0.0, 1.0);
    for (int i = 0; i < steps && T > 0.01; ++i) {
        const double t = t0 + (i + 0.5) * dt;
        const double haze = std::exp(-t / 35000.0);
        const V p{d[0] * t, d[1] * t - (t * t) / (2 * R), d[2] * t};  // height above curved ground
        const double rho = c.densityAt(p, detailW);
        if (rho <= 0) continue;
        double od = 0;  // optical depth toward the sun (6 taps)
        for (int k = 1; k <= 6; ++k) od += c.densityAt(add(p, mul(L.sunDir, 120.0 * k * k / 6.0))) * 120.0 * (2 * k - 1) / 6.0;
        const double sunT = std::exp(-od) * (1 - std::exp(-2 * od)) * 2.0 + std::exp(-od) * 0.0;  // Beer-powder
        const double hgt = (p[1] - c.w.base) / (c.w.top - c.w.base);
        const V ambient = mul(add(mul(L.skyZenith, 0.6 + 0.4 * hgt), mul(L.skyHorizon, 0.3)), 0.9);
        const V S = add(mul(L.sunColor, sunT * phase * 4.0), ambient);
        const double a = std::exp(-rho * dt);
        // cloud light is attenuated by the air in front of it and replaced by horizon haze
        acc = add(acc, mul(add(mul(S, haze), mul(L.skyHorizon, 1 - haze)), T * (1 - a)));
        T *= a;
    }
    return {acc, T};
}

// ---------------------------------------------------------------- octahedral panorama (upper hemisphere)
struct Panorama {
    int n;
    std::vector<Texel> t;
    // Octahedral hemisphere with an elevation warp: stored elevation a = 90*sqrt(e/90), so the horizon
    // (where distant clouds are tiny) gets many more texels than the zenith.
    static V warp(V d, bool toStored) {
        const double e = deg(std::asin(std::clamp(d[1], 0.0, 1.0)));
        const double e2 = toStored ? 90.0 * std::sqrt(e / 90.0) : 90.0 * (e / 90.0) * (e / 90.0);
        const double h = std::sqrt(d[0] * d[0] + d[2] * d[2]);
        if (h < 1e-12) return {0, 1, 0};
        const double c = std::cos(rad(e2)) / h;
        return {d[0] * c, std::sin(rad(e2)), d[2] * c};
    }
    static V dirOf(double u, double v) {  // u,v in [-1,1]
        const double x = (u + v) / 2, z = (u - v) / 2;
        const double y = 1 - std::abs(x) - std::abs(z);
        return warp(norm({x, std::max(y, 0.0) + 1e-6, z}), false);
    }
    static std::pair<double, double> uvOf(V d0) {
        const V d = warp(d0, true);
        const double s = std::abs(d[0]) + std::abs(d[1]) + std::abs(d[2]);
        const double x = d[0] / s, z = d[2] / s;
        return {x + z, x - z};
    }
    void build(const Clouds& c, const Light& L, int tile = -1, int tiles = 1) {  // tile-amortized refresh
        t.resize(size_t(n) * n);
        const int rowsPer = (n + tiles - 1) / tiles;
        const int y0 = tile < 0 ? 0 : tile * rowsPer, y1 = tile < 0 ? n : std::min(n, y0 + rowsPer);
        const int threads = int(std::max(1u, std::thread::hardware_concurrency()));
        std::vector<std::thread> pool;
        for (int k = 0; k < threads; ++k)
            pool.emplace_back([&, k] {
                for (int y = y0 + k; y < y1; y += threads)
                    for (int x = 0; x < n; ++x)
                        t[size_t(y) * n + x] = march(c, dirOf((x + .5) / n * 2 - 1, (y + .5) / n * 2 - 1), L);
            });
        for (auto& th : pool) th.join();
    }
    Texel sample(V d) const {  // bilinear
        auto [u, v] = uvOf(d);
        const double fx = (u + 1) / 2 * n - .5, fy = (v + 1) / 2 * n - .5;
        const int x0 = std::clamp(int(std::floor(fx)), 0, n - 2), y0 = std::clamp(int(std::floor(fy)), 0, n - 2);
        const double ax = std::clamp(fx - x0, 0.0, 1.0), ay = std::clamp(fy - y0, 0.0, 1.0);
        Texel r{{0, 0, 0}, 0};
        for (int k = 0; k < 4; ++k) {
            const int dx = k & 1, dy = k >> 1;
            const double w = (dx ? ax : 1 - ax) * (dy ? ay : 1 - ay);
            const auto& s = t[size_t(y0 + dy) * n + x0 + dx];
            r.radiance = add(r.radiance, mul(s.radiance, w));
            r.transmittance += s.transmittance * w;
        }
        return r;
    }
};

static void writePpm(const std::string& path, int w, int h, const std::vector<V>& px, double exposure) {
    FILE* f = std::fopen(path.c_str(), "wb");
    std::fprintf(f, "P6 %d %d 255\n", w, h);
    for (const auto& c : px)
        for (int k = 0; k < 3; ++k) {
            const double x = c[k] * exposure;
            const double a = (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14);  // ACES fit
            std::fputc(int(255 * std::pow(std::clamp(a, 0.0, 1.0), 1 / 2.2)), f);
        }
    std::fclose(f);
}
static std::vector<V> view(const Panorama& p, const Light& L, int w, int h, double yawDeg, double pitchDeg, double fovDeg) {
    std::vector<V> img(size_t(w) * h);
    const double yaw = rad(yawDeg), pit = rad(pitchDeg), f = std::tan(rad(fovDeg) / 2);
    const V fwd = norm({std::sin(yaw) * std::cos(pit), std::sin(pit), -std::cos(yaw) * std::cos(pit)});
    const V right = norm({std::cos(yaw), 0, std::sin(yaw)});
    const V up = {right[1] * fwd[2] - right[2] * fwd[1], right[2] * fwd[0] - right[0] * fwd[2], right[0] * fwd[1] - right[1] * fwd[0]};
    for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x) {
            const double sx = ((x + .5) / w * 2 - 1) * f * w / h, sy = (1 - (y + .5) / h * 2) * f;
            const V d = norm(add(add(fwd, mul(right, sx)), mul(up, sy)));
            V c;
            if (d[1] < 0) c = mul(add(mul(L.sunColor, 0.02 * std::max(0.0, L.sunDir[1])), mul(L.skyZenith, 0.25)), 0.6);  // plain ground
            else {
                const auto s = p.sample(d);
                c = add(mul(skyColor(d, L), s.transmittance), s.radiance);
            }
            img[size_t(y) * w + x] = c;
        }
    return img;
}

int main(int argc, char** argv) {
    const std::string out = argc > 1 ? argv[1] : ".";
    using clk = std::chrono::steady_clock;
    auto ms = [](clk::time_point a) { return std::chrono::duration<double, std::milli>(clk::now() - a).count(); };
    auto t = clk::now();
    const Noise3 shape = worleyFbm(48, 4, 11), detail = worleyFbm(24, 4, 97);
    std::printf("noise (own Worley fBm 48^3 + 24^3): %.0f ms (one-time, would be a baked 3D texture)\n", ms(t));
    Clouds clouds{shape, detail, {}};
    const int N = argc > 2 ? std::atoi(argv[2]) : 512;
    Panorama pano{N, {}};
    struct Shot { const char* name; double utc; double yaw; double pitch; double cov; };
    const Shot shots[] = {{"01_morning", 3.2, 80, 8, 0.45}, {"02_noon", 9.5, 200, 14, 0.5},
                          {"03_sunset", 18.05, 300, 4, 0.42}, {"04_overcast_noon", 9.5, 200, 14, 0.78}};
    for (const auto& s : shots) {
        clouds.w.coverage = s.cov;
        const Light L = lightFor(s.utc, 55.75, 37.62);
        t = clk::now();
        pano.build(clouds, L);
        const double buildMs = ms(t);
        t = clk::now();
        const auto img = view(pano, L, 640, 360, s.yaw, s.pitch, 75);
        const double viewMs = ms(t);
        writePpm(out + "/" + s.name + ".ppm", 640, 360, img, 0.55);
        std::printf("%-18s panorama %dx%d build %.0f ms (%u threads, CPU)  view 640x360 sample %.1f ms\n", s.name, N, N,
                    buildMs, std::thread::hardware_concurrency(), viewMs);
    }
    // Amortized refresh: 1/16 of rows per frame. Error = difference a player could see (tonemapped 8-bit)
    // between the amortized panorama and a full rebuild at the final sun position.
    clouds.w.coverage = 0.45;
    auto display = [](double x) {
        x *= 0.55;
        const double a = (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14);
        return 255 * std::pow(std::clamp(a, 0.0, 1.0), 1 / 2.2);
    };
    auto compare = [&](const Panorama& a, const Panorama& b, double& p99, double& mx) {
        std::vector<double> e;
        for (size_t i = 0; i < a.t.size(); ++i) {
            double w = 0;
            for (int k = 0; k < 3; ++k) w = std::max(w, std::abs(display(a.t[i].radiance[k]) - display(b.t[i].radiance[k])));
            e.push_back(w);
        }
        std::sort(e.begin(), e.end());
        p99 = e[e.size() * 99 / 100];
        mx = e.back();
    };
    for (double speed : {1.0, 60.0}) {  // game seconds per real second
        const double startH = 9.5, frameH = speed / 30.0 / 3600.0;  // 30 fps
        Light L = lightFor(startH, 55.75, 37.62);
        pano.build(clouds, L);
        double tileMs = 0;
        for (int frame = 0; frame < 16; ++frame) {
            L = lightFor(startH + frameH * (frame + 1), 55.75, 37.62);
            t = clk::now();
            pano.build(clouds, L, frame, 16);
            tileMs = std::max(tileMs, ms(t));
        }
        Panorama full{N, {}};
        full.build(clouds, L);
        double p99, mx;
        compare(full, pano, p99, mx);
        std::printf("amortized refresh @%gx time: tile %.0f ms/frame (CPU), error vs full rebuild: p99 %.2f, max %.2f (8-bit levels)\n",
                    speed, tileMs, p99, mx);
    }
    {  // stress: a 6-minute jump in one window (scrubbing the time slider) -> must trigger a full rebuild
        Panorama a{N, {}}, b{N, {}};
        a.build(clouds, lightFor(9.5, 55.75, 37.62));
        b.build(clouds, lightFor(9.6, 55.75, 37.62));
        double p99, mx;
        compare(a, b, p99, mx);
        std::printf("stress 6-min sun jump: p99 %.2f, max %.2f levels -> slider scrubs use full rebuild, not tiles\n", p99, mx);
    }
    // Moving camera: consecutive frames use only the current panorama + current projection.
    std::printf("history used by view pass: NONE (no previous-frame colour) -> no ghosting by construction\n");
    return 0;
}
