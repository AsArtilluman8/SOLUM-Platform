package com.solum.engine.vfx;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * One-shot proof that a VFX declaration and its packaged runtime bytes are identical.
 *
 * <p>This class owns no Filament resources and performs no per-frame work. A verified set is an
 * opaque capability produced only after every allowlisted asset passes exact length and SHA-256
 * validation.</p>
 */
public final class SolumVfxPackagedArtifactResolver {
    public static final String RUNTIME_MAPPING = "RUNTIME_MAPPING";
    public static final String RESOURCE_MANIFEST = "RESOURCE_MANIFEST";
    public static final String FILAMENT_MATERIAL = "FILAMENT_MATERIAL";
    public static final String TEXTURE_ATLAS = "TEXTURE_ATLAS";

    private static final String ALLOWED_ROOT = "env/p63/vfx/";
    private static final int MAX_PATH_CHARS = 240;
    private static final int MAX_ARTIFACTS = 16;
    private static final int MAX_TOTAL_BYTES = 16 * 1024 * 1024;
    private static final int MAX_JSON_BYTES = 256 * 1024;
    private static final int MAX_FILAMAT_BYTES = 4 * 1024 * 1024;
    private static final int MAX_ATLAS_BYTES = 8 * 1024 * 1024;

    private SolumVfxPackagedArtifactResolver() { }

    public interface ArtifactSource {
        InputStream open(String path) throws Exception;
    }

    public static final class Requirement {
        public final String role;
        public final String path;
        public final int byteLength;
        public final String sha256;

        public Requirement(String role, String path, int byteLength, String sha256) {
            this.role = role == null ? "" : role.trim();
            this.path = path == null ? "" : path.trim();
            this.byteLength = byteLength;
            this.sha256 = sha256 == null ? "" : sha256.trim().toLowerCase();
        }
    }

    public static final class VerifiedArtifact {
        public final String role;
        public final String path;
        public final int byteLength;
        public final String sha256;
        private final byte[] bytes;

        private VerifiedArtifact(Requirement requirement, byte[] bytes) {
            this.role = requirement.role;
            this.path = requirement.path;
            this.byteLength = requirement.byteLength;
            this.sha256 = requirement.sha256;
            this.bytes = bytes.clone();
        }

        public byte[] copyBytes() {
            return bytes.clone();
        }
    }

    /** Opaque immutable dispatch capability. */
    public static final class VerifiedArtifactSet {
        private final Map<String, VerifiedArtifact> byPath;
        private final Map<String, List<VerifiedArtifact>> byRole;
        private final int totalBytes;
        private final String proofSha256;

        private VerifiedArtifactSet(
                Map<String, VerifiedArtifact> byPath,
                Map<String, List<VerifiedArtifact>> byRole,
                int totalBytes,
                String proofSha256) {
            this.byPath = Collections.unmodifiableMap(new LinkedHashMap<>(byPath));
            Map<String, List<VerifiedArtifact>> frozen = new LinkedHashMap<>();
            for (Map.Entry<String, List<VerifiedArtifact>> entry : byRole.entrySet()) {
                frozen.put(
                    entry.getKey(),
                    Collections.unmodifiableList(new ArrayList<>(entry.getValue())));
            }
            this.byRole = Collections.unmodifiableMap(frozen);
            this.totalBytes = totalBytes;
            this.proofSha256 = proofSha256;
        }

        public boolean isVerified() {
            return !byPath.isEmpty() && SolumVfxContract.isSha256(proofSha256);
        }

        public int artifactCount() {
            return byPath.size();
        }

        public int totalBytes() {
            return totalBytes;
        }

        public String proofSha256() {
            return proofSha256;
        }

        public VerifiedArtifact findPath(String path) {
            return path == null ? null : byPath.get(path);
        }

        public List<VerifiedArtifact> findRole(String role) {
            List<VerifiedArtifact> values = role == null ? null : byRole.get(role);
            return values == null
                ? Collections.<VerifiedArtifact>emptyList() : values;
        }
    }

