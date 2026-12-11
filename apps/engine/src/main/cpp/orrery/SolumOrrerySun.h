#pragma once
// Orrery (time / sky / weather) — portable C++ core, part 1: the Sun.
// World frame = Filament/glTF: +Y up, right-handed. Geographic convention for the real Sun:
// north = -Z, east = +X (so south = +Z, west = -X).
//
// Two sources, never mixed silently:
//  * udsManual(): exact port of the UDS default/manual trajectory already verified in Java
//    (SolumUdsSunTrajectory, contract P63_10_UDS_SUN_VALUES_CONTRACT.json). Artistic day cycle.
//  * realSun(): NOAA solar-position algorithm (Meeus-based, public), from UTC date/time and
//    latitude/longitude. Accuracy ~0.01° for 1800–2100; refraction near horizon included.
#include <cmath>
#include <stdexcept>
#include <string>

#pragma STDC FP_CONTRACT OFF  // deterministic across devices/build flags
namespace solum::orrery {

constexpr double kPi = 3.14159265358979323846;
inline double rad(double d) { return d * kPi / 180.0; }
inline double deg(double r) { return r * 180.0 / kPi; }
inline void need(bool ok, const char* code) {
    if (!ok) throw std::invalid_argument(code);
}

struct Vec3 { double x = 0, y = 0, z = 0; };

// ------------------------------------------------------------------ UDS manual cycle (exact port)
struct UdsSunInputs {
    double timeOfDay = 960.0;  // UDS units: 0..2400
    double dawnTime = 600.0, duskTime = 1800.0;
    bool daylightSavingsTime = false;
    double sunPitchDegrees = 30.0, sunYawDegrees = 0.0, sunVerticalOffset = 0.0;
    double extendDawnAndDusk = 0.0, actorYawDegrees = 0.0;
};
struct UdsSunOutput {
    Vec3 ueCachedSunVector, ueCachedSunZVector;
    Vec3 lightDirection;   // Filament directional-light ray direction
    Vec3 visualDirection;  // direction towards the visible sun disc
    double timeInRange = 0, timeCycleDegrees = 0, extendDawnDuskZ = 1;
    bool daytime = false;
};
namespace detail {
inline double finite(double v, double fb) { return std::isfinite(v) ? v : fb; }
inline double clamp(double v, double a, double b) { return std::max(a, std::min(b, v)); }
inline double lerp(double a, double b, double t) { return a + (b - a) * t; }
inline double mapClamped(double v, double ia, double ib, double oa, double ob) {
    if (ia == ib) return oa;
    return lerp(oa, ob, clamp((v - ia) / (ib - ia), 0.0, 1.0));
}
inline double pmod(double v, double m) {
    const double r = std::fmod(v, m);
    return r < 0 ? r + m : r;
}
inline Vec3 normalize(Vec3 v) {
    const double l = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
    if (!std::isfinite(l) || l < 1e-4) return {};
    return {v.x / l, v.y / l, v.z / l};
}
}  // namespace detail

inline UdsSunOutput udsManual(const UdsSunInputs& in) {
    using namespace detail;
    UdsSunOutput out;
    const double tod = finite(in.timeOfDay, 960.0);
    const double t = pmod(tod + (in.daylightSavingsTime ? -100.0 : 0.0) + 2400.0, 2400.0);
    double dawn = finite(in.dawnTime, 600.0), dusk = finite(in.duskTime, 1800.0);
    if (!(dawn >= 0.0 && dawn < dusk && dusk <= 2400.0)) { dawn = 600.0; dusk = 1800.0; }
    const bool day = t > dawn && t < dusk;
    double cycle;
    if (day) cycle = mapClamped(t, dawn, dusk, 90.0, 270.0);
    else {
        const double wrapped = t <= dawn ? t + 2400.0 : t;
        cycle = pmod(mapClamped(wrapped, dusk, dawn + 2400.0, 270.0, 450.0), 360.0);
    }
    double extendZ = 1.0;
    const double extend = finite(in.extendDawnAndDusk, 0.0);
    if (extend > 0.0) {
        const double base = mapClamped(extend, 0.0, 5.0, 1.0, 0.03);
        const double f = tod / 1200.0 - std::floor(tod / 1200.0);
        const double alpha = clamp(std::pow(std::abs(f - 0.5) * 2.0, 2.0), 0.0, 1.0);
        extendZ = lerp(base, 1.0, alpha);
    }
    const double pitch = rad(finite(in.sunPitchDegrees, 30.0));
    const Vec3 axis{std::cos(pitch), 0.0, std::sin(pitch)};
    const Vec3 v{-std::sin(pitch), 0.0, std::cos(pitch)};
    const double a = rad(cycle), c = std::cos(a), s = std::sin(a);
    const double d = v.x * axis.x + v.y * axis.y + v.z * axis.z;
    const Vec3 r{v.x * c + (axis.y * v.z - axis.z * v.y) * s + axis.x * d * (1 - c),
                 v.y * c + (axis.z * v.x - axis.x * v.z) * s + axis.y * d * (1 - c),
                 v.z * c + (axis.x * v.y - axis.y * v.x) * s + axis.z * d * (1 - c)};
    const double yaw = rad(finite(in.sunYawDegrees, 0.0) + finite(in.actorYawDegrees, 0.0));
    const double cy = std::cos(yaw), sy = std::sin(yaw);
    Vec3 cand{r.x * cy - r.y * sy, r.x * sy + r.y * cy, r.z};
    cand.z = (cand.z - finite(in.sunVerticalOffset, 0.0)) * extendZ;
    out.ueCachedSunVector = normalize(cand);
    out.ueCachedSunZVector = normalize({std::cos(pitch) * cy, std::cos(pitch) * sy, std::sin(pitch)});
    // verified mapping UE (X,Y,Z) -> Filament (Y,Z,-X); cached vector is the light ray direction
    const auto& u = out.ueCachedSunVector;
    out.lightDirection = {u.y, u.z, -u.x};
    out.visualDirection = {-u.y, -u.z, u.x};
    out.timeInRange = t;
    out.timeCycleDegrees = cycle;
    out.extendDawnDuskZ = extendZ;
    out.daytime = day;
    return out;
}

// ------------------------------------------------------------------ real Sun (NOAA)
struct UtcTime { int year = 2026, month = 6, day = 21; double hours = 12.0; };  // UTC, hours may be fractional
struct GeoSite { double latitudeDeg = 0, longitudeDeg = 0; };                 // east longitude positive
struct RealSunOutput {
    double julianDay = 0, declinationDeg = 0, equationOfTimeMin = 0;
    double elevationDeg = 0;  // apparent (with refraction)
    double azimuthDeg = 0;    // from north, clockwise (east = 90)
    Vec3 visualDirection, lightDirection;
};
inline double julianDay(const UtcTime& t) {
    need(t.month >= 1 && t.month <= 12 && t.day >= 1 && t.day <= 31 && t.year >= 1800 && t.year <= 2200 &&
             std::isfinite(t.hours) && t.hours >= 0 && t.hours < 24,
         "ORRERY_UTC_TIME");
    int y = t.year, m = t.month;
    if (m <= 2) { y -= 1; m += 12; }
    const int A = y / 100, B = 2 - A + A / 4;
    return std::floor(365.25 * (y + 4716)) + std::floor(30.6001 * (m + 1)) + t.day + B - 1524.5 + t.hours / 24.0;
}
inline RealSunOutput realSun(const UtcTime& t, const GeoSite& site) {
    need(std::isfinite(site.latitudeDeg) && std::abs(site.latitudeDeg) <= 90 && std::isfinite(site.longitudeDeg) &&
             std::abs(site.longitudeDeg) <= 180,
         "ORRERY_SITE");
    RealSunOutput o;
    o.julianDay = julianDay(t);
    const double T = (o.julianDay - 2451545.0) / 36525.0;
    const double L0 = detail::pmod(280.46646 + T * (36000.76983 + T * 0.0003032), 360.0);
    const double M = 357.52911 + T * (35999.05029 - 0.0001537 * T);
    const double e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T);
    const double C = std::sin(rad(M)) * (1.914602 - T * (0.004817 + 0.000014 * T)) +
                     std::sin(rad(2 * M)) * (0.019993 - 0.000101 * T) + std::sin(rad(3 * M)) * 0.000289;
    const double trueLong = L0 + C;
    const double omega = 125.04 - 1934.136 * T;
    const double lambda = trueLong - 0.00569 - 0.00478 * std::sin(rad(omega));
    const double eps0 = 23.0 + (26.0 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60.0) / 60.0;
    const double eps = eps0 + 0.00256 * std::cos(rad(omega));
    o.declinationDeg = deg(std::asin(std::sin(rad(eps)) * std::sin(rad(lambda))));
    const double yv = std::tan(rad(eps / 2)) * std::tan(rad(eps / 2));
    o.equationOfTimeMin = 4.0 * deg(yv * std::sin(2 * rad(L0)) - 2 * e * std::sin(rad(M)) +
                                    4 * e * yv * std::sin(rad(M)) * std::cos(2 * rad(L0)) -
                                    0.5 * yv * yv * std::sin(4 * rad(L0)) - 1.25 * e * e * std::sin(2 * rad(M)));
    const double trueSolarMin = detail::pmod(t.hours * 60.0 + o.equationOfTimeMin + 4.0 * site.longitudeDeg, 1440.0);
    double hourAngle = trueSolarMin / 4.0 - 180.0;
    const double lat = rad(site.latitudeDeg), dec = rad(o.declinationDeg), ha = rad(hourAngle);
    const double cosZen = detail::clamp(std::sin(lat) * std::sin(dec) + std::cos(lat) * std::cos(dec) * std::cos(ha), -1, 1);
    const double zen = std::acos(cosZen);
    const double elev = 90.0 - deg(zen);
    // atmospheric refraction (NOAA)
    double refr = 0;
    if (elev <= 85.0) {
        const double te = std::tan(rad(elev));
        if (elev > 5.0) refr = 58.1 / te - 0.07 / (te * te * te) + 0.000086 / std::pow(te, 5);
        else if (elev > -0.575) refr = 1735.0 + elev * (-518.2 + elev * (103.4 + elev * (-12.79 + elev * 0.711)));
        else refr = -20.772 / te;
        refr /= 3600.0;
    }
    o.elevationDeg = elev + refr;
    // azimuth from north, clockwise
    const double sz = std::sin(zen);
    double az;
    if (std::abs(sz) < 1e-12) az = 0.0;
    else {
        const double cosAz = detail::clamp((std::sin(lat) * cosZen - std::sin(dec)) / (std::cos(lat) * sz), -1, 1);
        az = deg(std::acos(cosAz));
        az = hourAngle > 0 ? detail::pmod(az + 180.0, 360.0) : detail::pmod(540.0 - az, 360.0);
    }
    o.azimuthDeg = az;
    const double el = rad(o.elevationDeg), azr = rad(az);
    // north = -Z, east = +X
    o.visualDirection = {std::cos(el) * std::sin(azr), std::sin(el), -std::cos(el) * std::cos(azr)};
    o.lightDirection = {-o.visualDirection.x, -o.visualDirection.y, -o.visualDirection.z};
    return o;
}

