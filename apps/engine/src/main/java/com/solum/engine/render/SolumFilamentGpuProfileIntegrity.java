package com.solum.engine.render;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Nonblocking fail-closed integrity filter for asynchronous Filament profiler snapshots. */
final class SolumFilamentGpuProfileIntegrity {
    static final class Result {
        final String json;
        final int rejectedFrames;
        final int rejectedRecords;
        final boolean staleRingReplayDetected;
        final boolean filterSucceeded;

        Result(
                String json,
                int rejectedFrames,
                int rejectedRecords,
                boolean staleRingReplayDetected,
                boolean filterSucceeded) {
            this.json = json;
            this.rejectedFrames = rejectedFrames;
            this.rejectedRecords = rejectedRecords;
            this.staleRingReplayDetected = staleRingReplayDetected;
            this.filterSucceeded = filterSucceeded;
        }
    }

    private static final class Aggregate {
        int count;
        long totalGpuNs;
        long maxGpuNs;
    }

    private static final class Distribution {
        final String kind;
        final String owner;
        final String view;
        final String pass;
        final List<Long> samples = new ArrayList<>();

        Distribution(String kind, String owner, String view, String pass) {
            this.kind = kind;
            this.owner = owner;
            this.view = view;
            this.pass = pass;
        }
    }

    private SolumFilamentGpuProfileIntegrity() { }

    static Result sanitize(String rawJson) {
        try {
            JSONObject root = new JSONObject(rawJson);
            String nativeStatus = root.optString("status", "UNKNOWN");
            JSONArray records = root.optJSONArray("records");
            if (records == null || records.length() == 0) {
                root.put("nativeStatus", nativeStatus);
                root.put("status", "PARTIAL_NO_RECORDS");
                root.put("integrityStatus", "PARTIAL_NO_RECORDS");
                root.put("maximaAccepted", false);
                return new Result(root.toString(), 0, 0, false, true);
            }

            int queryBudget = Math.max(1, root.optInt("queryHandleBudget", 20));
            Set<Long> rejectedFrameIds = new HashSet<>();
            int replayMatches = detectStaleRingReplay(
                records, queryBudget, rejectedFrameIds);
            boolean staleReplay = replayMatches >= 3;
            if (!staleReplay) rejectedFrameIds.clear();
            rejectImpossibleNesting(records, rejectedFrameIds);

            int rawRecordCount = records.length();
            int rawCompletedScopes = root.optInt("completedScopes", rawRecordCount);
            int rawSampledFrames = root.optInt("sampledFrames", 0);
            JSONArray acceptedRecords = new JSONArray();
            Set<Long> acceptedFrameIds = new HashSet<>();
            for (int index = 0; index < records.length(); index++) {
                JSONObject record = records.getJSONObject(index);
                long frameId = record.optLong("frameId", Long.MIN_VALUE);
                if (rejectedFrameIds.contains(frameId)) continue;
                acceptedRecords.put(record);
                if ("frame".equals(record.optString("kind"))) {
                    acceptedFrameIds.add(frameId);
                }
            }

            int rejectedRecords = rawRecordCount - acceptedRecords.length();
            root.put("rawCompletedScopes", rawCompletedScopes);
            root.put("rawSampledFrames", rawSampledFrames);
            root.put("rawRecordCount", rawRecordCount);
            root.put("nativeStatus", nativeStatus);
            root.put("records", acceptedRecords);
            root.put("aggregates", buildAggregates(acceptedRecords));
            root.put("distributions", buildDistributions(acceptedRecords));
            root.put("distributionPolicy",
                "EXACT_ACCEPTED_GPU_RECORDS_GROUPED_BY_KIND_OWNER_VIEW_PASS_"
                    + "P50_P95_P99_INDEPENDENT_NOT_ADDITIVE");
            appendFrameDistribution(root, acceptedRecords);
            appendPassDistribution(root, acceptedRecords,
                "SOLUM_MainScene", "Color Pass", "mainColor");
            root.put("completedScopes", acceptedRecords.length());
            root.put("sampledFrames", acceptedFrameIds.size());
            root.put("rejectedFrames", rejectedFrameIds.size());
            root.put("rejectedRecords", rejectedRecords);
            root.put("staleRingReplayDetected", staleReplay);
            // Until the native producer gains an issue-generation/age gate, exact maxima remain
            // fail-closed even when no structural violation is observed in this snapshot.
            root.put("maximaAccepted", false);
            root.put("integrityStatus", rejectedFrameIds.isEmpty()
                ? "AVAILABLE_NO_STRUCTURAL_VIOLATION_DETECTED"
                : "PARTIAL_INVALID_ASYNC_QUERY_GENERATION_FRAMES_REMOVED");
            if (!rejectedFrameIds.isEmpty()) root.put("status", "PARTIAL_SANITIZED");
            return new Result(
                root.toString(), rejectedFrameIds.size(), rejectedRecords, staleReplay, true);
        } catch (Throwable error) {
            return new Result(rawJson, 0, 0, false, false);
        }
    }

