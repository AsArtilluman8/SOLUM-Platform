package com.solum.engine.vfx;

/**
 * Exact integer-overflow port of Niagara's deterministic 24-bit rand3 path.
 *
 * <p>Source evidence: EpicGames/UnrealEngine release commit
 * 71fe36aac5a8df5ccd66c763ffc902b29b6a9c43,
 * NiagaraEmitterInstanceShader.usf. Java int overflow is the required 32-bit wraparound.</p>
 */
public final class SolumNiagaraRandom {
    private static final int MULTIPLIER = 1664525;
    private static final int INCREMENT = 1013904223;
    private static final int MANTISSA_MASK = 0x00ffffff;
    private static final float MANTISSA_SCALE = 1.0f / 16777216.0f;

    private SolumNiagaraRandom() { }

    public static void rand3(
            int seed1, int seed2, int seed3, int seed4, float[] output) {
        if (output == null || output.length < 3) {
            throw new IllegalArgumentException("niagara_random_output_too_small");
        }
        int x = seed1 * MULTIPLIER + INCREMENT;
        int y = seed2 * MULTIPLIER + INCREMENT;
        int z = (seed4 | (seed3 << 16)) * MULTIPLIER + INCREMENT;
        x += y * z;
        y += z * x;
        z += x * y;
        x += y * z;
        y += z * x;
        z += x * y;
        output[0] = ((x >> 8) & MANTISSA_MASK) * MANTISSA_SCALE;
        output[1] = ((y >> 8) & MANTISSA_MASK) * MANTISSA_SCALE;
        output[2] = ((z >> 8) & MANTISSA_MASK) * MANTISSA_SCALE;
    }

    /** UE5.0/5.1 NiagaraEmitterInstanceShader.usf rand4. The caller owns seeds,
     * counters and call ordering; this does not invent a dispatch policy.
     * Verified source: 05ce24e3038cb1994a7c71d4d0058dbdb112f52b and
     * bd14f12b6ec2153ef168a4ae958be8f68d3cd68b.
     */
    public static void rand4(int a,int b,int c,int d,float[] output) {
        if(output==null || output.length<4)
            throw new IllegalArgumentException("niagara_random_output_too_small");
        int x=a*MULTIPLIER+INCREMENT, y=b*MULTIPLIER+INCREMENT;
        int z=c*MULTIPLIER+INCREMENT, w=d*MULTIPLIER+INCREMENT;
        for(int round=0;round<2;round++) {
            x+=y*w;y+=z*x;z+=x*y;w+=y*z;
        }
        output[0]=(x>>>8)*MANTISSA_SCALE;output[1]=(y>>>8)*MANTISSA_SCALE;
        output[2]=(z>>>8)*MANTISSA_SCALE;output[3]=(w>>>8)*MANTISSA_SCALE;
    }

    /** One Niagara script-invocation sequence; deterministic counter starts at zero. */
    public static final class Sequence {
        private final float[] scratch = new float[3];
        private int counter;

        public void reset() {
            counter = 0;
        }

        public int getCounter() {
            return counter;
        }

        public float nextFloat(float maximum, int seed1, int seed2, int seed3) {
            counter++;
            rand3(seed1, seed2, seed3, counter, scratch);
            return scratch[0] * maximum;
        }

        public void nextFloat3(
                float maximumX,
                float maximumY,
                float maximumZ,
                int seed1,
                int seed2,
                int seed3,
                float[] output) {
            if (output == null || output.length < 3) {
                throw new IllegalArgumentException("niagara_random_output_too_small");
            }
            counter++;
            rand3(seed1, seed2, seed3, counter, scratch);
            output[0] = scratch[0] * maximumX;
            output[1] = scratch[1] * maximumY;
            output[2] = scratch[2] * maximumZ;
        }

        public int nextIntInclusive(int maximum, int seed1, int seed2, int seed3) {
            if (maximum < 0) throw new IllegalArgumentException("niagara_random_max_negative");
            counter++;
            rand3(seed1, seed2, seed3, counter, scratch);
            return (int)(scratch[0] * (maximum + 1.0f));
        }
    }
}
