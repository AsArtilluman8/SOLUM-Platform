package com.solum.engine.environment.p63;

import java.util.Locale;

/**
 * Exact UDS Sun lens-flare constants plus the bounded Filament coordinate/visibility adaptation.
 *
 * Source assets:
 * - /Game/UltraDynamicSky/Materials/Lens_Flare
 * - /Game/UltraDynamicSky/Materials/Material_Functions/Lens_Flare_Element
 * - /Game/UltraDynamicSky/Materials/Material_Instances/Lens_Flares/
 */
public final class SolumUdsSunLensFlare {
    public static final String CONTRACT_STATUS =
        "VERIFIED_UDS_LENS_FLARE_ELEMENTS_GPU_SCENE_DEPTH_AND_CLOUD_VISIBILITY";
    public static final String RUNTIME_BOUNDARY =
        "FILAMENT_ADAPTATION_UDS_ELEMENTS_DEPTH_TESTED_SCENE_ALPHA_MASK_CLOUD_T_CONTINUOUS_HORIZON";
    public static final String FLARE_LINE_STATUS =
        "NOT_IMPLEMENTED_ENGINE_VECTOR_TO_RADIAL_VALUE_FUNCTION_BODY_NOT_IN_VERIFIED_SOURCE_SET";

    /** UDS SceneDepth sample offsets in source post-process UV space (top-left Y convention). */
    public static final float[][] SOURCE_DEPTH_SAMPLE_OFFSETS = {
        {0.0f, -0.0044999998062849045f},
        {0.003375000087544322f, 0.0011249999515712261f},
        {-0.003375000087544322f, 0.0011249999515712261f}
    };
    public static final float SOURCE_DEPTH_THRESHOLD_CENTIMETERS = 3_000_000.0f;
    public static final float DEFAULT_STRENGTH = 0.30000001192092896f;
    public static final float DEFAULT_BRIGHTNESS_THRESHOLD = 0.95f;
    public static final float DEFAULT_SCALE_FLARE_ELEMENTS = 1.0f;
    public static final float DEFAULT_TINT_R = 1.0f;
    public static final float DEFAULT_TINT_G = 0.7104669809341431f;
    public static final float DEFAULT_TINT_B = 0.4404979944229126f;

    public static final String PRESET_ZOOM_CHROMATIC = "Zoom Chromatic";
    public static final String PRESET_ANAMORPHIC = "Anamorphic";
    public static final String PRESET_35MM_PRIME = "35mm Prime";

    public static final Preset ZOOM_CHROMATIC = new Preset(
        PRESET_ZOOM_CHROMATIC,
        7.0f, 3.0f, 3.3700358867645264f, -44.97446823120117f,
        0.9125639796257019f,
        new float[][] {
            {1.350000023841858f, 1.350000023841858f, 1.0f, 1.0f},
            {3.5f, 3.5f, 0.20000000298023224f, 0.20000000298023224f},
            {6.0f, 6.0f, 0.5600000023841858f, 0.5600000023841858f},
            {2.0f, 2.0f, 0.0f, 0.0f},
            {9.0f, 9.0f, 0.4300000071525574f, 0.4300000071525574f}
        },
        new float[][] {
            {0.75f, 0.6697829961776733f, 0.5742189884185791f},
            {0.265625f, 0.2171880006790161f, 0.17021700739860535f},
            {0.27083298563957214f, 0.27083298563957214f, 0.27083298563957214f},
            {0.15625f, 0.15625f, 0.15625f},
            {0.24479199945926666f, 0.24479199945926666f, 0.24479199945926666f}
        },
        new String[] {
            "Star_Flare", "Rough_Abberated_Bokeh", "Soft_Abberation",
            "Rainbow_Ring", "Rough_Abberated_Bokeh"
        },
        new boolean[] {false, false, true, false, false}
    );

