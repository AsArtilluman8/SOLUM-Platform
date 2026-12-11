package com.solum.engine.vfx;

import java.nio.FloatBuffer;

/**
 * Fixed Card/Spot particle state for the exact active UDS Dust visible emitters.
 *
 * <p>The two source emitters keep independent random streams, spawn accumulators and accepted
 * limits. Their active Niagara renderers share one material graph but override its Dust Sheet
 * parameter with different exact textures. One selector in the vertex color lets the pooled
 * Filament draw preserve that split without collapsing source semantics.</p>
 */
public final class SolumDustParticlePool {
    public static final int CAPACITY = 2400;
    public static final int VERTICES_PER_PARTICLE = 4;
    public static final int FLOATS_PER_VERTEX = 9;
    public static final int BYTES_PER_VERTEX = FLOATS_PER_VERTEX * 4;

    private static final int EMITTER_RANDOM_SEED = 0;
    private static final float CARD_SOURCE_RATE = 1000.0f;
    private static final float SPOT_SOURCE_RATE = 10000.0f;
    private static final float SOURCE_RATE_TOTAL = CARD_SOURCE_RATE + SPOT_SOURCE_RATE;
    private static final float UDW_DUST_ALPHA = 0.6f;
    private static final float UDW_ALPHA_WRITER_SCALE = 0.55f;
    private static final float MIN_CAMERA_DISTANCE_M = 0.25f;
    private static final float MAX_CAMERA_DISTANCE_M = 10000.0f;
    private static final float TWO_PI = 6.283185307179586f;
    private static final float EPSILON = 1.0e-6f;

    private static final class Branch {
        final boolean spot;
        final int pathSalt;
        final int offsetSalt;
        final int appearanceSalt;
        final float sourceRate;
        final float colorMinimum;
        final float colorMaximum;
        final float alphaMinimum;
        final float alphaMaximum;
        final float sizeMinimumCm;
        final float sizeMaximumCm;

        final float[] startX = new float[CAPACITY];
        final float[] startY = new float[CAPACITY];
        final float[] startZ = new float[CAPACITY];
        final float[] endX = new float[CAPACITY];
        final float[] endY = new float[CAPACITY];
        final float[] endZ = new float[CAPACITY];
        final float[] age = new float[CAPACITY];
        final float[] lifetime = new float[CAPACITY];
        final float[] color = new float[CAPACITY];
        final float[] alpha = new float[CAPACITY];
        final float[] sizeM = new float[CAPACITY];
        final float[] rotationRadians = new float[CAPACITY];
        final int[] subImage = new int[CAPACITY];
        final SolumNiagaraRandom.Sequence pathRandom = new SolumNiagaraRandom.Sequence();
        final SolumNiagaraRandom.Sequence offsetRandom = new SolumNiagaraRandom.Sequence();
        final SolumNiagaraRandom.Sequence appearanceRandom = new SolumNiagaraRandom.Sequence();
        final float[] random3 = new float[3];

        int aliveCount;
        int uniqueId;
        int acceptedLimit;
        int sourceAttemptedThisFrame;
        int spawnedThisFrame;
        int droppedThisFrame;
        float spawnAccumulator;

        Branch(
                boolean spot,
                int pathSalt,
                int offsetSalt,
                int appearanceSalt,
                float sourceRate,
                float colorMinimum,
                float colorMaximum,
                float alphaMinimum,
                float alphaMaximum,
                float sizeMinimumCm,
                float sizeMaximumCm) {
            this.spot = spot;
            this.pathSalt = pathSalt;
            this.offsetSalt = offsetSalt;
            this.appearanceSalt = appearanceSalt;
            this.sourceRate = sourceRate;
            this.colorMinimum = colorMinimum;
            this.colorMaximum = colorMaximum;
            this.alphaMinimum = alphaMinimum;
            this.alphaMaximum = alphaMaximum;
            this.sizeMinimumCm = sizeMinimumCm;
            this.sizeMaximumCm = sizeMaximumCm;
        }

