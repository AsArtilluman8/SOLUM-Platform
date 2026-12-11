package com.solum.engine.runtime.io;

import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;

/** Reads one trusted packaged asset into exactly one direct buffer. */
public final class SolumDirectAssetBuffer {
    private static final int COPY_CHUNK_BYTES = 64 * 1024;
    private static final int MAX_ASSET_BYTES = 512 * 1024 * 1024;

    private SolumDirectAssetBuffer() {
    }

    public static ByteBuffer read(InputStream source, int expectedBytes) throws IOException {
        if (source == null) throw new IllegalArgumentException("asset_stream_missing");
        if (expectedBytes <= 0 || expectedBytes > MAX_ASSET_BYTES) {
            throw new IllegalArgumentException("asset_length_invalid_" + expectedBytes);
        }
        ByteBuffer target = ByteBuffer.allocateDirect(expectedBytes);
        byte[] chunk = new byte[Math.min(COPY_CHUNK_BYTES, expectedBytes)];
        int copied = 0;
        while (target.hasRemaining()) {
            int count = source.read(
                chunk, 0, Math.min(chunk.length, target.remaining()));
            if (count < 0) {
                throw new EOFException(
                    "asset_truncated_expected_" + expectedBytes + "_actual_" + copied);
            }
            if (count == 0) {
                int value = source.read();
                if (value < 0) {
                    throw new EOFException(
                        "asset_truncated_expected_" + expectedBytes + "_actual_" + copied);
                }
                target.put((byte)value);
                copied++;
                continue;
            }
            target.put(chunk, 0, count);
            copied += count;
        }
        if (source.read() != -1) {
            throw new IOException("asset_longer_than_reported_" + expectedBytes);
        }
        target.flip();
        return target;
    }
}
