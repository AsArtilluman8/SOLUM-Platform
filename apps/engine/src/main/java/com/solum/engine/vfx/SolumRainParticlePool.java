package com.solum.engine.vfx;

import java.nio.FloatBuffer;

/**
 * Fixed visible-particle pool for the exact current UDS Rain GPU emitter slice.
 *
 * <p>The source Niagara emitter may request 20k particles/s, but SOLUM's quality contract caps
 * the live mobile pool before rendering. Every accepted particle keeps the exact deterministic
 * spawn-call order, path lifetime, velocity-aligned pivot, distance visibility and alpha branch.
 * One caller-owned vertex buffer receives all visible quads; this class creates no entity and
 * performs no per-frame heap allocation.</p>
 */
public final class SolumRainParticlePool {
    public static final int CAPACITY = 2400;
    public static final int VERTICES_PER_PARTICLE = 4;
    public static final int FLOATS_PER_VERTEX = 7;
    public static final int BYTES_PER_VERTEX = FLOATS_PER_VERTEX * 4;

    private static final int SALT_PATH_AND_BOOL = 1333374239;
    private static final int SALT_SPHERE = 1333374240;
    private static final int SALT_ALPHA_AND_SCALE = 1333374241;
    private static final int SALT_REFRACTION = 1333374242;
    private static final int SALT_REFRACTION_ROTATION = 1333374243;
    private static final int SALT_MATERIAL_RANDOM = 1333374244;
    private static final float MIN_CAMERA_DISTANCE_M = 0.45f;
    private static final float MAX_CAMERA_DISTANCE_M = 20.0f;
    private static final float SOURCE_SPAWN_COUNT = 20000.0f;
    private static final float SOURCE_SPAWN_EXPONENT = 1.7f;
    private static final float CAMERA_LINEAR_FACTOR = 0.25f;
    private static final float CAMERA_ANGULAR_FACTOR_M = 0.5f;
    private static final float EPSILON = 1.0e-6f;
    private static final float TWO_PI = 6.283185307179586f;

    private final float[] startX = new float[CAPACITY];
    private final float[] startY = new float[CAPACITY];
    private final float[] startZ = new float[CAPACITY];
    private final float[] endX = new float[CAPACITY];
    private final float[] endY = new float[CAPACITY];
    private final float[] endZ = new float[CAPACITY];
    private final float[] velocityX = new float[CAPACITY];
    private final float[] velocityY = new float[CAPACITY];
    private final float[] velocityZ = new float[CAPACITY];
    private final float[] age = new float[CAPACITY];
    private final float[] lifetime = new float[CAPACITY];
    private final float[] alpha = new float[CAPACITY];
    private final float[] spriteScaleM = new float[CAPACITY];
    private final SolumNiagaraRandom.Sequence random = new SolumNiagaraRandom.Sequence();
    private final float[] random3 = new float[3];

    private int aliveCount;
    private int uniqueId;
    private int acceptedLimit;
    private int spawnedThisFrame;
    private int visibleThisFrame;
    private int culledThisFrame;
    private int behindCameraCulledThisFrame;
    private int droppedThisFrame;
    private int writtenFloats;
    private float spawnAccumulator;
    private float originX;
    private float originY;
    private float originZ;
    private boolean originValid;
    private float cameraX;
    private float cameraY;
    private float cameraZ;
    private float cameraForwardX;
    private float cameraForwardY;
    private float cameraForwardZ = -1.0f;
    private float cameraVelocityX;
    private float cameraVelocityY;
    private float cameraVelocityZ;
    private float cameraAngularVelocityX;
    private float cameraAngularVelocityY;
    private float cameraAngularVelocityZ;
    private int sourceAttemptedThisFrame;
    private String status = "EMPTY";