        void advance(
                float deltaSeconds,
                float dustScale,
                int nextAcceptedLimit,
                SolumDustPathBuffer paths,
                float cameraSpawnMultiplier) {
            sourceAttemptedThisFrame = 0;
            spawnedThisFrame = 0;
            droppedThisFrame = 0;
            acceptedLimit = Math.max(0, Math.min(CAPACITY, nextAcceptedLimit));
            updateExisting(deltaSeconds);
            while (aliveCount > acceptedLimit) removeAt(aliveCount - 1);

            float spawnRate = dustScale * sourceRate * cameraSpawnMultiplier;
            spawnAccumulator += deltaSeconds * spawnRate;
            int attempts = (int)Math.floor(spawnAccumulator);
            spawnAccumulator -= attempts;
            sourceAttemptedThisFrame = attempts;
            float spriteAlpha = dustScale * UDW_DUST_ALPHA * UDW_ALPHA_WRITER_SCALE;
            for (int attempt = 0; attempt < attempts; attempt++) {
                int particleId = uniqueId++;
                if (aliveCount >= acceptedLimit || !spawn(paths, particleId, spriteAlpha)) {
                    droppedThisFrame++;
                }
            }
        }

        private boolean spawn(
                SolumDustPathBuffer paths,
                int particleId,
                float spriteAlpha) {
            pathRandom.reset();
            int pathIndex = pathRandom.nextIntInclusive(
                paths.getCount() - 1, particleId, pathSalt, EMITTER_RANDOM_SEED);
            if (!paths.isValid(pathIndex)) return false;
            float pathLifetime = paths.getLifetime(pathIndex);
            if (!Float.isFinite(pathLifetime) || pathLifetime <= EPSILON) return false;

            offsetRandom.reset();
            offsetRandom.nextFloat3(
                TWO_PI, 2.0f, 0.992f,
                particleId, offsetSalt, EMITTER_RANDOM_SEED,
                random3);
            float phi = random3[0];
            float cosTheta = random3[1] - 1.0f;
            float radius = (float)Math.pow(0.008f + random3[2], 0.333333f) * 0.25f;
            float radial = (float)Math.sqrt(Math.max(0.0f, 1.0f - cosTheta * cosTheta));
            float ueOffsetX = (float)Math.cos(phi) * radial * radius;
            float ueOffsetY = (float)Math.sin(phi) * radial * radius;
            float ueOffsetZ = cosTheta * radius;
            float offsetX = ueOffsetY;
            float offsetY = ueOffsetZ;
            float offsetZ = -ueOffsetX;

            appearanceRandom.reset();
            float particleColor = colorMinimum + appearanceRandom.nextFloat(
                colorMaximum - colorMinimum,
                particleId, appearanceSalt, EMITTER_RANDOM_SEED);
            float particleAlpha = spriteAlpha * (alphaMinimum + appearanceRandom.nextFloat(
                alphaMaximum - alphaMinimum,
                particleId, appearanceSalt, EMITTER_RANDOM_SEED));
            float particleSizeM = (sizeMinimumCm + appearanceRandom.nextFloat(
                sizeMaximumCm - sizeMinimumCm,
                particleId, appearanceSalt, EMITTER_RANDOM_SEED)) * 0.01f;
            float particleRotation = appearanceRandom.nextFloat(
                360.0f, particleId, appearanceSalt, EMITTER_RANDOM_SEED)
                * (TWO_PI / 360.0f);
            // MaterialRandom is authored and consumed even though Dust_ParticleMat does not bind it.
            appearanceRandom.nextFloat(
                1.0f, particleId, appearanceSalt, EMITTER_RANDOM_SEED);
            int particleSubImage = Math.round(appearanceRandom.nextFloat(
                3.0f, particleId, appearanceSalt, EMITTER_RANDOM_SEED));

            int slot = aliveCount++;
            startX[slot] = paths.getStartX(pathIndex) + offsetX;
            startY[slot] = paths.getStartY(pathIndex) + offsetY;
            startZ[slot] = paths.getStartZ(pathIndex) + offsetZ;
            endX[slot] = paths.getEndX(pathIndex) + offsetX;
            endY[slot] = paths.getEndY(pathIndex) + offsetY;
            endZ[slot] = paths.getEndZ(pathIndex) + offsetZ;
            age[slot] = 0.0f;
            lifetime[slot] = pathLifetime;
            color[slot] = particleColor;
            alpha[slot] = particleAlpha;
            sizeM[slot] = particleSizeM;
            rotationRadians[slot] = particleRotation;
            subImage[slot] = Math.max(0, Math.min(3, particleSubImage));
            spawnedThisFrame++;
            return true;
        }