    public static VerifiedArtifactSet verify(
            List<Requirement> requirements,
            ArtifactSource source) throws Exception {
        if (source == null) {
            throw new IllegalArgumentException("vfx_artifact_source_missing");
        }
        if (requirements == null
                || requirements.isEmpty()
                || requirements.size() > MAX_ARTIFACTS) {
            throw new IllegalArgumentException("vfx_artifact_count_invalid");
        }

        Map<String, Requirement> uniquePaths = new LinkedHashMap<>();
        Map<String, Integer> roleCounts = new LinkedHashMap<>();
        long declaredTotal = 0L;
        for (Requirement requirement : requirements) {
            validateRequirement(requirement);
            if (uniquePaths.put(requirement.path, requirement) != null) {
                throw new IllegalArgumentException("vfx_artifact_path_duplicate");
            }
            int count = roleCounts.containsKey(requirement.role)
                ? roleCounts.get(requirement.role) + 1 : 1;
            roleCounts.put(requirement.role, count);
            if ((RUNTIME_MAPPING.equals(requirement.role)
                    || RESOURCE_MANIFEST.equals(requirement.role))
                    && count != 1) {
                throw new IllegalArgumentException("vfx_artifact_singleton_role_duplicate");
            }
            declaredTotal += requirement.byteLength;
            if (declaredTotal > MAX_TOTAL_BYTES) {
                throw new IllegalArgumentException("vfx_artifact_total_too_large");
            }
        }
        requireRoleCount(roleCounts, RUNTIME_MAPPING, 1);
        requireRoleCount(roleCounts, RESOURCE_MANIFEST, 1);
        requireMinimumRoleCount(roleCounts, FILAMENT_MATERIAL, 1);
        requireMinimumRoleCount(roleCounts, TEXTURE_ATLAS, 1);

        Map<String, VerifiedArtifact> byPath = new LinkedHashMap<>();
        Map<String, List<VerifiedArtifact>> byRole = new LinkedHashMap<>();
        MessageDigest proof = MessageDigest.getInstance("SHA-256");
        int actualTotal = 0;
        for (Requirement requirement : requirements) {
            byte[] bytes = readExactlyOnce(source, requirement);
            byte[] actualSha = MessageDigest.getInstance("SHA-256").digest(bytes);
            if (!MessageDigest.isEqual(actualSha, decodeSha256(requirement.sha256))) {
                throw new IllegalArgumentException(
                    "vfx_artifact_hash_mismatch_" + safeRole(requirement.role));
            }
            VerifiedArtifact artifact = new VerifiedArtifact(requirement, bytes);
            byPath.put(requirement.path, artifact);
            List<VerifiedArtifact> roleArtifacts = byRole.get(requirement.role);
            if (roleArtifacts == null) {
                roleArtifacts = new ArrayList<>();
                byRole.put(requirement.role, roleArtifacts);
            }
            roleArtifacts.add(artifact);
            actualTotal += bytes.length;
            updateProof(proof, requirement);
        }
        return new VerifiedArtifactSet(
            byPath, byRole, actualTotal, hex(proof.digest()));
    }

    private static void validateRequirement(Requirement requirement) {
        if (requirement == null) {
            throw new IllegalArgumentException("vfx_artifact_requirement_missing");
        }
        if (!isCanonicalAllowedPath(requirement.path)) {
            throw new IllegalArgumentException("vfx_artifact_path_invalid");
        }
        if (!SolumVfxContract.isSha256(requirement.sha256)) {
            throw new IllegalArgumentException("vfx_artifact_hash_invalid");
        }
        int maximum;
        if (RUNTIME_MAPPING.equals(requirement.role)
                || RESOURCE_MANIFEST.equals(requirement.role)) {
            maximum = MAX_JSON_BYTES;
            requireSuffix(requirement.path, ".json");
        } else if (FILAMENT_MATERIAL.equals(requirement.role)) {
            maximum = MAX_FILAMAT_BYTES;
            requireSuffix(requirement.path, ".filamat");
        } else if (TEXTURE_ATLAS.equals(requirement.role)) {
            maximum = MAX_ATLAS_BYTES;
            if (!(requirement.path.endsWith(".png")
                    || requirement.path.endsWith(".ktx2"))) {
                throw new IllegalArgumentException("vfx_artifact_atlas_suffix_invalid");
            }
        } else {
            throw new IllegalArgumentException("vfx_artifact_role_invalid");
        }
        if (requirement.byteLength <= 0 || requirement.byteLength > maximum) {
            throw new IllegalArgumentException("vfx_artifact_length_invalid");
        }
    }

