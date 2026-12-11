package com.solum.engine.vfx;

/**
 * Bounded CPU producer for the exact active UDS Dust collision/path chain.
 *
 * <p>Constants and call order are reduced from the hash-gated Dust GPU_Collision translation,
 * Dust_GeneralVelocity graph and UDW Blueprint writers. Values are converted from UE centimetres
 * to SOLUM/Filament metres only at this boundary.</p>
 */
public final class SolumDustPathBuffer {
    public static final int CAPACITY = 2000;
    public static final float PATHS_PER_SECOND = 2000.0f;
    public static final float MAX_SPAWN_DISTANCE_M = 16.0f;
    public static final float MAX_PATH_EXTENT_M = 60.0f;

    private static final int EMITTER_RANDOM_SEED = 0;
    private static final int SALT_RANGE = -566884720;
    private static final int SALT_UNIT_VECTOR = -566884719;
    private static final int SALT_BIAS = -566884718;
    private static final int SALT_DISTANCE = -566884717;
    private static final int SALT_RADIAL = -566884716;
    private static final int SALT_VERTICAL = -566884715;
    private static final float TWO_PI_GENERATED = 6.28319f;
    private static final float TWO_PI = 6.283185307179586f;
    private static final float EPSILON = 1.0e-6f;
    private static final float WIND_VELOCITY_M_PER_SECOND = 14.0f;
    private static final float MAX_LIFETIME_SECONDS = 2.0f;
    private static final float SPAWN_BOX_HEIGHT_M = 25.0f;
    private static final float SPAWN_DISTANCE_DISTRIBUTION = 3.0f;
    private static final float CEILING_CHECK_HEIGHT_M = 35.0f;

    private final float[] startX = new float[CAPACITY];
    private final float[] startY = new float[CAPACITY];
    private final float[] startZ = new float[CAPACITY];
    private final float[] endX = new float[CAPACITY];
    private final float[] endY = new float[CAPACITY];
    private final float[] endZ = new float[CAPACITY];
    private final float[] lifetime = new float[CAPACITY];
    private final boolean[] valid = new boolean[CAPACITY];
    private final SolumNiagaraRandom.Sequence random = new SolumNiagaraRandom.Sequence();
    private final float[] randomVector = new float[3];
    private final float[] velocity = new float[3];
    private final float[] specificVelocity = new float[3];
    private final SolumVfxSceneHit hit = new SolumVfxSceneHit();

    private int writeIndex;
    private int count;
    private int validCount;
    private int uniqueId;
    private float spawnAccumulator;
    private String status = "EMPTY";

    public int advance(SolumVfxFrameContext frame, SolumVfxParticleRequest request) {
        if (frame == null || request == null || request.isOff()) {
            status = "OFF";
            return 0;
        }
        if (!"Dust".equals(request.systemId) || !request.exactWeatherInputs) {
            status = "BLOCKED_EXACT_DUST_INPUTS_MISSING";
            return 0;
        }
        if (frame.sceneQuery == null) {
            status = "BLOCKED_SCENE_QUERY_MISSING";
            return 0;
        }
        spawnAccumulator += frame.deltaSeconds * PATHS_PER_SECOND;
        int requested = Math.min(CAPACITY, (int)Math.floor(spawnAccumulator));
        spawnAccumulator -= requested;
        int produced = 0;
        for (int index = 0; index < requested; index++) {
            if (produce(frame, request, uniqueId++)) produced++;
        }
        status = produced > 0
            ? "ACTIVE_EXACT_UDS_DUST_PATHS" : "ACTIVE_NO_VALID_DUST_GROUND_HITS";
        return produced;
    }

    public void clear() {
        writeIndex = 0;
        count = 0;
        validCount = 0;
        uniqueId = 0;
        spawnAccumulator = 0.0f;
        status = "EMPTY";
        for (int index = 0; index < CAPACITY; index++) valid[index] = false;
    }

    public int getCount() { return count; }
    public int getValidCount() { return validCount; }
    public String getStatus() { return status; }
    public boolean isValid(int index) { return valid[checked(index)]; }
    public float getStartX(int index) { return startX[checked(index)]; }
    public float getStartY(int index) { return startY[checked(index)]; }
    public float getStartZ(int index) { return startZ[checked(index)]; }
    public float getEndX(int index) { return endX[checked(index)]; }
    public float getEndY(int index) { return endY[checked(index)]; }
    public float getEndZ(int index) { return endZ[checked(index)]; }
    public float getLifetime(int index) { return lifetime[checked(index)]; }

