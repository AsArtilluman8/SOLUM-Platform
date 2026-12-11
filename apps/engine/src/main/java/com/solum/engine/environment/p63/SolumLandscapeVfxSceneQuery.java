package com.solum.engine.environment.p63;

import com.solum.engine.vfx.SolumVfxSceneHit;
import com.solum.engine.vfx.SolumVfxSceneQuery;

/** Exact SHT1 triangle collision capability for the current Meadow landscape only. */
public final class SolumLandscapeVfxSceneQuery implements SolumVfxSceneQuery {
    public static final String CAPABILITY_ID =
        "SOLUM_MEADOW_SHT1_VISIBILITY_GROUND_V1";
    private static final float EPSILON = 1.0e-6f;

    private final SolumLandscapeHeightfield field;
    private final float[] clipScratch = new float[2];
    private final float[] normalScratch = new float[4];

    public SolumLandscapeVfxSceneQuery(SolumLandscapeHeightfield field) {
        if (field == null) throw new IllegalArgumentException("vfx_heightfield_missing");
        this.field = field;
    }

    @Override
    public String getCapabilityId() {
        return CAPABILITY_ID;
    }

    @Override
    public boolean supportsDecalPlane(float x,float y,float z,
            float nx,float ny,float nz,float radius) {
        if (!finite(x)||!finite(y)||!finite(z)||!finite(radius)||radius<=0
                || !finite(nx)||!finite(ny)||!finite(nz)||ny<0.2f) return false;
        float xa=field.rendererZToGridX(z-radius), xb=field.rendererZToGridX(z+radius);
        float ya=field.rendererXToGridY(x-radius), yb=field.rendererXToGridY(x+radius);
        int x0=(int)Math.floor(Math.min(xa,xb)), x1=(int)Math.ceil(Math.max(xa,xb));
        int y0=(int)Math.floor(Math.min(ya,yb)), y1=(int)Math.ceil(Math.max(ya,yb));
        if (x0<0||y0<0||x1>=field.getWidth()||y1>=field.getHeight()
                || (long)(x1-x0+1)*(y1-y0+1)>256) return false;
        // Every vertex of every intersecting SHT1 triangle must belong to this plane.
        // Unlike a few ray samples, this proves the complete continuous footprint.
        for(int gx=x0;gx<=x1;gx++) for(int gy=y0;gy<=y1;gy++) {
            float d=(field.rendererXAtGridY(gy)-x)*nx
                +(field.heightAtGrid(gx,gy)-y)*ny+(field.rendererZAtGridX(gx)-z)*nz;
            if(!finite(d)||Math.abs(d)>0.001f) return false;
        }
        return true;
    }

    @Override
    public boolean traceSegment(
            float startX,
            float startY,
            float startZ,
            float endX,
            float endY,
            float endZ,
            SolumVfxSceneHit outHit) {
        if (outHit == null) throw new IllegalArgumentException("vfx_scene_hit_missing");
        outHit.clear();
        if (!finite(startX) || !finite(startY) || !finite(startZ)
                || !finite(endX) || !finite(endY) || !finite(endZ)) {
            return false;
        }

        float directionX = endX - startX;
        float directionY = endY - startY;
        float directionZ = endZ - startZ;
        if (Math.abs(directionX) + Math.abs(directionY) + Math.abs(directionZ) <= EPSILON) {
            return false;
        }

        float gridStartX = field.rendererZToGridX(startZ);
        float gridStartY = field.rendererXToGridY(startX);
        float gridDirectionX = field.rendererZToGridX(endZ) - gridStartX;
        float gridDirectionY = field.rendererXToGridY(endX) - gridStartY;
        float[] clipped = clipScratch;
        clipped[0] = 0.0f;
        clipped[1] = 1.0f;
        if (!clipAxis(gridStartX, gridDirectionX, 0.0f, field.getWidth() - 1.0f, clipped)
                || !clipAxis(gridStartY, gridDirectionY, 0.0f,
                    field.getHeight() - 1.0f, clipped)) {
            return false;
        }

        float entry = clipped[0];
        float exit = clipped[1];
        float gridX = gridStartX + gridDirectionX * entry;
        float gridY = gridStartY + gridDirectionY * entry;
        int stepX = sign(gridDirectionX);
        int stepY = sign(gridDirectionY);
        int cellX = startingCell(gridX, stepX, field.getWidth());
        int cellY = startingCell(gridY, stepY, field.getHeight());
        float nextX = nextBoundary(entry, gridX, gridDirectionX, cellX, stepX);
        float nextY = nextBoundary(entry, gridY, gridDirectionY, cellY, stepY);
        float deltaX = stepX == 0 ? Float.POSITIVE_INFINITY
            : Math.abs(1.0f / gridDirectionX);
        float deltaY = stepY == 0 ? Float.POSITIVE_INFINITY
            : Math.abs(1.0f / gridDirectionY);

        int remaining = field.getWidth() + field.getHeight() + 4;
        float closest = Float.POSITIVE_INFINITY;
        float[] candidate = normalScratch;
        while (remaining-- > 0
                && cellX >= 0 && cellX < field.getWidth() - 1
                && cellY >= 0 && cellY < field.getHeight() - 1) {
            float cellExit = Math.min(exit, Math.min(nextX, nextY));
            float hitA = intersectTriangle(
                startX, startY, startZ, directionX, directionY, directionZ,
                field.rendererXAtGridY(cellY), field.heightAtGrid(cellX, cellY),
                field.rendererZAtGridX(cellX),
                field.rendererXAtGridY(cellY), field.heightAtGrid(cellX + 1, cellY),
                field.rendererZAtGridX(cellX + 1),
                field.rendererXAtGridY(cellY + 1),
                field.heightAtGrid(cellX + 1, cellY + 1),
                field.rendererZAtGridX(cellX + 1),
                entry, cellExit, candidate);
            if (hitA < closest) {
                closest = hitA;
                writeHit(outHit, hitA, startX, startY, startZ,
                    directionX, directionY, directionZ, candidate);
            }
            float hitB = intersectTriangle(
                startX, startY, startZ, directionX, directionY, directionZ,
                field.rendererXAtGridY(cellY), field.heightAtGrid(cellX, cellY),
                field.rendererZAtGridX(cellX),
                field.rendererXAtGridY(cellY + 1),
                field.heightAtGrid(cellX + 1, cellY + 1),
                field.rendererZAtGridX(cellX + 1),
                field.rendererXAtGridY(cellY + 1), field.heightAtGrid(cellX, cellY + 1),
                field.rendererZAtGridX(cellX),
                entry, cellExit, candidate);
            if (hitB < closest) {
                closest = hitB;
                writeHit(outHit, hitB, startX, startY, startZ,
                    directionX, directionY, directionZ, candidate);
            }
            if (outHit.hit) return true;
            if (cellExit >= exit - EPSILON) break;
            boolean advanceX = nextX <= nextY + EPSILON;
            boolean advanceY = nextY <= nextX + EPSILON;
            entry = cellExit;
            if (advanceX) {
                cellX += stepX;
                nextX += deltaX;
            }
            if (advanceY) {
                cellY += stepY;
                nextY += deltaY;
            }
        }
        return false;
    }

