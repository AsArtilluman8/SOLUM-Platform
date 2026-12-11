package com.solum.engine.runtime.tessera;

import com.solum.engine.runtime.renderexperiments.PerfV3TechnologyRegistry;

/**
 * Fail-closed Tessera V3 orchestration authority.
 *
 * <p>It observes current world revisions and accepted technology lifecycle state. It never treats
 * camera intent as visibility truth, never authorizes final-colour reuse, and cannot activate a
 * planned or merely packaged experiment. Actual renderer adapters remain separate owners.</p>
 */
public final class TesseraReactiveWorldGovernor {
    public static final String SCHEMA = "solum.tessera_reactive_world_governor/v1";
    private static final PerfV3TechnologyRegistry.Technology[] TECHNOLOGIES =
        PerfV3TechnologyRegistry.Technology.values();

    public enum Profile { REFERENCE, QUALITY, BALANCED, PERFORMANCE, ADAPTIVE, CUSTOM }

    public static final long DIRTY_CAMERA = 1L << 0;
    public static final long DIRTY_CHARACTER = 1L << 1;
    public static final long DIRTY_VEGETATION = 1L << 2;
    public static final long DIRTY_ENVIRONMENT = 1L << 3;
    public static final long DIRTY_POST = 1L << 4;
    public static final long DIRTY_INDIRECT = 1L << 5;
    public static final long DIRTY_CLOUD_DENSITY = 1L << 6;
    public static final long DIRTY_CLOUD_LIGHTING = 1L << 7;
    public static final long DIRTY_CLOUD_COMPOSITE = 1L << 8;
    public static final long DIRTY_VFX = 1L << 9;
    public static final long DIRTY_WATER = 1L << 10;
    public static final long DIRTY_TERRAIN = 1L << 11;
    public static final long DIRTY_DESTRUCTION = 1L << 12;
    public static final long DIRTY_CAMERA_CUT = 1L << 13;

    public static final class Input {
        public long presentedFrame;
        public long cameraKey;
        public long characterPoseKey;
        public long vegetationKey;
        public long environmentRevision;
        public long postRevision;
        public long indirectRevision;
        public long cloudDensityRevision;
        public long cloudLightingRevision;
        public long cloudCompositeRevision;
        public long vfxRevision;
        public long waterRevision;
        public long terrainRevision;
        public long destructionRevision;
        public boolean currentVisibilityValid;
        public boolean currentDepthValid;
        public boolean cameraCut;
        public boolean cameraIntentAvailable;
        public long cameraIntentPrefetchKey;
    }

    public static final class Snapshot {
        public final Profile profileRequested;
        public final Profile profileActual;
        public final long dirtyMask;
        public final long acceptedModuleMask;
        public final long activeModuleMask;
        public final long presentedFramesObserved;
        public final long invalidationCount;
        public final boolean currentVisibilityRequired;
        public final boolean currentDepthRequired;
        public final boolean finalColorReuseAllowed;
        public final boolean cameraIntentUsedForPrefetch;
        public final boolean surfaceCacheReuseAllowed;
        public final boolean cloudWorldCacheReuseAllowed;
        public final String transitionReason;
        public final String fallbackReason;

        Snapshot(Profile requested, Profile actual, long dirtyMask,
                long acceptedModuleMask, long activeModuleMask,
                long presentedFramesObserved, long invalidationCount,
                boolean cameraIntentUsedForPrefetch,
                boolean surfaceCacheReuseAllowed,
                boolean cloudWorldCacheReuseAllowed,
                String transitionReason, String fallbackReason) {
            profileRequested = requested;
            profileActual = actual;
            this.dirtyMask = dirtyMask;
            this.acceptedModuleMask = acceptedModuleMask;
            this.activeModuleMask = activeModuleMask;
            this.presentedFramesObserved = presentedFramesObserved;
            this.invalidationCount = invalidationCount;
            currentVisibilityRequired = true;
            currentDepthRequired = true;
            finalColorReuseAllowed = false;
            this.cameraIntentUsedForPrefetch = cameraIntentUsedForPrefetch;
            this.surfaceCacheReuseAllowed = surfaceCacheReuseAllowed;
            this.cloudWorldCacheReuseAllowed = cloudWorldCacheReuseAllowed;
            this.transitionReason = safe(transitionReason);
            this.fallbackReason = safe(fallbackReason);
        }
    }

