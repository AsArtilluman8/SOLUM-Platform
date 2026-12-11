package com.solum.engine.vfx;

import android.content.res.AssetManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Android asset/JSON boundary kept separate from the engine-neutral VFX contract. */
public final class SolumVfxContractLoader {
    private static final int MAX_CONTRACT_BYTES = 1024 * 1024;

    private SolumVfxContractLoader() { }

    public static SolumVfxContract load(AssetManager assets) throws Exception {
        if (assets == null) throw new IllegalArgumentException("vfx_asset_manager_missing");
        try (InputStream input = assets.open(SolumVfxContract.ASSET_PATH);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int count;
            int total = 0;
            while ((count = input.read(buffer)) != -1) {
                total += count;
                if (total > MAX_CONTRACT_BYTES) {
                    throw new IllegalArgumentException("vfx_contract_too_large");
                }
                output.write(buffer, 0, count);
            }
            return parse(
                new String(output.toByteArray(), StandardCharsets.UTF_8),
                new SolumVfxPackagedArtifactResolver.ArtifactSource() {
                    @Override
                    public InputStream open(String path) throws Exception {
                        return assets.open(path, AssetManager.ACCESS_STREAMING);
                    }
                });
        }
    }

    /**
     * Loads the optional VFX manifest without making the main Environment package depend on it.
     *
     * <p>Only ordinary load/parse exceptions are isolated. VM errors such as OOM are deliberately
     * not swallowed. The diagnostic contains no asset path or exception message.</p>
     */
    public static SolumVfxContract loadOrUnavailable(AssetManager assets) {
        try {
            return load(assets);
        } catch (Exception exception) {
            return SolumVfxContract.unavailable(
                "manifest_load_failed_" + safeExceptionClass(exception));
        }
    }

    public static SolumVfxContract parse(String jsonText) throws Exception {
        return parse(jsonText, null);
    }