    private static int detectStaleRingReplay(
            JSONArray records,
            int queryBudget,
            Set<Long> rejectedFrameIds) throws Exception {
        int start = Math.max(queryBudget, records.length() - queryBudget);
        int matches = 0;
        Set<Long> candidates = new HashSet<>();
        for (int index = start; index < records.length(); index++) {
            JSONObject current = records.getJSONObject(index);
            JSONObject old = records.getJSONObject(index - queryBudget);
            if (current.optLong("gpuNs", -1L) >= 0L
                    && current.optLong("gpuNs", -1L) == old.optLong("gpuNs", -2L)
                    && !sameMetadata(current, old)) {
                matches++;
                candidates.add(current.optLong("frameId", Long.MIN_VALUE));
            }
        }
        if (matches >= 3) rejectedFrameIds.addAll(candidates);
        return matches;
    }

    private static boolean sameMetadata(JSONObject a, JSONObject b) {
        return a.optLong("frameId", Long.MIN_VALUE)
                == b.optLong("frameId", Long.MAX_VALUE)
            && a.optString("kind").equals(b.optString("kind"))
            && a.optString("owner").equals(b.optString("owner"))
            && a.optString("view").equals(b.optString("view"))
            && a.optString("pass").equals(b.optString("pass"));
    }

    private static void rejectImpossibleNesting(
            JSONArray records,
            Set<Long> rejectedFrameIds) throws Exception {
        Map<Long, Long> frameDurations = new HashMap<>();
        Map<String, Long> viewDurations = new HashMap<>();
        for (int index = 0; index < records.length(); index++) {
            JSONObject record = records.getJSONObject(index);
            long frameId = record.optLong("frameId", Long.MIN_VALUE);
            long gpuNs = record.optLong("gpuNs", -1L);
            if (frameId == Long.MIN_VALUE || gpuNs < 0L) continue;
            String kind = record.optString("kind");
            if ("frame".equals(kind)) frameDurations.put(frameId, gpuNs);
            if ("view".equals(kind)) {
                viewDurations.put(viewKey(frameId, record.optString("view")), gpuNs);
            }
        }
        for (int index = 0; index < records.length(); index++) {
            JSONObject record = records.getJSONObject(index);
            long frameId = record.optLong("frameId", Long.MIN_VALUE);
            long gpuNs = record.optLong("gpuNs", -1L);
            if (frameId == Long.MIN_VALUE || gpuNs < 0L) continue;
            Long frameNs = frameDurations.get(frameId);
            String kind = record.optString("kind");
            if ("view".equals(kind) && frameNs != null && gpuNs > frameNs) {
                rejectedFrameIds.add(frameId);
            } else if ("pass".equals(kind)) {
                Long viewNs = viewDurations.get(
                    viewKey(frameId, record.optString("view")));
                if (viewNs != null && gpuNs > viewNs) rejectedFrameIds.add(frameId);
            }
        }
    }

    private static JSONArray buildAggregates(JSONArray records) throws Exception {
        Map<String, Aggregate> values = new LinkedHashMap<>();
        for (int index = 0; index < records.length(); index++) {
            JSONObject record = records.getJSONObject(index);
            String owner = record.optString("owner", "UNKNOWN");
            long gpuNs = Math.max(0L, record.optLong("gpuNs", 0L));
            Aggregate aggregate = values.get(owner);
            if (aggregate == null) {
                aggregate = new Aggregate();
                values.put(owner, aggregate);
            }
            aggregate.count++;
            aggregate.totalGpuNs += gpuNs;
            aggregate.maxGpuNs = Math.max(aggregate.maxGpuNs, gpuNs);
        }
        JSONArray output = new JSONArray();
        for (Map.Entry<String, Aggregate> entry : values.entrySet()) {
            Aggregate aggregate = entry.getValue();
            JSONObject row = new JSONObject();
            row.put("owner", entry.getKey());
            row.put("count", aggregate.count);
            row.put("totalGpuNs", aggregate.totalGpuNs);
            row.put("maxGpuNs", aggregate.maxGpuNs);
            output.put(row);
        }
        return output;
    }