    public static final Preset ANAMORPHIC = new Preset(
        PRESET_ANAMORPHIC,
        8.0f, 4.6459431648254395f, 3.3458940982818604f, 50.82897186279297f,
        0.9125639796257019f,
        new float[][] {
            {0.539555013179779f, 1.9608149528503418f, 1.0f, 1.0f},
            {0.6666659712791443f, 17.43874740600586f, 0.30000001192092896f, 0.30000001192092896f},
            {0.43939998745918274f, 13.282686233520508f, 0.3219049870967865f, 0.06476200371980667f},
            {1.3824870586395264f, 17.500642776489258f, 0.6095240116119385f, 0.6000000238418579f},
            {0.6777459979057312f, 2.774588108062744f, 0.20000000298023224f, 0.20000000298023224f}
        },
        new float[][] {
            {0.9114580154418945f, 0.9114580154418945f, 0.9114580154418945f},
            {0.1095689982175827f, 0.17631199955940247f, 0.28125f},
            {0.21344199776649475f, 0.2986690104007721f, 0.43229201436042786f},
            {0.3562540113925934f, 0.43005800247192383f, 0.53125f},
            {0.31435900926589966f, 0.375f, 0.3599089980125427f}
        },
        new String[] {
            "Anamorphic_Flare", "Anamorphic_Streak", "Anamorphic_Streak",
            "Anamorphic_Streak", "Anamorphic_Streak"
        },
        new boolean[] {false, false, false, false, false}
    );

    public static final Preset PRIME_35MM = new Preset(
        PRESET_35MM_PRIME,
        7.0f, 3.128247022628784f, 2.7500851154327393f, -22.184829711914062f,
        0.9125639796257019f,
        new float[][] {
            {1.600000023841858f, 1.600000023841858f, 1.0f, 1.0f},
            {4.0f, 4.0f, 0.25f, 0.25f},
            {9.0f, 9.0f, 0.550000011920929f, 0.550000011920929f},
            {1.649999976158142f, 1.649999976158142f, -0.10000000149011612f, -0.10000000149011612f},
            {13.0f, 13.0f, 0.46000000834465027f, 0.46000000834465027f}
        },
        new float[][] {
            {0.75f, 0.6697829961776733f, 0.5742189884185791f},
            {0.16666699945926666f, 0.16450299322605133f, 0.16278499364852905f},
            {0.08246500045061111f, 0.11686400324106216f, 0.20833300054073334f},
            {0.1347779929637909f, 0.17708300054073334f, 0.09952200204133987f},
            {0.30729201436042786f, 0.2831740081310272f, 0.2738730013370514f}
        },
        new String[] {
            "Prime_Flare", "Rainbow_Ring", "Circle_Bokeh", "Circle_Bokeh", "Circle_Bokeh"
        },
        new boolean[] {false, false, false, false, false}
    );

    private SolumUdsSunLensFlare() { }

    public static Preset preset(String name) {
        if (PRESET_ANAMORPHIC.equals(name)) return ANAMORPHIC;
        if (PRESET_35MM_PRIME.equals(name)) return PRIME_35MM;
        return ZOOM_CHROMATIC;
    }

    /**
     * Keeps the exact UDS aspect scaler and element values while fitting their landscape-authored
     * physical size to the smaller viewport dimension on a portrait device. Without this
     * coordinate-only adapter, a square UDS element is sized from viewport height and a
     * 2x Rainbow Ring necessarily exceeds the complete portrait width. The user control keeps
     * its existing intuitive convention: values above one enlarge the visible elements.
     */
    public static float viewportScaleElements(float aspect, float userScale) {
        if (!Float.isFinite(aspect) || aspect <= 0.0f
                || !Float.isFinite(userScale) || userScale <= 0.0f) {
            return 1.0f;
        }
        float minimumDimensionFit = Math.max(1.0f, 1.0f / aspect);
        return minimumDimensionFit / userScale;
    }

