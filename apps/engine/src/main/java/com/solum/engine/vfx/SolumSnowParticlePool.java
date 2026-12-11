package com.solum.engine.vfx;

import java.nio.FloatBuffer;

/** Fixed pooled presenter state for the verified default falling UDS GPU Snow emitter. */
public final class SolumSnowParticlePool {
    public static final int CAPACITY = 2400;
    public static final int VERTICES_PER_PARTICLE = 4;
    public static final int FLOATS_PER_VERTEX = 11;
    public static final int BYTES_PER_VERTEX = FLOATS_PER_VERTEX * 4;

    private static final int SALT_APPEARANCE_FLOAT = -703598052;
    private static final int SALT_APPEARANCE_BOOL = -703598051;
    private static final int SALT_UPDATE_TWIRL = -703597028;
    private static final int SALT_PATH = 1333374239;
    private static final float SOURCE_SPAWN_COUNT = 20000.0f;
    private static final float SOURCE_SPAWN_EXPONENT = 1.5f;
    private static final float MIN_CAMERA_DISTANCE_M = 0.25f;
    private static final float MAX_CAMERA_DISTANCE_M = 100.0f;
    private static final float TWO_PI = 6.283185307179586f;
    private static final float EPSILON = 1.0e-6f;

    private final float[] startX = new float[CAPACITY];
    private final float[] startY = new float[CAPACITY];
    private final float[] startZ = new float[CAPACITY];
    private final float[] endX = new float[CAPACITY];
    private final float[] endY = new float[CAPACITY];
    private final float[] endZ = new float[CAPACITY];
    private final float[] age = new float[CAPACITY];
    private final float[] lifetime = new float[CAPACITY];
    private final float[] pathLifetime = new float[CAPACITY];
    private final float[] alpha = new float[CAPACITY];
    private final float[] spriteSizeM = new float[CAPACITY];
    private final float[] atlasOffsetU = new float[CAPACITY];
    private final float[] atlasOffsetV = new float[CAPACITY];
    private final float[] twirlPhaseX = new float[CAPACITY];
    private final float[] twirlPhaseY = new float[CAPACITY];
    private final float[] twirlPhaseZ = new float[CAPACITY];
    private final float[] twirlAmplitude = new float[CAPACITY];
    private final SolumNiagaraRandom.Sequence appearanceRandom = new SolumNiagaraRandom.Sequence();
    private final SolumNiagaraRandom.Sequence twirlRandom = new SolumNiagaraRandom.Sequence();
    private final SolumNiagaraRandom.Sequence pathRandom = new SolumNiagaraRandom.Sequence();
    private final float[] tangentQuatScratch = new float[4];

    private int aliveCount;
    private int uniqueId;
    private int acceptedLimit;
    private int sourceAttemptedThisFrame;
    private int spawnedThisFrame;
    private int visibleThisFrame;
    private int culledThisFrame;
    private int droppedThisFrame;
    private int writtenFloats;
    private float spawnAccumulator;
    private float elapsedSeconds;
    private float cameraX;
    private float cameraY;
    private float cameraZ;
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
        if (!"Snow".equals(request.systemId) || !request.exactWeatherInputs) {
            clear();
            status = "BLOCKED_EXACT_SNOW_INPUTS_MISSING";
            return;
        }
        if (paths == null || paths.getCount() == 0 || cameraMotion == null) {
            clear();
            status = "BLOCKED_SNOW_PATH_OR_CAMERA_MISSING";
            return;
        }
        cameraX = frame.cameraX;
        cameraY = frame.cameraY;
        cameraZ = frame.cameraZ;
        elapsedSeconds += frame.deltaSeconds;
        acceptedLimit = Math.min(CAPACITY, request.requestedParticles);
        updateExisting(frame.deltaSeconds);
        while (aliveCount > acceptedLimit) removeAt(aliveCount - 1);

