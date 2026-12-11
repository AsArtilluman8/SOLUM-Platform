package com.solum.engine.environment.p63;

/** Requested/effective/actual contract for the fixture-bound UDS P0 mobile adapter. */
public final class SolumEffectiveEnvironmentState {
    public static final String CANONICAL_FIXTURE =
        "SOLUM_CANONICAL_COMPARISON_FIXTURE_V1";
    public static final String SOURCE_FIXTURE =
        "UDS94_DEMOMAP_PARTLY_CLOUDY_SAVED_STATE_V1";
    public static final String CUSTOM_FIXTURE = "CUSTOM_OR_PARTIAL";

    public String fixtureRequested = CANONICAL_FIXTURE;
    public String fixtureActual = "PENDING";
    public String sourceFixture = SOURCE_FIXTURE;
    public String requestOwner = "SOURCE_FIXTURE_BOOTSTRAP";
    public String weatherPreset = "Partly_Cloudy";
    public float time = 960.0f;
    public int year = 2021;
    public int month = 3;
    public int day = 26;
    public double latitude = 51.1788559;
    public double longitude = -1.82618499;

    public String atmosphereRequested = "SKY_ATMOSPHERE";
    public String atmosphereActual = "PENDING";
    public String fogRequested = "HEIGHT_FOG";
    public String fogActual = "PENDING";
    public String postRequested = "UDS94_AUTHORED_POST";
    public String postActual = "PENDING";
    public String exposureRequested = "ENABLED_SOURCE_UNKNOWN_PRESERVED_CURRENT";
    public String exposureActual = "PENDING";
    public String diffuseIndirectRequested =
        "CAPTURE_BASED_REALTIME_SOURCE_SEMANTIC_MOBILE_ADAPTER";
    public String diffuseIndirectActual = "PENDING";
    public String fallbackReason = "NONE";
    public String weatherCloudRequested = "MANUAL_EXACT_CLOUD_CONTROL";
    public String weatherCloudActual = "PENDING";
    public String weatherFogActual = "PENDING";
    public float effectiveUdwWindValue = SolumUdsCloudValues.DEFAULT_UDW_WIND_VALUE;

    public float postContrast = 1.10f;
    public float postGamma = 0.97f;
    public float postGain = 0.77f;
    public float postBloom = 3.0f;
    public float postBloomThreshold = 0.0f;
    public float postBloomScale = 8.0f;
    public float postVignette = 0.50f;
    public float postAmbientOcclusion = 0.30f;
    public String nativeExposureState = "SOURCE_UNKNOWN_PRESERVED_CURRENT";

    public float fogDensity = 0.00551f;
    public float fogHeightFalloff = 0.06f;
    public float fogStartDistanceMetres = 73.480337f;

    public long environmentRevision;
    public long postStateRevision;
    public long indirectLightRevision;
    public long indirectLightUpdateCount;
}
