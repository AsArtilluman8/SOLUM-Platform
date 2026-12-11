package com.solum.engine.vfx;

/** Lightweight coverage/overlap signal. It never substitutes for physical GPU evidence. */
public final class SolumVfxCoverageCostModel {
    public static final class Estimate {
        public final float projectedCoverage;
        public final float transparentLayerEquivalent;
        public final float materialCostUnits;
        public final int submittedElements;
        public final int lightLayers;
        public final String status;

        Estimate(
                float projectedCoverage, float transparentLayerEquivalent,
                float materialCostUnits, int submittedElements, int lightLayers,
                String status) {
            this.projectedCoverage = projectedCoverage;
            this.transparentLayerEquivalent = transparentLayerEquivalent;
            this.materialCostUnits = materialCostUnits;
            this.submittedElements = submittedElements;
            this.lightLayers = lightLayers;
            this.status = status;
        }
    }

    public Estimate estimate(
            SolumVfxSystem system, SolumVfxFrameContext frame,
            float originX, float originY, float originZ) {
        if (system == null || frame == null) {
            return new Estimate(0, 0, 0, 0, 0, "UNKNOWN_INPUT_CURRENT_SOURCE");
        }
        float dx = originX - frame.cameraX;
        float dy = originY - frame.cameraY;
        float dz = originZ - frame.cameraZ;
        float distanceSquared = Math.max(0.25f, dx * dx + dy * dy + dz * dz);
        float coverage = 0.0f;
        float layers = 0.0f;
        float material = 0.0f;
        int elements = 0;
        int lights = 0;
        for (SolumVfxSystem.Layer layer : system.layers) {
            if (!layer.enabled) continue;
            if (layer.renderer == SolumVfxSystem.RendererType.LIGHT) {
                lights++;
                continue;
            }
            float radius = Math.max(0.01f, Math.abs(layer.spawnRadius.a()));
            float size = Math.max(0.002f, Math.abs(layer.size.a()));
            float localCoverage = Math.min(1.0f,
                (radius + size) * (radius + size) / distanceSquared);
            coverage = Math.min(1.0f, coverage + localCoverage);
            float blendWeight = layer.material.blendMode == SolumVfxSystem.BlendMode.ADDITIVE
                ? 1.0f : 1.25f;
            layers += localCoverage * Math.max(1, layer.budget) * blendWeight;
            material += localCoverage * materialClass(layer) * Math.max(1, layer.budget);
            elements += layer.budget;
        }
        return new Estimate(coverage, layers, material, elements, lights,
            "ESTIMATE_ONLY_PHYSICAL_GPU_REQUIRED");
    }

    private static float materialClass(SolumVfxSystem.Layer layer) {
        float value = layer.renderer == SolumVfxSystem.RendererType.FLIPBOOK ? 1.25f : 1.0f;
        if (layer.material.fresnel) value += 0.15f;
        if (!"none".equals(layer.material.dissolveMaskId)) value += 0.20f;
        if (layer.material.meshPbrHook) value += 1.0f;
        if (layer.material.distortionHook) value += 0.75f;
        return value;
    }
}