        private void updateExisting(float deltaSeconds) {
            int index = 0;
            while (index < aliveCount) {
                age[index] += deltaSeconds;
                if (age[index] >= lifetime[index]) removeAt(index);
                else index++;
            }
        }

        private void removeAt(int index) {
            int last = aliveCount - 1;
            if (index != last) {
                startX[index] = startX[last]; startY[index] = startY[last];
                startZ[index] = startZ[last]; endX[index] = endX[last];
                endY[index] = endY[last]; endZ[index] = endZ[last];
                age[index] = age[last]; lifetime[index] = lifetime[last];
                color[index] = color[last]; alpha[index] = alpha[last];
                sizeM[index] = sizeM[last];
                rotationRadians[index] = rotationRadians[last];
                subImage[index] = subImage[last];
            }
            aliveCount = Math.max(0, last);
        }

        void clear() {
            aliveCount = 0;
            uniqueId = 0;
            acceptedLimit = 0;
            sourceAttemptedThisFrame = 0;
            spawnedThisFrame = 0;
            droppedThisFrame = 0;
            spawnAccumulator = 0.0f;
        }
    }

    private final Branch card = new Branch(
        false, 2045129423, 2045129424, 2045129425,
        CARD_SOURCE_RATE, 0.2f, 1.0f, 0.1f, 0.3f, 70.0f, 150.0f);
    private final Branch spot = new Branch(
        true, 473568217, 473568218, 473568219,
        SPOT_SOURCE_RATE, 0.2f, 0.9f, 0.3f, 0.5f, 1.5f, 3.0f);

    private int acceptedLimit;
    private int visibleThisFrame;
    private int culledThisFrame;
    private int writtenFloats;
    private float cameraX;
    private float cameraY;
    private float cameraZ;
    private String status = "EMPTY";

    public void advance(
            SolumVfxFrameContext frame,
            SolumVfxParticleRequest request,
            SolumDustPathBuffer paths,
            SolumWeatherCameraMotion cameraMotion) {
        visibleThisFrame = 0;
        culledThisFrame = 0;
        writtenFloats = 0;
        if (frame == null || request == null || request.isOff()) {
            clear();
            status = "OFF";
            return;
        }
        if (!"Dust".equals(request.systemId) || !request.exactWeatherInputs) {
            clear();
            status = "BLOCKED_EXACT_DUST_INPUTS_MISSING";
            return;
        }
        if (paths == null || paths.getCount() == 0 || cameraMotion == null) {
            clear();
            status = "BLOCKED_DUST_PATH_OR_CAMERA_MISSING";
            return;
        }
        cameraX = frame.cameraX;
        cameraY = frame.cameraY;
        cameraZ = frame.cameraZ;
        acceptedLimit = Math.min(CAPACITY, request.requestedParticles);
        int cardLimit = (int)Math.floor(
            acceptedLimit * (CARD_SOURCE_RATE / SOURCE_RATE_TOTAL));
        int spotLimit = acceptedLimit - cardLimit;
        float cameraSpawnMultiplier = cameraMotion.spawnMultiplier(7.0f);
        card.advance(
            frame.deltaSeconds, request.intensity, cardLimit, paths, cameraSpawnMultiplier);
        spot.advance(
            frame.deltaSeconds, request.intensity, spotLimit, paths, cameraSpawnMultiplier);
        status = getAliveCount() > 0
            ? "ACTIVE_EXACT_UDS_DUST_CARD_SPOT_POOLS"
            : "ACTIVE_NO_VALID_VISIBLE_DUST_PATHS";
    }

