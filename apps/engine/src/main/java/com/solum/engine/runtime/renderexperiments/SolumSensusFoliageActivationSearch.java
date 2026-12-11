package com.solum.engine.runtime.renderexperiments;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/** Data-only owner for the short normal-selector search which precedes device captures. */
public final class SolumSensusFoliageActivationSearch {
    public static final String SCHEMA = "solum.sensus_foliage_activation_search/v1";

    public enum Relevance {
        SEARCHING,
        GAMEPLAY_RELEVANT_ACTIVE,
        TECH_PROOF_ACTIVE_NOT_USEFUL_IN_GAMEPLAY_RANGE,
        INVALID_NO_NATURAL_ACTIVATION_IN_TEST_RANGE
    }

    public static final class Probe {
        public String id = "UNKNOWN";
        public float cameraDistanceMeters;
        public String cameraDomain = "UNKNOWN";
        public boolean gameplayRange;
        public boolean selectorSettled;
        public long presentedFramesWaited;
        public long elapsedMs;
        public float eyeX;
        public float eyeY;
        public float eyeZ;
        public float targetX;
        public float targetY;
        public float targetZ;
        public int sourceGroups;
        public int midGroups;
        public long sourceTrianglesNotSubmitted;
        public long clusterTrianglesSubmitted;
        public double removedPercent;
        public String representationErrorHistogram = "[]";
        public String sourceReasonHistogram = "{}";
        public String familySummary = "[]";
        public String candidateSummary = "[]";
        public String rawTelemetry = "{}";

        public boolean active() {
            return selectorSettled && midGroups > 0
                && sourceTrianglesNotSubmitted > 0L
                && clusterTrianglesSubmitted > 0L && removedPercent > 0.0;
        }
    }

    private final List<Probe> probes = new ArrayList<>();
    private Relevance relevance = Relevance.SEARCHING;
    private Probe firstNaturalActivation;
    private String rootCause = "SEARCH_NOT_COMPLETE";

    public void reset() {
        probes.clear();
        relevance = Relevance.SEARCHING;
        firstNaturalActivation = null;
        rootCause = "SEARCH_NOT_COMPLETE";
    }

    public void record(Probe probe) {
        if (probe == null || relevance != Relevance.SEARCHING) return;
        probes.add(probe);
        if (firstNaturalActivation == null && probe.active()) {
            firstNaturalActivation = probe;
        }
    }

    public Relevance finish() {
        int gameplay = 0;
        int gameplayActive = 0;
        for (Probe probe : probes) {
            if (probe.gameplayRange) {
                gameplay++;
                if (probe.active()) gameplayActive++;
            }
        }
        if (gameplayActive > 0) {
            relevance = Relevance.GAMEPLAY_RELEVANT_ACTIVE;
            rootCause = "CANONICAL_CAMERA_POSE_OUTSIDE_CURRENT_NATURAL_MID_ENVELOPE";
        } else if (firstNaturalActivation != null) {
            relevance = Relevance.TECH_PROOF_ACTIVE_NOT_USEFUL_IN_GAMEPLAY_RANGE;
            rootCause = "CONSERVATIVE_SOURCE_TO_MID_ERROR_EXCEEDS_THRESHOLD_IN_GAMEPLAY_RANGE";
        } else {
            relevance = Relevance.INVALID_NO_NATURAL_ACTIVATION_IN_TEST_RANGE;
            rootCause = classifyInactiveRootCause();
        }
        return relevance;
    }

    public Relevance relevance() { return relevance; }
    public String rootCause() { return rootCause; }
    public Probe firstNaturalActivation() { return firstNaturalActivation; }
    public List<Probe> probes() { return Collections.unmodifiableList(probes); }

    public double gameplayActivePercent() {
        int total = 0;
        int active = 0;
        for (Probe probe : probes) {
            if (!probe.gameplayRange) continue;
            total++;
            if (probe.active()) active++;
        }
        return total == 0 ? 0.0 : 100.0 * active / total;
    }

    public double medianRemovedPercent() {
        return medianRemovedPercent(false);
    }

    public double gameplayMedianRemovedPercent() {
        return medianRemovedPercent(true);
    }

    private double medianRemovedPercent(boolean gameplayOnly) {
        List<Double> values = new ArrayList<>();
        for (Probe probe : probes) {
            if (!gameplayOnly || probe.gameplayRange) {
                values.add(probe.removedPercent);
            }
        }
        if (values.isEmpty()) return 0.0;
        Collections.sort(values);
        int middle = values.size() / 2;
        return values.size() % 2 == 0
            ? (values.get(middle - 1) + values.get(middle)) * 0.5
            : values.get(middle);
    }

    public double maximumRemovedPercent() {
        return maximumRemovedPercent(false);
    }

    public double gameplayMaximumRemovedPercent() {
        return maximumRemovedPercent(true);
    }

    private double maximumRemovedPercent(boolean gameplayOnly) {
        double maximum = 0.0;
        for (Probe probe : probes) {
            if (!gameplayOnly || probe.gameplayRange) {
                maximum = Math.max(maximum, probe.removedPercent);
            }
        }
        return maximum;
    }

    public String compactSummary() {
        return relevance.name() + " probes=" + probes.size()
            + " gameplayActive=" + String.format(Locale.US, "%.1f%%",
                gameplayActivePercent())
            + " gameplayMedian/MaxRemoved=" + String.format(Locale.US, "%.2f/%.2f%%",
                gameplayMedianRemovedPercent(), gameplayMaximumRemovedPercent())
            + " searchMaxRemoved=" + String.format(Locale.US, "%.2f%%",
                maximumRemovedPercent());
    }

    private String classifyInactiveRootCause() {
        if (probes.isEmpty()) return "CAMERA_ACTIVATION_SEARCH_DID_NOT_RUN";
        for (Probe probe : probes) {
            if (!probe.selectorSettled) return "CAMERA_SEARCH_SELECTOR_DID_NOT_SETTLE";
            String reasons = probe.sourceReasonHistogram;
            if (reasons.contains("INVALID_METADATA")
                    && !reasons.contains("\"INVALID_METADATA\":0")) {
                return "SELECTOR_INVALID_METADATA_OR_COORDINATE_SPACE";
            }
            if (reasons.contains("FAIL_CLOSED")
                    && !reasons.contains("\"FAIL_CLOSED\":0")) {
                return "SELECTOR_FAIL_CLOSED";
            }
        }
        return "MID_REPRESENTATION_ERROR_OR_CONSERVATIVE_ESTIMATOR_EXCEEDS_TEST_RANGE";
    }
}
