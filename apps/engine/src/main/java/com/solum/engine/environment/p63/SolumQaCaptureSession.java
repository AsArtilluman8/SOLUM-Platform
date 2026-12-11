package com.solum.engine.environment.p63;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/**
 * Non-persistent owner for deterministic P63 QA capture identity.
 *
 * <p>The seed is a diagnostic coordinate, not a UDS default or a production weather value.
 * Normal project startup keeps the extracted UDS random-starting-formation writer.</p>
 */
public final class SolumQaCaptureSession {
    public static final String SCHEMA = "solum.p63_10_6.capture_session/v1";
    public static final long CLOUD_FORMATION_SEED = 0x503633313036L;

    public static final class Capture {
        public final int index;
        public final String image;
        public final String truth;
        public final String isolation;
        public final String stateHash;
        public final String cameraHash;

        Capture(
                int index,
                String image,
                String truth,
                String isolation,
                String stateHash,
                String cameraHash) {
            this.index = index;
            this.image = safe(image);
            this.truth = safe(truth);
            this.isolation = safe(isolation);
            this.stateHash = safe(stateHash);
            this.cameraHash = safe(cameraHash);
        }
    }

    private final List<Capture> captures = new ArrayList<>();
    private boolean active;
    private String sessionId = "none";
    private String startedAt = "none";
    private String buildId = "UNKNOWN";
    private String baselineStateHash = "UNKNOWN";
    private String baselineCameraHash = "UNKNOWN";
    private int nextCaptureIndex = 1;

    public void start(
            String requestedSessionId,
            String timestamp,
            String requestedBuildId,
            String stateHash,
            String cameraHash) {
        String stableId = safe(requestedSessionId);
        if (stableId.isEmpty() || "UNKNOWN".equals(stableId)) {
            throw new IllegalArgumentException("qa_session_id_missing");
        }
        active = true;
        sessionId = stableId;
        startedAt = safe(timestamp);
        buildId = safe(requestedBuildId);
        baselineStateHash = safe(stateHash);
        baselineCameraHash = safe(cameraHash);
        nextCaptureIndex = 1;
        captures.clear();
    }

    public void stop() {
        active = false;
    }

    public int reserveCaptureIndex() {
        if (!active) return 0;
        return nextCaptureIndex++;
    }

    public void recordCapture(
            int index,
            String image,
            String truth,
            String isolation,
            String stateHash,
            String cameraHash) {
        if (!active || index <= 0) return;
        captures.add(new Capture(
            index, image, truth, isolation, stateHash, cameraHash));
    }

    public boolean matchesBaseline(String stateHash, String cameraHash) {
        return active
            && baselineStateHash.equals(safe(stateHash))
            && baselineCameraHash.equals(safe(cameraHash));
    }

    public boolean isActive() { return active; }
    public String getSessionId() { return sessionId; }
    public String getStartedAt() { return startedAt; }
    public String getBuildId() { return buildId; }
    public String getBaselineStateHash() { return baselineStateHash; }
    public String getBaselineCameraHash() { return baselineCameraHash; }
    public List<Capture> getCaptures() {
        return Collections.unmodifiableList(captures);
    }

    public static String stableFingerprint(String... values) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            if (values != null) {
                for (String value : values) {
                    byte[] bytes = safe(value).getBytes(StandardCharsets.UTF_8);
                    digest.update((byte)(bytes.length >>> 24));
                    digest.update((byte)(bytes.length >>> 16));
                    digest.update((byte)(bytes.length >>> 8));
                    digest.update((byte)bytes.length);
                    digest.update(bytes);
                }
            }
            StringBuilder out = new StringBuilder(64);
            for (byte value : digest.digest()) {
                out.append(String.format(Locale.US, "%02x", value & 0xff));
            }
            return out.toString();
        } catch (Throwable error) {
            return "HASH_UNAVAILABLE";
        }
    }

    private static String safe(String value) {
        return value == null ? "" : value;
    }
}
