package com.solum.engine.runtime.renderexperiments;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Generic conservative visibility contract used before Cardinal command submission.
 *
 * <p>The contract is deliberately fail-visible: only a homogeneous clip-plane proof or a
 * certified current-depth query may classify a cluster hidden. Unsupported, incomplete and stale
 * inputs render through their local SOURCE/current fallback. World metadata may be retained, but
 * every view-dependent decision is rebuilt for the supplied view revision.</p>
 */
public final class SolumCosmoforgeVisibilityV1 {
    public enum Mode { SOURCE_CURRENT, COSMOFORGE_VISIBILITY_V1 }

    public enum Classification {
        VISIBLE,
        UNCERTAIN_RENDER,
        PROVEN_FRUSTUM_HIDDEN,
        PROVEN_OCCLUDED,
        LOCAL_SOURCE_FALLBACK
    }

    public enum VisibilityCapability {
        FRUSTUM_ONLY,
        FRUSTUM_AND_CERTIFIED_DEPTH,
        UNSUPPORTED
    }

    public enum OccluderCertification {
        CERTIFIED_OPAQUE,
        THIN_CUTOUT,
        UNVERIFIED
    }

    public enum OcclusionResult { VISIBLE, PROVEN_OCCLUDED, UNCERTAIN }

    /** Optional current-view depth owner. V1 production currently supplies none. */
    public interface DepthEvidence {
        boolean available();
        boolean certifiedOpaqueOnly();
        long generation();
        OcclusionResult classify(Cluster cluster, ViewState view);
    }

    public static final class Bounds {
        public final float centerX;
        public final float centerY;
        public final float centerZ;
        public final float halfExtentX;
        public final float halfExtentY;
        public final float halfExtentZ;

        public Bounds(float centerX, float centerY, float centerZ,
                float halfExtentX, float halfExtentY, float halfExtentZ) {
            this.centerX = centerX;
            this.centerY = centerY;
            this.centerZ = centerZ;
            this.halfExtentX = halfExtentX;
            this.halfExtentY = halfExtentY;
            this.halfExtentZ = halfExtentZ;
        }

        public boolean valid() {
            return finite(centerX, centerY, centerZ, halfExtentX, halfExtentY, halfExtentZ)
                && halfExtentX >= 0.0f && halfExtentY >= 0.0f && halfExtentZ >= 0.0f;
        }
    }

    /** Immutable WORLD/CELL -> ENTITY -> CLUSTER -> REPRESENTATION authority. */
    public static final class Cluster {
        public final long clusterId;
        public final String cellId;
        public final int entityId;
        public final String sourceOwner;
        public final String representationOwner;
        public final Bounds worldBounds;
        public final VisibilityCapability visibilityCapability;
        public final OccluderCertification occluderCertification;
        public final long candidateCommands;
        public final long candidatePrimitives;

        public Cluster(long clusterId, String cellId, int entityId,
                String sourceOwner, String representationOwner, Bounds worldBounds,
                VisibilityCapability visibilityCapability,
                OccluderCertification occluderCertification,
                long candidateCommands, long candidatePrimitives) {
            this.clusterId = clusterId;
            this.cellId = safeIdentity(cellId);
            this.entityId = entityId;
            this.sourceOwner = safeIdentity(sourceOwner);
            this.representationOwner = safeIdentity(representationOwner);
            this.worldBounds = worldBounds;
            this.visibilityCapability = visibilityCapability == null
                ? VisibilityCapability.UNSUPPORTED : visibilityCapability;
            this.occluderCertification = occluderCertification == null
                ? OccluderCertification.UNVERIFIED : occluderCertification;
            this.candidateCommands = candidateCommands;
            this.candidatePrimitives = candidatePrimitives;
        }

        public boolean validIdentity() {
            return clusterId != 0L && entityId > 0 && !cellId.isEmpty()
                && !sourceOwner.isEmpty() && !representationOwner.isEmpty();
        }

        public boolean supported() {
            return validIdentity() && worldBounds != null && worldBounds.valid()
                && visibilityCapability != VisibilityCapability.UNSUPPORTED
                && candidateCommands >= 0L && candidatePrimitives >= 0L;
        }
    }

    /** Current VIEW truth. Matrices follow Filament's column-major convention. */
    public static final class ViewState {
        public final float[] viewMatrix;
        public final double[] projectionMatrix;
        public final int viewportWidth;
        public final int viewportHeight;
        public final long viewRevision;
        public final long worldRevision;
        public final DepthEvidence depthEvidence;