    static SolumVfxContract parse(
            String jsonText,
            SolumVfxPackagedArtifactResolver.ArtifactSource artifactSource)
            throws Exception {
        JSONObject root = new JSONObject(jsonText);
        if (!"solum.p63_9.uds_weather_vfx_contract".equals(root.optString("schema", ""))) {
            throw new IllegalArgumentException("vfx_contract_schema_mismatch");
        }
        int schemaVersion = root.optInt("schemaVersion", 0);
        if (schemaVersion != 2 && schemaVersion != 3) {
            throw new IllegalArgumentException("vfx_contract_version_unsupported");
        }
        String manifestStatus = root.optString("status", "").trim();
        if (!"PROVENANCE_CURRENT_RUNTIME_FAIL_CLOSED".equals(manifestStatus)
                && !"RUNTIME_EXECUTABLE_VERIFIED".equals(manifestStatus)) {
            throw new IllegalArgumentException("vfx_contract_manifest_status_invalid");
        }
        JSONObject sourceGate = root.optJSONObject("sourceGate");
        if (sourceGate == null) {
            throw new IllegalArgumentException("vfx_contract_source_gate_missing");
        }
        String sourceGateStatus = sourceGate.optString("status", "").trim();
        String sourceGateSha256 =
            sourceGate.optString("sha256", "").trim().toLowerCase();
        if (!"PASS".equals(sourceGateStatus)
                || !SolumVfxContract.isSha256(sourceGateSha256)) {
            throw new IllegalArgumentException("vfx_contract_source_gate_invalid");
        }
        JSONObject runtime = root.optJSONObject("runtime");
        if (runtime == null
                || !"SolumVfxRuntime".equals(runtime.optString("owner", "").trim())) {
            throw new IllegalArgumentException("vfx_contract_runtime_owner_invalid");
        }
        String manifestBackend = runtime.optString("backend", "").trim();
        if (manifestBackend.isEmpty()) {
            throw new IllegalArgumentException("vfx_contract_runtime_backend_missing");
        }
        JSONArray items = root.optJSONArray("systems");
        if (items == null || items.length() == 0) {
            throw new IllegalArgumentException("vfx_contract_systems_missing");
        }
        Map<String, SolumVfxContract.SystemDefinition> systems = new LinkedHashMap<>();
        boolean anyExecutable = false;
        for (int index = 0; index < items.length(); index++) {
            JSONObject item = items.optJSONObject(index);
            if (item == null) throw new IllegalArgumentException("vfx_contract_system_invalid_" + index);
            String id = item.optString("id", "").trim();
            String sourceKind = item.optString("kind", "").trim();
            String provenanceKind = item.optString("provenanceKind", "").trim();
            String sourceRelativePath = item.optString("sourceRelativePath", "").trim();
            String sourceSha256 = item.optString("sourceSha256", "").trim().toLowerCase();
            String evidenceContractSha256 =
                item.optString("evidenceContractSha256", "").trim().toLowerCase();
            String evidenceContractStatus =
                item.optString("evidenceContractStatus", "").trim();
            String dependencyClosureStatus =
                item.optString("dependencyClosureStatus", "").trim();
            String runtimeReachability =
                item.optString("runtimeReachability", "").trim();
            String runtimeConsumer = item.optString("runtimeConsumer", "").trim();
            String runtimeMappingId = item.optString("runtimeMappingId", "").trim();
            String runtimeMappingPath =
                item.optString("runtimeMappingPath", "").trim();
            String runtimeMappingSha256 =
                item.optString("runtimeMappingSha256", "").trim().toLowerCase();
            String backendId = item.optString("backendId", "").trim();
            String resourceManifestPath =
                item.optString("resourceManifestPath", "").trim();
            String resourceManifestSha256 =
                item.optString("resourceManifestSha256", "").trim().toLowerCase();
            String runtimeStatus = item.optString("runtimeStatus", "").trim();
            String blocker = item.optString("blocker", "").trim();
            if (id.isEmpty() || systems.containsKey(id)) {
                throw new IllegalArgumentException("vfx_contract_system_id_invalid_" + id);
            }
            if (sourceKind.isEmpty()
                    || provenanceKind.isEmpty()
                    || sourceRelativePath.isEmpty()
                    || evidenceContractStatus.isEmpty()
                    || dependencyClosureStatus.isEmpty()
                    || runtimeReachability.isEmpty()
                    || runtimeConsumer.isEmpty()
                    || runtimeStatus.isEmpty()) {
                throw new IllegalArgumentException("vfx_contract_system_fields_missing_" + id);
            }
            if (!isCanonicalRelativePath(sourceRelativePath)) {
                throw new IllegalArgumentException(
                    "vfx_contract_source_path_invalid_" + id);
            }
            validateConsumer(sourceKind, runtimeConsumer, id);
            if (!SolumVfxContract.isSha256(sourceSha256)) {
                throw new IllegalArgumentException("vfx_contract_source_hash_invalid_" + id);
            }
            if (!SolumVfxContract.isSha256(evidenceContractSha256)) {
                throw new IllegalArgumentException("vfx_contract_evidence_hash_invalid_" + id);
            }
            if (!item.has("filamentExecutable")
                    || !(item.get("filamentExecutable") instanceof Boolean)) {
                throw new IllegalArgumentException(
                    "vfx_contract_executable_boolean_invalid_" + id);
            }
            boolean executable = item.getBoolean("filamentExecutable");
            SolumVfxPackagedArtifactResolver.VerifiedArtifactSet artifactProof = null;
            if (executable) {
                validateExecutable(
                    id,
                    sourceKind,
                    evidenceContractStatus,
                    dependencyClosureStatus,
                    runtimeReachability,
                    runtimeConsumer,
                    runtimeMappingId,
                    runtimeMappingPath,
                    runtimeMappingSha256,
                    backendId,
                    resourceManifestPath,
                    resourceManifestSha256,
                    runtimeStatus,
                    blocker,
                    manifestBackend);
                if (schemaVersion != 3) {
                    throw new IllegalArgumentException(
                        "vfx_contract_v2_executable_not_supported_" + id);
                }
                artifactProof = verifyExecutableArtifacts(
                    item,
                    id,
                    runtimeMappingId,
                    runtimeMappingPath,
                    runtimeMappingSha256,
                    backendId,
                    resourceManifestPath,
                    resourceManifestSha256,
                    artifactSource);
                anyExecutable = true;
            } else if (blocker.isEmpty()) {
                throw new IllegalArgumentException(
                    "vfx_contract_fail_closed_blocker_missing_" + id);
            }
            systems.put(id, new SolumVfxContract.SystemDefinition(
                id,
                sourceKind,
                provenanceKind,
                sourceRelativePath,
                sourceSha256,
                evidenceContractSha256,
                evidenceContractStatus,
                dependencyClosureStatus,
                runtimeReachability,
                runtimeConsumer,
                runtimeMappingId,
                runtimeMappingPath,
                runtimeMappingSha256,
                backendId,
                resourceManifestPath,
                resourceManifestSha256,
                runtimeStatus,
                blocker,
                executable,
                artifactProof));
        }
        if (anyExecutable
                != "RUNTIME_EXECUTABLE_VERIFIED".equals(manifestStatus)) {
            throw new IllegalArgumentException(
                "vfx_contract_manifest_executable_status_mismatch");
        }
        if (!anyExecutable && !"UNBOUND".equals(manifestBackend)) {
            throw new IllegalArgumentException(
                "vfx_contract_fail_closed_backend_must_be_unbound");
        }
        return SolumVfxContract.manifestValidated(
            systems, manifestStatus, sourceGateStatus, sourceGateSha256);
    }

