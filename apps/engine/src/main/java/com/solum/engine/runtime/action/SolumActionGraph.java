package com.solum.engine.runtime.action;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

/** Deterministic single-slot Action Graph with explicit buffer and cancel semantics. */
public final class SolumActionGraph {
    public enum Phase { IDLE, STARTUP, ACTIVE, RECOVERY }
    public enum Result { STARTED, BUFFERED, CANCELLED_INTO, REJECTED }

    private final Map<String, SolumActionDefinition> definitions = new LinkedHashMap<>();
    private SolumActionDefinition active;
    private SolumActionDefinition buffered;
    private float normalizedTime;
    private Phase phase = Phase.IDLE;
    private String lastReason = "idle";

    public void register(SolumActionDefinition definition) {
        if (definition == null) throw new IllegalArgumentException("action_definition_missing");
        if (definitions.put(definition.id, definition) != null) {
            throw new IllegalArgumentException("action_duplicate_" + definition.id);
        }
    }

    public Result request(String id, Set<String> tags) {
        SolumActionDefinition requested = definitions.get(id);
        if (requested == null) return reject("unknown_action_" + id);
        if (!requested.admits(tags)) return reject("conditions_rejected_" + id);
        if (active == null) {
            start(requested, "started");
            return Result.STARTED;
        }
        if (normalizedTime >= active.cancelStart && requested.priority > active.priority) {
            start(requested, "priority_cancel");
            return Result.CANCELLED_INTO;
        }
        if (normalizedTime >= active.bufferStart && normalizedTime <= active.bufferEnd) {
            buffered = requested;
            lastReason = "buffered_" + requested.id;
            return Result.BUFFERED;
        }
        return reject("outside_buffer_or_cancel_window");
    }

    public void updateNormalized(float value) {
        if (active == null) return;
        if (!Float.isFinite(value)) throw new IllegalArgumentException("action_time_non_finite");
        normalizedTime = clamp(value, 0.0f, 1.0f);
        if (normalizedTime < active.startupEnd) phase = Phase.STARTUP;
        else if (normalizedTime < active.activeEnd) phase = Phase.ACTIVE;
        else phase = Phase.RECOVERY;
    }

    /** Completes the current action and atomically starts the buffered one when still admissible. */
    public boolean finish(Set<String> tags) {
        if (active == null) return false;
        SolumActionDefinition next = buffered;
        active = null;
        buffered = null;
        normalizedTime = 0.0f;
        phase = Phase.IDLE;
        lastReason = "completed";
        if (next != null && next.admits(tags)) start(next, "buffer_consumed");
        return true;
    }

    public void reset() {
        active = null;
        buffered = null;
        normalizedTime = 0.0f;
        phase = Phase.IDLE;
        lastReason = "reset";
    }

    public boolean cancel(String reason) {
        if (active == null) return false;
        active = null;
        buffered = null;
        normalizedTime = 0.0f;
        phase = Phase.IDLE;
        lastReason = "cancelled_" + (reason == null ? "unspecified" : reason);
        return true;
    }

    public Phase phase() { return phase; }
    public String activeId() { return active == null ? "none" : active.id; }
    public String activeAnimation() { return active == null ? "none" : active.animation; }
    public String bufferedId() { return buffered == null ? "none" : buffered.id; }
    public float normalizedTime() { return normalizedTime; }
    public String lastReason() { return lastReason; }
    public Map<String, SolumActionDefinition> definitions() {
        return Collections.unmodifiableMap(definitions);
    }

    private void start(SolumActionDefinition definition, String reason) {
        active = definition;
        buffered = null;
        normalizedTime = 0.0f;
        phase = definition.startupEnd > 0.0f ? Phase.STARTUP : Phase.ACTIVE;
        lastReason = reason + "_" + definition.id;
    }

    private Result reject(String reason) {
        lastReason = reason;
        return Result.REJECTED;
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }
}