    /**
     * Projects the visual Sun direction to Filament bottom-left viewport UV.
     * outUvFacing = {u, v, saturate(dot(cameraForward, sunDirection))}.
     */
    public static boolean projectToFilamentUv(
            float[] sunDirection, float[] cameraForward, float[] cameraLeft, float[] cameraUp,
            float verticalFovDegrees, float aspect, float[] outUvFacing) {
        if (!vec3(sunDirection) || !vec3(cameraForward) || !vec3(cameraLeft)
                || !vec3(cameraUp) || outUvFacing == null || outUvFacing.length < 3
                || !Float.isFinite(verticalFovDegrees) || !Float.isFinite(aspect)
                || verticalFovDegrees <= 0.0f || verticalFovDegrees >= 179.0f || aspect <= 0.0f) {
            return false;
        }
        float rightX = -cameraLeft[0];
        float rightY = -cameraLeft[1];
        float rightZ = -cameraLeft[2];
        float x = dot(sunDirection, rightX, rightY, rightZ);
        float y = dot(sunDirection, cameraUp[0], cameraUp[1], cameraUp[2]);
        float z = dot(sunDirection, cameraForward[0], cameraForward[1], cameraForward[2]);
        outUvFacing[2] = clamp01(z);
        if (!(z > 0.0f)) return false;
        float tanHalfFov = (float)Math.tan(Math.toRadians(verticalFovDegrees * 0.5f));
        if (!(tanHalfFov > 0.0f) || !Float.isFinite(tanHalfFov)) return false;
        outUvFacing[0] = 0.5f + 0.5f * x / (z * tanHalfFov * aspect);
        outUvFacing[1] = 0.5f + 0.5f * y / (z * tanHalfFov);
        return Float.isFinite(outUvFacing[0]) && Float.isFinite(outUvFacing[1]);
    }

    /**
     * Projects the analytic Sun direction with Filament's actual camera view/projection matrices.
     * This is the runtime owner so a cached FOV or camera-basis convention cannot mirror FX away
     * from the disk rendered from the same direction.
     */
    public static boolean projectDirectionWithCameraMatrices(
            float[] worldDirection, float[] viewMatrix, double[] projectionMatrix,
            float[] outUvFacing) {
        if (outUvFacing != null && outUvFacing.length >= 3) {
            outUvFacing[0] = 0.0f;
            outUvFacing[1] = 0.0f;
            outUvFacing[2] = 0.0f;
        }
        if (!vec3(worldDirection) || viewMatrix == null || viewMatrix.length < 16
                || projectionMatrix == null || projectionMatrix.length < 16
                || outUvFacing == null || outUvFacing.length < 3) {
            return false;
        }
        for (int index = 0; index < 16; index++) {
            if (!Float.isFinite(viewMatrix[index])
                    || !Double.isFinite(projectionMatrix[index])) {
                return false;
            }
        }

        double viewX = viewMatrix[0] * worldDirection[0]
            + viewMatrix[4] * worldDirection[1]
            + viewMatrix[8] * worldDirection[2];
        double viewY = viewMatrix[1] * worldDirection[0]
            + viewMatrix[5] * worldDirection[1]
            + viewMatrix[9] * worldDirection[2];
        double viewZ = viewMatrix[2] * worldDirection[0]
            + viewMatrix[6] * worldDirection[1]
            + viewMatrix[10] * worldDirection[2];
        double viewW = viewMatrix[3] * worldDirection[0]
            + viewMatrix[7] * worldDirection[1]
            + viewMatrix[11] * worldDirection[2];
        double viewLength = Math.sqrt(
            viewX * viewX + viewY * viewY + viewZ * viewZ);
        if (!(viewLength > 0.0) || !Double.isFinite(viewLength)) return false;
        double forward = -viewZ / viewLength;
        outUvFacing[2] = clamp01((float)forward);
        if (!(forward > 0.0)) return false;

        double clipX = projectionMatrix[0] * viewX
            + projectionMatrix[4] * viewY
            + projectionMatrix[8] * viewZ
            + projectionMatrix[12] * viewW;
        double clipY = projectionMatrix[1] * viewX
            + projectionMatrix[5] * viewY
            + projectionMatrix[9] * viewZ
            + projectionMatrix[13] * viewW;
        double clipW = projectionMatrix[3] * viewX
            + projectionMatrix[7] * viewY
            + projectionMatrix[11] * viewZ
            + projectionMatrix[15] * viewW;
        if (!(clipW > 0.0) || !Double.isFinite(clipX)
                || !Double.isFinite(clipY) || !Double.isFinite(clipW)) {
            return false;
        }
        outUvFacing[0] = (float)(clipX / clipW * 0.5 + 0.5);
        outUvFacing[1] = (float)(clipY / clipW * 0.5 + 0.5);
        return Float.isFinite(outUvFacing[0]) && Float.isFinite(outUvFacing[1]);
    }

