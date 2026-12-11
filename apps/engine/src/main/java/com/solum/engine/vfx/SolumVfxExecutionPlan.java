package com.solum.engine.vfx;

/**
 * Immutable compiler output describing how each canonical layer physically executes.
 * The mode is derived from capabilities; it is not an unchecked authoring toggle.
 */
public final class SolumVfxExecutionPlan {
    public enum Mode { STATELESS_ANALYTIC, STATEFUL }

    public static final class LayerPlan {
        public final String layerId;
        public final int layerIndex;
        public final Mode mode;
        public final String reason;
        public final SolumVfxSystem.Stage[] orderedStages;
        /** -1 preserves legacy authored time; otherwise source-certified packed policy. */
        public final int particleClockPolicy;

        LayerPlan(
                String layerId, int layerIndex, Mode mode, String reason,
                SolumVfxSystem.Stage[] orderedStages, int particleClockPolicy) {
            this.layerId = layerId;
            this.layerIndex = layerIndex;
            this.mode = mode;
            this.reason = reason;
            this.orderedStages = orderedStages.clone();
            this.particleClockPolicy = particleClockPolicy;
        }
    }

    public final LayerPlan[] layers;
    public final int statelessLayers;
    public final int statefulLayers;

    SolumVfxExecutionPlan(LayerPlan[] layers) {
        this.layers = layers == null ? new LayerPlan[0] : layers.clone();
        int analytic = 0;
        int persistent = 0;
        for (LayerPlan layer : this.layers) {
            if (layer.mode == Mode.STATEFUL) persistent++;
            else analytic++;
        }
        statelessLayers = analytic;
        statefulLayers = persistent;
    }

    public LayerPlan layer(int index) {
        return index >= 0 && index < layers.length ? layers[index] : null;
    }
}
