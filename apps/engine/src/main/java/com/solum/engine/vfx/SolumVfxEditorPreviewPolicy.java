package com.solum.engine.vfx;

/**
 * Stateless editor-only framing policy derived from compiled VFX capabilities.
 * It never owns, spawns or renders an effect; Activity remains the camera/fixture owner.
 */
public final class SolumVfxEditorPreviewPolicy {
    public enum FocusKind {
        TRAJECTORY,
        WORLD_ORIGIN,
        BUOYANT_VOLUME,
        DOWNWARD_BEAM,
        SURFACE_PREVIEW
    }

    public static final class Focus {
        public final FocusKind kind;
        public final float targetX;
        public final float targetY;
        public final float targetZ;
        public final float distance;

        Focus(FocusKind kind, float targetX, float targetY, float targetZ, float distance) {
            this.kind = kind;
            this.targetX = targetX;
            this.targetY = targetY;
            this.targetZ = targetZ;
            this.distance = distance;
        }
    }

    private SolumVfxEditorPreviewPolicy() { }

    /**
     * Editor preview has one explicit fixture anchor. All attachment-relative layer spaces resolve
     * to that same point without mutating the authored recipe; Play continues to use live owners.
     */
    public static SolumVfxSpaceBindings fixedFixtureBindings(
            String fixtureId, long revision, float x, float y, float z) {
        String safeFixture = fixtureId == null || fixtureId.isEmpty()
            ? "UNKNOWN" : fixtureId;
        return SolumVfxSpaceBindings.legacy(
            "editor_preview_fixture_" + safeFixture, revision, x, y, z);
    }

    /** Stable, allocation-free identity for an editable preview anchor transform. */
    public static long anchorSignature(
            String fixtureId, float x, float y, float z,
            float rotationX, float rotationY, float rotationZ,
            float scaleX, float scaleY, float scaleZ) {
        long hash = 1469598103934665603L;
        String safeFixture = fixtureId == null ? "" : fixtureId;
        for (int index = 0; index < safeFixture.length(); index++) {
            hash = (hash ^ safeFixture.charAt(index)) * 1099511628211L;
        }
        hash = mixFloat(hash, x);
        hash = mixFloat(hash, y);
        hash = mixFloat(hash, z);
        hash = mixFloat(hash, rotationX);
        hash = mixFloat(hash, rotationY);
        hash = mixFloat(hash, rotationZ);
        hash = mixFloat(hash, scaleX);
        hash = mixFloat(hash, scaleY);
        return mixFloat(hash, scaleZ);
    }

    private static long mixFloat(long hash, float value) {
        return (hash ^ Float.floatToIntBits(value)) * 1099511628211L;
    }

    public static Focus focus(
            SolumVfxRecipe recipe, float originX, float originY, float originZ,
            float directionX, float directionY, float directionZ) {
        float baseDistance = clamp(5.4f + safeSize(recipe) * 0.65f, 5.4f, 7.0f);
        float beamLength = downwardBeamLength(recipe);
        if (beamLength > 0.0f) {
            return new Focus(FocusKind.DOWNWARD_BEAM,
                originX, originY - beamLength * 0.5f, originZ,
                clamp(beamLength * 0.78f, 6.0f, 16.0f));
        }
        if (hasBuoyantVolume(recipe)) {
            return new Focus(FocusKind.BUOYANT_VOLUME,
                originX, originY + Math.max(0.75f, safeSize(recipe) * 0.75f), originZ,
                baseDistance);
        }
        if (needsSurfacePreviewInput(recipe)) {
            return new Focus(FocusKind.SURFACE_PREVIEW,
                originX, originY - 0.20f, originZ, baseDistance);
        }
        if (!hasTrajectoryOutput(recipe)) {
            return new Focus(FocusKind.WORLD_ORIGIN,
                originX, originY, originZ, baseDistance);
        }
        float length = length(directionX, directionY, directionZ);
        float x = length > 0.0001f ? directionX / length : 0.0f;
        float y = length > 0.0001f ? directionY / length : 0.0f;
        float z = length > 0.0001f ? directionZ / length : -1.0f;
        float travel = Math.min(safeSpeed(recipe) * safeDuration(recipe) * 0.26f, 2.8f);
        return new Focus(FocusKind.TRAJECTORY,
            originX + x * travel,
            originY + y * travel + 0.12f,
            originZ + z * travel,
            baseDistance);
    }

