// Hand port of the Java enum SolumEnvironmentIsolationMode (enum with fields): values generated from the Java source by a one-off script.
struct SolumEnvironmentIsolationMode {
    int ordinalValue = 0;
    std::string id, changedOwner;
    bool singleOwnerAttributionEligible = false;
    bool sky = false, clouds = false, cloudPrepass = false, cloudDensityProbe = false, sun = false, moon = false, stars = false, aurora = false, flare = false, postFx = false, lightShafts = false;
    static const SolumEnvironmentIsolationMode ACCEPTED_COMBINED;
    static const SolumEnvironmentIsolationMode CLOUDS_OFF;
    static const SolumEnvironmentIsolationMode CLOUD_DENSITY_ONLY;
    static const SolumEnvironmentIsolationMode SUN_FAMILY_OFF;
    static const SolumEnvironmentIsolationMode POST_FX_OFF;
    static const SolumEnvironmentIsolationMode MOON_OFF;
    static const SolumEnvironmentIsolationMode STARS_OFF;
    static const SolumEnvironmentIsolationMode AURORA_OFF;
    static const SolumEnvironmentIsolationMode STAGE_BASELINE;
    static const SolumEnvironmentIsolationMode P0A_CLOUDS_ONLY;
    static const SolumEnvironmentIsolationMode P0A_ATMOSPHERE_ONLY;
    static const SolumEnvironmentIsolationMode P0A_FLARE_ONLY;
    static const SolumEnvironmentIsolationMode P0A_SHAFT_ONLY;
    static const std::vector<SolumEnvironmentIsolationMode>& values();
    int ordinal() const { return ordinalValue; }
    bool operator==(const SolumEnvironmentIsolationMode& o) const { return ordinalValue == o.ordinalValue; }
    bool operator!=(const SolumEnvironmentIsolationMode& o) const { return ordinalValue != o.ordinalValue; }
    SolumEnvironmentIsolationMode next() const { const auto& v = values(); return v[size_t((ordinal() + 1) % int(v.size()))]; }
    std::string actualPassSet() const {
        if (!sky) return "stage+prepared_ibl+directional_lights";
        return std::string("stage+prepared_ibl+directional_lights+atmosphere")
            + (sun ? "+sun_visual" : "") + (moon ? "+moon_visual" : "") + (stars ? "+stars" : "") + (aurora ? "+aurora" : "")
            + (cloudDensityProbe ? "+cloud_density_trace" : "")
            + (cloudPrepass ? "+cloud_v3_density+cloud_v3_optical_light+cloud_v3_resolve" : "")
            + (clouds && cloudPrepass ? "+cloud_sky_composite" : "") + (flare ? "+sun_flare" : "")
            + (lightShafts && cloudPrepass ? "+light_shafts" : "") + (postFx ? "+environment_post_fx" : "");
    }
    bool isP0aCaptureMode() const {
        return *this == ACCEPTED_COMBINED || *this == P0A_CLOUDS_ONLY || *this == P0A_ATMOSPHERE_ONLY || *this == P0A_FLARE_ONLY || *this == P0A_SHAFT_ONLY;
    }
    SolumEnvironmentIsolationMode nextP0aCaptureMode() const {
        if (*this == ACCEPTED_COMBINED) return P0A_CLOUDS_ONLY;
        if (*this == P0A_CLOUDS_ONLY) return P0A_ATMOSPHERE_ONLY;
        if (*this == P0A_ATMOSPHERE_ONLY) return P0A_FLARE_ONLY;
        if (*this == P0A_FLARE_ONLY) return P0A_SHAFT_ONLY;
        return ACCEPTED_COMBINED;
    }
};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::ACCEPTED_COMBINED{0, "accepted_combined", "none", true, true, true, true, false, true, true, true, true, true, true, true};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::CLOUDS_OFF{1, "clouds_off", "CloudLightingCompositeRenderer", true, true, false, false, false, true, true, true, true, true, true, false};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::CLOUD_DENSITY_ONLY{2, "cloud_density_only", "CloudDensityRenderer", false, true, false, false, true, true, true, true, true, true, true, false};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::SUN_FAMILY_OFF{3, "sun_family_off", "SunVisualFamily", true, true, true, true, false, false, true, true, true, false, true, false};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::POST_FX_OFF{4, "post_fx_off", "EnvironmentPostFxRenderer", true, true, true, true, false, true, true, true, true, false, false, true};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::MOON_OFF{5, "moon_off", "MoonRenderer", true, true, true, true, false, true, false, true, true, true, true, true};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::STARS_OFF{6, "stars_off", "StarsRenderer", true, true, true, true, false, true, true, false, true, true, true, true};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::AURORA_OFF{7, "aurora_off", "AuroraRenderer", true, true, true, true, false, true, true, true, false, true, true, true};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::STAGE_BASELINE{8, "stage_baseline", "EnvironmentCompositeFamily", false, false, false, false, false, false, false, false, false, false, false, false};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::P0A_CLOUDS_ONLY{9, "p0a_clouds_only", "CloudVolumeV3", true, true, true, true, false, false, false, false, false, false, false, false};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::P0A_ATMOSPHERE_ONLY{10, "p0a_atmosphere_only", "AnalyticAtmosphere", true, true, false, false, false, false, false, false, false, false, false, false};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::P0A_FLARE_ONLY{11, "p0a_flare_only", "UdsSunLensFlareRenderer", true, true, false, true, false, false, false, false, false, true, false, false};
inline const SolumEnvironmentIsolationMode SolumEnvironmentIsolationMode::P0A_SHAFT_ONLY{12, "p0a_shaft_only", "UdsLightShaftRenderer", true, true, false, true, false, false, false, false, false, false, false, true};
inline const std::vector<SolumEnvironmentIsolationMode>& SolumEnvironmentIsolationMode::values() { static const std::vector<SolumEnvironmentIsolationMode> v{ACCEPTED_COMBINED, CLOUDS_OFF, CLOUD_DENSITY_ONLY, SUN_FAMILY_OFF, POST_FX_OFF, MOON_OFF, STARS_OFF, AURORA_OFF, STAGE_BASELINE, P0A_CLOUDS_ONLY, P0A_ATMOSPHERE_ONLY, P0A_FLARE_ONLY, P0A_SHAFT_ONLY}; return v; }