        public ViewState(float[] viewMatrix, double[] projectionMatrix,
                int viewportWidth, int viewportHeight,
                long viewRevision, long worldRevision, DepthEvidence depthEvidence) {
            this.viewMatrix = copy16(viewMatrix);
            this.projectionMatrix = copy16(projectionMatrix);
            this.viewportWidth = viewportWidth;
            this.viewportHeight = viewportHeight;
            this.viewRevision = viewRevision;
            this.worldRevision = worldRevision;
            this.depthEvidence = depthEvidence;
        }

        public boolean valid() {
            return viewMatrix != null && projectionMatrix != null
                && viewportWidth > 0 && viewportHeight > 0
                && viewRevision > 0L && worldRevision > 0L
                && finite(viewMatrix) && finite(projectionMatrix);
        }
    }

    public static final class Readback {
        public final Mode requestedMode;
        public final Mode actualMode;
        public final boolean requested;
        public final boolean actual;
        public final boolean effective;
        public final boolean healthy;
        public final int testedClusters;
        public final int frustumHiddenClusters;
        public final int occlusionHiddenClusters;
        public final int visibleClusters;
        public final int uncertainClusters;
        public final int fallbackClusters;
        public final long candidateCommands;
        public final long emittedCommands;
        public final long commandsRemoved;
        public final long candidatePrimitives;
        public final long emittedPrimitives;
        public final long primitivesRemoved;
        public final int occluderCertifiedCount;
        public final int occluderRejectedCount;
        public final long depthGeneration;
        public final long viewRevision;
        public final long worldRevision;
        public final long visibilityGeneration;
        public final long optimizationCpuNanos;
        public final String fallbackReason;
        public final String coverage;

        Readback(Mode requestedMode, Mode actualMode, boolean requested,
                boolean actual, boolean effective, boolean healthy,
                int testedClusters, int frustumHiddenClusters,
                int occlusionHiddenClusters, int visibleClusters,
                int uncertainClusters, int fallbackClusters,
                long candidateCommands, long emittedCommands, long commandsRemoved,
                long candidatePrimitives, long emittedPrimitives, long primitivesRemoved,
                int occluderCertifiedCount, int occluderRejectedCount,
                long depthGeneration, long viewRevision, long worldRevision,
                long visibilityGeneration, long optimizationCpuNanos,
                String fallbackReason, String coverage) {
            this.requestedMode = requestedMode;
            this.actualMode = actualMode;
            this.requested = requested;
            this.actual = actual;
            this.effective = effective;
            this.healthy = healthy;
            this.testedClusters = testedClusters;
            this.frustumHiddenClusters = frustumHiddenClusters;
            this.occlusionHiddenClusters = occlusionHiddenClusters;
            this.visibleClusters = visibleClusters;
            this.uncertainClusters = uncertainClusters;
            this.fallbackClusters = fallbackClusters;
            this.candidateCommands = candidateCommands;
            this.emittedCommands = emittedCommands;
            this.commandsRemoved = commandsRemoved;
            this.candidatePrimitives = candidatePrimitives;
            this.emittedPrimitives = emittedPrimitives;
            this.primitivesRemoved = primitivesRemoved;
            this.occluderCertifiedCount = occluderCertifiedCount;
            this.occluderRejectedCount = occluderRejectedCount;
            this.depthGeneration = depthGeneration;
            this.viewRevision = viewRevision;
            this.worldRevision = worldRevision;
            this.visibilityGeneration = visibilityGeneration;
            this.optimizationCpuNanos = optimizationCpuNanos;
            this.fallbackReason = fallbackReason;
            this.coverage = coverage;
        }

