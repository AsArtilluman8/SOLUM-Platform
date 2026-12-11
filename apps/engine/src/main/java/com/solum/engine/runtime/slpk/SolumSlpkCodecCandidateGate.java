package com.solum.engine.runtime.slpk;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/**
 * Output-neutral exactness gate for one experimental SLPK codec candidate.
 *
 * <p>The gate is intentionally not referenced by {@link SolumSlpkV3}. It proves candidate decode
 * and Raw fallback behavior before any production owner can be switched.</p>
 */
public final class SolumSlpkCodecCandidateGate {
    public static final String SOURCE_LZ4_BLOCK_CANDIDATE =
        "LZ4_BLOCK_CANDIDATE";
    public static final String SOURCE_RAW_FALLBACK = "RAW_FALLBACK";
    private static final int SHA256_BYTES = 32;

    public static final class Result {
        public final String selectedSource;
        public final boolean fallbackUsed;
        public final String candidateFailure;
        private final ByteBuffer bytes;

        Result(
                String selectedSource,
                boolean fallbackUsed,
                String candidateFailure,
                ByteBuffer bytes) {
            this.selectedSource = selectedSource;
            this.fallbackUsed = fallbackUsed;
            this.candidateFailure = candidateFailure;
            this.bytes = bytes.asReadOnlyBuffer();
        }

        public ByteBuffer bytes() {
            return bytes.asReadOnlyBuffer();
        }
    }

    private SolumSlpkCodecCandidateGate() {
    }

    /**
     * Probes LZ4 into caller-owned scratch memory and falls back to an already available Raw view.
     *
     * <p>The Raw payload is validated first because this gate may never claim a safe fallback that
     * is missing, the wrong size or has the wrong SHA-256.</p>
     */
    public static Result probeLz4OrRaw(
            ByteBuffer lz4Candidate,
            ByteBuffer candidateOutput,
            ByteBuffer rawFallback,
            int expectedRawBytes,
            byte[] expectedSha256)
            throws IOException {
        validateContract(
            candidateOutput,
            rawFallback,
            expectedRawBytes,
            expectedSha256);
        ByteBuffer rawView = exactView(rawFallback, expectedRawBytes);
        if (!MessageDigest.isEqual(sha256(rawView), expectedSha256)) {
            throw error("ERR_RAW_FALLBACK_SHA256", "");
        }

        String candidateFailure = null;
        if (lz4Candidate == null) {
            candidateFailure = "ERR_LZ4_CANDIDATE_MISSING";
        } else {
            try {
                ByteBuffer decoded = SolumSlpkLz4BlockDecoder.decode(
                    lz4Candidate,
                    candidateOutput);
                if (!MessageDigest.isEqual(
                        sha256(decoded),
                        expectedSha256)) {
                    candidateFailure = "ERR_LZ4_SHA256";
                } else {
                    return new Result(
                        SOURCE_LZ4_BLOCK_CANDIDATE,
                        false,
                        "",
                        decoded);
                }
            } catch (IOException failure) {
                candidateFailure = failure.getMessage();
            }
        }

        // Re-check immediately before returning. This also fails closed if a caller accidentally
        // supplied scratch memory that aliases the Raw fallback and a failed decode changed it.
        if (!MessageDigest.isEqual(sha256(rawView), expectedSha256)) {
            throw error(
                "ERR_RAW_FALLBACK_SHA256_AFTER_CANDIDATE",
                "");
        }
        return new Result(
            SOURCE_RAW_FALLBACK,
            true,
            candidateFailure == null ? "ERR_LZ4_UNKNOWN" : candidateFailure,
            rawView);
    }

    private static void validateContract(
            ByteBuffer candidateOutput,
            ByteBuffer rawFallback,
            int expectedRawBytes,
            byte[] expectedSha256)
            throws IOException {
        if (expectedRawBytes <= 0) {
            throw error(
                "ERR_CODEC_EXPECTED_RAW_SIZE",
                String.valueOf(expectedRawBytes));
        }
        if (expectedSha256 == null
                || expectedSha256.length != SHA256_BYTES) {
            throw error(
                "ERR_CODEC_EXPECTED_SHA256",
                expectedSha256 == null
                    ? "null"
                    : String.valueOf(expectedSha256.length));
        }
        if (candidateOutput == null) {
            throw error("ERR_CODEC_OUTPUT_MISSING", "");
        }
        if (candidateOutput.isReadOnly()) {
            throw error("ERR_CODEC_OUTPUT_READ_ONLY", "");
        }
        if (candidateOutput.remaining() != expectedRawBytes) {
            throw error(
                "ERR_CODEC_OUTPUT_SIZE",
                "actual=" + candidateOutput.remaining()
                    + " expected=" + expectedRawBytes);
        }
        if (rawFallback == null) {
            throw error("ERR_RAW_FALLBACK_MISSING", "");
        }
        if (rawFallback.remaining() != expectedRawBytes) {
            throw error(
                "ERR_RAW_FALLBACK_SIZE",
                "actual=" + rawFallback.remaining()
                    + " expected=" + expectedRawBytes);
        }
    }

    private static ByteBuffer exactView(
            ByteBuffer source,
            int expectedBytes)
            throws IOException {
        if (source.remaining() != expectedBytes) {
            throw error(
                "ERR_CODEC_VIEW_SIZE",
                "actual=" + source.remaining()
                    + " expected=" + expectedBytes);
        }
        ByteBuffer view = source.slice();
        view.limit(expectedBytes);
        return view.asReadOnlyBuffer();
    }

    private static byte[] sha256(ByteBuffer source) throws IOException {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            digest.update(source.asReadOnlyBuffer());
            return digest.digest();
        } catch (NoSuchAlgorithmException unavailable) {
            throw new IOException(
                "ERR_SHA256_UNAVAILABLE",
                unavailable);
        }
    }

    private static IOException error(String code, String detail) {
        return new IOException(
            detail == null || detail.isEmpty() ? code : code + ": " + detail);
    }
}