    private Profile profileRequested = Profile.REFERENCE;
    private Profile profileActual = Profile.REFERENCE;
    private final Input last = new Input();
    private boolean hasLast;
    private long dirtyMask = -1L;
    private long acceptedModuleMask;
    private long acceptedRegistryRevision = Long.MIN_VALUE;
    private long activeModuleMask;
    private long presentedFramesObserved;
    private long invalidationCount;
    private boolean cameraIntentUsedForPrefetch;
    private boolean surfaceCacheReuseAllowed;
    private boolean cloudWorldCacheReuseAllowed;
    private String transitionReason = "created_observe_only";
    private String fallbackReason = "all_modules_fail_closed_until_accepted";

    public synchronized void requestProfile(Profile requested, String reason) {
        profileRequested = requested == null ? Profile.REFERENCE : requested;
        transitionReason = "profile_requested_" + safe(reason);
    }

    public synchronized void observe(
            Input input, PerfV3TechnologyRegistry registry) {
        if (input == null || registry == null || !input.currentVisibilityValid
                || !input.currentDepthValid || input.presentedFrame <= 0L) {
            activeModuleMask = 0L;
            profileActual = Profile.REFERENCE;
            surfaceCacheReuseAllowed = false;
            cloudWorldCacheReuseAllowed = false;
            fallbackReason = "current_visibility_or_depth_truth_missing";
            transitionReason = "fail_closed_invalid_input";
            return;
        }
        dirtyMask = hasLast ? changes(last, input) : -1L;
        if (dirtyMask != 0L) invalidationCount++;
        long registryRevision = registry.revision();
        if (registryRevision != acceptedRegistryRevision) {
            acceptedModuleMask = acceptedMask(registry);
            acceptedRegistryRevision = registryRevision;
        }
        // This owner only authorizes lifecycle-accepted adapters. Actual adapters still have to
        // report active independently; until they are wired, requested and active remain zero.
        activeModuleMask = 0L;
        profileActual = Profile.REFERENCE;
        cameraIntentUsedForPrefetch = input.cameraIntentAvailable
            && input.cameraIntentPrefetchKey != 0L;
        surfaceCacheReuseAllowed = moduleAccepted(
            PerfV3TechnologyRegistry.Technology.T5_TESSERA_SURFACE_CACHE_V2)
            && (dirtyMask & (DIRTY_CAMERA_CUT | DIRTY_CHARACTER | DIRTY_VEGETATION
                | DIRTY_ENVIRONMENT | DIRTY_POST | DIRTY_INDIRECT
                | DIRTY_DESTRUCTION)) == 0L;
        cloudWorldCacheReuseAllowed = moduleAccepted(
            PerfV3TechnologyRegistry.Technology.T7_UDS_CLOUD_WORLD_CACHE)
            && (dirtyMask & (DIRTY_CLOUD_DENSITY | DIRTY_CLOUD_LIGHTING
                | DIRTY_ENVIRONMENT | DIRTY_CAMERA_CUT)) == 0L;
        fallbackReason = acceptedModuleMask == 0L
            ? "all_modules_fail_closed_until_accepted"
            : "accepted_modules_require_runtime_adapter_readback";
        transitionReason = dirtyMask == 0L
            ? "stable_current_world_observed" : "current_world_revision_changed";
        copy(last, input);
        hasLast = true;
        presentedFramesObserved++;
    }

    public synchronized Snapshot snapshot() {
        return new Snapshot(profileRequested, profileActual, dirtyMask,
            acceptedModuleMask, activeModuleMask, presentedFramesObserved,
            invalidationCount, cameraIntentUsedForPrefetch,
            surfaceCacheReuseAllowed, cloudWorldCacheReuseAllowed,
            transitionReason, fallbackReason);
    }

    public synchronized String toJson() {
        Snapshot value = snapshot();
        return "{\"schema\":\"" + SCHEMA + "\","
            + "\"profileRequested\":\"" + value.profileRequested.name() + "\","
            + "\"profileActual\":\"" + value.profileActual.name() + "\","
            + "\"dirtyMask\":" + value.dirtyMask + ','
            + "\"acceptedModuleMask\":" + value.acceptedModuleMask + ','
            + "\"activeModuleMask\":" + value.activeModuleMask + ','
            + "\"presentedFramesObserved\":" + value.presentedFramesObserved + ','
            + "\"invalidationCount\":" + value.invalidationCount + ','
            + "\"currentVisibilityRequired\":true,"
            + "\"currentDepthRequired\":true,"
            + "\"finalColorReuseAllowed\":false,"
            + "\"cameraIntentAuthority\":\"PREFETCH_ONLY_NEVER_VISIBILITY\","
            + "\"cameraIntentUsedForPrefetch\":"
                + value.cameraIntentUsedForPrefetch + ','
            + "\"surfaceCacheReuseAllowed\":"
                + value.surfaceCacheReuseAllowed + ','
            + "\"cloudWorldCacheReuseAllowed\":"
                + value.cloudWorldCacheReuseAllowed + ','
            + "\"transitionReason\":\"" + escape(value.transitionReason) + "\","
            + "\"fallbackReason\":\"" + escape(value.fallbackReason) + "\"}";
    }