        public String toJson() {
            return new StringBuilder(768)
                .append('{')
                .append("\"schema\":\"solum.patch5.cosmoforge_visibility/v1\",")
                .append("\"requested\":").append(requested).append(',')
                .append("\"actual\":").append(actual).append(',')
                .append("\"effective\":").append(effective).append(',')
                .append("\"healthy\":").append(healthy).append(',')
                .append("\"requestedMode\":\"").append(requestedMode.name()).append("\",")
                .append("\"actualMode\":\"").append(actualMode.name()).append("\",")
                .append("\"visibilityOwner\":\"COSMOFORGE_CONSERVATIVE_VIEW_PLUS_CARDINAL_PRE_SUBMISSION\",")
                .append("\"coverage\":\"").append(json(coverage)).append("\",")
                .append("\"testedClusters\":").append(testedClusters).append(',')
                .append("\"frustumHiddenClusters\":").append(frustumHiddenClusters).append(',')
                .append("\"occlusionHiddenClusters\":").append(occlusionHiddenClusters).append(',')
                .append("\"visibleClusters\":").append(visibleClusters).append(',')
                .append("\"uncertainClusters\":").append(uncertainClusters).append(',')
                .append("\"fallbackClusters\":").append(fallbackClusters).append(',')
                .append("\"candidateCommands\":").append(candidateCommands).append(',')
                .append("\"emittedCommands\":").append(emittedCommands).append(',')
                .append("\"commandsRemoved\":").append(commandsRemoved).append(',')
                .append("\"candidatePrimitives\":").append(candidatePrimitives).append(',')
                .append("\"emittedPrimitives\":").append(emittedPrimitives).append(',')
                .append("\"primitivesRemoved\":").append(primitivesRemoved).append(',')
                .append("\"counterEvidence\":\"EXACT_DECISION_CONTRACT_NATIVE_CARDINAL_REPORTED_SEPARATELY\",")
                .append("\"occluderCertifiedCount\":").append(occluderCertifiedCount).append(',')
                .append("\"occluderRejectedCount\":").append(occluderRejectedCount).append(',')
                .append("\"depthHzbStatus\":\"")
                    .append(depthGeneration >= 0L ? "CURRENT_CERTIFIED_DEPTH" : "UNAVAILABLE_UNCERTAIN_RENDER")
                    .append("\",")
                .append("\"depthGeneration\":").append(depthGeneration).append(',')
                .append("\"viewRevision\":").append(viewRevision).append(',')
                .append("\"worldRevision\":").append(worldRevision).append(',')
                .append("\"visibilityGeneration\":").append(visibilityGeneration).append(',')
                .append("\"optimizationCpuNanos\":").append(optimizationCpuNanos).append(',')
                .append("\"fallbackReason\":\"").append(json(fallbackReason)).append("\"")
                .append('}').toString();
        }
    }

    private final List<Cluster> clusters = new ArrayList<>();
    private final List<Classification> classifications = new ArrayList<>();
    private Mode requestedMode = Mode.SOURCE_CURRENT;
    private long authorityWorldRevision = 1L;
    private long visibilityGeneration;
    private Readback readback = emptyReadback();

    public static long deterministicClusterId(String cellId, int entityId,
            String clusterIdentity, String sourceOwner) {
        String value = safeIdentity(cellId) + '|' + entityId + '|'
            + safeIdentity(clusterIdentity) + '|' + safeIdentity(sourceOwner);
        long hash = 0xcbf29ce484222325L;
        for (int index = 0; index < value.length(); index++) {
            hash = (hash ^ value.charAt(index)) * 0x100000001b3L;
        }
        return hash == 0L ? 1L : hash;
    }

    public static boolean canUseAsOpaqueOccluder(OccluderCertification value) {
        return value == OccluderCertification.CERTIFIED_OPAQUE;
    }

    public void requestMode(Mode mode) {
        requestedMode = mode == null ? Mode.SOURCE_CURRENT : mode;
    }

    public Mode requestedMode() { return requestedMode; }

    public void replaceClusters(List<Cluster> authority, long worldRevision) {
        clusters.clear();
        classifications.clear();
        if (authority != null) clusters.addAll(authority);
        for (int index = 0; index < clusters.size(); index++) {
            classifications.add(Classification.LOCAL_SOURCE_FALLBACK);
        }
        authorityWorldRevision = worldRevision > 0L ? worldRevision
            : saturatedIncrement(authorityWorldRevision);
        visibilityGeneration = saturatedIncrement(visibilityGeneration);
    }

    public List<Cluster> clusters() { return Collections.unmodifiableList(clusters); }

    public Classification classification(int index) {
        if (index < 0 || index >= classifications.size()) {
            return Classification.LOCAL_SOURCE_FALLBACK;
        }
        return classifications.get(index);
    }

    public boolean render(int index) {
        Classification value = classification(index);
        return value != Classification.PROVEN_FRUSTUM_HIDDEN
            && value != Classification.PROVEN_OCCLUDED;
    }

    public Readback readback() { return readback; }