    private static void validateConsumer(
            String sourceKind,
            String runtimeConsumer,
            String id) {
        if ("NiagaraSystem".equals(sourceKind)) {
            if (!SolumVfxContract.PARTICLE_BACKEND_CONSUMER.equals(runtimeConsumer)) {
                throw new IllegalArgumentException(
                    "vfx_contract_niagara_consumer_invalid_" + id);
            }
            return;
        }
        if ("MaterialFunction".equals(sourceKind)) {
            if (!SolumVfxContract.SURFACE_MATERIAL_CONSUMER.equals(runtimeConsumer)) {
                throw new IllegalArgumentException(
                    "vfx_contract_material_consumer_invalid_" + id);
            }
            return;
        }
        throw new IllegalArgumentException("vfx_contract_source_kind_invalid_" + id);
    }

    private static void validateExecutable(
            String id,
            String sourceKind,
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
            String manifestBackend) {
        if (!"NiagaraSystem".equals(sourceKind)
                || !SolumVfxContract.PARTICLE_BACKEND_CONSUMER.equals(runtimeConsumer)) {
            throw new IllegalArgumentException(
                "vfx_contract_executable_consumer_invalid_" + id);
        }
        if (!"VERIFIED".equals(evidenceContractStatus)
                || !"COMPLETE".equals(dependencyClosureStatus)
                || !"REQUESTED".equals(runtimeReachability)
                || !"EXECUTABLE_VERIFIED".equals(runtimeStatus)) {
            throw new IllegalArgumentException(
                "vfx_contract_executable_evidence_incomplete_" + id);
        }
        if (runtimeMappingId.isEmpty()
                || !isCanonicalRelativePath(runtimeMappingPath)
                || !SolumVfxContract.isSha256(runtimeMappingSha256)
                || backendId.isEmpty()
                || "UNBOUND".equals(backendId)
                || "RELEASED".equals(backendId)
                || "UNNAMED".equals(backendId)
                || !backendId.equals(manifestBackend)
                || !isCanonicalRelativePath(resourceManifestPath)
                || !SolumVfxContract.isSha256(resourceManifestSha256)) {
            throw new IllegalArgumentException(
                "vfx_contract_executable_runtime_proof_missing_" + id);
        }
        if (!blocker.isEmpty()) {
            throw new IllegalArgumentException(
                "vfx_contract_executable_has_blocker_" + id);
        }
    }