// ------------------------------------------------------------------ UDS manual moon (exact port)
struct UdsMoonInputs {
    double timeCycleDegrees = 0, extendDawnDuskZ = 1.0;  // from udsManual(sun)
    double moonPitchDegrees = 35.0, moonYawDegrees = 15.0, moonVerticalOffset = 0.04;
    double moonOrbitOffset = 0, moonTextureRotationDegrees = 0, actorYawDegrees = 0;
};
struct UdsMoonOutput {
    Vec3 ueCachedMoonVector, ueCachedMoonZVector, ueMoonAlignment, lightDirection, visualDirection;
    double cycleDegrees = 0;
};
inline UdsMoonOutput udsMoon(const UdsMoonInputs& in) {
    using namespace detail;
    UdsMoonOutput out;
    auto rotZ = [](Vec3 v, double degrees) {
        const double r = rad(degrees), c = std::cos(r), s = std::sin(r);
        return Vec3{v.x * c - v.y * s, v.x * s + v.y * c, v.z};
    };
    auto rotAxis = [](Vec3 v, double angle, Vec3 a) {
        const double c = std::cos(angle), s = std::sin(angle), d = v.x * a.x + v.y * a.y + v.z * a.z;
        return Vec3{v.x * c + (a.y * v.z - a.z * v.y) * s + a.x * d * (1 - c),
                    v.y * c + (a.z * v.x - a.x * v.z) * s + a.y * d * (1 - c),
                    v.z * c + (a.x * v.y - a.y * v.x) * s + a.z * d * (1 - c)};
    };
    const double pitch = rad(finite(in.moonPitchDegrees, 35.0));
    const Vec3 axis{std::cos(pitch), 0.0, std::sin(pitch)};
    const Vec3 base{-std::sin(pitch), 0.0, std::cos(pitch)};
    const double q = finite(in.timeCycleDegrees, 0.0) / 360.0 + finite(in.moonOrbitOffset, 0.0);
    const double cycle = pmod((q - std::floor(q)) * 360.0 + 180.0, 360.0);
    const double yaw = finite(in.moonYawDegrees, 15.0) + finite(in.actorYawDegrees, 0.0);
    Vec3 cand = rotZ(rotAxis(base, rad(cycle), axis), yaw);
    cand.z = (cand.z - finite(in.moonVerticalOffset, 0.04)) * finite(in.extendDawnDuskZ, 1.0);
    out.ueCachedMoonVector = normalize(cand);
    out.ueCachedMoonZVector = normalize(rotZ(axis, yaw));
    const Vec3 ref = rotZ(axis, finite(in.moonYawDegrees, 15.0));
    const auto& m = out.ueCachedMoonVector;
    const Vec3 al = normalize({m.y * ref.z - m.z * ref.y, m.z * ref.x - m.x * ref.z, m.x * ref.y - m.y * ref.x});
    out.ueMoonAlignment = normalize(rotAxis(al, rad(finite(in.moonTextureRotationDegrees, 0.0)), m));
    out.lightDirection = {m.y, m.z, -m.x};
    out.visualDirection = {-m.y, -m.z, m.x};
    out.cycleDegrees = cycle;
    return out;
}

}  // namespace solum::orrery
#pragma STDC FP_CONTRACT DEFAULT