    /**
     * Converts the exact UDS top-left post-process offsets to Filament bottom-left UV.
     */
    public static void depthSampleUv(float sunU, float sunV, int index, float[] outUv) {
        if (outUv == null || outUv.length < 2 || index < 0
                || index >= SOURCE_DEPTH_SAMPLE_OFFSETS.length) {
            throw new IllegalArgumentException("uds_lens_flare_depth_sample_bounds");
        }
        outUv[0] = sunU + SOURCE_DEPTH_SAMPLE_OFFSETS[index][0];
        outUv[1] = sunV - SOURCE_DEPTH_SAMPLE_OFFSETS[index][1];
    }

    /**
     * Opaque picking returns a renderable for an actual scene blocker. A missing result, a result
     * without a renderable, or the far analytic-sky renderable is clear-sky evidence. This avoids
     * making mobile reverse-Z quantization a binary production gate.
     */
    public static boolean sampleSeesSun(
            boolean hasResult, float reverseZDepth, int renderable, int analyticSkyEntity) {
        if (!hasResult || renderable == 0) return true;
        if (!Float.isFinite(reverseZDepth)) return false;
        return analyticSkyEntity != 0 && renderable == analyticSkyEntity;
    }

    public static boolean sampleSeesSun(
            float reverseZDepth, int renderable, int analyticSkyEntity) {
        return sampleSeesSun(true, reverseZDepth, renderable, analyticSkyEntity);
    }

    public static String sampleClassification(
            boolean hasResult, float reverseZDepth, int renderable, int analyticSkyEntity) {
        if (!hasResult) return "CLEAR_NO_PICK_RESULT";
        if (renderable == 0) return "CLEAR_NO_RENDERABLE";
        if (!Float.isFinite(reverseZDepth)) return "INVALID_DEPTH_FAIL_CLOSED";
        if (analyticSkyEntity != 0 && renderable == analyticSkyEntity) {
            return "CLEAR_ANALYTIC_SKY_ENTITY";
        }
        return "BLOCKED_OPAQUE_FOREIGN_RENDERABLE";
    }

    public static float visibilityFromVisibleSampleCount(int count) {
        return Math.max(0, Math.min(3, count)) / 3.0f;
    }

    public static float edgeGate(float sunU, float sunV) {
        float x = clamp01((1.0f - Math.abs(sunU - 0.5f) * 1.9500000476837158f) * 12.0f);
        float y = clamp01((1.0f - Math.abs(sunV - 0.5f) * 1.9500000476837158f) * 12.0f);
        return x * y;
    }

    /**
     * Fraction of the physical circular Sun disc above the geometric horizon.
     *
     * <p>The previous center-only boolean switched all FX off while an edge of the exact
     * 0.47-degree disc was still visible. This circle-segment area is continuous from zero to one
     * and does not change the physical disc radius.</p>
     */
    public static float discHorizonVisibility(
            float sunDirectionY, float sunRadiusRadians) {
        if (!Float.isFinite(sunDirectionY) || !Float.isFinite(sunRadiusRadians)
                || sunRadiusRadians <= 0.0f) {
            return 0.0f;
        }
        float elevation = (float)Math.asin(clamp(sunDirectionY, -1.0f, 1.0f));
        float normalizedCenter = elevation / sunRadiusRadians;
        if (normalizedCenter <= -1.0f) return 0.0f;
        if (normalizedCenter >= 1.0f) return 1.0f;
        float root = (float)Math.sqrt(Math.max(
            0.0f, 1.0f - normalizedCenter * normalizedCenter));
        return clamp01(((float)Math.acos(-normalizedCenter)
            + normalizedCenter * root) / (float)Math.PI);
    }