    /** Writes POSITION, 2x2-atlas UV0 and COLOR(color, alpha, Card/Spot selector, one). */
    public int writeVertices(FloatBuffer output) {
        if (output == null) throw new IllegalArgumentException("dust_vertex_output_missing");
        int required = getAliveCount() * VERTICES_PER_PARTICLE * FLOATS_PER_VERTEX;
        if (output.capacity() < required) {
            throw new IllegalArgumentException("dust_vertex_output_too_small");
        }
        output.clear();
        visibleThisFrame = 0;
        culledThisFrame = 0;
        writeBranch(output, card);
        writeBranch(output, spot);
        output.flip();
        writtenFloats = output.remaining();
        return visibleThisFrame;
    }

    public void clear() {
        card.clear();
        spot.clear();
        acceptedLimit = 0;
        visibleThisFrame = 0;
        culledThisFrame = 0;
        writtenFloats = 0;
        status = "EMPTY";
    }

    public int getAcceptedLimit() { return acceptedLimit; }
    public int getSourceAttemptedThisFrame() {
        return card.sourceAttemptedThisFrame + spot.sourceAttemptedThisFrame;
    }
    public int getCardSourceAttemptedThisFrame() { return card.sourceAttemptedThisFrame; }
    public int getSpotSourceAttemptedThisFrame() { return spot.sourceAttemptedThisFrame; }
    public int getSpawnedThisFrame() { return card.spawnedThisFrame + spot.spawnedThisFrame; }
    public int getAliveCount() { return card.aliveCount + spot.aliveCount; }
    public int getCardAliveCount() { return card.aliveCount; }
    public int getSpotAliveCount() { return spot.aliveCount; }
    public int getCulledThisFrame() { return culledThisFrame; }
    public int getDroppedThisFrame() { return card.droppedThisFrame + spot.droppedThisFrame; }
    public long getUploadBytes() { return (long)writtenFloats * 4L; }
    public String getStatus() { return status; }
    public float getCardColor(int index) { return card.color[checked(card, index)]; }
    public float getCardAlpha(int index) { return card.alpha[checked(card, index)]; }
    public float getCardSizeM(int index) { return card.sizeM[checked(card, index)]; }
    public float getSpotColor(int index) { return spot.color[checked(spot, index)]; }
    public float getSpotAlpha(int index) { return spot.alpha[checked(spot, index)]; }
    public float getSpotSizeM(int index) { return spot.sizeM[checked(spot, index)]; }

