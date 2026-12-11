package com.solum.engine.render.field;

import com.solum.engine.environment.p63.SolumLandscapeHeightfield;

import java.util.Arrays;

/**
 * Conservative CPU depth evidence from the exact opaque Meadow SHT1 terrain.
 *
 * <p>This owner exists before Cardinal publication, unlike Filament's later FrameGraph depth
 * pyramid. A cell is certified only when one exact terrain triangle fully covers the cell. An
 * AABB is hidden only when every cell in its outward-rounded projected rectangle is certified and
 * the nearest AABB depth is behind the farthest depth of the certifying triangle. Every clipping,
 * precision, coverage or resource ambiguity returns UNCERTAIN and renders.</p>
 */
public final class SolumTerrainOcclusionDepthV1 {
    public enum Result { PROVEN_OCCLUDED, UNCERTAIN_RENDER }

    public static final String SCHEMA = "solum.terrain_occlusion_depth/v1";
    private static final int DEPTH_WIDTH = 96;
    private static final int DEPTH_HEIGHT = 192;
    private static final double MIN_POSITIVE_W = 0.05;
    private static final double EDGE_INSET = 1.0e-9;
    private static final double TARGET_DEPTH_MARGIN_METERS = 0.08;

    private final String sourceSha256;
    private final int gridWidth;
    private final int gridHeight;
    private final float[] worldX;
    private final float[] worldY;
    private final float[] worldZ;
    private final double[] ndcX;
    private final double[] ndcY;
    private final double[] clipZ;
    private final double[] clipW;
    private final float[] certifiedFarDepth = new float[DEPTH_WIDTH * DEPTH_HEIGHT];

    private long generation;
    private int trianglesConsidered;
    private int trianglesCertified;
    private int certifiedCells;
    private int lastProjectedCells;
    private boolean available;
    private String reason = "NOT_PREPARED";

    public SolumTerrainOcclusionDepthV1(SolumLandscapeHeightfield heightfield) {
        if (heightfield == null) throw new IllegalArgumentException("terrain_heightfield_missing");
        sourceSha256 = heightfield.getSha256();
        gridWidth = heightfield.getWidth();
        gridHeight = heightfield.getHeight();
        int count = gridWidth * gridHeight;
        worldX = new float[count];
        worldY = new float[count];
        worldZ = new float[count];
        ndcX = new double[count];
        ndcY = new double[count];
        clipZ = new double[count];
        clipW = new double[count];
        for (int y = 0; y < gridHeight; y++) {
            for (int x = 0; x < gridWidth; x++) {
                int index = y * gridWidth + x;
                worldX[index] = heightfield.rendererXAtGridY(y);
                worldY[index] = heightfield.heightAtGrid(x, y);
                worldZ[index] = heightfield.rendererZAtGridX(x);
            }
        }
    }

    public String sourceSha256() { return sourceSha256; }
    public boolean available() { return available; }
    public long generation() { return generation; }
    public int trianglesConsidered() { return trianglesConsidered; }
    public int trianglesCertified() { return trianglesCertified; }
    public int certifiedCells() { return certifiedCells; }
    public int lastProjectedCells() { return lastProjectedCells; }
    public int persistentBytes() {
        return (worldX.length + worldY.length + worldZ.length) * Float.BYTES
            + (ndcX.length + ndcY.length + clipZ.length + clipW.length) * Double.BYTES
            + certifiedFarDepth.length * Float.BYTES;
    }
    public String reason() { return reason; }

