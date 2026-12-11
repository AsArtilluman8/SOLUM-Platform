package com.solum.engine.render;

public class RenderActualState {
    public static final String REQUESTED = "requested";
    public static final String APPLIED = "applied";
    public static final String NOT_VERIFIED = "not_verified";
    public static final String NOT_EXPOSED = "not_exposed";
    public static final String REQUIRES_RECREATE = "requires_recreate";
    public static final String FAILED = "failed";

    private boolean actualDynamicResolution = true;
    private String requestedDynamicResolutionPolicy = "FILAMENT_MAJOR_AXIS_FIRST";
    private String actualDynamicResolutionPolicy = "FILAMENT_MAJOR_AXIS_FIRST";
    private boolean actualDynamicResolutionHomogeneous;
    private int actualMsaa = 2;
    private boolean actualTaa = false;
    private String actualAo = "OFF";
    private String actualAoPipelineTier = "FILAMENT_QUALITY";
    private float requestedAoResolution = 1.0f;
    private float actualAoResolution = 1.0f;
    private String requestedAoQuality = "not_applied";
    private String actualAoQuality = "not_applied";
    private String requestedAoLowPass = "not_applied";
    private String actualAoLowPass = "not_applied";
    private String requestedAoUpsampling = "not_applied";
    private String actualAoUpsampling = "not_applied";
    private String aoResolutionApplyStatus = NOT_VERIFIED;
    private String aoPipelineApplyStatus = NOT_VERIFIED;
    private String actualBloom = "OFF";
    private String actualShadows = "OFF";
    private String dynamicResolutionApplyStatus = NOT_VERIFIED;
    private String msaaApplyStatus = NOT_VERIFIED;
    private String taaApplyStatus = NOT_VERIFIED;
    private String aoApplyStatus = NOT_VERIFIED;
    private String bloomApplyStatus = NOT_VERIFIED;
    private String shadowsApplyStatus = NOT_VERIFIED;
    private String fxaaApplyStatus = NOT_VERIFIED;
    private String ditheringApplyStatus = NOT_VERIFIED;
    private String ssrApplyStatus = NOT_VERIFIED;
    private String refractionApplyStatus = NOT_VERIFIED;
    private String renderScaleApplyStatus = NOT_VERIFIED;
    private String colorApplyStatus = "activity_local";
    private String fogApplyStatus = "activity_local";
    private String lightingApplyStatus = "activity_local";
    private String iblApplyStatus = "activity_local";
    private String skyboxApplyStatus = "activity_local";
    private String sunGlareApplyStatus = "activity_local";
    private String modelTransformApplyStatus = "activity_local";
    private String cameraApplyStatus = "activity_local";
    private String fogVisibilityConfidence = "not_verified";
    private String fogWarning = "not_verified";
    private float actualBloomStrength = 0.0f;
    private float actualBloomHighlight = 1000.0f;
    private float dynamicMinScale = 0.72f;
    private float dynamicMaxScale = 0.95f;