    private boolean moduleAccepted(PerfV3TechnologyRegistry.Technology technology) {
        return (acceptedModuleMask & bit(technology)) != 0L;
    }

    private static long acceptedMask(PerfV3TechnologyRegistry registry) {
        long result = 0L;
        for (PerfV3TechnologyRegistry.Technology technology : TECHNOLOGIES) {
            if (technology
                    == PerfV3TechnologyRegistry.Technology.G0_MEASUREMENT_INTEGRITY) {
                continue;
            }
            PerfV3TechnologyRegistry.Status status = registry.get(technology).status;
            if (status == PerfV3TechnologyRegistry.Status.ACCEPTED_INDIVIDUAL
                    || status == PerfV3TechnologyRegistry.Status.ACCEPTED_COMBINATION) {
                result |= bit(technology);
            }
        }
        return result;
    }

    private static long bit(PerfV3TechnologyRegistry.Technology technology) {
        return 1L << technology.ordinal();
    }

    private static long changes(Input old, Input now) {
        long result = 0L;
        if (old.cameraKey != now.cameraKey) result |= DIRTY_CAMERA;
        if (old.characterPoseKey != now.characterPoseKey) result |= DIRTY_CHARACTER;
        if (old.vegetationKey != now.vegetationKey) result |= DIRTY_VEGETATION;
        if (old.environmentRevision != now.environmentRevision) result |= DIRTY_ENVIRONMENT;
        if (old.postRevision != now.postRevision) result |= DIRTY_POST;
        if (old.indirectRevision != now.indirectRevision) result |= DIRTY_INDIRECT;
        if (old.cloudDensityRevision != now.cloudDensityRevision) result |= DIRTY_CLOUD_DENSITY;
        if (old.cloudLightingRevision != now.cloudLightingRevision) result |= DIRTY_CLOUD_LIGHTING;
        if (old.cloudCompositeRevision != now.cloudCompositeRevision) result |= DIRTY_CLOUD_COMPOSITE;
        if (old.vfxRevision != now.vfxRevision) result |= DIRTY_VFX;
        if (old.waterRevision != now.waterRevision) result |= DIRTY_WATER;
        if (old.terrainRevision != now.terrainRevision) result |= DIRTY_TERRAIN;
        if (old.destructionRevision != now.destructionRevision) result |= DIRTY_DESTRUCTION;
        if (now.cameraCut) result |= DIRTY_CAMERA_CUT;
        return result;
    }

    private static void copy(Input out, Input in) {
        out.presentedFrame = in.presentedFrame;
        out.cameraKey = in.cameraKey;
        out.characterPoseKey = in.characterPoseKey;
        out.vegetationKey = in.vegetationKey;
        out.environmentRevision = in.environmentRevision;
        out.postRevision = in.postRevision;
        out.indirectRevision = in.indirectRevision;
        out.cloudDensityRevision = in.cloudDensityRevision;
        out.cloudLightingRevision = in.cloudLightingRevision;
        out.cloudCompositeRevision = in.cloudCompositeRevision;
        out.vfxRevision = in.vfxRevision;
        out.waterRevision = in.waterRevision;
        out.terrainRevision = in.terrainRevision;
        out.destructionRevision = in.destructionRevision;
        out.currentVisibilityValid = in.currentVisibilityValid;
        out.currentDepthValid = in.currentDepthValid;
        out.cameraCut = in.cameraCut;
        out.cameraIntentAvailable = in.cameraIntentAvailable;
        out.cameraIntentPrefetchKey = in.cameraIntentPrefetchKey;
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty() ? "unspecified" : value.trim();
    }

    private static String escape(String value) {
        return safe(value).replace("\\", "\\\\").replace("\"", "\\\"")
            .replace("\n", "\\n").replace("\r", "\\r");
    }
}
