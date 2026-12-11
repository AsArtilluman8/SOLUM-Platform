package com.solum.engine.environment.p63;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.security.MessageDigest;

/**
 * Exact runtime reader for the SHT1 collision data cooked from the Meadow UE Landscape.
 *
 * <p>The triangle split is shared with the terrain cooker. This prevents the character
 * capsule from following a smooth approximation while the rendered landscape follows UE's
 * v00-v11 diagonal.</p>
 */
public final class SolumLandscapeHeightfield {
    public static final int HEADER_SIZE = 48;

    private final int width;
    private final int height;
    private final short[] samples;
    private final float originX;
    private final float originZ;
    private final float spacingX;
    private final float spacingZ;
    private final float heightScale;
    private final float heightBias;
    private final String sha256;

    private SolumLandscapeHeightfield(
            int width,
            int height,
            short[] samples,
            float originX,
            float originZ,
            float spacingX,
            float spacingZ,
            float heightScale,
            float heightBias,
            String sha256) {
        this.width = width;
        this.height = height;
        this.samples = samples;
        this.originX = originX;
        this.originZ = originZ;
        this.spacingX = spacingX;
        this.spacingZ = spacingZ;
        this.heightScale = heightScale;
        this.heightBias = heightBias;
        this.sha256 = sha256;
    }

    public static SolumLandscapeHeightfield decode(
            ByteBuffer source, String expectedSha256) throws Exception {
        if (source == null) throw new IllegalArgumentException("heightfield_source_missing");
        ByteBuffer bytes = source.duplicate();
        bytes.position(0);
        byte[] payload = new byte[bytes.remaining()];
        bytes.get(payload);
        return decode(payload, expectedSha256);
    }

    public static SolumLandscapeHeightfield decode(
            byte[] payload, String expectedSha256) throws Exception {
        if (payload == null || payload.length < HEADER_SIZE) {
            throw new IllegalArgumentException("heightfield_payload_truncated");
        }
        String actualSha256 = sha256(payload);
        if (expectedSha256 == null
                || !actualSha256.equals(expectedSha256.toLowerCase())) {
            throw new IllegalArgumentException(
                "heightfield_sha256_mismatch_" + actualSha256);
        }
        ByteBuffer buffer = ByteBuffer.wrap(payload).order(ByteOrder.LITTLE_ENDIAN);
        if (buffer.get() != 'S' || buffer.get() != 'H'
                || buffer.get() != 'T' || buffer.get() != '1') {
            throw new IllegalArgumentException("heightfield_magic_invalid");
        }
        int version = buffer.getInt();
        int headerSize = buffer.getInt();
        int width = buffer.getInt();
        int height = buffer.getInt();
        int sampleCount = buffer.getInt();
        float originX = buffer.getFloat();
        float originZ = buffer.getFloat();
        float spacingX = buffer.getFloat();
        float spacingZ = buffer.getFloat();
        float heightScale = buffer.getFloat();
        float heightBias = buffer.getFloat();
        if (version != 1 || headerSize != HEADER_SIZE
                || width < 2 || height < 2
                || sampleCount != width * height
                || payload.length != HEADER_SIZE + sampleCount * 2
                || !Float.isFinite(originX) || !Float.isFinite(originZ)
                || !Float.isFinite(spacingX) || !Float.isFinite(spacingZ)
                || !Float.isFinite(heightScale) || !Float.isFinite(heightBias)
                || spacingX == 0.0f || spacingZ == 0.0f
                || heightScale <= 0.0f) {
            throw new IllegalArgumentException("heightfield_header_invalid");
        }
        short[] samples = new short[sampleCount];
        for (int index = 0; index < sampleCount; index++) {
            samples[index] = buffer.getShort();
        }
        return new SolumLandscapeHeightfield(
            width, height, samples, originX, originZ,
            spacingX, spacingZ, heightScale, heightBias, actualSha256);
    }

    public float sampleTriangleHeight(float rendererX, float rendererZ) {
        float gx = (rendererZ - originZ) / spacingZ;
        float gy = (rendererX - originX) / spacingX;
        if (gx < 0.0f || gy < 0.0f || gx > width - 1.0f || gy > height - 1.0f) {
            throw new IllegalArgumentException("heightfield_position_outside_meadow");
        }
        int cellX = Math.min(width - 2, Math.max(0, (int)Math.floor(gx)));
        int cellY = Math.min(height - 2, Math.max(0, (int)Math.floor(gy)));
        float fx = clamp(gx - cellX, 0.0f, 1.0f);
        float fy = clamp(gy - cellY, 0.0f, 1.0f);
        float h00 = heightAt(cellX, cellY);
        float h10 = heightAt(cellX + 1, cellY);
        float h01 = heightAt(cellX, cellY + 1);
        float h11 = heightAt(cellX + 1, cellY + 1);
        if (fy <= fx) {
            return h00 + fx * (h10 - h00) + fy * (h11 - h10);
        }
        return h00 + fx * (h11 - h01) + fy * (h01 - h00);
    }

    public float clampRendererX(float value, float inset) {
        return clamp(value, minimumRendererX() + inset, maximumRendererX() - inset);
    }

    public float clampRendererZ(float value, float inset) {
        return clamp(value, minimumRendererZ() + inset, maximumRendererZ() - inset);
    }

    public float minimumRendererX() {
        return Math.min(originX, originX + (height - 1) * spacingX);
    }

    public float maximumRendererX() {
        return Math.max(originX, originX + (height - 1) * spacingX);
    }

    public float minimumRendererZ() {
        return Math.min(originZ, originZ + (width - 1) * spacingZ);
    }

    public float maximumRendererZ() {
        return Math.max(originZ, originZ + (width - 1) * spacingZ);
    }

    public String getSha256() {
        return sha256;
    }

    public int getWidth() {
        return width;
    }

    public int getHeight() {
        return height;
    }

    float rendererXToGridY(float rendererX) {
        return (rendererX - originX) / spacingX;
    }

    float rendererZToGridX(float rendererZ) {
        return (rendererZ - originZ) / spacingZ;
    }

    /** Exact renderer-space X coordinate for a serialized SHT1 grid row. */
    public float rendererXAtGridY(int gridY) {
        requireGridY(gridY);
        return originX + gridY * spacingX;
    }

    /** Exact renderer-space Z coordinate for a serialized SHT1 grid column. */
    public float rendererZAtGridX(int gridX) {
        requireGridX(gridX);
        return originZ + gridX * spacingZ;
    }

    /** Exact decoded SHT1 height used by the rendered Meadow triangle topology. */
    public float heightAtGrid(int gridX, int gridY) {
        requireGridX(gridX);
        requireGridY(gridY);
        return heightAt(gridX, gridY);
    }

    private void requireGridX(int gridX) {
        if (gridX < 0 || gridX >= width) {
            throw new IndexOutOfBoundsException("heightfield_grid_x_" + gridX);
        }
    }

    private void requireGridY(int gridY) {
        if (gridY < 0 || gridY >= height) {
            throw new IndexOutOfBoundsException("heightfield_grid_y_" + gridY);
        }
    }

    private float heightAt(int x, int y) {
        return Short.toUnsignedInt(samples[y * width + x]) * heightScale + heightBias;
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }

    private static String sha256(byte[] payload) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(payload);
        StringBuilder result = new StringBuilder(digest.length * 2);
        for (byte value : digest) result.append(String.format("%02x", value & 0xff));
        return result.toString();
    }
}