    /**
     * Applies the exact UDS threshold topology to the exact SOLUM Sun contribution at the same
     * three offsets. It deliberately omits background/cloud framebuffer color, so it is a
     * conservative clear-sky lower bound rather than a claim of PostProcessInput0 access.
     */
    public static float clearSkyBrightnessFactor(
            float sunU, float sunV, float verticalFovDegrees, float aspect,
            float sunRadiusRadians, float sunSoftness, float sunDiscVisibility,
            float[] exactCurrentSunDiskColor, float brightnessThreshold) {
        if (!Float.isFinite(sunU) || !Float.isFinite(sunV)
                || !Float.isFinite(verticalFovDegrees) || !Float.isFinite(aspect)
                || !Float.isFinite(sunRadiusRadians) || !Float.isFinite(sunSoftness)
                || !Float.isFinite(sunDiscVisibility) || !vec3(exactCurrentSunDiskColor)
                || aspect <= 0.0f || sunRadiusRadians <= 0.0f) {
            return 0.0f;
        }
        float tanHalfFov = (float)Math.tan(Math.toRadians(verticalFovDegrees * 0.5f));
        float[] centerRay = rayForUv(sunU, sunV, tanHalfFov, aspect);
        float[] sampleUv = new float[2];
        float rgbSum = exactCurrentSunDiskColor[0]
            + exactCurrentSunDiskColor[1] + exactCurrentSunDiskColor[2];
        float brightnessSum = 0.0f;
        for (int index = 0; index < 3; index++) {
            depthSampleUv(sunU, sunV, index, sampleUv);
            float[] sampleRay = rayForUv(sampleUv[0], sampleUv[1], tanHalfFov, aspect);
            float cosine = clamp(dot(centerRay, sampleRay[0], sampleRay[1], sampleRay[2]),
                -1.0f, 1.0f);
            float angle = (float)Math.acos(cosine);
            float relative = clamp01(angle / sunRadiusRadians);
            float disk = (float)Math.pow(Math.max(0.0f, 1.0f - relative),
                clamp(sunSoftness, 0.5f, 8.0f));
            disk *= clamp01(cosine * 100.0f);
            brightnessSum += rgbSum * disk * clamp01(sunDiscVisibility);
        }
        float average = brightnessSum / 9.0f;
        float threshold = clamp01(brightnessThreshold);
        float normalized;
        if (threshold >= 1.0f) {
            normalized = average > 1.0f ? 1.0f : 0.0f;
        } else {
            normalized = clamp01((average - threshold) / (1.0f - threshold));
        }
        return normalized * normalized * normalized;
    }

    public static String status(float visibility, float brightness, String preset) {
        return String.format(Locale.US,
            "%s preset=%s depthVisibility=%.3f clearSkyBrightness=%.3f line=%s",
            RUNTIME_BOUNDARY, preset(preset).name, visibility, brightness, FLARE_LINE_STATUS);
    }

    private static float[] rayForUv(float u, float v, float tanHalfFov, float aspect) {
        float x = (u * 2.0f - 1.0f) * tanHalfFov * aspect;
        float y = (v * 2.0f - 1.0f) * tanHalfFov;
        float inverseLength = 1.0f / (float)Math.sqrt(x * x + y * y + 1.0f);
        return new float[] {x * inverseLength, y * inverseLength, inverseLength};
    }

    private static boolean vec3(float[] value) {
        return value != null && value.length >= 3
            && Float.isFinite(value[0]) && Float.isFinite(value[1]) && Float.isFinite(value[2]);
    }

    private static float dot(float[] a, float x, float y, float z) {
        return a[0] * x + a[1] * y + a[2] * z;
    }

    private static float clamp(float value, float low, float high) {
        return Math.max(low, Math.min(high, value));
    }

    private static float clamp01(float value) {
        return clamp(value, 0.0f, 1.0f);
    }

    public static final class Preset {
        public final String name;
        public final float flareLineIntensity;
        public final float flareLineLength;
        public final float flareLineWidth;
        public final float flareLineCurve;
        public final float lensDistortion;
        public final float[][] scalePosition;
        public final float[][] color;
        public final String[] texture;
        public final boolean[] useDistortion;

        private Preset(String name, float lineIntensity, float lineLength, float lineWidth,
                       float lineCurve, float lensDistortion, float[][] scalePosition,
                       float[][] color, String[] texture, boolean[] useDistortion) {
            this.name = name;
            this.flareLineIntensity = lineIntensity;
            this.flareLineLength = lineLength;
            this.flareLineWidth = lineWidth;
            this.flareLineCurve = lineCurve;
            this.lensDistortion = lensDistortion;
            this.scalePosition = scalePosition;
            this.color = color;
            this.texture = texture;
            this.useDistortion = useDistortion;
        }
    }
}