    public void advance(
            SolumVfxFrameContext frame,
            SolumVfxParticleRequest request,
            SolumRainPathBuffer paths,
            SolumWeatherCameraMotion cameraMotion) {
        resetFrameStats();
        if (frame == null || request == null || request.isOff()) {
            clear();
            status = "OFF";
            return;
        }
        if (!request.exactWeatherInputs) {
            clear();
            status = "BLOCKED_EXACT_WEATHER_INPUTS_MISSING";
            return;
        }
        if (paths == null || paths.getCount() == 0) {
            clear();
            status = "BLOCKED_PATH_BUFFER_EMPTY";
            return;
        }
        updateCamera(frame, cameraMotion);
        if (!originValid) {
            originX = cameraX;
            originY = cameraY;
            originZ = cameraZ;
            originValid = true;
        }
        acceptedLimit = Math.min(CAPACITY, request.requestedParticles);
        updateExisting(frame.deltaSeconds);
        while (aliveCount > acceptedLimit) removeAt(aliveCount - 1);

        float spawnRate = (float)Math.pow(request.intensity, SOURCE_SPAWN_EXPONENT)
            * SOURCE_SPAWN_COUNT
            * cameraMotion.spawnMultiplier(7.0f);
        spawnAccumulator += frame.deltaSeconds * spawnRate;
        int spawnAttempts = (int)Math.floor(spawnAccumulator);
        spawnAccumulator -= spawnAttempts;
        sourceAttemptedThisFrame = spawnAttempts;
        for (int attempt = 0; attempt < spawnAttempts; attempt++) {
            int particleUniqueId = uniqueId++;
            if (aliveCount >= acceptedLimit) {
                droppedThisFrame++;
                continue;
            }
            if (!spawn(paths, particleUniqueId)) droppedThisFrame++;
        }
        status = aliveCount > 0
            ? "ACTIVE_EXACT_UDS_RAIN_POOL" : "ACTIVE_NO_VALID_VISIBLE_PATHS";
    }