    private static boolean clipAxis(
            float origin, float direction, float minimum, float maximum, float[] range) {
        if (Math.abs(direction) <= EPSILON) {
            return origin >= minimum && origin <= maximum;
        }
        float a = (minimum - origin) / direction;
        float b = (maximum - origin) / direction;
        if (a > b) {
            float swap = a;
            a = b;
            b = swap;
        }
        range[0] = Math.max(range[0], a);
        range[1] = Math.min(range[1], b);
        return range[0] <= range[1] + EPSILON;
    }

    private static int startingCell(float grid, int step, int sampleCount) {
        int cell = (int)Math.floor(grid);
        if (step < 0 && Math.abs(grid - cell) <= EPSILON) cell--;
        return Math.max(0, Math.min(sampleCount - 2, cell));
    }

    private static float nextBoundary(
            float entry, float grid, float direction, int cell, int step) {
        if (step == 0) return Float.POSITIVE_INFINITY;
        float boundary = step > 0 ? cell + 1.0f : cell;
        return entry + (boundary - grid) / direction;
    }

    private static float intersectTriangle(
            float sx, float sy, float sz,
            float dx, float dy, float dz,
            float ax, float ay, float az,
            float bx, float by, float bz,
            float cx, float cy, float cz,
            float minimumT, float maximumT,
            float[] normalOut) {
        float e1x = bx - ax;
        float e1y = by - ay;
        float e1z = bz - az;
        float e2x = cx - ax;
        float e2y = cy - ay;
        float e2z = cz - az;
        float px = dy * e2z - dz * e2y;
        float py = dz * e2x - dx * e2z;
        float pz = dx * e2y - dy * e2x;
        float determinant = e1x * px + e1y * py + e1z * pz;
        if (Math.abs(determinant) <= EPSILON) return Float.POSITIVE_INFINITY;
        float inverse = 1.0f / determinant;
        float tx = sx - ax;
        float ty = sy - ay;
        float tz = sz - az;
        float u = (tx * px + ty * py + tz * pz) * inverse;
        if (u < -EPSILON || u > 1.0f + EPSILON) return Float.POSITIVE_INFINITY;
        float qx = ty * e1z - tz * e1y;
        float qy = tz * e1x - tx * e1z;
        float qz = tx * e1y - ty * e1x;
        float v = (dx * qx + dy * qy + dz * qz) * inverse;
        if (v < -EPSILON || u + v > 1.0f + EPSILON) return Float.POSITIVE_INFINITY;
        float t = (e2x * qx + e2y * qy + e2z * qz) * inverse;
        if (t < minimumT - EPSILON || t > maximumT + EPSILON
                || t < -EPSILON || t > 1.0f + EPSILON) {
            return Float.POSITIVE_INFINITY;
        }
        float nx = e1y * e2z - e1z * e2y;
        float ny = e1z * e2x - e1x * e2z;
        float nz = e1x * e2y - e1y * e2x;
        float length = (float)Math.sqrt(nx * nx + ny * ny + nz * nz);
        if (length <= EPSILON) return Float.POSITIVE_INFINITY;
        if (ny < 0.0f) length = -length;
        normalOut[0] = nx / length;
        normalOut[1] = ny / length;
        normalOut[2] = nz / length;
        return Math.max(0.0f, Math.min(1.0f, t));
    }

    private static void writeHit(
            SolumVfxSceneHit out,
            float fraction,
            float sx,
            float sy,
            float sz,
            float dx,
            float dy,
            float dz,
            float[] normal) {
        out.set(
            fraction,
            sx + dx * fraction,
            sy + dy * fraction,
            sz + dz * fraction,
            normal[0], normal[1], normal[2]);
    }

    private static int sign(float value) {
        return value > EPSILON ? 1 : value < -EPSILON ? -1 : 0;
    }

    private static boolean finite(float value) {
        return Float.isFinite(value);
    }
}