    /**
     * Exact owner/view/pass distributions are built once after profiler stop. This adds no work
     * to normal frames. Independent percentiles are attribution evidence and are not additive.
     */
    private static JSONArray buildDistributions(JSONArray records) throws Exception {
        Map<String, Distribution> values = new LinkedHashMap<>();
        for (int index = 0; index < records.length(); index++) {
            JSONObject record = records.getJSONObject(index);
            long gpuNs = record.optLong("gpuNs", -1L);
            if (gpuNs < 0L) continue;
            String kind = record.optString("kind", "unknown");
            String owner = record.optString("owner", "UNKNOWN");
            String view = record.optString("view", "");
            String pass = record.optString("pass", "");
            String key = kind + '\u001f' + owner + '\u001f' + view + '\u001f' + pass;
            Distribution distribution = values.get(key);
            if (distribution == null) {
                distribution = new Distribution(kind, owner, view, pass);
                values.put(key, distribution);
            }
            distribution.samples.add(gpuNs);
        }
        JSONArray output = new JSONArray();
        for (Distribution distribution : values.values()) {
            distribution.samples.sort(null);
            int count = distribution.samples.size();
            long total = 0L;
            for (long sample : distribution.samples) total += sample;
            JSONObject row = new JSONObject();
            row.put("kind", distribution.kind);
            row.put("owner", distribution.owner);
            row.put("view", distribution.view);
            row.put("pass", distribution.pass);
            row.put("sampleCount", count);
            row.put("totalGpuNs", total);
            row.put("meanMs", count <= 0
                ? JSONObject.NULL : total / (count * 1_000_000.0));
            row.put("p50Ms", count <= 0 ? JSONObject.NULL
                : distribution.samples.get(percentileIndex(count, 0.50)) / 1_000_000.0);
            row.put("p95Ms", count <= 0 ? JSONObject.NULL
                : distribution.samples.get(percentileIndex(count, 0.95)) / 1_000_000.0);
            row.put("p99Ms", count <= 0 ? JSONObject.NULL
                : distribution.samples.get(percentileIndex(count, 0.99)) / 1_000_000.0);
            output.put(row);
        }
        return output;
    }

    private static void appendFrameDistribution(
            JSONObject root, JSONArray records) throws Exception {
        long[] frameGpuNs = new long[records.length()];
        int count = 0;
        Set<Long> frameIds = new HashSet<>();
        for (int index = 0; index < records.length(); index++) {
            JSONObject record = records.getJSONObject(index);
            if (!"frame".equals(record.optString("kind"))) continue;
            long frameId = record.optLong("frameId", Long.MIN_VALUE);
            long gpuNs = record.optLong("gpuNs", -1L);
            if (frameId == Long.MIN_VALUE || gpuNs < 0L
                    || !frameIds.add(frameId)) continue;
            frameGpuNs[count++] = gpuNs;
        }
        Arrays.sort(frameGpuNs, 0, count);
        root.put("filamentFrameSampleCount", count);
        if (count <= 0) {
            root.put("filamentFrameP50Ms", JSONObject.NULL);
            root.put("filamentFrameP95Ms", JSONObject.NULL);
            root.put("filamentFrameP99Ms", JSONObject.NULL);
            return;
        }
        root.put("filamentFrameP50Ms",
            percentile(frameGpuNs, count, 0.50) / 1_000_000.0);
        root.put("filamentFrameP95Ms",
            percentile(frameGpuNs, count, 0.95) / 1_000_000.0);
        root.put("filamentFrameP99Ms",
            percentile(frameGpuNs, count, 0.99) / 1_000_000.0);
    }

    private static void appendPassDistribution(
            JSONObject root, JSONArray records, String viewName,
            String passName, String keyPrefix) throws Exception {
        long[] samples = new long[records.length()];
        int count = 0;
        for (int index = 0; index < records.length(); index++) {
            JSONObject record = records.getJSONObject(index);
            if (!"pass".equals(record.optString("kind"))
                    || !viewName.equals(record.optString("view"))
                    || !passName.equals(record.optString("pass"))) continue;
            long gpuNs = record.optLong("gpuNs", -1L);
            if (gpuNs >= 0L) samples[count++] = gpuNs;
        }
        Arrays.sort(samples, 0, count);
        root.put(keyPrefix + "SampleCount", count);
        if (count <= 0) {
            root.put(keyPrefix + "P50Ms", JSONObject.NULL);
            root.put(keyPrefix + "P95Ms", JSONObject.NULL);
            return;
        }
        root.put(keyPrefix + "P50Ms",
            percentile(samples, count, 0.50) / 1_000_000.0);
        root.put(keyPrefix + "P95Ms",
            percentile(samples, count, 0.95) / 1_000_000.0);
    }

    private static long percentile(long[] sorted, int count, double fraction) {
        return sorted[percentileIndex(count, fraction)];
    }

    private static int percentileIndex(int count, double fraction) {
        return Math.min(count - 1,
            Math.max(0, (int)Math.ceil(count * fraction) - 1));
    }

    private static String viewKey(long frameId, String view) {
        return frameId + "\n" + view;
    }
}
