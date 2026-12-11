package com.solum.engine.vfx;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Runtime capability contract for SOLUM VFX.
 *
 * <p>The source system name or a decoded asset hash is not sufficient to make a renderer
 * executable. A system is dispatchable only when its contract explicitly declares a verified
 * Filament implementation. Missing or partial evidence therefore fails closed.</p>
 */
public final class SolumVfxContract {
    public static final String ASSET_PATH = "env/p63/P63_9_UDS_WEATHER_VFX_CONTRACT.json";
    public static final String PARTICLE_BACKEND_CONSUMER = "PARTICLE_BACKEND";
    public static final String SURFACE_MATERIAL_CONSUMER = "SURFACE_MATERIAL";

    public static final class SystemDefinition {
        public final String id;
        public final String sourceKind;
        public final String provenanceKind;
        public final String sourceRelativePath;
        public final String sourceSha256;
        public final String evidenceContractSha256;
        public final String evidenceContractStatus;
        public final String dependencyClosureStatus;
        public final String runtimeReachability;
        public final String runtimeConsumer;
        public final String runtimeMappingId;
        public final String runtimeMappingPath;
        public final String runtimeMappingSha256;
        public final String backendId;
        public final String resourceManifestPath;
        public final String resourceManifestSha256;
        public final String runtimeStatus;
        public final String blocker;
        public final boolean filamentExecutable;
        private final SolumVfxPackagedArtifactResolver.VerifiedArtifactSet artifactProof;

        SystemDefinition(
                String id,
                String sourceKind,
                String provenanceKind,
                String sourceRelativePath,
                String sourceSha256,
                String evidenceContractSha256,
                String evidenceContractStatus,
                String dependencyClosureStatus,
                String runtimeReachability,
                String runtimeConsumer,
                String runtimeMappingId,
                String runtimeMappingPath,
                String runtimeMappingSha256,
                String backendId,
                String resourceManifestPath,
                String resourceManifestSha256,
                String runtimeStatus,
                String blocker,
                boolean filamentExecutable,
                SolumVfxPackagedArtifactResolver.VerifiedArtifactSet artifactProof) {
            this.id = id;
            this.sourceKind = sourceKind;
            this.provenanceKind = provenanceKind;
            this.sourceRelativePath = sourceRelativePath;
            this.sourceSha256 = sourceSha256;
            this.evidenceContractSha256 = evidenceContractSha256;
            this.evidenceContractStatus = evidenceContractStatus;
            this.dependencyClosureStatus = dependencyClosureStatus;
            this.runtimeReachability = runtimeReachability;
            this.runtimeConsumer = runtimeConsumer;
            this.runtimeMappingId = runtimeMappingId;
            this.runtimeMappingPath = runtimeMappingPath;
            this.runtimeMappingSha256 = runtimeMappingSha256;
            this.backendId = backendId;
            this.resourceManifestPath = resourceManifestPath;
            this.resourceManifestSha256 = resourceManifestSha256;
            this.runtimeStatus = runtimeStatus;
            this.blocker = blocker;
            this.filamentExecutable = filamentExecutable;
            this.artifactProof = artifactProof;
        }

        public boolean isDispatchable() {
            if (!filamentExecutable
                    || artifactProof == null
                    || !artifactProof.isVerified()) {
                return false;
            }
            SolumVfxPackagedArtifactResolver.VerifiedArtifact mapping =
                artifactProof.findPath(runtimeMappingPath);
            SolumVfxPackagedArtifactResolver.VerifiedArtifact resources =
                artifactProof.findPath(resourceManifestPath);
            return mapping != null
                && resources != null
                && SolumVfxPackagedArtifactResolver.RUNTIME_MAPPING.equals(mapping.role)
                && SolumVfxPackagedArtifactResolver.RESOURCE_MANIFEST.equals(resources.role)
                && runtimeMappingSha256.equals(mapping.sha256)
                && resourceManifestSha256.equals(resources.sha256);
        }

        public String artifactProofSha256() {
            return artifactProof == null ? "" : artifactProof.proofSha256();
        }

        /** Returns a defensive copy only after the loader verified the complete artifact set. */
        public byte[] copyVerifiedArtifact(String path) {
            if (!isDispatchable() || path == null) return null;
            SolumVfxPackagedArtifactResolver.VerifiedArtifact artifact =
                artifactProof.findPath(path);
            return artifact == null ? null : artifact.copyBytes();
        }

        /** A runtime role is unambiguous only when exactly one verified artifact owns it. */
        public byte[] copySingleVerifiedArtifactByRole(String role) {
            if (!isDispatchable() || role == null) return null;
            java.util.List<SolumVfxPackagedArtifactResolver.VerifiedArtifact> artifacts =
                artifactProof.findRole(role);
            return artifacts.size() == 1 ? artifacts.get(0).copyBytes() : null;
        }
    }

    private final Map<String, SystemDefinition> systems;
    private final String status;
    private final String failureReason;
    private final String manifestStatus;
    private final String sourceGateStatus;
    private final String sourceGateSha256;

    private SolumVfxContract(
            Map<String, SystemDefinition> systems,
            String status,
            String failureReason,
            String manifestStatus,
            String sourceGateStatus,
            String sourceGateSha256) {
        this.systems = Collections.unmodifiableMap(new LinkedHashMap<>(systems));
        this.status = status;
        this.failureReason = failureReason;
        this.manifestStatus = manifestStatus;
        this.sourceGateStatus = sourceGateStatus;
        this.sourceGateSha256 = sourceGateSha256;
    }

    static SolumVfxContract manifestValidated(
            Map<String, SystemDefinition> systems,
            String manifestStatus,
            String sourceGateStatus,
            String sourceGateSha256) {
        if (systems == null || systems.isEmpty()) {
            throw new IllegalArgumentException("vfx_contract_systems_missing");
        }
        return new SolumVfxContract(
            systems,
            "RUNTIME_EXECUTABLE_VERIFIED".equals(manifestStatus)
                ? "RUNTIME_EXECUTABLE_VERIFIED"
                : "MANIFEST_VALIDATED_FAIL_CLOSED",
            "",
            manifestStatus,
            sourceGateStatus,
            sourceGateSha256);
    }

    public static SolumVfxContract unavailable(String reason) {
        String safeReason = reason == null || reason.trim().isEmpty()
            ? "unknown" : reason.trim();
        return new SolumVfxContract(
            Collections.<String, SystemDefinition>emptyMap(),
            "UNAVAILABLE",
            safeReason,
            "UNAVAILABLE",
            "UNAVAILABLE",
            "");
    }

    public SystemDefinition find(String id) {
        return id == null ? null : systems.get(id);
    }

    public SystemDefinition findParticleSystem(String id) {
        SystemDefinition definition = find(id);
        if (definition == null
                || !"NiagaraSystem".equals(definition.sourceKind)
                || !PARTICLE_BACKEND_CONSUMER.equals(definition.runtimeConsumer)) {
            return null;
        }
        return definition;
    }

    public int systemCount() {
        return systems.size();
    }

    public String getStatus() {
        return status;
    }

    public String getFailureReason() {
        return failureReason;
    }

    public String getManifestStatus() {
        return manifestStatus;
    }

    public String getSourceGateStatus() {
        return sourceGateStatus;
    }

    public String getSourceGateSha256() {
        return sourceGateSha256;
    }

    static boolean isSha256(String value) {
        if (value == null) return false;
        if (value.length() != 64) return false;
        for (int index = 0; index < value.length(); index++) {
            char c = value.charAt(index);
            if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
        }
        return true;
    }
}