    /** Builds current-camera conservative evidence with no per-frame allocation. */
    public boolean prepare(double[] worldToClip) {
        generation = generation == Long.MAX_VALUE ? generation : generation + 1L;
        available = false;
        trianglesConsidered = 0;
        trianglesCertified = 0;
        certifiedCells = 0;
        lastProjectedCells = 0;
        Arrays.fill(certifiedFarDepth, Float.NaN);
        if (!validMatrix(worldToClip)) {
            reason = "VIEW_PROJECTION_INVALID";
            return false;
        }
        for (int index = 0; index < worldX.length; index++) {
            double x = worldX[index];
            double y = worldY[index];
            double z = worldZ[index];
            double cx = worldToClip[0] * x + worldToClip[4] * y
                + worldToClip[8] * z + worldToClip[12];
            double cy = worldToClip[1] * x + worldToClip[5] * y
                + worldToClip[9] * z + worldToClip[13];
            double cz = worldToClip[2] * x + worldToClip[6] * y
                + worldToClip[10] * z + worldToClip[14];
            double cw = worldToClip[3] * x + worldToClip[7] * y
                + worldToClip[11] * z + worldToClip[15];
            clipZ[index] = cz;
            clipW[index] = cw;
            if (Double.isFinite(cx) && Double.isFinite(cy)
                    && Double.isFinite(cz) && Double.isFinite(cw)
                    && cw > MIN_POSITIVE_W && cz >= -cw && cz <= cw) {
                ndcX[index] = cx / cw;
                ndcY[index] = cy / cw;
            } else {
                ndcX[index] = Double.NaN;
                ndcY[index] = Double.NaN;
            }
        }
        // Matches SHT1 / rendered Meadow v00-v11 diagonal exactly.
        for (int y = 0; y < gridHeight - 1; y++) {
            for (int x = 0; x < gridWidth - 1; x++) {
                int v00 = y * gridWidth + x;
                int v10 = v00 + 1;
                int v01 = v00 + gridWidth;
                int v11 = v01 + 1;
                rasterizeCertifiedTriangle(v00, v10, v11);
                rasterizeCertifiedTriangle(v00, v11, v01);
            }
        }
        for (float value : certifiedFarDepth) {
            if (Float.isFinite(value)) certifiedCells++;
        }
        available = certifiedCells > 0;
        reason = available ? "CURRENT_CERTIFIED_OPAQUE_SHT1"
            : "NO_FULLY_COVERED_DEPTH_CELLS";
        return available;
    }

    public Result classify(SolumCanonicalWorkUnitV1 unit, double[] worldToClip) {
        lastProjectedCells = 0;
        if (!available || unit == null || !unit.boundsValid()
                || !validMatrix(worldToClip)) return Result.UNCERTAIN_RENDER;
        double minX = Double.POSITIVE_INFINITY;
        double minY = Double.POSITIVE_INFINITY;
        double maxX = Double.NEGATIVE_INFINITY;
        double maxY = Double.NEGATIVE_INFINITY;
        double nearestW = Double.POSITIVE_INFINITY;
        for (int corner = 0; corner < 8; corner++) {
            double x = unit.center(0)
                + ((corner & 1) == 0 ? -unit.extent(0) : unit.extent(0));
            double y = unit.center(1)
                + ((corner & 2) == 0 ? -unit.extent(1) : unit.extent(1));
            double z = unit.center(2)
                + ((corner & 4) == 0 ? -unit.extent(2) : unit.extent(2));
            double cx = worldToClip[0] * x + worldToClip[4] * y
                + worldToClip[8] * z + worldToClip[12];
            double cy = worldToClip[1] * x + worldToClip[5] * y
                + worldToClip[9] * z + worldToClip[13];
            double cw = worldToClip[3] * x + worldToClip[7] * y
                + worldToClip[11] * z + worldToClip[15];
            if (!Double.isFinite(cx) || !Double.isFinite(cy)
                    || !Double.isFinite(cw) || cw <= MIN_POSITIVE_W) {
                return Result.UNCERTAIN_RENDER;
            }
            double sx = cx / cw;
            double sy = cy / cw;
            minX = Math.min(minX, sx);
            maxX = Math.max(maxX, sx);
            minY = Math.min(minY, sy);
            maxY = Math.max(maxY, sy);
            nearestW = Math.min(nearestW, cw);
        }
        if (maxX < -1.0 || minX > 1.0 || maxY < -1.0 || minY > 1.0) {
            return Result.UNCERTAIN_RENDER;
        }
        minX = Math.max(-1.0, minX);
        maxX = Math.min(1.0, maxX);
        minY = Math.max(-1.0, minY);
        maxY = Math.min(1.0, maxY);
        int left = clampCell((int)Math.floor((minX * 0.5 + 0.5) * DEPTH_WIDTH),
            DEPTH_WIDTH);
        int right = clampCell((int)Math.floor((maxX * 0.5 + 0.5) * DEPTH_WIDTH),
            DEPTH_WIDTH);
        int bottom = clampCell((int)Math.floor((minY * 0.5 + 0.5) * DEPTH_HEIGHT),
            DEPTH_HEIGHT);
        int top = clampCell((int)Math.floor((maxY * 0.5 + 0.5) * DEPTH_HEIGHT),
            DEPTH_HEIGHT);
        for (int y = bottom; y <= top; y++) {
            int row = y * DEPTH_WIDTH;
            for (int x = left; x <= right; x++) {
                lastProjectedCells++;
                float farDepth = certifiedFarDepth[row + x];
                if (!Float.isFinite(farDepth)
                        || nearestW <= farDepth + TARGET_DEPTH_MARGIN_METERS) {
                    return Result.UNCERTAIN_RENDER;
                }
            }
        }
        return lastProjectedCells > 0
            ? Result.PROVEN_OCCLUDED : Result.UNCERTAIN_RENDER;
    }

