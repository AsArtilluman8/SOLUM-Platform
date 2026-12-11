package com.solum.engine.environment.p63;

/**
 * Single owner for choosing the normal SOLUM project scene versus imported and R1 diagnostic
 * scenes.
 *
 * <p>The project startup policy never calls a factory reset and never changes a restored
 * Environment control. It only activates the already-restored UDS owner for the bundled project
 * scene. First-run defaults and versioned migrations belong to
 * {@link SolumCelestialControlState}, before this policy is applied.</p>
 */
public final class SolumProjectScenePolicy {
    public enum Mode {
        PROJECT_DEMO,
        IMPORTED_MODEL,
        R1_DIAGNOSTIC
    }

    public static final String PROJECT_STAGE_ASSET =
        "private_premium/meadow/meadow_quinn_stage.glb";
    public static final String PROJECT_STAGE_SHA256 =
        "18ce21d22eaa230c4c951ed4b7148e2e99f7f640677824dc8f611f9ae4a81370";
    public static final String R1_STAGE_ASSET =
        "env/p63/p63_r1_lean_stage.glb";
    public static final String R1_STAGE_SHA256 =
        "77f188ee5e12607319ff50814c225b93403b3c6629ac27ca1ff899cdde0b12e2";

    private SolumProjectScenePolicy() {
    }

    public static Mode startupMode(String explicitIntentModelPath) {
        return explicitIntentModelPath == null || explicitIntentModelPath.isEmpty()
            ? Mode.PROJECT_DEMO
            : Mode.IMPORTED_MODEL;
    }

    public static boolean usesUds(Mode mode) {
        return mode == Mode.PROJECT_DEMO || mode == Mode.R1_DIAGNOSTIC;
    }

    public static String stageAsset(Mode mode) {
        if (mode == Mode.PROJECT_DEMO) return PROJECT_STAGE_ASSET;
        if (mode == Mode.R1_DIAGNOSTIC) return R1_STAGE_ASSET;
        throw new IllegalArgumentException("imported_model_has_no_bundled_stage");
    }

    public static String expectedStageSha256(Mode mode) {
        if (mode == Mode.PROJECT_DEMO) return PROJECT_STAGE_SHA256;
        if (mode == Mode.R1_DIAGNOSTIC) return R1_STAGE_SHA256;
        throw new IllegalArgumentException("imported_model_has_no_stage_hash");
    }

    public static String applyProjectEnvironment(SolumEnvironmentController controller) {
        if (controller == null) {
            throw new IllegalArgumentException("environment_controller_missing");
        }
        controller.setCelestialOnlyMode(true);
        controller.takeManualCloudControl();
        return "PROJECT_UDS_ACTIVE_RESTORED_CONTROLS_UNCHANGED";
    }
}
