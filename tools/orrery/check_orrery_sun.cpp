#include "../../apps/engine/src/main/cpp/orrery/SolumOrrerySun.h"
#include <cstdio>
#include <fstream>
#include <iostream>
#include <sstream>
using namespace solum::orrery;
int fails = 0;
void need2(bool ok, const char* w) { if (!ok) { ++fails; std::printf("FAIL %s\n", w); } }
int main(int argc, char** argv) {
    if (argc < 2) return 2;
    // 1) parity with the verified Java UDS port
    std::ifstream java(argv[1]); std::string line; double maxDiff = 0; long n = 0; long dayMismatch = 0;
    double moonDiff = 0; long moonN = 0;
    while (std::getline(java, line)) {
        if (line.rfind("M ", 0) == 0) {
            std::istringstream s(line.substr(2)); UdsMoonInputs in; double jx, jy, jz, ax, ay, az, jc;
            s >> in.timeCycleDegrees >> in.moonPitchDegrees >> in.moonYawDegrees >> in.moonVerticalOffset >> in.moonOrbitOffset
              >> in.moonTextureRotationDegrees >> in.extendDawnDuskZ >> jx >> jy >> jz >> ax >> ay >> az >> jc;
            in.actorYawDegrees = 3;
            const auto o = udsMoon(in);
            for (double d : {o.lightDirection.x - jx, o.lightDirection.y - jy, o.lightDirection.z - jz, o.ueMoonAlignment.x - ax,
                             o.ueMoonAlignment.y - ay, o.ueMoonAlignment.z - az, (o.cycleDegrees - jc) / 360.0})
                moonDiff = std::max(moonDiff, std::abs(d));
            ++moonN; continue;
        }
        std::istringstream s(line); double tod, p, y, e; int dst; double jx, jy, jz, jc, je; int jd;
        s >> tod >> p >> y >> e >> dst >> jx >> jy >> jz >> jc >> jd >> je;
        UdsSunInputs in; in.timeOfDay = tod; in.sunPitchDegrees = p; in.sunYawDegrees = y; in.extendDawnAndDusk = e;
        in.daylightSavingsTime = dst == 1; in.sunVerticalOffset = 0.1 * dst; in.actorYawDegrees = 7 * dst;
        const auto o = udsManual(in);
        for (double d : {o.lightDirection.x - jx, o.lightDirection.y - jy, o.lightDirection.z - jz, (o.timeCycleDegrees - jc) / 360.0, o.extendDawnDuskZ - je})
            maxDiff = std::max(maxDiff, std::abs(d));
        dayMismatch += (o.daytime ? 1 : 0) != jd; ++n;
    }
    std::printf("UDS parity: %ld cases, max |diff| = %.2e, daytime mismatches = %ld\n", n, maxDiff, dayMismatch);
    need2(n > 1000 && maxDiff < 2e-6 && dayMismatch == 0, "uds parity (float output)");
    std::printf("UDS moon parity: %ld cases, max |diff| = %.2e\n", moonN, moonDiff);
    need2(moonN > 1000 && moonDiff < 2e-6, "uds moon parity");
    // 2) real Sun: physical sanity
    auto dec = [](int y, int m, int d) { return realSun({y, m, d, 12.0}, {0, 0}).declinationDeg; };
    std::printf("declination: Mar20 %.3f  Jun21 %.3f  Sep23 %.3f  Dec21 %.3f\n", dec(2026,3,20), dec(2026,6,21), dec(2026,9,23), dec(2026,12,21));
    need2(std::abs(dec(2026,3,20)) < 0.5 && std::abs(dec(2026,9,23)) < 0.6, "equinox declination ~0");
    need2(std::abs(dec(2026,6,21) - 23.44) < 0.05 && std::abs(dec(2026,12,21) + 23.44) < 0.05, "solstice declination ~±23.44");
    // solar noon at 55.75N 37.62E (Moscow) on Jun 21: elevation = 90 - lat + dec (+ refraction ~0.01)
    double best = -90, bestH = 0, bestAz = 0;
    for (double h = 6; h < 12; h += 1.0 / 600) { const auto o = realSun({2026, 6, 21, h}, {55.75, 37.62}); if (o.elevationDeg > best) { best = o.elevationDeg; bestH = h; bestAz = o.azimuthDeg; } }
    const double expect = 90 - 55.75 + dec(2026, 6, 21);
    std::printf("Moscow Jun21 solar noon %.3f UTC: elev %.3f (expect %.3f), azimuth %.2f\n", bestH, best, expect, bestAz);
    need2(std::abs(best - expect) < 0.1 && std::abs(bestAz - 180) < 0.5, "noon elevation & south azimuth");
    // morning sun is in the east half, evening in the west half; visual direction is unit and +Y when up
    const auto am = realSun({2026, 6, 21, 4.0}, {55.75, 37.62}), pm = realSun({2026, 6, 21, 15.0}, {55.75, 37.62});
    std::printf("Moscow 07:00 local: elev %.2f az %.2f | 18:00 local: elev %.2f az %.2f\n", am.elevationDeg, am.azimuthDeg, pm.elevationDeg, pm.azimuthDeg);
    need2(am.azimuthDeg > 40 && am.azimuthDeg < 140 && am.visualDirection.x > 0, "morning sun east (+X)");
    need2(pm.azimuthDeg > 220 && pm.azimuthDeg < 320 && pm.visualDirection.x < 0, "evening sun west (-X)");
    const auto& v = am.visualDirection;
    need2(std::abs(std::sqrt(v.x*v.x+v.y*v.y+v.z*v.z) - 1) < 1e-12 && std::abs(v.y - std::sin(rad(am.elevationDeg))) < 1e-12, "unit direction, +Y up");
    // southern hemisphere noon sun is north (-Z)
    const auto syd = realSun({2026, 6, 21, 2.0}, {-33.87, 151.21});
    need2(syd.azimuthDeg < 20 || syd.azimuthDeg > 340, "Sydney noon sun in the north");
    std::printf("%s (%d failures)\n", fails ? "FAIL" : "PASS", fails);
    return fails ? 1 : 0;
}
