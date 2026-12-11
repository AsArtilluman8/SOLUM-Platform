package com.solum.engine.runtime.slpk;

import java.io.IOException;
import java.nio.ByteBuffer;

/**
 * Strict bounded decoder for an LZ4 block whose exact raw size is supplied by SLPK metadata.
 *
 * <p>This class deliberately implements only the LZ4 block sequences needed by a future Prism
 * codec alternative. It does not parse the LZ4 frame format, allocate memory, select a runtime
 * resource owner or modify the source/destination buffer positions.</p>
 */
public final class SolumSlpkLz4BlockDecoder {
    private static final int MINIMUM_MATCH_LENGTH = 4;
    private static final int EXTENDED_LENGTH_MARKER = 15;
    private static final int EXTENDED_LENGTH_CONTINUE = 255;

    private SolumSlpkLz4BlockDecoder() {
    }

    /**
     * Decodes one complete raw LZ4 block into the caller-owned output buffer.
     *
     * @return a read-only view containing exactly the decoded bytes
     */
    public static ByteBuffer decode(ByteBuffer encoded, ByteBuffer output)
            throws IOException {
        if (encoded == null) {
            throw error("ERR_LZ4_INPUT_MISSING", "");
        }
        if (output == null) {
            throw error("ERR_LZ4_OUTPUT_MISSING", "");
        }
        if (output.isReadOnly()) {
            throw error("ERR_LZ4_OUTPUT_READ_ONLY", "");
        }

        ByteBuffer input = encoded.slice();
        ByteBuffer decoded = output.slice();
        int expectedRawBytes = decoded.remaining();
        if (!input.hasRemaining()) {
            throw error("ERR_LZ4_INPUT_EMPTY", "");
        }
        if (expectedRawBytes <= 0) {
            throw error(
                "ERR_LZ4_RAW_SIZE",
                String.valueOf(expectedRawBytes));
        }

        int decodedBytes = 0;
        while (input.hasRemaining()) {
            int token = unsigned(input.get());
            int literalLength = token >>> 4;
            if (literalLength == EXTENDED_LENGTH_MARKER) {
                literalLength = readExtendedLength(
                    input,
                    literalLength,
                    "ERR_LZ4_LITERAL_LENGTH_TRUNCATED",
                    "ERR_LZ4_LITERAL_LENGTH_OVERFLOW");
            }
            if (literalLength > input.remaining()) {
                throw error(
                    "ERR_LZ4_LITERAL_TRUNCATED",
                    "need=" + literalLength + " remaining=" + input.remaining());
            }
            if (literalLength > expectedRawBytes - decodedBytes) {
                throw error(
                    "ERR_LZ4_OUTPUT_OVERFLOW",
                    "literal=" + literalLength
                        + " decoded=" + decodedBytes
                        + " expected=" + expectedRawBytes);
            }
            copyLiterals(input, decoded, literalLength);
            decodedBytes += literalLength;

            // A final literals-only sequence consumes the complete block.
            if (!input.hasRemaining()) {
                break;
            }
            if (input.remaining() < 2) {
                throw error(
                    "ERR_LZ4_OFFSET_TRUNCATED",
                    "remaining=" + input.remaining());
            }
            int distance = unsigned(input.get())
                | (unsigned(input.get()) << 8);
            if (distance == 0) {
                throw error("ERR_LZ4_OFFSET_ZERO", "");
            }
            if (distance > decodedBytes) {
                throw error(
                    "ERR_LZ4_OFFSET_OUT_OF_RANGE",
                    "distance=" + distance + " decoded=" + decodedBytes);
            }

            int matchLength = token & 0x0f;
            if (matchLength == EXTENDED_LENGTH_MARKER) {
                matchLength = readExtendedLength(
                    input,
                    matchLength,
                    "ERR_LZ4_MATCH_LENGTH_TRUNCATED",
                    "ERR_LZ4_MATCH_LENGTH_OVERFLOW");
            }
            if (matchLength > Integer.MAX_VALUE - MINIMUM_MATCH_LENGTH) {
                throw error(
                    "ERR_LZ4_MATCH_LENGTH_OVERFLOW",
                    String.valueOf(matchLength));
            }
            matchLength += MINIMUM_MATCH_LENGTH;
            if (matchLength > expectedRawBytes - decodedBytes) {
                throw error(
                    "ERR_LZ4_OUTPUT_OVERFLOW",
                    "match=" + matchLength
                        + " decoded=" + decodedBytes
                        + " expected=" + expectedRawBytes);
            }

            // Absolute reads plus relative writes preserve the required overlapping-copy rule.
            for (int index = 0; index < matchLength; index++) {
                int sourceIndex = decoded.position() - distance;
                decoded.put(decoded.get(sourceIndex));
            }
            decodedBytes += matchLength;
        }

        if (decodedBytes != expectedRawBytes) {
            throw error(
                "ERR_LZ4_DECODED_SIZE",
                "decoded=" + decodedBytes + " expected=" + expectedRawBytes);
        }
        ByteBuffer result = output.slice();
        result.limit(expectedRawBytes);
        return result.asReadOnlyBuffer();
    }

    private static int readExtendedLength(
            ByteBuffer input,
            int base,
            String truncatedCode,
            String overflowCode)
            throws IOException {
        int length = base;
        int extra;
        do {
            if (!input.hasRemaining()) {
                throw error(truncatedCode, "");
            }
            extra = unsigned(input.get());
            if (length > Integer.MAX_VALUE - extra) {
                throw error(overflowCode, String.valueOf(length));
            }
            length += extra;
        } while (extra == EXTENDED_LENGTH_CONTINUE);
        return length;
    }

    private static void copyLiterals(
            ByteBuffer input,
            ByteBuffer output,
            int length) {
        if (length == 0) return;
        ByteBuffer literals = input.slice();
        literals.limit(length);
        output.put(literals);
        input.position(input.position() + length);
    }

    private static int unsigned(byte value) {
        return value & 0xff;
    }

    private static IOException error(String code, String detail) {
        return new IOException(
            detail == null || detail.isEmpty() ? code : code + ": " + detail);
    }
}
