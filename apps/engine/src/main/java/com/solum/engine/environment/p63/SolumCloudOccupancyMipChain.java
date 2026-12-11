package com.solum.engine.environment.p63;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Pure-Java Formation-R mip builder shared by production upload and bounded host tests. */
final class SolumCloudOccupancyMipChain {
    static final int BYTES_PER_TEXEL = 1;

    static final class Level {
        final int index;
        final int width;
        final int height;
        final int depth;
        private final ByteBuffer payload;

        Level(int index, int width, int height, int depth, ByteBuffer payload) {
            this.index = index;
            this.width = width;
            this.height = height;
            this.depth = depth;
            this.payload = payload;
            validatePayloadSize(index, width, height, depth, payload);
        }

        int expectedBytes() {
            return checkedByteCount(width, height, depth);
        }

        int remainingBytes() {
            return payload.remaining();
        }

        ByteBuffer uploadPayload() {
            validatePayloadSize(index, width, height, depth, payload);
            ByteBuffer upload = payload.duplicate().order(ByteOrder.nativeOrder());
            upload.position(0);
            upload.limit(expectedBytes());
            return upload;
        }

        int unsignedAt(int x, int y, int z) {
            if (x < 0 || x >= width || y < 0 || y >= height
                    || z < 0 || z >= depth) {
                throw new IllegalArgumentException("caelion_mip_coordinate_out_of_bounds");
            }
            return payload.get((z * height + y) * width + x) & 0xff;
        }
    }

    private SolumCloudOccupancyMipChain() { }

    static List<Level> build(ByteBuffer level0, int width, int height, int depth,
            int mipLevels) {
        if (mipLevels <= 0) {
            throw new IllegalArgumentException("caelion_mip_level_count_invalid");
        }
        validatePayloadSize(0, width, height, depth, level0);
        List<Level> levels = new ArrayList<>(mipLevels);
        ByteBuffer source = level0.duplicate().order(ByteOrder.nativeOrder());
        source.position(0);
        source.limit(checkedByteCount(width, height, depth));
        Level previous = new Level(0, width, height, depth, source);
        levels.add(previous);

        for (int levelIndex = 1; levelIndex < mipLevels; levelIndex++) {
            int nextWidth = Math.max(1, previous.width / 2);
            int nextHeight = Math.max(1, previous.height / 2);
            int nextDepth = Math.max(1, previous.depth / 2);
            int expectedBytes = checkedByteCount(nextWidth, nextHeight, nextDepth);
            ByteBuffer next = ByteBuffer.allocateDirect(expectedBytes)
                .order(ByteOrder.nativeOrder());

            // A single immutable output extent owns allocation, generation and upload. Writing by
            // linear output index prevents an independently-mutated Z loop/count from producing a
            // partial volume while the upload still advertises the full mip extent.
            for (int outputIndex = 0; outputIndex < expectedBytes; outputIndex++) {
                int x = outputIndex % nextWidth;
                int yz = outputIndex / nextWidth;
                int y = yz % nextHeight;
                int z = yz / nextHeight;
                int x0 = Math.min(x * 2, previous.width - 1);
                int x1 = Math.min(x0 + 1, previous.width - 1);
                int y0 = Math.min(y * 2, previous.height - 1);
                int y1 = Math.min(y0 + 1, previous.height - 1);
                int z0 = Math.min(z * 2, previous.depth - 1);
                int z1 = Math.min(z0 + 1, previous.depth - 1);
                int sum = previous.unsignedAt(x0, y0, z0)
                    + previous.unsignedAt(x1, y0, z0)
                    + previous.unsignedAt(x0, y1, z0)
                    + previous.unsignedAt(x1, y1, z0)
                    + previous.unsignedAt(x0, y0, z1)
                    + previous.unsignedAt(x1, y0, z1)
                    + previous.unsignedAt(x0, y1, z1)
                    + previous.unsignedAt(x1, y1, z1);
                next.put(outputIndex, (byte)((sum + 4) / 8));
            }
            // Absolute puts intentionally leave position at zero. The upload view therefore has
            // exactly the validated full payload, never an implicit position-derived half-volume.
            next.position(0);
            next.limit(expectedBytes);
            previous = new Level(levelIndex, nextWidth, nextHeight, nextDepth, next);
            levels.add(previous);
        }
        return Collections.unmodifiableList(levels);
    }

    static void validatePayloadSize(int level, int width, int height, int depth,
            ByteBuffer payload) {
        int expected = checkedByteCount(width, height, depth);
        int actual = payload == null ? -1 : payload.remaining();
        if (actual != expected) {
            throw new IllegalArgumentException(
                "caelion_mip_payload_size_mismatch_level=" + level
                    + "_dimensions=" + width + "x" + height + "x" + depth
                    + "_expected=" + expected + "_actual=" + actual);
        }
    }

    static int checkedByteCount(int width, int height, int depth) {
        if (width <= 0 || height <= 0 || depth <= 0) {
            throw new IllegalArgumentException("caelion_mip_dimensions_invalid");
        }
        long bytes = (long)width * height * depth * BYTES_PER_TEXEL;
        if (bytes > Integer.MAX_VALUE) {
            throw new IllegalArgumentException("caelion_mip_payload_too_large");
        }
        return (int)bytes;
    }
}