    private static byte[] readExactlyOnce(
            ArtifactSource source,
            Requirement requirement) throws Exception {
        try (InputStream input = source.open(requirement.path);
             ByteArrayOutputStream output =
                 new ByteArrayOutputStream(requirement.byteLength)) {
            if (input == null) {
                throw new IllegalArgumentException("vfx_artifact_source_returned_null");
            }
            byte[] buffer = new byte[8192];
            int total = 0;
            while (total < requirement.byteLength) {
                int count = input.read(
                    buffer, 0,
                    Math.min(buffer.length, requirement.byteLength - total));
                if (count < 0) break;
                if (count == 0) continue;
                output.write(buffer, 0, count);
                total += count;
            }
            if (total != requirement.byteLength || input.read() != -1) {
                throw new IllegalArgumentException(
                    "vfx_artifact_length_mismatch_" + safeRole(requirement.role));
            }
            return output.toByteArray();
        }
    }

    private static void requireRoleCount(
            Map<String, Integer> counts, String role, int expected) {
        int actual = counts.containsKey(role) ? counts.get(role) : 0;
        if (actual != expected) {
            throw new IllegalArgumentException("vfx_artifact_required_role_invalid_" + role);
        }
    }

    private static void requireMinimumRoleCount(
            Map<String, Integer> counts, String role, int minimum) {
        int actual = counts.containsKey(role) ? counts.get(role) : 0;
        if (actual < minimum) {
            throw new IllegalArgumentException("vfx_artifact_required_role_missing_" + role);
        }
    }

    private static void requireSuffix(String path, String suffix) {
        if (!path.endsWith(suffix)) {
            throw new IllegalArgumentException("vfx_artifact_suffix_invalid");
        }
    }

    private static boolean isCanonicalAllowedPath(String value) {
        if (value == null
                || value.length() > MAX_PATH_CHARS
                || !value.startsWith(ALLOWED_ROOT)
                || value.startsWith("/")
                || value.startsWith("\\")
                || value.contains("\\")
                || value.contains("\u0000")) {
            return false;
        }
        String[] parts = value.split("/", -1);
        for (String part : parts) {
            if (part.isEmpty() || ".".equals(part) || "..".equals(part)) return false;
        }
        return true;
    }

    private static byte[] decodeSha256(String value) {
        byte[] output = new byte[32];
        for (int index = 0; index < output.length; index++) {
            output[index] = (byte) Integer.parseInt(
                value.substring(index * 2, index * 2 + 2), 16);
        }
        return output;
    }

    private static void updateProof(
            MessageDigest digest, Requirement requirement) {
        String line = requirement.role + "\u0000"
            + requirement.path + "\u0000"
            + requirement.byteLength + "\u0000"
            + requirement.sha256 + "\n";
        digest.update(line.getBytes(StandardCharsets.UTF_8));
    }

    private static String safeRole(String role) {
        return role == null ? "UNKNOWN" : role.replaceAll("[^A-Za-z0-9_]", "_");
    }

    private static String hex(byte[] value) {
        StringBuilder output = new StringBuilder(value.length * 2);
        for (byte item : value) {
            output.append(String.format(java.util.Locale.US, "%02x", item & 0xff));
        }
        return output.toString();
    }
}
