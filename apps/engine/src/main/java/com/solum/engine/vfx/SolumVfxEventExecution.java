package com.solum.engine.vfx;

import java.util.Arrays;

/** Bounded per-instance execution state owned by the existing presenter, not another runtime.
 * Producer bindings address a layer by stable id; "self" retains the V3 listener convention.
 * Events fire once per binding per instance. Child chains are bounded, never recursive.
 */
final class SolumVfxEventExecution {
    // Keep the execution state aligned with SolumVfxSystem.valid().  The old 16/24 split
    // accepted a recipe structurally and then indexed past the event arrays at runtime.
    static final int MAX_LAYERS = SolumVfxSystem.MAX_LAYERS;
    static final int MAX_BINDINGS = 32;
    private final float[] starts = new float[MAX_LAYERS];
    private final long[] fired = new long[MAX_LAYERS];
    private final boolean[] stopped = new boolean[MAX_LAYERS];
    private float motionStart;
    private boolean motionGated;
    long firedCount;
    long childCount;

    SolumVfxEventExecution() { reset(); }

    void reset() {
        Arrays.fill(starts, Float.POSITIVE_INFINITY);
        Arrays.fill(fired, 0L);
        Arrays.fill(stopped, false);
        motionStart = 0.0f;
        motionGated = false;
        firedCount = childCount = 0;
    }

    float start(int layer) { return stopped[layer] ? Float.POSITIVE_INFINITY : starts[layer]; }

    boolean fired(int layer, int binding) {
        return layer >= 0 && layer < MAX_LAYERS && binding >= 0 && binding < 63
            && (fired[layer] & (1L << binding)) != 0L;
    }

    float motionAge(float eventAge) {
        if (!motionGated) return Math.max(0.0f, eventAge);
        if (!Float.isFinite(motionStart)) return 0.0f;
        return Math.max(0.0f, eventAge - motionStart);
    }

    float eventAgeForMotion(float movingAge) {
        return motionGated && Float.isFinite(motionStart)
            ? motionStart + Math.max(0.0f, movingAge) : Math.max(0.0f, movingAge);
    }

    float motionStart() { return motionStart; }

    void advance(SolumVfxSystem system, float age, float hitAge, boolean signal,
            float distance, float[] lifetimes, float energy) {
        int n = system.layers.length;
        if (!motionGated && hasMotionGate(system)) {
            motionGated = true;
            motionStart = Float.POSITIVE_INFINITY;
        }
        for (int i = 0; i < n; i++) {
            SolumVfxSystem.Layer layer = system.layers[i];
            if (!layer.enabled) continue;
            boolean listener = false;
            for (SolumVfxSystem.EventBinding event : layer.events)
                listener |= "self".equals(event.targetId) && activates(event.action);
            for (SolumVfxSystem.Layer producer : system.layers)
                for (SolumVfxSystem.EventBinding event : producer.events)
                    listener |= layer.id.equals(event.targetId) && activates(event.action);
            if (!listener) starts[i] = Math.min(starts[i], 0);
        }
        // A child may itself produce a spawn event. Bound propagation by the number of layers;
        // fired masks prevent cycles from creating more instances or unbounded work.
        for (int pass = 0; pass < n; pass++) {
            boolean changed = false;
            for (int i = 0; i < n; i++) {
                SolumVfxSystem.Layer layer = system.layers[i];
                if (!layer.enabled || stopped[i]) continue;
                for (int e = 0; e < layer.events.length; e++) {
                    if ((fired[i] & (1L << e)) != 0) continue;
                    SolumVfxSystem.EventBinding binding = layer.events[e];
                    boolean self = "self".equals(binding.targetId);
                    float producerStart = self ? 0 : starts[i];
                    if (!Float.isFinite(producerStart)) continue;
                    float threshold = Math.max(0, binding.threshold.sample(0, energy, 0, 0, i));
                    float at;
                    switch (binding.trigger) {
                        case ON_SPAWN: at = producerStart; break;
                        case ON_AGE: at = producerStart + threshold; break;
                        case ON_COLLISION: at = hitAge; break;
                        case ON_DEATH: at = producerStart + lifetimes[i]; break;
                        case ON_DISTANCE: at = distance >= threshold ? age : Float.POSITIVE_INFINITY; break;
                        case ON_SIGNAL: at = signal ? producerStart : Float.POSITIVE_INFINITY; break;
                        default: at = Float.POSITIVE_INFINITY;
                    }
                    if (!Float.isFinite(at) || at > age || at < producerStart) continue;
                    fired[i] |= 1L << e;
                    firedCount++;
                    int target = self ? i : index(system, binding.targetId);
                    if (binding.action == SolumVfxSystem.EventActionType.START_MOTION) {
                        if (!Float.isFinite(motionStart)) motionStart = at;
                        continue;
                    }
                    if (target < 0) continue; // World requests remain runtime-owned.
                    if (binding.action == SolumVfxSystem.EventActionType.DISABLE_LAYER) {
                        stopped[target] = true;
                    } else if (activates(binding.action)) {
                        if (!Float.isFinite(starts[target])) {
                            starts[target] = at;
                            changed = true;
                            if (binding.action == SolumVfxSystem.EventActionType.SPAWN_CHILD)
                                childCount++;
                        }
                    }
                }
            }
            if (!changed) break;
        }
    }

    private static boolean hasMotionGate(SolumVfxSystem system) {
        for (SolumVfxSystem.Layer layer : system.layers)
            for (SolumVfxSystem.EventBinding binding : layer.events)
                if (binding.action == SolumVfxSystem.EventActionType.START_MOTION) return true;
        return false;
    }

    static boolean activates(SolumVfxSystem.EventActionType action) {
        return action == SolumVfxSystem.EventActionType.SPAWN_CHILD
            || action == SolumVfxSystem.EventActionType.ENABLE_LAYER;
    }

    static int index(SolumVfxSystem system, String id) {
        for (int i = 0; i < system.layers.length; i++)
            if (system.layers[i].id.equals(id)) return i;
        return -1;
    }
}