    /** Writes POSITION, UV0 and UV1(alpha,dynamicOpacity) for one pooled Filament draw. */
    public int writeVertices(FloatBuffer output) {
        if (output == null) throw new IllegalArgumentException("rain_vertex_output_missing");
        int required = aliveCount * VERTICES_PER_PARTICLE * FLOATS_PER_VERTEX;
        if (output.capacity() < required) {
            throw new IllegalArgumentException("rain_vertex_output_too_small");
        }
        output.clear();
        visibleThisFrame = 0;
        culledThisFrame = 0;
        for (int index = 0; index < aliveCount; index++) {
            float normalizedAge = clamp(age[index] / lifetime[index], 0.0f, 1.0f);
            float px = lerp(startX[index], endX[index], normalizedAge);
            float py = lerp(startY[index], endY[index], normalizedAge);
            float pz = lerp(startZ[index], endZ[index], normalizedAge);
            float toCameraX = cameraX - px;
            float toCameraY = cameraY - py;
            float toCameraZ = cameraZ - pz;
            float cameraDistance = length(toCameraX, toCameraY, toCameraZ);
            if (cameraDistance <= MIN_CAMERA_DISTANCE_M
                    || cameraDistance >= MAX_CAMERA_DISTANCE_M) {
                culledThisFrame++;
                continue;
            }

            float adjustedX = velocityX[index]
                - cameraVelocityX * CAMERA_LINEAR_FACTOR
                - cameraAngularVelocityX * CAMERA_ANGULAR_FACTOR_M;
            float adjustedY = velocityY[index]
                - cameraVelocityY * CAMERA_LINEAR_FACTOR
                - cameraAngularVelocityY * CAMERA_ANGULAR_FACTOR_M;
            float adjustedZ = velocityZ[index]
                - cameraVelocityZ * CAMERA_LINEAR_FACTOR
                - cameraAngularVelocityZ * CAMERA_ANGULAR_FACTOR_M;
            float adjustedLength = length(adjustedX, adjustedY, adjustedZ);
            if (adjustedLength <= EPSILON) {
                culledThisFrame++;
                continue;
            }
            float particleDirectionX = adjustedX / adjustedLength;
            float particleDirectionY = adjustedY / adjustedLength;
            float particleDirectionZ = adjustedZ / adjustedLength;
            float cameraDirectionX = toCameraX / cameraDistance;
            float cameraDirectionY = toCameraY / cameraDistance;
            float cameraDirectionZ = toCameraZ / cameraDistance;
            float rightX = cameraDirectionY * particleDirectionZ
                - cameraDirectionZ * particleDirectionY;
            float rightY = cameraDirectionZ * particleDirectionX
                - cameraDirectionX * particleDirectionZ;
            float rightZ = cameraDirectionX * particleDirectionY
                - cameraDirectionY * particleDirectionX;
            float rightLength = length(rightX, rightY, rightZ);
            if (rightLength <= EPSILON) {
                rightX = -cameraForwardZ;
                rightY = 0.0f;
                rightZ = cameraForwardX;
                rightLength = length(rightX, rightY, rightZ);
                if (rightLength <= EPSILON) {
                    rightX = 1.0f;
                    rightY = 0.0f;
                    rightZ = 0.0f;
                    rightLength = 1.0f;
                }
            }
            rightX /= rightLength;
            rightY /= rightLength;
            rightZ /= rightLength;
            float upX = -particleDirectionX;
            float upY = -particleDirectionY;
            float upZ = -particleDirectionZ;

            float width = spriteScaleM[index];
            float height = width * (1.0f + adjustedLength * 4.0f);
            if (isEntireQuadBehindCamera(
                    px, py, pz,
                    cameraX, cameraY, cameraZ,
                    cameraForwardX, cameraForwardY, cameraForwardZ,
                    width, height)) {
                culledThisFrame++;
                behindCameraCulledThisFrame++;
                continue;
            }
            float sourceSpeed = length(
                velocityX[index], velocityY[index], velocityZ[index]);
            float speedAlpha = Math.max(1.0f - clamp(sourceSpeed / 50.0f, 0.0f, 1.0f), 0.2f);
            float distanceAlpha = lerp(1.0f, 3.0f, clamp(cameraDistance / 25.0f, 0.0f, 1.0f));
            float particleAlpha = alpha[index] * speedAlpha * distanceAlpha;
            float dynamicOpacity = clamp(cameraDistance / 4.0f + 0.05f, 0.0f, 1.0f);

            putVertex(output, px, py, pz, rightX, rightY, rightZ, upX, upY, upZ,
                width, height, 0.0f, 0.0f, particleAlpha, dynamicOpacity);
            putVertex(output, px, py, pz, rightX, rightY, rightZ, upX, upY, upZ,
                width, height, 1.0f, 0.0f, particleAlpha, dynamicOpacity);
            putVertex(output, px, py, pz, rightX, rightY, rightZ, upX, upY, upZ,
                width, height, 1.0f, 1.0f, particleAlpha, dynamicOpacity);
            putVertex(output, px, py, pz, rightX, rightY, rightZ, upX, upY, upZ,
                width, height, 0.0f, 1.0f, particleAlpha, dynamicOpacity);
            visibleThisFrame++;
        }
        output.flip();
        writtenFloats = output.remaining();
        return visibleThisFrame;
    }

    public void clear() {
        aliveCount = 0;
        uniqueId = 0;
        acceptedLimit = 0;
        spawnAccumulator = 0.0f;
        originValid = false;
        cameraVelocityX = cameraVelocityY = cameraVelocityZ = 0.0f;
        cameraAngularVelocityX = cameraAngularVelocityY = cameraAngularVelocityZ = 0.0f;
        resetFrameStats();
        status = "EMPTY";
    }

    public int getAcceptedLimit() { return acceptedLimit; }
    public int getSpawnedThisFrame() { return spawnedThisFrame; }
    public int getAliveCount() { return aliveCount; }
    public int getVisibleThisFrame() { return visibleThisFrame; }
    public int getCulledThisFrame() { return culledThisFrame; }
    public int getBehindCameraCulledThisFrame() {
        return behindCameraCulledThisFrame;
    }
    public int getDroppedThisFrame() { return droppedThisFrame; }
    public int getSourceAttemptedThisFrame() { return sourceAttemptedThisFrame; }
    public int getWrittenFloats() { return writtenFloats; }
    public long getUploadBytes() { return (long)writtenFloats * 4L; }
    public String getStatus() { return status; }
    public float getParticleAlpha(int index) { return alpha[checked(index)]; }
    public float getParticleScaleM(int index) { return spriteScaleM[checked(index)]; }