    /**
     * A collision-only system has no visible editor output without an impact input.
     * The editor may provide an explicitly tagged preview-fixture impact; gameplay continues
     * to require its authoritative event or canonical scene query.
     */
    public static boolean needsSurfacePreviewInput(SolumVfxRecipe recipe) {
        if (recipe == null || recipe.system == null) return false;
        boolean collisionOutput = false;
        boolean independentOutput = false;
        for (SolumVfxSystem.Layer layer : recipe.system.layers) {
            if (layer == null || !layer.enabled
                    || layer.renderer == SolumVfxSystem.RendererType.LIGHT) continue;
            if (layer.events.length == 0) {
                independentOutput = true;
                continue;
            }
            for (SolumVfxSystem.EventBinding binding : layer.events) {
                if (binding == null) continue;
                if (binding.trigger == SolumVfxSystem.EventTrigger.ON_COLLISION) {
                    collisionOutput = true;
                } else {
                    independentOutput = true;
                }
            }
        }
        return collisionOutput && !independentOutput;
    }

    public static float downwardBeamLength(SolumVfxRecipe recipe) {
        if (recipe == null || recipe.system == null) return 0.0f;
        float result = 0.0f;
        for (SolumVfxSystem.Layer layer : recipe.system.layers) {
            if (layer == null || !layer.enabled
                    || layer.space != SolumVfxSystem.Space.WORLD
                    || layer.renderer != SolumVfxSystem.RendererType.BEAM_LINE) continue;
            boolean downward = false;
            for (SolumVfxSystem.Module module : layer.modules) {
                if (module == null || !module.enabled
                        || module.type != SolumVfxSystem.ModuleType.BEAM_DIRECTION) continue;
                float x = sample(module.x, recipe, layer.id.hashCode());
                float y = sample(module.y, recipe, layer.id.hashCode() ^ 1);
                float z = sample(module.z, recipe, layer.id.hashCode() ^ 2);
                float magnitude = length(x, y, z);
                downward = magnitude > 0.0001f && y / magnitude <= -0.85f;
                if (downward) break;
            }
            if (!downward) continue;
            float value = sample(layer.spawnRadius, recipe, layer.id.hashCode());
            if (Float.isFinite(value)) result = Math.max(result, Math.max(0.0f, value));
        }
        return result;
    }

    public static boolean hasBuoyantVolume(SolumVfxRecipe recipe) {
        if (recipe == null || recipe.system == null) return false;
        for (SolumVfxSystem.Layer layer : recipe.system.layers) {
            if (layer == null || !layer.enabled
                    || layer.space != SolumVfxSystem.Space.WORLD
                    || layer.renderer != SolumVfxSystem.RendererType.FLIPBOOK) continue;
            for (SolumVfxSystem.Module module : layer.modules) {
                if (module == null || !module.enabled
                        || module.type != SolumVfxSystem.ModuleType.INITIAL_VELOCITY) continue;
                if (sample(module.y, recipe, layer.id.hashCode()) > 0.1f) return true;
            }
        }
        return false;
    }

    private static boolean hasTrajectoryOutput(SolumVfxRecipe recipe) {
        if (recipe == null || recipe.system == null) return false;
        for (SolumVfxSystem.Layer layer : recipe.system.layers) {
            if (layer == null || !layer.enabled) continue;
            for (SolumVfxSystem.Module module : layer.modules) {
                if (module != null && module.enabled
                        && module.type == SolumVfxSystem.ModuleType.ALIGN_TO_VELOCITY) return true;
            }
        }
        return false;
    }

    private static float sample(
            SolumVfxParameterSource source, SolumVfxRecipe recipe, int seed) {
        if (source == null) return 0.0f;
        return source.sample(0.0f, recipe.intensity, 0.0f, 0.0f, seed,
            (id, fallback) -> recipe.exposedParameter(id, fallback));
    }

    private static float safeSize(SolumVfxRecipe recipe) {
        return recipe == null || !Float.isFinite(recipe.size) ? 1.0f : recipe.size;
    }

    private static float safeSpeed(SolumVfxRecipe recipe) {
        return recipe == null || !Float.isFinite(recipe.speed) ? 0.0f : recipe.speed;
    }

    private static float safeDuration(SolumVfxRecipe recipe) {
        return recipe == null || !Float.isFinite(recipe.durationSeconds)
            ? 0.0f : recipe.durationSeconds;
    }

    private static float length(float x, float y, float z) {
        return (float)Math.sqrt(x * x + y * y + z * z);
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }
}
