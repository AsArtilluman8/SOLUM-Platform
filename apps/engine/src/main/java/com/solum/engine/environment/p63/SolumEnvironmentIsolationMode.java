package com.solum.engine.environment.p63;

/**
 * Non-persistent R1 diagnostic overrides.
 *
 * <p>The saved UDS controls remain untouched. Each feature mode removes one runtime owner family
 * from the accepted combined environment so target-device captures can be compared without
 * rewriting presets. {@link #STAGE_BASELINE} is a multi-owner baseline and is never eligible for
 * single-owner attribution.</p>
 */
public enum SolumEnvironmentIsolationMode {
    ACCEPTED_COMBINED(
        "accepted_combined", "none", true,
        true, true, true, false, true, true, true, true, true, true, true),
    CLOUDS_OFF(
        "clouds_off", "CloudLightingCompositeRenderer", true,
        true, false, false, false, true, true, true, true, true, true, false),
    CLOUD_DENSITY_ONLY(
        "cloud_density_only", "CloudDensityRenderer", false,
        true, false, false, true, true, true, true, true, true, true, false),
    SUN_FAMILY_OFF(
        "sun_family_off", "SunVisualFamily", true,
        true, true, true, false, false, true, true, true, false, true, false),
    POST_FX_OFF(
        "post_fx_off", "EnvironmentPostFxRenderer", true,
        true, true, true, false, true, true, true, true, false, false, true),
    MOON_OFF(
        "moon_off", "MoonRenderer", true,
        true, true, true, false, true, false, true, true, true, true, true),
    STARS_OFF(
        "stars_off", "StarsRenderer", true,
        true, true, true, false, true, true, false, true, true, true, true),
    AURORA_OFF(
        "aurora_off", "AuroraRenderer", true,
        true, true, true, false, true, true, true, false, true, true, true),
    STAGE_BASELINE(
        "stage_baseline", "EnvironmentCompositeFamily", false,
        false, false, false, false, false, false, false, false, false, false, false),
    P0A_CLOUDS_ONLY(
        "p0a_clouds_only", "CloudVolumeV3", true,
        true, true, true, false, false, false, false, false, false, false, false),
    P0A_ATMOSPHERE_ONLY(
        "p0a_atmosphere_only", "AnalyticAtmosphere", true,
        true, false, false, false, false, false, false, false, false, false, false),
    P0A_FLARE_ONLY(
        "p0a_flare_only", "UdsSunLensFlareRenderer", true,
        true, false, true, false, false, false, false, false, true, false, false),
    P0A_SHAFT_ONLY(
        "p0a_shaft_only", "UdsLightShaftRenderer", true,
        true, false, true, false, false, false, false, false, false, false, true);

    public final String id;
    public final String changedOwner;
    public final boolean singleOwnerAttributionEligible;
    public final boolean sky;
    public final boolean clouds;
    public final boolean cloudPrepass;
    public final boolean cloudDensityProbe;
    public final boolean sun;
    public final boolean moon;
    public final boolean stars;
    public final boolean aurora;
    public final boolean flare;
    public final boolean postFx;
    public final boolean lightShafts;

    SolumEnvironmentIsolationMode(
            String id,
            String changedOwner,
            boolean singleOwnerAttributionEligible,
            boolean sky,
            boolean clouds,
            boolean cloudPrepass,
            boolean cloudDensityProbe,
            boolean sun,
            boolean moon,
            boolean stars,
            boolean aurora,
            boolean flare,
            boolean postFx,
            boolean lightShafts) {
        this.id = id;
        this.changedOwner = changedOwner;
        this.singleOwnerAttributionEligible = singleOwnerAttributionEligible;
        this.sky = sky;
        this.clouds = clouds;
        this.cloudPrepass = cloudPrepass;
        this.cloudDensityProbe = cloudDensityProbe;
        this.sun = sun;
        this.moon = moon;
        this.stars = stars;
        this.aurora = aurora;
        this.flare = flare;
        this.postFx = postFx;
        this.lightShafts = lightShafts;
    }

    public SolumEnvironmentIsolationMode next() {
        SolumEnvironmentIsolationMode[] values = values();
        return values[(ordinal() + 1) % values.length];
    }

    public String actualPassSet() {
        if (!sky) return "stage+prepared_ibl+directional_lights";
        return "stage+prepared_ibl+directional_lights+atmosphere"
            + (sun ? "+sun_visual" : "")
            + (moon ? "+moon_visual" : "")
            + (stars ? "+stars" : "")
            + (aurora ? "+aurora" : "")
            + (cloudDensityProbe ? "+cloud_density_trace" : "")
            + (cloudPrepass
                ? "+cloud_v3_density+cloud_v3_optical_light+cloud_v3_resolve" : "")
            + (clouds && cloudPrepass ? "+cloud_sky_composite" : "")
            + (flare ? "+sun_flare" : "")
            // Flare/Shaft isolation can keep the CloudFrame hidden while consuming the same
            // transmittance owner used by normal Cloud presentation.
            + (lightShafts && cloudPrepass ? "+light_shafts" : "")
            + (postFx ? "+environment_post_fx" : "");
    }

    public boolean isP0aCaptureMode() {
        return this == ACCEPTED_COMBINED
            || this == P0A_CLOUDS_ONLY
            || this == P0A_ATMOSPHERE_ONLY
            || this == P0A_FLARE_ONLY
            || this == P0A_SHAFT_ONLY;
    }

    public SolumEnvironmentIsolationMode nextP0aCaptureMode() {
        switch (this) {
            case ACCEPTED_COMBINED: return P0A_CLOUDS_ONLY;
            case P0A_CLOUDS_ONLY: return P0A_ATMOSPHERE_ONLY;
            case P0A_ATMOSPHERE_ONLY: return P0A_FLARE_ONLY;
            case P0A_FLARE_ONLY: return P0A_SHAFT_ONLY;
            default: return ACCEPTED_COMBINED;
        }
    }
}