    public Readback evaluate(ViewState view) {
        long started = System.nanoTime();
        visibilityGeneration = saturatedIncrement(visibilityGeneration);
        boolean requested = requestedMode == Mode.COSMOFORGE_VISIBILITY_V1;
        if (!requested) {
            for (int index = 0; index < classifications.size(); index++) {
                classifications.set(index, Classification.VISIBLE);
            }
            long candidateCommands = 0L;
            long candidatePrimitives = 0L;
            for (Cluster cluster : clusters) {
                candidateCommands = saturatedAdd(candidateCommands,
                    Math.max(0L, cluster.candidateCommands));
                candidatePrimitives = saturatedAdd(candidatePrimitives,
                    Math.max(0L, cluster.candidatePrimitives));
            }
            readback = new Readback(requestedMode, Mode.SOURCE_CURRENT,
                false, true, false, true,
                0, 0, 0, clusters.size(), 0, 0,
                candidateCommands, candidateCommands, 0L,
                candidatePrimitives, candidatePrimitives, 0L,
                countCertified(), countRejected(), -1L,
                view == null ? 0L : view.viewRevision, authorityWorldRevision,
                visibilityGeneration, elapsed(started), "NONE",
                "PREPARED_MEADOW_SCENEXUS_CLUSTERS");
            return readback;
        }

        boolean viewValid = view != null && view.valid()
            && view.worldRevision == authorityWorldRevision;
        int tested = 0;
        int frustumHidden = 0;
        int occlusionHidden = 0;
        int visible = 0;
        int uncertain = 0;
        int fallback = 0;
        long candidateCommands = 0L;
        long emittedCommands = 0L;
        long candidatePrimitives = 0L;
        long emittedPrimitives = 0L;
        DepthEvidence depth = view == null ? null : view.depthEvidence;
        boolean depthUsable = depth != null && depth.available()
            && depth.certifiedOpaqueOnly() && depth.generation() >= 0L;
        for (int index = 0; index < clusters.size(); index++) {
            Cluster cluster = clusters.get(index);
            long commands = Math.max(0L, cluster.candidateCommands);
            long primitives = Math.max(0L, cluster.candidatePrimitives);
            candidateCommands = saturatedAdd(candidateCommands, commands);
            candidatePrimitives = saturatedAdd(candidatePrimitives, primitives);
            Classification classification;
            if (!cluster.supported() || !viewValid) {
                classification = Classification.LOCAL_SOURCE_FALLBACK;
                fallback++;
            } else {
                tested++;
                Classification frustum = classifyFrustum(cluster.worldBounds, view);
                if (frustum == Classification.PROVEN_FRUSTUM_HIDDEN) {
                    classification = frustum;
                    frustumHidden++;
                } else if (depthUsable && cluster.visibilityCapability
                        == VisibilityCapability.FRUSTUM_AND_CERTIFIED_DEPTH) {
                    OcclusionResult result = depth.classify(cluster, view);
                    if (result == OcclusionResult.PROVEN_OCCLUDED) {
                        classification = Classification.PROVEN_OCCLUDED;
                        occlusionHidden++;
                    } else if (result == OcclusionResult.VISIBLE) {
                        classification = Classification.VISIBLE;
                        visible++;
                    } else {
                        classification = Classification.UNCERTAIN_RENDER;
                        uncertain++;
                    }
                } else {
                    // No R24 current-depth/HZB contract: an in-frustum target may be occluded,
                    // therefore it is explicitly UNCERTAIN and must render.
                    classification = Classification.UNCERTAIN_RENDER;
                    uncertain++;
                }
            }
            classifications.set(index, classification);
            if (classification != Classification.PROVEN_FRUSTUM_HIDDEN
                    && classification != Classification.PROVEN_OCCLUDED) {
                emittedCommands = saturatedAdd(emittedCommands, commands);
                emittedPrimitives = saturatedAdd(emittedPrimitives, primitives);
            }
        }
        long removedCommands = Math.max(0L, candidateCommands - emittedCommands);
        long removedPrimitives = Math.max(0L, candidatePrimitives - emittedPrimitives);
        boolean actual = viewValid && tested > 0;
        boolean healthy = viewValid && classifications.size() == clusters.size();
        String reason = !viewValid ? "VIEW_OR_WORLD_REVISION_INVALID_LOCAL_SOURCE_FALLBACK"
            : tested == 0 ? "NO_SUPPORTED_CLUSTERS"
            : depthUsable ? "NONE" : "R24_DEPTH_HZB_UNAVAILABLE_UNCERTAIN_RENDER";
        readback = new Readback(requestedMode,
            actual ? Mode.COSMOFORGE_VISIBILITY_V1 : Mode.SOURCE_CURRENT,
            true, actual, actual && tested > 0, healthy,
            tested, frustumHidden, occlusionHidden, visible, uncertain, fallback,
            candidateCommands, emittedCommands, removedCommands,
            candidatePrimitives, emittedPrimitives, removedPrimitives,
            countCertified(), countRejected(), depthUsable ? depth.generation() : -1L,
            view == null ? 0L : view.viewRevision, authorityWorldRevision,
            visibilityGeneration, elapsed(started), reason,
            "PREPARED_MEADOW_SCENEXUS_CLUSTERS");
        return readback;
    }