    private void rasterizeCertifiedTriangle(int i0, int i1, int i2) {
        trianglesConsidered++;
        double x0 = ndcX[i0], y0 = ndcY[i0], w0 = clipW[i0];
        double x1 = ndcX[i1], y1 = ndcY[i1], w1 = clipW[i1];
        double x2 = ndcX[i2], y2 = ndcY[i2], w2 = clipW[i2];
        if (!Double.isFinite(x0) || !Double.isFinite(y0) || !Double.isFinite(w0)
                || !Double.isFinite(x1) || !Double.isFinite(y1) || !Double.isFinite(w1)
                || !Double.isFinite(x2) || !Double.isFinite(y2) || !Double.isFinite(w2)
                || w0 <= MIN_POSITIVE_W || w1 <= MIN_POSITIVE_W
                || w2 <= MIN_POSITIVE_W) return;
        double area = edge(x0, y0, x1, y1, x2, y2);
        if (!Double.isFinite(area) || Math.abs(area) <= EDGE_INSET) return;
        double minX = Math.max(-1.0, Math.min(x0, Math.min(x1, x2)));
        double maxX = Math.min(1.0, Math.max(x0, Math.max(x1, x2)));
        double minY = Math.max(-1.0, Math.min(y0, Math.min(y1, y2)));
        double maxY = Math.min(1.0, Math.max(y0, Math.max(y1, y2)));
        if (minX >= maxX || minY >= maxY) return;
        int left = clampCell((int)Math.floor((minX * 0.5 + 0.5) * DEPTH_WIDTH),
            DEPTH_WIDTH);
        int right = clampCell((int)Math.floor((maxX * 0.5 + 0.5) * DEPTH_WIDTH),
            DEPTH_WIDTH);
        int bottom = clampCell((int)Math.floor((minY * 0.5 + 0.5) * DEPTH_HEIGHT),
            DEPTH_HEIGHT);
        int top = clampCell((int)Math.floor((maxY * 0.5 + 0.5) * DEPTH_HEIGHT),
            DEPTH_HEIGHT);
        boolean positive = area > 0.0;
        float farDepth = (float)Math.max(w0, Math.max(w1, w2));
        int writes = 0;
        for (int y = bottom; y <= top; y++) {
            double yA = -1.0 + 2.0 * y / DEPTH_HEIGHT;
            double yB = -1.0 + 2.0 * (y + 1) / DEPTH_HEIGHT;
            int row = y * DEPTH_WIDTH;
            for (int x = left; x <= right; x++) {
                double xA = -1.0 + 2.0 * x / DEPTH_WIDTH;
                double xB = -1.0 + 2.0 * (x + 1) / DEPTH_WIDTH;
                if (!inside(xA, yA, x0, y0, x1, y1, x2, y2, positive)
                        || !inside(xB, yA, x0, y0, x1, y1, x2, y2, positive)
                        || !inside(xA, yB, x0, y0, x1, y1, x2, y2, positive)
                        || !inside(xB, yB, x0, y0, x1, y1, x2, y2, positive)) {
                    continue;
                }
                int index = row + x;
                float old = certifiedFarDepth[index];
                if (!Float.isFinite(old) || farDepth < old) {
                    certifiedFarDepth[index] = farDepth;
                    writes++;
                }
            }
        }
        if (writes > 0) trianglesCertified++;
    }

    private static boolean inside(double x, double y,
            double x0, double y0, double x1, double y1,
            double x2, double y2, boolean positive) {
        double e0 = edge(x0, y0, x1, y1, x, y);
        double e1 = edge(x1, y1, x2, y2, x, y);
        double e2 = edge(x2, y2, x0, y0, x, y);
        return positive
            ? e0 > EDGE_INSET && e1 > EDGE_INSET && e2 > EDGE_INSET
            : e0 < -EDGE_INSET && e1 < -EDGE_INSET && e2 < -EDGE_INSET;
    }

    private static double edge(double ax, double ay, double bx, double by,
            double px, double py) {
        return (bx - ax) * (py - ay) - (by - ay) * (px - ax);
    }

    private static int clampCell(int value, int size) {
        return Math.max(0, Math.min(size - 1, value));
    }

    private static boolean validMatrix(double[] matrix) {
        if (matrix == null || matrix.length != 16) return false;
        for (double value : matrix) if (!Double.isFinite(value)) return false;
        return true;
    }

}
