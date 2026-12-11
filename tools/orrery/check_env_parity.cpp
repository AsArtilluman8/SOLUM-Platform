// C++ side of the environment-controller parity check (oracle: tools/orrery/parity/ParityEnv.java).
// Builds the same package, replays the same call script, dumps the complete controller state after every
// step in the oracle's format. usage: check_env_parity <dir with pkg.txt, script.txt>  -> cpp_dump.txt
#include "env_harness.h"
#include <cstdio>
#include <fstream>
#include <sstream>
#include <type_traits>
using namespace solum::orrery;
using namespace solum::orrery::env;
using namespace solum::orrery::harness;

static void applyCmd(SolumEnvironmentController& c, const std::vector<std::string>& p) {
    const std::string& m = p[0];
    if (m == "control") { if (!assignField(c.getCelestialControls(), p[1], p[2])) throw std::runtime_error("no control " + p[1]); return; }
    if (m == "update") { c.update(pf(p[1])); return; }
    if (m == "selectWeather") { c.selectWeather(p[1].substr(1), pf(p[2])); return; }
    if (m == "setWeatherValue") { c.setWeatherValue(p[1].substr(1), pf(p[2])); return; }
    if (m == "setCameraPosition") { c.setCameraPosition(pf(p[1]), pf(p[2]), pf(p[3])); return; }
    if (m == "transitionTime") { c.transitionTime(pf(p[1]), pf(p[2])); return; }
    auto& k = c.getCelestialControls();
    if (m == "ctlS") { const std::string a = p[2].substr(1);
#define CS(f) if (p[1] == #f) { k.f(a); return; }
        CS(applySunPreset) CS(applyCloudPreset) CS(applyScenarioPreset) CS(applyLensFlarePreset) }
    if (m == "ctl3") { const float r = pf(p[2]), g = pf(p[3]), b = pf(p[4]);
#define C3(f) if (p[1] == #f) { k.f(r, g, b); return; }
        C3(setLensFlareTint) C3(setLightShaftTint) C3(setSunTint) C3(setSunLightTint) C3(setMoonTint) C3(setMoonLightTint) C3(setStarTint)
        C3(setUdsStarColor) C3(setCloudTint) C3(setSkyArtTint) C3(setUdsAuroraColor1) C3(setUdsAuroraColor2) C3(setUdsAuroraColor3) }
    if (m == "ctl0") {
        // replay of the formation Java drew from ThreadLocalRandom inside the *Defaults methods
        auto replay = [&] { if (p.size() > 4) { k.udsCloudPositionXCm = pf(p[2]); k.udsCloudPositionYCm = pf(p[3]); k.udsCloudPositionZCm = pf(p[4]); } };
#define C0(f) if (p[1] == #f) { k.f(); replay(); return; }
        C0(applyExactQaStageDefaults) C0(applyPremiumProjectFirstRunDefaults) C0(reset) C0(resetSun) C0(resetMoon) C0(resetStars)
        C0(resetClouds) C0(resetPostProcess) C0(sanitize) }
    if (m == "ctlL") { k.applyDeterministicQaCloudFormation(std::stoll(p[2].substr(1))); return; }
    if (m == "applyCanonicalComparisonFixtureV1") { c.applyCanonicalComparisonFixtureV1(); return; }
    if (m == "triggerLightning") { c.triggerLightning(); return; }
    if (m == "resetManualOverrides") { c.resetManualOverrides(); return; }
    if (m == "takeManualCloudControl") { c.takeManualCloudControl(); return; }
#define FM(f) if (m == #f) { c.f(pf(p[1])); return; }
    FM(nextWeather) FM(setTime) FM(setTimeSpeed) FM(setSunScale) FM(setSunDiskScale) FM(setMoonScale) FM(setMoonDiskScale)
    FM(setStarBrightness) FM(setStarDensity) FM(setCloudSpeedScale) FM(setIblIntensityScale) FM(setManualPuddle)
    FM(setManualSnowCover) FM(setManualIce) FM(setMoonPhase) FM(setAudioVolume) FM(setDayLengthMinutes)
#define IM(f) if (m == #f) { c.f(int(std::stoi(p[1].substr(1)))); return; }
    IM(setSunTintMode) IM(setMoonTintMode) IM(setCloudTintMode)
#define BM(f) if (m == #f) { c.f(p[1] == "b1"); return; }
    BM(setCelestialOnlyMode) BM(setTimePaused) BM(setAudioMuted) BM(setSmartWeatherEnabled)
#define SM(f) if (m == #f) { c.f(p[1].substr(1)); return; }
    SM(setQuality) SM(setClimateProfile)
    throw std::runtime_error("unknown command " + m);
}

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    const std::string dir = argv[1];
    SolumEnvironmentPackage pkg = loadPackage(dir + "/pkg.txt");
    SolumEnvironmentController c(pkg);
    std::ofstream o(dir + "/cpp_dump.txt");
    o << "STEP -1 init\n"; dumpV(o, "", c);
    std::ifstream sc(dir + "/script.txt"); std::string l; int step = 0;
    while (std::getline(sc, l)) {
        std::string res = "ok";
        try { applyCmd(c, split(l)); }
        catch (const std::invalid_argument&) { res = "EXC IllegalArgumentException"; }
        catch (const std::out_of_range&) { res = "EXC ArrayIndexOutOfBoundsException"; }
        catch (const std::logic_error&) { res = "EXC IllegalStateException"; }
        o << "STEP " << step++ << " " << res << '\n';
        dumpV(o, "", c);
        aux(o, c.getState());
    }
    return 0;
}