    private int countCertified() {
        int count = 0;
        for (Cluster cluster : clusters) {
            if (canUseAsOpaqueOccluder(cluster.occluderCertification)) count++;
        }
        return count;
    }

    private int countRejected() { return clusters.size() - countCertified(); }

    private static Classification classifyFrustum(Bounds bounds, ViewState view) {
        boolean left = true;
        boolean right = true;
        boolean bottom = true;
        boolean top = true;
        boolean allPositiveW = true;
        boolean allInside = true;
        for (int corner = 0; corner < 8; corner++) {
            float x = bounds.centerX
                + ((corner & 1) == 0 ? -bounds.halfExtentX : bounds.halfExtentX);
            float y = bounds.centerY
                + ((corner & 2) == 0 ? -bounds.halfExtentY : bounds.halfExtentY);
            float z = bounds.centerZ
                + ((corner & 4) == 0 ? -bounds.halfExtentZ : bounds.halfExtentZ);
            double[] clip = project(view.viewMatrix, view.projectionMatrix, x, y, z);
            if (!finite(clip)) return Classification.UNCERTAIN_RENDER;
            double w = clip[3];
            if (!(w > 1.0e-6)) allPositiveW = false;
            left &= clip[0] < -w;
            right &= clip[0] > w;
            bottom &= clip[1] < -w;
            top &= clip[1] > w;
            allInside &= w > 1.0e-6 && clip[0] >= -w && clip[0] <= w
                && clip[1] >= -w && clip[1] <= w;
        }
        // Plane rejection is only accepted when all corners are in the positive homogeneous
        // domain. Near-plane/camera crossings remain UNCERTAIN -> RENDER.
        if (allPositiveW && (left || right || bottom || top)) {
            return Classification.PROVEN_FRUSTUM_HIDDEN;
        }
        return allInside ? Classification.VISIBLE : Classification.UNCERTAIN_RENDER;
    }

    private static double[] project(float[] view, double[] projection,
            float x, float y, float z) {
        double vx = view[0] * x + view[4] * y + view[8] * z + view[12];
        double vy = view[1] * x + view[5] * y + view[9] * z + view[13];
        double vz = view[2] * x + view[6] * y + view[10] * z + view[14];
        double vw = view[3] * x + view[7] * y + view[11] * z + view[15];
        return new double[] {
            projection[0] * vx + projection[4] * vy
                + projection[8] * vz + projection[12] * vw,
            projection[1] * vx + projection[5] * vy
                + projection[9] * vz + projection[13] * vw,
            projection[2] * vx + projection[6] * vy
                + projection[10] * vz + projection[14] * vw,
            projection[3] * vx + projection[7] * vy
                + projection[11] * vz + projection[15] * vw,
        };
    }

    private static Readback emptyReadback() {
        return new Readback(Mode.SOURCE_CURRENT, Mode.SOURCE_CURRENT,
            false, true, false, true,
            0, 0, 0, 0, 0, 0,
            0L, 0L, 0L, 0L, 0L, 0L,
            0, 0, -1L, 0L, 1L, 0L, 0L,
            "NONE", "PREPARED_MEADOW_SCENEXUS_CLUSTERS");
    }

    private static long saturatedIncrement(long value) {
        return value == Long.MAX_VALUE ? value : value + 1L;
    }

    private static long saturatedAdd(long a, long b) {
        if (b <= 0L) return a;
        return a > Long.MAX_VALUE - b ? Long.MAX_VALUE : a + b;
    }

    private static long elapsed(long started) {
        return Math.max(0L, System.nanoTime() - started);
    }

    private static String safeIdentity(String value) {
        return value == null ? "" : value.trim();
    }

    private static String json(String value) {
        return value == null ? "" : value.replace("\\", "\\\\")
            .replace("\"", "\\\"");
    }

    private static boolean finite(float... values) {
        if (values == null) return false;
        for (float value : values) if (!Float.isFinite(value)) return false;
        return true;
    }

    private static boolean finite(double... values) {
        if (values == null) return false;
        for (double value : values) if (!Double.isFinite(value)) return false;
        return true;
    }

    private static float[] copy16(float[] value) {
        return value == null || value.length != 16 ? null : value.clone();
    }

    private static double[] copy16(double[] value) {
        return value == null || value.length != 16 ? null : value.clone();
    }
}