    private void writeBranch(FloatBuffer output, Branch branch) {
        for (int index = 0; index < branch.aliveCount; index++) {
            float normalizedAge = clamp(
                branch.age[index] / branch.lifetime[index], 0.0f, 1.0f);
            float px = lerp(branch.startX[index], branch.endX[index], normalizedAge);
            float py = lerp(branch.startY[index], branch.endY[index], normalizedAge);
            float pz = lerp(branch.startZ[index], branch.endZ[index], normalizedAge);
            float toCameraX = cameraX - px;
            float toCameraY = cameraY - py;
            float toCameraZ = cameraZ - pz;
            float cameraDistance = length(toCameraX, toCameraY, toCameraZ);
            if (cameraDistance <= MIN_CAMERA_DISTANCE_M
                    || cameraDistance >= MAX_CAMERA_DISTANCE_M) {
                culledThisFrame++;
                continue;
            }
            float cameraDirectionX = toCameraX / cameraDistance;
            float cameraDirectionY = toCameraY / cameraDistance;
            float cameraDirectionZ = toCameraZ / cameraDistance;
            float rightX = cameraDirectionZ;
            float rightY = 0.0f;
            float rightZ = -cameraDirectionX;
            float rightLength = length(rightX, rightY, rightZ);
            if (rightLength <= EPSILON) {
                rightX = 1.0f;
                rightY = rightZ = 0.0f;
            } else {
                rightX /= rightLength;
                rightZ /= rightLength;
            }
            float upX = cameraDirectionY * rightZ - cameraDirectionZ * rightY;
            float upY = cameraDirectionZ * rightX - cameraDirectionX * rightZ;
            float upZ = cameraDirectionX * rightY - cameraDirectionY * rightX;
            float rotation = branch.rotationRadians[index];
            float cos = (float)Math.cos(rotation);
            float sin = (float)Math.sin(rotation);
            float rotatedRightX = rightX * cos + upX * sin;
            float rotatedRightY = rightY * cos + upY * sin;
            float rotatedRightZ = rightZ * cos + upZ * sin;
            float rotatedUpX = upX * cos - rightX * sin;
            float rotatedUpY = upY * cos - rightY * sin;
            float rotatedUpZ = upZ * cos - rightZ * sin;
            float ageDistance = Math.abs(normalizedAge - 0.5f);
            float ageOpacity = 1.0f - clamp((ageDistance - 0.3f) / 0.2f, 0.0f, 1.0f);
            float particleAlpha = branch.alpha[index] * ageOpacity;
            int frame = branch.subImage[index];
            float atlasU = (frame & 1) * 0.5f;
            float atlasV = ((frame >> 1) & 1) * 0.5f;
            float size = branch.sizeM[index];
            putVertex(output, px, py, pz,
                rotatedRightX, rotatedRightY, rotatedRightZ,
                rotatedUpX, rotatedUpY, rotatedUpZ,
                size, 0.0f, 0.0f, atlasU, atlasV,
                branch.color[index], particleAlpha, branch.spot ? 1.0f : 0.0f);
            putVertex(output, px, py, pz,
                rotatedRightX, rotatedRightY, rotatedRightZ,
                rotatedUpX, rotatedUpY, rotatedUpZ,
                size, 1.0f, 0.0f, atlasU, atlasV,
                branch.color[index], particleAlpha, branch.spot ? 1.0f : 0.0f);
            putVertex(output, px, py, pz,
                rotatedRightX, rotatedRightY, rotatedRightZ,
                rotatedUpX, rotatedUpY, rotatedUpZ,
                size, 1.0f, 1.0f, atlasU, atlasV,
                branch.color[index], particleAlpha, branch.spot ? 1.0f : 0.0f);
            putVertex(output, px, py, pz,
                rotatedRightX, rotatedRightY, rotatedRightZ,
                rotatedUpX, rotatedUpY, rotatedUpZ,
                size, 0.0f, 1.0f, atlasU, atlasV,
                branch.color[index], particleAlpha, branch.spot ? 1.0f : 0.0f);
            visibleThisFrame++;
        }
    }

    private static void putVertex(
            FloatBuffer output,
            float px, float py, float pz,
            float rightX, float rightY, float rightZ,
            float upX, float upY, float upZ,
            float size,
            float u, float v,
            float atlasU, float atlasV,
            float color,
            float alpha,
            float spotSelector) {
        float horizontal = (u - 0.5f) * size;
        float vertical = (v - 0.5f) * size;
        output.put(px + rightX * horizontal + upX * vertical);
        output.put(py + rightY * horizontal + upY * vertical);
        output.put(pz + rightZ * horizontal + upZ * vertical);
        output.put(u * 0.5f + atlasU);
        output.put(v * 0.5f + atlasV);
        output.put(color);
        output.put(alpha);
        output.put(spotSelector);
        output.put(1.0f);
    }

    private static int checked(Branch branch, int index) {
        if (index < 0 || index >= branch.aliveCount) {
            throw new IndexOutOfBoundsException(
                (branch.spot ? "dust_spot_index_" : "dust_card_index_") + index);
        }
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