    private boolean spawn(SolumRainPathBuffer paths, int particleUniqueId) {
        random.reset();
        int pathIndex = random.nextIntInclusive(
            paths.getCount() - 1,
            particleUniqueId,
            SALT_PATH_AND_BOOL,
            SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        random.nextFloat3(
            1.0f, 1.0f, 1.0f,
            particleUniqueId,
            SALT_SPHERE,
            SolumRainPathBuffer.EMITTER_RANDOM_SEED,
            random3);
        float phi = random3[0] * TWO_PI;
        float cosTheta = random3[1] * 2.0f - 1.0f;
        float radiusCubed = 0.008f + random3[2] * 0.992f;
        float radius = (float)Math.pow(Math.max(0.0f, radiusCubed), 0.333333f);
        float radial = (float)Math.sqrt(Math.max(0.0f, 1.0f - cosTheta * cosTheta));
        float ueOffsetX = (float)Math.cos(phi) * radial * radius;
        float ueOffsetY = (float)Math.sin(phi) * radial * radius;
        float ueOffsetZ = cosTheta * radius;
        float offsetX = ueOffsetY * 0.25f;
        float offsetY = ueOffsetZ * 0.25f;
        float offsetZ = -ueOffsetX * 0.25f;

        float initialAlpha = 0.06f + random.nextFloat(
            0.065f, particleUniqueId, SALT_ALPHA_AND_SCALE,
            SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        float initialScale = 0.5f + random.nextFloat(
            0.2f, particleUniqueId, SALT_ALPHA_AND_SCALE,
            SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        random.nextFloat(
            1.0f, particleUniqueId, SALT_REFRACTION,
            SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        random.nextFloat(
            1.0f, particleUniqueId, SALT_REFRACTION_ROTATION,
            SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        random.nextFloat(
            1.0f, particleUniqueId, SALT_MATERIAL_RANDOM,
            SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        random.nextIntInclusive(
            1, particleUniqueId, SALT_PATH_AND_BOOL,
            SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        random.nextIntInclusive(
            1, particleUniqueId, SALT_PATH_AND_BOOL,
            SolumRainPathBuffer.EMITTER_RANDOM_SEED);

        float pathLifetime = paths.getLifetime(pathIndex);
        if (!paths.isValid(pathIndex)
                || !Float.isFinite(pathLifetime)
                || pathLifetime <= EPSILON) {
            return false;
        }
        int slot = aliveCount++;
        startX[slot] = paths.getStartX(pathIndex) + offsetX;
        startY[slot] = paths.getStartY(pathIndex) + offsetY;
        startZ[slot] = paths.getStartZ(pathIndex) + offsetZ;
        endX[slot] = paths.getEndX(pathIndex) + offsetX;
        endY[slot] = paths.getEndY(pathIndex) + offsetY;
        endZ[slot] = paths.getEndZ(pathIndex) + offsetZ;
        lifetime[slot] = pathLifetime;
        velocityX[slot] = (endX[slot] - startX[slot]) / pathLifetime;
        velocityY[slot] = (endY[slot] - startY[slot]) / pathLifetime;
        velocityZ[slot] = (endZ[slot] - startZ[slot]) / pathLifetime;
        age[slot] = 0.0f;
        alpha[slot] = initialAlpha;
        spriteScaleM[slot] = initialScale * 0.01f;
        spawnedThisFrame++;
        return true;
    }

    private void updateExisting(float deltaSeconds) {
        int index = 0;
        while (index < aliveCount) {
            age[index] += deltaSeconds;
            if (age[index] >= lifetime[index]) {
                removeAt(index);
                continue;
            }
            float normalizedAge = clamp(age[index] / lifetime[index], 0.0f, 1.0f);
            float px = lerp(startX[index], endX[index], normalizedAge);
            float py = lerp(startY[index], endY[index], normalizedAge);
            float pz = lerp(startZ[index], endZ[index], normalizedAge);
            float originDistance = length(px - originX, py - originY, pz - originZ);
            float cameraDistance = length(px - cameraX, py - cameraY, pz - cameraZ);
            if (Math.min(originDistance, cameraDistance) >= MAX_CAMERA_DISTANCE_M) {
                removeAt(index);
                continue;
            }
            index++;
        }
    }

    private void updateCamera(
            SolumVfxFrameContext frame,
            SolumWeatherCameraMotion cameraMotion) {
        if (cameraMotion == null) {
            throw new IllegalArgumentException("rain_camera_motion_missing");
        }
        cameraX = frame.cameraX;
        cameraY = frame.cameraY;
        cameraZ = frame.cameraZ;
        cameraForwardX = frame.cameraForwardX;
        cameraForwardY = frame.cameraForwardY;
        cameraForwardZ = frame.cameraForwardZ;
        cameraVelocityX = cameraMotion.linearX();
        cameraVelocityY = cameraMotion.linearY();
        cameraVelocityZ = cameraMotion.linearZ();
        cameraAngularVelocityX = cameraMotion.angularX();
        cameraAngularVelocityY = cameraMotion.angularY();
        cameraAngularVelocityZ = cameraMotion.angularZ();
    }

    private void removeAt(int index) {
        int last = aliveCount - 1;
        if (index != last) {
            startX[index] = startX[last]; startY[index] = startY[last]; startZ[index] = startZ[last];
            endX[index] = endX[last]; endY[index] = endY[last]; endZ[index] = endZ[last];
            velocityX[index] = velocityX[last];
            velocityY[index] = velocityY[last];
            velocityZ[index] = velocityZ[last];
            age[index] = age[last]; lifetime[index] = lifetime[last];
            alpha[index] = alpha[last]; spriteScaleM[index] = spriteScaleM[last];
        }
        aliveCount = Math.max(0, last);
    }

    private static void putVertex(
            FloatBuffer output,
            float px, float py, float pz,
            float rightX, float rightY, float rightZ,
            float upX, float upY, float upZ,
            float width, float height,
            float u, float v,
            float particleAlpha, float dynamicOpacity) {
        float horizontal = (u - 0.5f) * width;
        float vertical = (v + 0.5f) * height;
        output.put(px + rightX * horizontal + upX * vertical);
        output.put(py + rightY * horizontal + upY * vertical);
        output.put(pz + rightZ * horizontal + upZ * vertical);
        output.put(u * 0.5f);
        output.put(v * 0.5f);
        output.put(particleAlpha);
        output.put(dynamicOpacity);
    }

    private void resetFrameStats() {
        spawnedThisFrame = 0;
        visibleThisFrame = 0;
        culledThisFrame = 0;
        behindCameraCulledThisFrame = 0;
        droppedThisFrame = 0;
        sourceAttemptedThisFrame = 0;
        writtenFloats = 0;
    }

    private int checked(int index) {
        if (index < 0 || index >= aliveCount) {
            throw new IndexOutOfBoundsException("rain_particle_index_" + index);
        }
        return index;
    }

    private static float length(float x, float y, float z) {
        return (float)Math.sqrt(x * x + y * y + z * z);
    }

    static boolean isEntireQuadBehindCamera(
            float particleX, float particleY, float particleZ,
            float cameraX, float cameraY, float cameraZ,
            float forwardX, float forwardY, float forwardZ,
            float width, float height) {
        float forwardLength = length(forwardX, forwardY, forwardZ);
        if (forwardLength <= EPSILON) return false;
        float centerForwardDistance = (
            (particleX - cameraX) * forwardX
                + (particleY - cameraY) * forwardY
                + (particleZ - cameraZ) * forwardZ) / forwardLength;
        // putVertex spans +/- 0.5 width and 0.5..1.5 height. Summing both maximum
        // projected extents is conservative for every velocity-aligned basis: only a quad whose
        // every possible vertex is behind the camera plane is rejected.
        float conservativeForwardExtent = Math.abs(width) * 0.5f
            + Math.abs(height) * 1.5f;
        return centerForwardDistance + conservativeForwardExtent <= 0.0f;
    }

    private static float lerp(float a, float b, float alpha) {
        return a + (b - a) * alpha;
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }
}