    public boolean isActualDynamicResolution() { return actualDynamicResolution; }
    public void setActualDynamicResolution(boolean value) { actualDynamicResolution = value; }
    public String getRequestedDynamicResolutionPolicy() { return requestedDynamicResolutionPolicy; }
    public void setRequestedDynamicResolutionPolicy(String value) {
        requestedDynamicResolutionPolicy = value;
    }
    public String getActualDynamicResolutionPolicy() { return actualDynamicResolutionPolicy; }
    public void setActualDynamicResolutionPolicy(String value) {
        actualDynamicResolutionPolicy = value;
    }
    public boolean isActualDynamicResolutionHomogeneous() {
        return actualDynamicResolutionHomogeneous;
    }
    public void setActualDynamicResolutionHomogeneous(boolean value) {
        actualDynamicResolutionHomogeneous = value;
    }
    public int getActualMsaa() { return actualMsaa; }
    public void setActualMsaa(int value) { actualMsaa = value; }
    public boolean isActualTaa() { return actualTaa; }
    public void setActualTaa(boolean value) { actualTaa = value; }
    public String getActualAo() { return actualAo; }
    public void setActualAo(String value) { actualAo = value; }
    public String getActualAoPipelineTier() { return actualAoPipelineTier; }
    public void setActualAoPipelineTier(String value) { actualAoPipelineTier = value; }
    public float getRequestedAoResolution() { return requestedAoResolution; }
    public void setRequestedAoResolution(float value) { requestedAoResolution = value; }
    public float getActualAoResolution() { return actualAoResolution; }
    public void setActualAoResolution(float value) { actualAoResolution = value; }
    public String getRequestedAoQuality() { return requestedAoQuality; }
    public void setRequestedAoQuality(String value) { requestedAoQuality = value; }
    public String getActualAoQuality() { return actualAoQuality; }
    public void setActualAoQuality(String value) { actualAoQuality = value; }
    public String getRequestedAoLowPass() { return requestedAoLowPass; }
    public void setRequestedAoLowPass(String value) { requestedAoLowPass = value; }
    public String getActualAoLowPass() { return actualAoLowPass; }
    public void setActualAoLowPass(String value) { actualAoLowPass = value; }
    public String getRequestedAoUpsampling() { return requestedAoUpsampling; }
    public void setRequestedAoUpsampling(String value) { requestedAoUpsampling = value; }
    public String getActualAoUpsampling() { return actualAoUpsampling; }
    public void setActualAoUpsampling(String value) { actualAoUpsampling = value; }
    public String getAoResolutionApplyStatus() { return aoResolutionApplyStatus; }
    public void setAoResolutionApplyStatus(String value) { aoResolutionApplyStatus = value; }
    public String getAoPipelineApplyStatus() { return aoPipelineApplyStatus; }
    public void setAoPipelineApplyStatus(String value) { aoPipelineApplyStatus = value; }
    public String getActualBloom() { return actualBloom; }
    public void setActualBloom(String value) { actualBloom = value; }
    public String getActualShadows() { return actualShadows; }
    public void setActualShadows(String value) { actualShadows = value; }
    public String getDynamicResolutionApplyStatus() { return dynamicResolutionApplyStatus; }
    public void setDynamicResolutionApplyStatus(String value) { dynamicResolutionApplyStatus = value; }
    public String getMsaaApplyStatus() { return msaaApplyStatus; }
    public void setMsaaApplyStatus(String value) { msaaApplyStatus = value; }
    public String getTaaApplyStatus() { return taaApplyStatus; }
    public void setTaaApplyStatus(String value) { taaApplyStatus = value; }
    public String getAoApplyStatus() { return aoApplyStatus; }
    public void setAoApplyStatus(String value) { aoApplyStatus = value; }
    public String getBloomApplyStatus() { return bloomApplyStatus; }
    public void setBloomApplyStatus(String value) { bloomApplyStatus = value; }
    public String getShadowsApplyStatus() { return shadowsApplyStatus; }
    public void setShadowsApplyStatus(String value) { shadowsApplyStatus = value; }
    public String getFxaaApplyStatus() { return fxaaApplyStatus; }
    public void setFxaaApplyStatus(String value) { fxaaApplyStatus = value; }
    public String getDitheringApplyStatus() { return ditheringApplyStatus; }
    public void setDitheringApplyStatus(String value) { ditheringApplyStatus = value; }
    public String getSsrApplyStatus() { return ssrApplyStatus; }
    public void setSsrApplyStatus(String value) { ssrApplyStatus = value; }
    public String getRefractionApplyStatus() { return refractionApplyStatus; }
    public void setRefractionApplyStatus(String value) { refractionApplyStatus = value; }
    public String getRenderScaleApplyStatus() { return renderScaleApplyStatus; }
    public void setRenderScaleApplyStatus(String value) { renderScaleApplyStatus = value; }
    public String getColorApplyStatus() { return colorApplyStatus; }
    public void setColorApplyStatus(String value) { colorApplyStatus = value; }
    public String getFogApplyStatus() { return fogApplyStatus; }
    public void setFogApplyStatus(String value) { fogApplyStatus = value; }
    public String getLightingApplyStatus() { return lightingApplyStatus; }
    public void setLightingApplyStatus(String value) { lightingApplyStatus = value; }
    public String getIblApplyStatus() { return iblApplyStatus; }
    public void setIblApplyStatus(String value) { iblApplyStatus = value; }
    public String getSkyboxApplyStatus() { return skyboxApplyStatus; }
    public void setSkyboxApplyStatus(String value) { skyboxApplyStatus = value; }
    public String getSunGlareApplyStatus() { return sunGlareApplyStatus; }
    public void setSunGlareApplyStatus(String value) { sunGlareApplyStatus = value; }
    public String getModelTransformApplyStatus() { return modelTransformApplyStatus; }
    public void setModelTransformApplyStatus(String value) { modelTransformApplyStatus = value; }
    public String getCameraApplyStatus() { return cameraApplyStatus; }
    public void setCameraApplyStatus(String value) { cameraApplyStatus = value; }
    public String getFogVisibilityConfidence() { return fogVisibilityConfidence; }
    public void setFogVisibilityConfidence(String value) { fogVisibilityConfidence = value; }
    public String getFogWarning() { return fogWarning; }
    public void setFogWarning(String value) { fogWarning = value; }
    public float getActualBloomStrength() { return actualBloomStrength; }
    public void setActualBloomStrength(float value) { actualBloomStrength = value; }
    public float getActualBloomHighlight() { return actualBloomHighlight; }
    public void setActualBloomHighlight(float value) { actualBloomHighlight = value; }
    public float getDynamicMinScale() { return dynamicMinScale; }
    public void setDynamicMinScale(float value) { dynamicMinScale = value; }
    public float getDynamicMaxScale() { return dynamicMaxScale; }
    public void setDynamicMaxScale(float value) { dynamicMaxScale = value; }
}
