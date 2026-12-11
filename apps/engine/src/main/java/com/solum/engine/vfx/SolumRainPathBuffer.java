package com.solum.engine.vfx;

/**
 * Bounded CPU producer for the structurally shared exact UDS Rain/Snow collision-path chain.
 *
 * <p>All source constants are from the hash-gated Rain Niagara/UDW contracts. Positions and
 * velocities are stored in SOLUM/Filament meters after the canonical UE mapping.</p>
 */
public final class SolumRainPathBuffer {
    public static final int CAPACITY = 2000;
    public static final float PATHS_PER_SECOND = 2000.0f;
    public static final int EMITTER_RANDOM_SEED = 0;
    public static final float SHARED_MAX_SPAWN_DISTANCE_M = 20.0f;

    private static final int SALT_RANGE = -566884720;
    private static final int SALT_UNIT_VECTOR = -566884719;
    private static final int SALT_BIAS = -566884718;
    private static final int SALT_DISTANCE = -566884717;
    private static final int SALT_RADIAL = -566884716;
    private static final int SALT_VERTICAL = -566884715;
    private static final float TWO_PI_GENERATED = 6.28319f;
    private static final float TWO_PI = 6.283185307179586f;
    private static final float EPSILON = 1.0e-6f;
    private static final float SNOW_WIND_VELOCITY_CM_PER_SECOND = 1500.0f;
    private static final float SNOW_VELOCITY_RANDOMIZATION_SCALE = 1.0f;
    private static final float RAIN_MAX_LIFETIME_SECONDS = 1.0f;
    private static final float SNOW_MAX_LIFETIME_SECONDS = 3.0f;

    private final float[] startX = new float[CAPACITY];
    private final float[] startY = new float[CAPACITY];
    private final float[] startZ = new float[CAPACITY];
    private final float[] endX = new float[CAPACITY];
    private final float[] endY = new float[CAPACITY];
    private final float[] endZ = new float[CAPACITY];
    private final float[] normalX = new float[CAPACITY];
    private final float[] normalY = new float[CAPACITY];
    private final float[] normalZ = new float[CAPACITY];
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

