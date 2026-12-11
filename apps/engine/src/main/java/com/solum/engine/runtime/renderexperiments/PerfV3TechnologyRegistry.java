package com.solum.engine.runtime.renderexperiments;

import java.util.EnumMap;
import java.util.Locale;

/**
 * Authoritative lifecycle registry for PERF V3 experiments.
 *
 * <p>A registry entry is evidence state, not a feature flag. In particular, PLANNED never means
 * that production code exists and AVAILABLE_UNTESTED never authorizes production enablement.</p>
 */
public final class PerfV3TechnologyRegistry {
    public static final String SCHEMA = "solum.perf_v3_technology_registry/v1";

    public enum Status {
        PLANNED,
        AVAILABLE_UNTESTED,
        MEASURED_VISUAL_PENDING,
        VISUAL_ACCEPTED_STATS_PENDING,
        ACCEPTED_INDIVIDUAL,
        ACCEPTED_COMBINATION,
        REJECTED,
        BLOCKED_CAPABILITY
    }

    public enum Technology {
        G0_MEASUREMENT_INTEGRITY("G0", "Measurement Integrity", true),
        T1_NANOMESH_MICROCLUSTERS("T1", "NanoMesh microclusters", false),
        T2_VISIBILITY_PATH("T2", "Visibility path A/B", false),
        T3_MASK_AWARE_FOLIAGE_VISIBILITY("T3", "Mask-aware foliage visibility", false),
        T4_DYNAMIC_CLUSTER_BOUNDS("T4", "Dynamic cluster bounds", false),
        T5_TESSERA_SURFACE_CACHE_V2("T5", "Tessera Surface Cache V2", false),
        T6_TILE_LOCAL_FRAMEGRAPH("T6", "Tile-local framegraph", false),
        T7_UDS_CLOUD_WORLD_CACHE("T7", "UDS Cloud World Cache", false),
        T8_GPU_VFX_COMPACTION("T8", "GPU VFX compaction", false),
        T9_REACTIVE_WATER_TILES("T9", "Reactive water tiles", false),
        T10_REACTIVE_TERRAIN_PAGES("T10", "Reactive terrain pages", false),
        T11_VIRTUAL_SHADOW_PAGES("T11", "Virtual shadow pages", false),
        T12_SKIN_ONCE_POSE_CACHE("T12", "Skin-once pose cache", false),
        T13_ARM_ASR_OPTIONAL("T13", "Arm ASR optional", false);

        public final String id;
        public final String label;
        public final boolean locallyAvailableAtBootstrap;

        Technology(String id, String label, boolean locallyAvailableAtBootstrap) {
            this.id = id;
            this.label = label;
            this.locallyAvailableAtBootstrap = locallyAvailableAtBootstrap;
        }
    }

    public static final class Entry {
        public final Technology technology;
        public final Status status;
        public final String evidence;

        private Entry(Technology technology, Status status, String evidence) {
            this.technology = technology;
            this.status = status;
            this.evidence = safe(evidence);
        }
    }

    private final EnumMap<Technology, Entry> entries =
        new EnumMap<>(Technology.class);
    private long revision = 1L;
    private int acceptedRuntimeTechnologyCount;

    public PerfV3TechnologyRegistry() {
        for (Technology technology : Technology.values()) {
            Status status = technology.locallyAvailableAtBootstrap
                ? Status.AVAILABLE_UNTESTED : Status.PLANNED;
            entries.put(technology, new Entry(technology, status,
                technology.locallyAvailableAtBootstrap
                    ? "G0_LOCAL_CONTRACT_PRESENT_DEVICE_PROOF_PENDING"
                    : "PLAN_ONLY_NO_IMPLEMENTATION_CLAIM"));
        }
    }

    public Entry get(Technology technology) {
        Entry entry = entries.get(technology);
        if (entry == null) throw new IllegalArgumentException("technology_missing");
        return entry;
    }

    public long revision() { return revision; }
    public boolean hasAcceptedRuntimeTechnology() {
        return acceptedRuntimeTechnologyCount > 0;
    }

    public void record(Technology technology, Status status, String evidence) {
        if (technology == null || status == null) {
            throw new IllegalArgumentException("technology_or_status_missing");
        }
        Entry current = get(technology);
        if (!transitionAllowed(current.status, status)) {
            throw new IllegalStateException("invalid_status_transition_"
                + current.status.name().toLowerCase(Locale.US) + "_to_"
                + status.name().toLowerCase(Locale.US));
        }
        String normalizedEvidence = safe(evidence);
        if (current.status == status && current.evidence.equals(normalizedEvidence)) return;
        boolean wasAcceptedRuntime = technology != Technology.G0_MEASUREMENT_INTEGRITY
            && accepted(current.status);
        boolean isAcceptedRuntime = technology != Technology.G0_MEASUREMENT_INTEGRITY
            && accepted(status);
        if (wasAcceptedRuntime != isAcceptedRuntime) {
            acceptedRuntimeTechnologyCount += isAcceptedRuntime ? 1 : -1;
        }
        entries.put(technology, new Entry(technology, status, normalizedEvidence));
        revision++;
    }

    public String toJson() {
        StringBuilder out = new StringBuilder(4096);
        out.append('{');
        field(out, "schema", SCHEMA).append(',');
        out.append("\"revision\":").append(revision).append(',')
            .append("\"entries\":[");
        int index = 0;
        for (Technology technology : Technology.values()) {
            if (index++ > 0) out.append(',');
            Entry entry = get(technology);
            out.append('{');
            field(out, "id", technology.id).append(',');
            field(out, "technology", technology.name()).append(',');
            field(out, "label", technology.label).append(',');
            field(out, "status", entry.status.name()).append(',');
            field(out, "evidence", entry.evidence);
            out.append('}');
        }
        return out.append("]}").toString();
    }

    private static boolean transitionAllowed(Status from, Status to) {
        if (from == to) return true;
        // A newer invalid bracket may revoke an older pending result. This is evidence state,
        // never an automatic runtime feature enablement.
        if (to == Status.AVAILABLE_UNTESTED) return true;
        if (to == Status.REJECTED || to == Status.BLOCKED_CAPABILITY) return true;
        if (from == Status.REJECTED || from == Status.BLOCKED_CAPABILITY) {
            return to == Status.AVAILABLE_UNTESTED;
        }
        return to.ordinal() >= from.ordinal();
    }

    private static boolean accepted(Status status) {
        return status == Status.ACCEPTED_INDIVIDUAL
            || status == Status.ACCEPTED_COMBINATION;
    }

    private static StringBuilder field(StringBuilder out, String name, String value) {
        return out.append('\"').append(escape(name)).append("\":\"")
            .append(escape(safe(value))).append('\"');
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty() ? "UNKNOWN" : value.trim();
    }

    private static String escape(String value) {
        return value.replace("\\", "\\\\").replace("\"", "\\\"")
            .replace("\n", "\\n").replace("\r", "\\r");
    }
}