        float spawnRate = (float)Math.pow(request.intensity, SOURCE_SPAWN_EXPONENT)
            * SOURCE_SPAWN_COUNT * cameraMotion.spawnMultiplier(7.0f);
        spawnAccumulator += frame.deltaSeconds * spawnRate;
        int attempts = (int)Math.floor(spawnAccumulator);
        spawnAccumulator -= attempts;
        sourceAttemptedThisFrame = attempts;
        for (int attempt = 0; attempt < attempts; attempt++) {
            int particleId = uniqueId++;
            if (aliveCount >= acceptedLimit || !spawn(paths, particleId)) {
                droppedThisFrame++;
            }
        }
        status = aliveCount > 0
            ? "ACTIVE_EXACT_UDS_DEFAULT_FALLING_SNOW_POOL"
            : "ACTIVE_NO_VALID_VISIBLE_SNOW_PATHS";
    }

    /** Writes one velocity-aligned FaceCamera quad per visible flake. */
    public int writeVertices(FloatBuffer output, SolumWeatherCameraMotion cameraMotion, float windIntensity) {
        if (output == null) throw new IllegalArgumentException("snow_vertex_output_missing");
        if (cameraMotion == null) throw new IllegalArgumentException("snow_camera_motion_missing");
        int required = aliveCount * VERTICES_PER_PARTICLE * FLOATS_PER_VERTEX;
        if (output.capacity() < required) throw new IllegalArgumentException("snow_vertex_output_too_small");
        output.clear();
        visibleThisFrame = 0;
        culledThisFrame = 0;
        float snowTwirl = lerp(
            0.15f, 1.0f, clamp(windIntensity / 0.3f, 0.0f, 1.0f));
        for (int index = 0; index < aliveCount; index++) {
            float normalizedAge = clamp(age[index] / pathLifetime[index], 0.0f, 1.0f);
            float baseX = lerp(startX[index], endX[index], normalizedAge);
            float baseY = lerp(startY[index], endY[index], normalizedAge);
            float baseZ = lerp(startZ[index], endZ[index], normalizedAge);
            float twirlX = (float)Math.sin(
                (elapsedSeconds + twirlPhaseX[index]) * TWO_PI / 0.6f)
                * twirlAmplitude[index] * 0.01f;
            float twirlY = (float)Math.sin(
                (elapsedSeconds + twirlPhaseY[index]) * TWO_PI / 0.8f)
                * twirlAmplitude[index] * 0.01f;
            float twirlZ = (float)Math.sin(
                (elapsedSeconds + twirlPhaseZ[index]) * TWO_PI / 0.4f)
                * 0.4f * twirlAmplitude[index] * 0.01f;
            float px = baseX + twirlX * snowTwirl;
            float py = baseY + twirlY * snowTwirl;
            float pz = baseZ + twirlZ * snowTwirl;
            float toCameraX = cameraX - px;
            float toCameraY = cameraY - py;
            float toCameraZ = cameraZ - pz;
            float cameraDistance = length(toCameraX, toCameraY, toCameraZ);
            if (cameraDistance <= MIN_CAMERA_DISTANCE_M
                    || cameraDistance >= MAX_CAMERA_DISTANCE_M) {
                culledThisFrame++;
                continue;
            }
            float safePathLifetime = Math.max(pathLifetime[index], EPSILON);
            float velocityX = (endX[index] - startX[index]) / safePathLifetime
                + twirlX * -15.0f;
            float velocityY = (endY[index] - startY[index]) / safePathLifetime
                + twirlY * -15.0f;
            float velocityZ = (endZ[index] - startZ[index]) / safePathLifetime
                + twirlZ * -15.0f;
            float velocityLength = length(velocityX, velocityY, velocityZ);
            if (velocityLength <= EPSILON) {
                culledThisFrame++;
                continue;
            }
            float directionX = velocityX / velocityLength;
            float directionY = velocityY / velocityLength;
            float directionZ = velocityZ / velocityLength;
            float cameraDirectionX = toCameraX / cameraDistance;
            float cameraDirectionY = toCameraY / cameraDistance;
            float cameraDirectionZ = toCameraZ / cameraDistance;
            float rightX = cameraDirectionY * directionZ - cameraDirectionZ * directionY;
            float rightY = cameraDirectionZ * directionX - cameraDirectionX * directionZ;
            float rightZ = cameraDirectionX * directionY - cameraDirectionY * directionX;
            float rightLength = length(rightX, rightY, rightZ);
            if (rightLength <= EPSILON) {
                rightX = 1.0f;
                rightY = rightZ = 0.0f;
            } else {
                rightX /= rightLength;
                rightY /= rightLength;
                rightZ /= rightLength;
            }
            float upX = cameraDirectionY * rightZ - cameraDirectionZ * rightY;
            float upY = cameraDirectionZ * rightX - cameraDirectionX * rightZ;
            float upZ = cameraDirectionX * rightY - cameraDirectionY * rightX;
            packTangentFrame(
                rightX, rightY, rightZ,
                upX, upY, upZ,
                cameraDirectionX, cameraDirectionY, cameraDirectionZ,
                tangentQuatScratch);
            float size = spriteSizeM[index];
            float u0 = atlasOffsetU[index];
            float v0 = atlasOffsetV[index];
            putVertex(output, px, py, pz, rightX, rightY, rightZ, upX, upY, upZ,
                tangentQuatScratch, size, 0.0f, 0.0f, u0, v0, alpha[index]);
            putVertex(output, px, py, pz, rightX, rightY, rightZ, upX, upY, upZ,
                tangentQuatScratch, size, 1.0f, 0.0f, u0, v0, alpha[index]);
            putVertex(output, px, py, pz, rightX, rightY, rightZ, upX, upY, upZ,
                tangentQuatScratch, size, 1.0f, 1.0f, u0, v0, alpha[index]);
            putVertex(output, px, py, pz, rightX, rightY, rightZ, upX, upY, upZ,
                tangentQuatScratch, size, 0.0f, 1.0f, u0, v0, alpha[index]);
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
        elapsedSeconds = 0.0f;
        resetFrameStats();
        status = "EMPTY";
    }

    public int getAcceptedLimit() { return acceptedLimit; }
    public int getSourceAttemptedThisFrame() { return sourceAttemptedThisFrame; }
    public int getSpawnedThisFrame() { return spawnedThisFrame; }
    public int getAliveCount() { return aliveCount; }
    public int getCulledThisFrame() { return culledThisFrame; }
    public int getDroppedThisFrame() { return droppedThisFrame; }
    public long getUploadBytes() { return (long)writtenFloats * 4L; }
    public String getStatus() { return status; }
    public float getParticleAlpha(int index) { return alpha[checked(index)]; }
    public float getParticleSizeM(int index) { return spriteSizeM[checked(index)]; }

    private boolean spawn(SolumRainPathBuffer paths, int particleId) {
        appearanceRandom.reset();
        float alphaRandom = appearanceRandom.nextFloat(
            1.0f, particleId, SALT_APPEARANCE_FLOAT, SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        float particleAlpha = lerp(0.15f, 0.6f,
            (float)Math.pow(Math.max(0.0f, alphaRandom), 15.0f));
        float sizeCm = 1.0f + appearanceRandom.nextFloat(
            1.4f, particleId, SALT_APPEARANCE_FLOAT, SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        appearanceRandom.nextFloat(
            2.0f, particleId, SALT_APPEARANCE_FLOAT, SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        appearanceRandom.nextFloat(
            2.0f, particleId, SALT_APPEARANCE_FLOAT, SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        float offsetU = appearanceRandom.nextIntInclusive(
            1, particleId, SALT_APPEARANCE_BOOL, SolumRainPathBuffer.EMITTER_RANDOM_SEED) == 0
            ? 0.5f : 0.0f;
        float offsetV = appearanceRandom.nextIntInclusive(
            1, particleId, SALT_APPEARANCE_BOOL, SolumRainPathBuffer.EMITTER_RANDOM_SEED) == 0
            ? 0.5f : 0.0f;

        pathRandom.reset();
        int pathIndex = pathRandom.nextIntInclusive(
            paths.getCount() - 1, particleId, SALT_PATH, SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        if (!paths.isValid(pathIndex)) return false;
        float pathLifetime = paths.getLifetime(pathIndex);
        if (!Float.isFinite(pathLifetime) || pathLifetime <= EPSILON) return false;

        twirlRandom.reset();
        float phaseX = twirlRandom.nextFloat(
            9.0f, particleId, SALT_UPDATE_TWIRL, SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        float phaseY = twirlRandom.nextFloat(
            9.0f, particleId, SALT_UPDATE_TWIRL, SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        float phaseZ = twirlRandom.nextFloat(
            9.0f, particleId, SALT_UPDATE_TWIRL, SolumRainPathBuffer.EMITTER_RANDOM_SEED);
        float amplitude = 2.0f + twirlRandom.nextFloat(
            5.0f, particleId, SALT_UPDATE_TWIRL, SolumRainPathBuffer.EMITTER_RANDOM_SEED);

        int slot = aliveCount++;
        startX[slot] = paths.getStartX(pathIndex);
        startY[slot] = paths.getStartY(pathIndex);
        startZ[slot] = paths.getStartZ(pathIndex);
        endX[slot] = paths.getEndX(pathIndex);
        endY[slot] = paths.getEndY(pathIndex);
        endZ[slot] = paths.getEndZ(pathIndex);
        age[slot] = 0.0f;
        lifetime[slot] = 5.0f;
        this.pathLifetime[slot] = pathLifetime;
        alpha[slot] = particleAlpha;
        spriteSizeM[slot] = sizeCm * 0.01f;
        atlasOffsetU[slot] = offsetU;
        atlasOffsetV[slot] = offsetV;
        twirlPhaseX[slot] = phaseX;
        twirlPhaseY[slot] = phaseY;
        twirlPhaseZ[slot] = phaseZ;
        twirlAmplitude[slot] = amplitude;
        spawnedThisFrame++;
        return true;
    }

    private void updateExisting(float deltaSeconds) {
        int index = 0;
        while (index < aliveCount) {
            age[index] += deltaSeconds;
            if (age[index] >= lifetime[index]) {
                removeAt(index);
            } else {
                index++;
            }
        }
    }

    private void removeAt(int index) {
        int last = aliveCount - 1;
        if (index != last) {
            startX[index] = startX[last]; startY[index] = startY[last]; startZ[index] = startZ[last];
            endX[index] = endX[last]; endY[index] = endY[last]; endZ[index] = endZ[last];
            age[index] = age[last]; lifetime[index] = lifetime[last];
            pathLifetime[index] = pathLifetime[last]; alpha[index] = alpha[last];
            spriteSizeM[index] = spriteSizeM[last];
            atlasOffsetU[index] = atlasOffsetU[last]; atlasOffsetV[index] = atlasOffsetV[last];
            twirlPhaseX[index] = twirlPhaseX[last]; twirlPhaseY[index] = twirlPhaseY[last];
            twirlPhaseZ[index] = twirlPhaseZ[last]; twirlAmplitude[index] = twirlAmplitude[last];
        }
        aliveCount = Math.max(0, last);
    }

    private static void putVertex(
            FloatBuffer output,
            float px, float py, float pz,
            float rightX, float rightY, float rightZ,
            float upX, float upY, float upZ,
            float[] tangentQuat,
            float size,
            float u, float v,
            float atlasU, float atlasV,
            float particleAlpha) {
        float horizontal = (u - 0.5f) * size;
        float vertical = (v + 0.5f) * size;
        output.put(px + rightX * horizontal + upX * vertical);
        output.put(py + rightY * horizontal + upY * vertical);
        output.put(pz + rightZ * horizontal + upZ * vertical);
        output.put(u * 0.5f + atlasU);
        output.put(v * 0.5f + atlasV);
        output.put(particleAlpha);
        output.put(1.0f);
        output.put(tangentQuat[0]);
        output.put(tangentQuat[1]);
        output.put(tangentQuat[2]);
        output.put(tangentQuat[3]);
    }

    /** Shared packing retains the existing snow frame convention. */
    static void packTangentFrame(
            float tx, float ty, float tz,
            float bx, float by, float bz,
            float nx, float ny, float nz,
            float[] output) {
        SolumVfxTangentFrame.packTangentFrame(tx,ty,tz,bx,by,bz,nx,ny,nz,output);
    }

    private void resetFrameStats() {
        sourceAttemptedThisFrame = 0;
        spawnedThisFrame = 0;
        visibleThisFrame = 0;
        culledThisFrame = 0;
        droppedThisFrame = 0;
        writtenFloats = 0;
    }

    private int checked(int index) {
        if (index < 0 || index >= aliveCount) throw new IndexOutOfBoundsException("snow_particle_index_" + index);
        return index;
    }

    private static float length(float x, float y, float z) {
        return (float)Math.sqrt(x * x + y * y + z * z);
    }

    private static float lerp(float a, float b, float alpha) {
        return a + (b - a) * alpha;
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }
}