    /** Exact Dust_GeneralVelocity after canonical UE-to-Filament coordinate conversion. */
    public static void computeGeneralVelocity(
            float windIntensity,
            float directionX,
            float directionZ,
            float[] output) {
        if (output == null || output.length < 3) {
            throw new IllegalArgumentException("dust_velocity_output_too_small");
        }
        float directionLength = (float)Math.sqrt(
            directionX * directionX + directionZ * directionZ);
        if (!Float.isFinite(directionLength) || directionLength <= EPSILON) {
            directionX = 0.0f;
            directionZ = 1.0f;
        } else {
            directionX /= directionLength;
            directionZ /= directionLength;
        }
        float windScale = windIntensity * windIntensity * WIND_VELOCITY_M_PER_SECOND;
        output[0] = directionX * windScale;
        output[1] = -0.1f * windScale - 0.25f;
        output[2] = directionZ * windScale;
    }

    private boolean produce(
            SolumVfxFrameContext frame,
            SolumVfxParticleRequest request,
            int particleUniqueId) {
        random.reset();
        computeGeneralVelocity(
            request.windIntensity,
            request.windDirectionX,
            request.windDirectionZ,
            velocity);

        float velocityScale = 0.8f + random.nextFloat(
            0.6f, particleUniqueId, SALT_RANGE, EMITTER_RANDOM_SEED);
        float baseX = velocity[0] * velocityScale;
        float baseY = velocity[1] * velocityScale;
        float baseZ = velocity[2] * velocityScale;
        float baseLength = length(baseX, baseY, baseZ);

        random.nextFloat3(
            TWO_PI_GENERATED, 2.0f, 0.0f,
            particleUniqueId, SALT_UNIT_VECTOR, EMITTER_RANDOM_SEED,
            randomVector);
        float phi = randomVector[0];
        float cosTheta = randomVector[1] - 1.0f;
        float radial = (float)Math.sqrt(Math.max(0.0f, 1.0f - cosTheta * cosTheta));
        float ueRandomX = (float)Math.cos(phi) * radial;
        float ueRandomY = (float)Math.sin(phi) * radial;
        float ueRandomZ = cosTheta;
        // The compiled helper also evaluates its unused 2D output.
        random.nextFloat(
            TWO_PI_GENERATED, particleUniqueId, SALT_RANGE, EMITTER_RANDOM_SEED);
        float randomRendererX = ueRandomY;
        float randomRendererY = ueRandomZ;
        float randomRendererZ = -ueRandomX;
        float randomization = lerp(
            0.45f, 0.15f, request.windIntensity * request.windIntensity);
        specificVelocity[0] = lerp(baseX, randomRendererX * baseLength, randomization);
        specificVelocity[1] = lerp(baseY, randomRendererY * baseLength, randomization);
        specificVelocity[2] = lerp(baseZ, randomRendererZ * baseLength, randomization);

        float ueForwardX = -frame.cameraForwardZ;
        float ueForwardY = frame.cameraForwardX;
        float ueForwardZ = frame.cameraForwardY;
        float horizontalForwardLength = (float)Math.sqrt(
            ueForwardX * ueForwardX + ueForwardY * ueForwardY);
        float directionX = horizontalForwardLength < 0.02f
            ? 1.0f : ueForwardX / horizontalForwardLength;
        float directionY = horizontalForwardLength < 0.02f
            ? 0.0f : ueForwardY / horizontalForwardLength;
        float nearAngle = -0.2f + random.nextFloat(
            0.4f, particleUniqueId, SALT_RANGE, EMITTER_RANDOM_SEED);
        float wideAngle = -0.5f + random.nextFloat(
            1.0f, particleUniqueId, SALT_RANGE, EMITTER_RANDOM_SEED);
        float biasRandom = random.nextFloat(
            1.0f, particleUniqueId, SALT_BIAS, EMITTER_RANDOM_SEED);
        float forwardWeight = (float)Math.pow(
            Math.max(0.0f, biasRandom), 0.9f * horizontalForwardLength);
        float normalizedAngle = lerp(nearAngle, wideAngle, forwardWeight);
        normalizedAngle = lerp(
            normalizedAngle,
            wideAngle,
            (float)Math.pow(Math.abs(ueForwardZ), 3.0f));
        float angle = normalizedAngle * TWO_PI;
        float rotatedX = directionX * (float)Math.cos(angle)
            - directionY * (float)Math.sin(angle);
        float rotatedY = directionX * (float)Math.sin(angle)
            + directionY * (float)Math.cos(angle);

        float distanceRandom = random.nextFloat(
            1.0f, particleUniqueId, SALT_DISTANCE, EMITTER_RANDOM_SEED);
        float distanceDistribution = (float)Math.pow(
            Math.max(0.0f, distanceRandom), SPAWN_DISTANCE_DISTRIBUTION);
        float radialRandom = random.nextFloat(
            1.0f, particleUniqueId, SALT_RADIAL, EMITTER_RANDOM_SEED);
        float radialFraction = lerp(0.1f, 1.0f, distanceDistribution)
            * (float)Math.sqrt(Math.max(0.0f, radialRandom));
        float distanceMeters = MAX_SPAWN_DISTANCE_M * radialFraction;
        float verticalRandom = random.nextFloat(
            1.0f, particleUniqueId, SALT_VERTICAL, EMITTER_RANDOM_SEED);
        float verticalMeters = SPAWN_BOX_HEIGHT_M * (verticalRandom - 0.25f);
        float positionX = frame.cameraX + rotatedY * distanceMeters;
        float positionY = frame.cameraY + verticalMeters;
        float positionZ = frame.cameraZ - rotatedX * distanceMeters;

        float speed = length(
            specificVelocity[0], specificVelocity[1], specificVelocity[2]);
        if (speed <= EPSILON) return false;
        float unitX = specificVelocity[0] / speed;
        float unitY = specificVelocity[1] / speed;
        float unitZ = specificVelocity[2] / speed;
        float traceStartX = positionX - unitX * CEILING_CHECK_HEIGHT_M;
        float traceStartY = positionY - unitY * CEILING_CHECK_HEIGHT_M;
        float traceStartZ = positionZ - unitZ * CEILING_CHECK_HEIGHT_M;
        float traceEndX = positionX + unitX * speed * MAX_LIFETIME_SECONDS;
        float traceEndY = positionY + unitY * speed * MAX_LIFETIME_SECONDS;
        float traceEndZ = positionZ + unitZ * speed * MAX_LIFETIME_SECONDS;
        boolean collision = frame.sceneQuery.traceSegment(
            traceStartX, traceStartY, traceStartZ,
            traceEndX, traceEndY, traceEndZ,
            hit);
        float packagedEndX = collision ? hit.positionX : traceEndX;
        float packagedEndY = collision ? hit.positionY : traceEndY;
        float packagedEndZ = collision ? hit.positionZ : traceEndZ;
        boolean validPastCeiling = collision && length(
            hit.positionX - traceStartX,
            hit.positionY - traceStartY,
            hit.positionZ - traceStartZ) > CEILING_CHECK_HEIGHT_M;
        float pathLifetime = length(
            positionX - packagedEndX,
            positionY - packagedEndY,
            positionZ - packagedEndZ) / speed;

        int slot = writeIndex;
        if (valid[slot]) validCount--;
        startX[slot] = positionX;
        startY[slot] = positionY;
        startZ[slot] = positionZ;
        endX[slot] = packagedEndX;
        endY[slot] = packagedEndY;
        endZ[slot] = packagedEndZ;
        lifetime[slot] = pathLifetime;
        valid[slot] = validPastCeiling;
        if (validPastCeiling) validCount++;
        writeIndex = (slot + 1) % CAPACITY;
        count = Math.min(CAPACITY, count + 1);
        return validPastCeiling;
    }

    private int checked(int index) {
        if (index < 0 || index >= count) {
            throw new IndexOutOfBoundsException("dust_path_index_" + index);
        }
        return index;
    }

    private static float length(float x, float y, float z) {
        return (float)Math.sqrt(x * x + y * y + z * z);
    }

    private static float lerp(float a, float b, float alpha) {
        return a + (b - a) * alpha;
    }
}
