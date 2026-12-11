package com.solum.engine.environment.p63;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.LinkedHashMap;
import java.util.Map;

/** Gate 0 capture scheduler only; it never selects renderer algorithms or quality. */
public final class SolumGate0SourceForensicsV1 {
    public static final long WARMUP_NANOS = 5_000_000_000L;
    // The current device can fall near 2-3 presented FPS. Forty seconds keeps the
    // required >=60 presented/query samples possible without changing render quality.
    public static final long MEASUREMENT_NANOS = 40_000_000_000L;

    public enum Stage {
        FRESH_SOURCE_1,
        FRESH_SOURCE_2,
        FRESH_SOURCE_3,
        SOURCE_CLEAN_A0,
        SOURCE_RESIDENT_DORMANT,
        SOURCE_RUNTIME_SYNC,
        SOURCE_RESTORED_CLEAN_A1
    }

    private final Map<Stage, String> captures = new LinkedHashMap<>();
    private Stage current;
    private boolean active;
    private boolean waitingForFreshProcess;
    private String status = "NOT_STARTED";
    private String sessionId = "not_started";
    private boolean sourceRestored;

    public void start(int freshOrdinal, String id, String priorFresh1, String priorFresh2) {
        if (freshOrdinal < 1 || freshOrdinal > 3) {
            throw new IllegalArgumentException("fresh_ordinal_1_to_3_required");
        }
        captures.clear();
        if (priorFresh1 != null && !priorFresh1.isEmpty()) {
            captures.put(Stage.FRESH_SOURCE_1, priorFresh1);
        }
        if (priorFresh2 != null && !priorFresh2.isEmpty()) {
            captures.put(Stage.FRESH_SOURCE_2, priorFresh2);
        }
        current = Stage.valueOf("FRESH_SOURCE_" + freshOrdinal);
        active = true;
        waitingForFreshProcess = false;
        sourceRestored = false;
        sessionId = id == null ? "gate0" : id;
        status = "READY_" + current.name();
    }

    /** Records one completed capture and returns true only after the full third-process ladder. */
    public boolean record(String rawJson) {
        if (!active || current == null) throw new IllegalStateException("gate0_not_active");
        String raw = rawJson == null ? "{}" : rawJson;
        captures.put(current, raw);
        if (current == Stage.FRESH_SOURCE_1 || current == Stage.FRESH_SOURCE_2) {
            active = false;
            waitingForFreshProcess = true;
            status = "WAITING_FOR_NEW_PROCESS_AFTER_" + current.name();
            return false;
        }
        if (current == Stage.FRESH_SOURCE_3) current = Stage.SOURCE_CLEAN_A0;
        else if (current == Stage.SOURCE_CLEAN_A0) current = Stage.SOURCE_RESIDENT_DORMANT;
        else if (current == Stage.SOURCE_RESIDENT_DORMANT) current = Stage.SOURCE_RUNTIME_SYNC;
        else if (current == Stage.SOURCE_RUNTIME_SYNC) current = Stage.SOURCE_RESTORED_CLEAN_A1;
        else {
            active = false;
            status = "COMPLETE_PENDING_EXPORT";
            return true;
        }
        status = "READY_" + current.name();
        return false;
    }

    public void markRestored(boolean value) { sourceRestored = value; }
    public boolean isActive() { return active; }
    public boolean waitingForFreshProcess() { return waitingForFreshProcess; }
    public Stage currentStage() { return current; }
    public String status() { return status; }
    public String sessionId() { return sessionId; }
    public String capture(Stage stage) { return captures.get(stage); }
    public int captureCount() { return captures.size(); }

    public void cancel(String reason) {
        active = false;
        status = "CANCELLED_" + safe(reason);
    }

    public String toJson() {
        JSONObject root = new JSONObject();
        try {
            root.put("schema", "solum.gate0.source_forensics/v1");
            root.put("sessionId", sessionId);
            root.put("status", status);
            root.put("active", active);
            root.put("waitingForFreshProcess", waitingForFreshProcess);
            root.put("currentStage", current == null ? "NONE" : current.name());
            root.put("sourceRestored", sourceRestored);
            JSONArray rows = new JSONArray();
            for (Map.Entry<Stage, String> entry : captures.entrySet()) {
                JSONObject row = new JSONObject();
                row.put("stage", entry.getKey().name());
                try { row.put("capture", new JSONObject(entry.getValue())); }
                catch (Throwable error) { row.put("captureRaw", entry.getValue()); }
                rows.put(row);
            }
            root.put("captures", rows);
        } catch (Throwable ignored) { }
        return root.toString();
    }

    public String toSummary() {
        return "SOLUM GATE 0 SOURCE FORENSICS V1\n"
            + "STATUS=" + status + "\n"
            + "CAPTURES=" + captures.size() + "/7\n"
            + "SOURCE_RESTORED=" + sourceRestored + "\n"
            + "DEVICE_VERDICT=NOT_COMPUTED_UNTIL_ALL_THREE_FRESH_PROCESSES_AND_LADDER\n";
    }

    private static String safe(String value) {
        return value == null ? "unknown" : value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
