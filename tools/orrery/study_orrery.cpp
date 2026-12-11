// Orrery light study: runs the parity-verified C++ P63 controller (same setup as parity/StudyEnvironment.java:
// celestial-only mode, weather drives the UDS sky) through day / twilight sweeps and weather presets, and prints
// per frame what P63 lights with and what the Orrery light layer (SolumOrreryFrame.h) lights with.
// usage: study_orrery <pkg.txt>  > frames.jsonl     (pkg.txt: written by ParityEnv with 0 steps)
#include "../../apps/engine/src/main/cpp/orrery/SolumOrreryFrame.h"
#include "env_harness.h"
#include <cstdio>

using namespace solum::orrery;
using namespace solum::orrery::env;

static SolumEnvironmentController make(const SolumEnvironmentPackage& pkg) {
    SolumEnvironmentController c(pkg);
    c.getCelestialControls().weatherDrivesSky = true;
    c.setCelestialOnlyMode(true);
    return c;
}

static void frame(SolumEnvironmentController& c, const char* scenario, double x) {
    const OrreryLight o = evaluateLight(c);
    const auto& l = c.getState().lighting;
    const auto& k = c.getCelestialControls();
    std::printf("{\"scenario\":\"%s\",\"x\":%.6f,\"weather\":\"%s\",\"sunSin\":%.9g,\"moonSin\":%.9g,"
                "\"p63Sun\":[%.9g,%.9g,%.9g],\"orrSun\":[%.9g,%.9g,%.9g],\"p63Moon\":[%.9g,%.9g,%.9g],\"orrMoon\":[%.9g,%.9g,%.9g],"
                "\"sunT\":[%.9g,%.9g,%.9g],\"p63Shaft\":[%.9g,%.9g,%.9g],\"orrShaft\":[%.9g,%.9g,%.9g],\"ambient\":%.9g,\"sunDisk\":%.9g}\n",
                scenario, x, c.getState().activePreset.c_str(), o.sun.sinElevation, o.moon.sinElevation,
                l.sunLux * l.sunColor[0], l.sunLux * l.sunColor[1], l.sunLux * l.sunColor[2],
                o.sun.lux * o.sun.color[0], o.sun.lux * o.sun.color[1], o.sun.lux * o.sun.color[2],
                l.moonLux * l.moonColor[0], l.moonLux * l.moonColor[1], l.moonLux * l.moonColor[2],
                o.moon.lux * o.moon.color[0], o.moon.lux * o.moon.color[1], o.moon.lux * o.moon.color[2],
                o.sun.transmittance[0], o.sun.transmittance[1], o.sun.transmittance[2],
                k.lightShaftStrength * k.lightShaftTint[0], k.lightShaftStrength * k.lightShaftTint[1], k.lightShaftStrength * k.lightShaftTint[2],
                o.shaftIntensity * o.shaftColor[0], o.shaftIntensity * o.shaftColor[1], o.shaftIntensity * o.shaftColor[2],
                l.ambientIntensity, l.sunDiskBrightness);
}

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    const SolumEnvironmentPackage pkg = harness::loadPackage(argv[1]);
    std::vector<std::string> ids;
    for (const auto& w : pkg.getPresets()) ids.push_back(w.id);
    SolumEnvironmentController c = make(pkg);
    c.setTimePaused(true);
    c.selectWeather(ids[0], 0.0f);
    for (int i = 0; i < 4; ++i) c.update(1.0f / 30);
    for (int t = 0; t <= 2400; t += 10) { c.setTime(float(t)); c.update(1.0f / 30); frame(c, "day", t); }
    for (double t = 500; t <= 640; t += 100.0 / 60) { c.setTime(float(t)); c.update(1.0f / 30); frame(c, "twilight_dawn", t); }
    for (double t = 1720; t <= 1900; t += 100.0 / 60) { c.setTime(float(t)); c.update(1.0f / 30); frame(c, "twilight_dusk", t); }
    for (const auto& id : ids) for (int t : {700, 1200, 1830, 2300}) {
        SolumEnvironmentController w = make(pkg);
        w.setTimePaused(true); w.setTime(float(t)); w.selectWeather(id, 0.0f);
        for (int i = 0; i < 90; ++i) w.update(1.0f / 30);
        frame(w, ("weather_" + id).c_str(), t);
    }
    return 0;
}