    public int advance(
            SolumVfxFrameContext frame,
            SolumVfxParticleRequest request) {
        if (frame == null || request == null || request.isOff()) {
            status = "OFF";
            return 0;
        }
        if (!request.exactWeatherInputs) {
            status = "BLOCKED_EXACT_WEATHER_INPUTS_MISSING";
            return 0;
        }
        if (!"Rain".equals(request.systemId) && !"Snow".equals(request.systemId)) {
            status = "BLOCKED_UNSUPPORTED_WEATHER_PATH_SYSTEM";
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
        status = produced > 0 ? "ACTIVE_EXACT_UDS_PATHS" : "ACTIVE_NO_VALID_GROUND_HITS";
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
    public float getNormalX(int index) { return normalX[checked(index)]; }
    public float getNormalY(int index) { return normalY[checked(index)]; }
    public float getNormalZ(int index) { return normalZ[checked(index)]; }
    public float getLifetime(int index) { return lifetime[checked(index)]; }

    public static void computeGeneralVelocity(
            float windIntensity,
            float directionX,
            float directionZ,
            float[] output) {
        if (output == null || output.length < 3) {
            throw new IllegalArgumentException("rain_velocity_output_too_small");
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
        float remapped = clamp((windIntensity - 0.2f) / 0.8f, 0.0f, 1.0f);
        float horizontal = (float)Math.pow(remapped, 2.5f) * 18.0f * 0.5f;
        output[0] = directionX * horizontal;
        output[1] = -7.5f;
        output[2] = directionZ * horizontal;
    }

    public static void computeSnowGeneralVelocity(
            float snowing,
            float windIntensity,
            float directionX,
            float directionZ,
            float[] output) {
        if (output == null || output.length < 3) {
            throw new IllegalArgumentException("snow_velocity_output_too_small");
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
        float windScaleMeters = windIntensity * windIntensity
            * SNOW_WIND_VELOCITY_CM_PER_SECOND * 0.01f;
        float snowScale = lerp(0.4f, 0.64f, clamp(snowing, 0.0f, 1.0f));
        output[0] = directionX * windScaleMeters * snowScale;
        output[1] = (-0.4f * windScaleMeters - 2.0f) * snowScale;
        output[2] = directionZ * windScaleMeters * snowScale;
    }

    private boolean produce(
            SolumVfxFrameContext frame,
            SolumVfxParticleRequest request,
            int particleUniqueId) {
        random.reset();
        boolean snow = "Snow".equals(request.systemId);
        if (snow) {
            computeSnowGeneralVelocity(
                request.intensity,
                request.windIntensity,
                request.windDirectionX,
                request.windDirectionZ,
                velocity);
        } else {
            computeGeneralVelocity(
                request.windIntensity,
                request.windDirectionX,
                request.windDirectionZ,
                velocity);
        }

        float velocityMinimum = snow ? 0.65f : 0.8f;
        float velocityScale = velocityMinimum + random.nextFloat(
            1.2f - velocityMinimum, particleUniqueId, SALT_RANGE, EMITTER_RANDOM_SEED);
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
        // CalculateRandomUnitVector also evaluates its 2D output, even though this caller ignores it.
        random.nextFloat(
            TWO_PI_GENERATED, particleUniqueId, SALT_RANGE, EMITTER_RANDOM_SEED);
        float randomRendererX = ueRandomY;
        float randomRendererY = ueRandomZ;
        float randomRendererZ = -ueRandomX;
        float randomization = snow
            ? lerp(0.4f, 0.23f, request.windIntensity * request.windIntensity)
                * SNOW_VELOCITY_RANDOMIZATION_SCALE
            : remapClamp(request.windIntensity, 0.0f, 1.0f, 0.01f, 0.228f);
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
        float distanceDistribution = (float)Math.pow(Math.max(0.0f, distanceRandom), 1.0f);
        float radialRandom = random.nextFloat(
            1.0f, particleUniqueId, SALT_RADIAL, EMITTER_RANDOM_SEED);
        float radialFraction = lerp(0.1f, 1.0f, distanceDistribution)
            * (float)Math.sqrt(Math.max(0.0f, radialRandom));
        float distanceMeters = SHARED_MAX_SPAWN_DISTANCE_M * radialFraction;
        float verticalRandom = random.nextFloat(
            1.0f, particleUniqueId, SALT_VERTICAL, EMITTER_RANDOM_SEED);
        float verticalMeters = 6.0f * (verticalRandom - 0.25f);
        float positionX = frame.cameraX + rotatedY * distanceMeters;
        float positionY = frame.cameraY + verticalMeters;
        float positionZ = frame.cameraZ - rotatedX * distanceMeters;

        float speed = length(
            specificVelocity[0], specificVelocity[1], specificVelocity[2]);
        if (speed <= EPSILON) return false;
        float unitX = specificVelocity[0] / speed;
        float unitY = specificVelocity[1] / speed;
        float unitZ = specificVelocity[2] / speed;
        float traceStartX = positionX - unitX * 80.0f;
        float traceStartY = positionY - unitY * 80.0f;
        float traceStartZ = positionZ - unitZ * 80.0f;
        float traceLifetimeSeconds = traceLifetimeSeconds(request.systemId);
        float traceEndX = positionX + unitX * speed * traceLifetimeSeconds;
        float traceEndY = positionY + unitY * speed * traceLifetimeSeconds;
        float traceEndZ = positionZ + unitZ * speed * traceLifetimeSeconds;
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
            hit.positionZ - traceStartZ) > 80.0f;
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
        normalX[slot] = collision ? hit.normalX : 0.0f;
        normalY[slot] = collision ? hit.normalY : 0.0f;
        normalZ[slot] = collision ? hit.normalZ : 0.0f;
        lifetime[slot] = pathLifetime;
        valid[slot] = validPastCeiling;
        if (validPastCeiling) validCount++;
        writeIndex = (slot + 1) % CAPACITY;
        count = Math.min(CAPACITY, count + 1);
        return validPastCeiling;
    }

    private int checked(int index) {
        if (index < 0 || index >= count) {
            throw new IndexOutOfBoundsException("rain_path_index_" + index);
        }
        return index;
    }

    static float traceLifetimeSeconds(String systemId) {
        return "Snow".equals(systemId)
            ? SNOW_MAX_LIFETIME_SECONDS : RAIN_MAX_LIFETIME_SECONDS;
    }

    private static float remapClamp(
            float value,
            float inputMin,
            float inputMax,
            float outputMin,
            float outputMax) {
        float alpha = clamp((value - inputMin) / (inputMax - inputMin), 0.0f, 1.0f);
        return lerp(outputMin, outputMax, alpha);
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
