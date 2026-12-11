package com.solum.engine.vfx;

/**
 * Allocation-free topology for a particle-linked ribbon. The caller supplies the actual
 * source-certified link-order binding, or NormalizedAge when that binding is absent.
 * UE 5.1.1 provenance: NiagaraRibbonRendererProperties.cpp CacheFromCompiledData and
 * NiagaraRendererRibbons.cpp GenerateVertexBufferForMultiRibbon/GenerateVertexBuffer.
 *
 * This only creates adjacency. It does not claim Niagara material, UV, tessellation,
 * interpolated-spawn, GPU simulation or complete renderer equivalence.
 */
public final class SolumVfxConnectedRibbonTopology {
    public static final int INVALID_INPUT = -1;
    public static final int AMBIGUOUS_ORDER = -2;
    public static final int BUDGET_EXCEEDED = -3;
    public static final int MAX_PARTICLES = 1024;

    private SolumVfxConnectedRibbonTopology() {}

    private static int compare(int a, int b, float[] key, long[] ribbonId) {
        long idA = ribbonId == null ? 0 : ribbonId[a];
        long idB = ribbonId == null ? 0 : ribbonId[b];
        int idCompare = Long.compare(idA, idB);
        return idCompare != 0 ? idCompare : Float.compare(key[a], key[b]);
    }

    /**
     * Returns segment count and writes pairs of source particle indices, or a negative
     * fail-closed reason. All buffers are caller-owned and reused between frames.
     */
    public static int build(float[] key, long[] ribbonId, boolean[] alive, int count,
            int[] sortedScratch, int[] mergeScratch, int[] outputPairs) {
        if (count < 0 || key == null || alive == null || sortedScratch == null
                || mergeScratch == null || outputPairs == null || key.length < count
                || alive.length < count || (ribbonId != null && ribbonId.length < count)) {
            return INVALID_INPUT;
        }
        if (count > MAX_PARTICLES || sortedScratch.length < count
                || mergeScratch.length < count || outputPairs.length < 2 * Math.max(0, count - 1)) {
            return BUDGET_EXCEEDED;
        }
        int live = 0;
        for (int i = 0; i < count; i++) {
            if (!alive[i]) continue;
            if (!Float.isFinite(key[i])) return INVALID_INPUT;
            sortedScratch[live++] = i;
        }
        for (int width = 1; width < live; width *= 2) {
            for (int left = 0; left < live; left += 2 * width) {
                int middle = Math.min(left + width, live);
                int right = Math.min(left + 2 * width, live);
                int a = left, b = middle;
                for (int out = left; out < right; out++) {
                    mergeScratch[out] = b >= right || (a < middle
                            && compare(sortedScratch[a], sortedScratch[b], key, ribbonId) <= 0)
                            ? sortedScratch[a++] : sortedScratch[b++];
                }
            }
            System.arraycopy(mergeScratch, 0, sortedScratch, 0, live);
        }
        int segments = 0;
        for (int i = 1; i < live; i++) {
            int previous = sortedScratch[i - 1], current = sortedScratch[i];
            long previousId = ribbonId == null ? 0 : ribbonId[previous];
            long currentId = ribbonId == null ? 0 : ribbonId[current];
            if (previousId != currentId) continue;
            if (Float.compare(key[previous], key[current]) == 0) return AMBIGUOUS_ORDER;
            outputPairs[segments * 2] = previous;
            outputPairs[segments * 2 + 1] = current;
            segments++;
        }
        return segments;
    }
}