    private static SolumVfxPackagedArtifactResolver.VerifiedArtifactSet
            verifyExecutableArtifacts(
                JSONObject item,
                String id,
                String runtimeMappingId,
                String runtimeMappingPath,
                String runtimeMappingSha256,
                String backendId,
                String resourceManifestPath,
                String resourceManifestSha256,
                SolumVfxPackagedArtifactResolver.ArtifactSource artifactSource)
                throws Exception {
        if (artifactSource == null) {
            throw new IllegalArgumentException(
                "vfx_contract_executable_artifact_source_missing_" + id);
        }
        JSONArray declarations = item.optJSONArray("packagedArtifacts");
        if (declarations == null || declarations.length() == 0) {
            throw new IllegalArgumentException(
                "vfx_contract_packaged_artifacts_missing_" + id);
        }
        List<SolumVfxPackagedArtifactResolver.Requirement> requirements =
            new ArrayList<>();
        for (int index = 0; index < declarations.length(); index++) {
            JSONObject declaration = declarations.optJSONObject(index);
            if (declaration == null) {
                throw new IllegalArgumentException(
                    "vfx_contract_packaged_artifact_invalid_" + id);
            }
            requirements.add(new SolumVfxPackagedArtifactResolver.Requirement(
                declaration.optString("role", ""),
                declaration.optString("path", ""),
                declaration.optInt("byteLength", -1),
                declaration.optString("sha256", "")));
        }
        SolumVfxPackagedArtifactResolver.VerifiedArtifactSet proof =
            SolumVfxPackagedArtifactResolver.verify(requirements, artifactSource);
        SolumVfxPackagedArtifactResolver.VerifiedArtifact mappingArtifact =
            proof.findPath(runtimeMappingPath);
        SolumVfxPackagedArtifactResolver.VerifiedArtifact manifestArtifact =
            proof.findPath(resourceManifestPath);
        if (mappingArtifact == null
                || manifestArtifact == null
                || !runtimeMappingSha256.equals(mappingArtifact.sha256)
                || !resourceManifestSha256.equals(manifestArtifact.sha256)) {
            throw new IllegalArgumentException(
                "vfx_contract_artifact_binding_missing_" + id);
        }

        JSONObject mapping = new JSONObject(
            new String(mappingArtifact.copyBytes(), StandardCharsets.UTF_8));
        JSONObject mappingManifest = mapping.optJSONObject("resourceManifest");
        if (!"solum.vfx.runtime_mapping/v1".equals(mapping.optString("schema", ""))
                || mapping.optInt("schemaVersion", 0) != 1
                || !id.equals(mapping.optString("systemId", ""))
                || !runtimeMappingId.equals(mapping.optString("runtimeMappingId", ""))
                || !backendId.equals(mapping.optString("backendId", ""))
                || mappingManifest == null
                || !resourceManifestPath.equals(
                    mappingManifest.optString("path", ""))
                || !resourceManifestSha256.equals(
                    mappingManifest.optString("sha256", "").toLowerCase())) {
            throw new IllegalArgumentException(
                "vfx_contract_runtime_mapping_binding_invalid_" + id);
        }

        JSONObject manifest = new JSONObject(
            new String(manifestArtifact.copyBytes(), StandardCharsets.UTF_8));
        JSONArray resources = manifest.optJSONArray("resources");
        if (!"solum.vfx.resource_manifest/v1".equals(
                    manifest.optString("schema", ""))
                || manifest.optInt("schemaVersion", 0) != 1
                || !id.equals(manifest.optString("systemId", ""))
                || !backendId.equals(manifest.optString("backendId", ""))
                || resources == null) {
            throw new IllegalArgumentException(
                "vfx_contract_resource_manifest_binding_invalid_" + id);
        }
        Set<String> expectedResources = new HashSet<>();
        for (SolumVfxPackagedArtifactResolver.Requirement requirement : requirements) {
            if (SolumVfxPackagedArtifactResolver.FILAMENT_MATERIAL.equals(
                    requirement.role)
                    || SolumVfxPackagedArtifactResolver.TEXTURE_ATLAS.equals(
                        requirement.role)) {
                expectedResources.add(artifactIdentity(requirement));
            }
        }
        Set<String> actualResources = new HashSet<>();
        for (int index = 0; index < resources.length(); index++) {
            JSONObject resource = resources.optJSONObject(index);
            if (resource == null) {
                throw new IllegalArgumentException(
                    "vfx_contract_resource_manifest_entry_invalid_" + id);
            }
            SolumVfxPackagedArtifactResolver.Requirement requirement =
                new SolumVfxPackagedArtifactResolver.Requirement(
                    resource.optString("role", ""),
                    resource.optString("path", ""),
                    resource.optInt("byteLength", -1),
                    resource.optString("sha256", ""));
            if (!actualResources.add(artifactIdentity(requirement))) {
                throw new IllegalArgumentException(
                    "vfx_contract_resource_manifest_duplicate_" + id);
            }
        }
        if (!expectedResources.equals(actualResources)) {
            throw new IllegalArgumentException(
                "vfx_contract_resource_manifest_set_mismatch_" + id);
        }
        return proof;
    }

    private static String artifactIdentity(
            SolumVfxPackagedArtifactResolver.Requirement requirement) {
        return requirement.role + "\u0000"
            + requirement.path + "\u0000"
            + requirement.byteLength + "\u0000"
            + requirement.sha256;
    }

    private static String safeExceptionClass(Exception exception) {
        String name = exception == null
            ? "UnknownException" : exception.getClass().getSimpleName();
        if (name == null || name.trim().isEmpty()) return "UnknownException";
        return name.trim().replaceAll("[^A-Za-z0-9_]", "_");
    }

    private static boolean isCanonicalRelativePath(String value) {
        if (value == null || value.isEmpty()
                || value.startsWith("/")
                || value.startsWith("\\")
                || value.contains("\\")
                || value.contains("\u0000")) {
            return false;
        }
        String[] parts = value.split("/");
        for (String part : parts) {
            if (part.isEmpty() || ".".equals(part) || "..".equals(part)) return false;
        }
        return true;
    }
}
