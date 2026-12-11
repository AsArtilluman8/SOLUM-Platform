package com.solum.engine.vfx;

/** Source camera Perlin channel. Caller owns actual RNG, duration/blend and view
 * application; no renderer or global camera registry lives here. Initial offset
 * is the explicit current RandHelper(255) result, NOT a float unit or asset hash.
 * Authority: PerlinNoiseCameraShakePattern.cpp at UE5.1 bd14f12b6ec2153ef168a4ae958be8f68d3cd68b,
 * SHA256 029b42619078c7ec32509eafd559d6f577951d5b543317cd6689a9fae2906a01.
 */
public final class SolumVfxPerlinOscillator implements AutoCloseable {
    private final Thread thread=Thread.currentThread();
    private final float amplitude,frequency;
    private float initial,current;
    private boolean started,released;
    public SolumVfxPerlinOscillator(float amplitude,float frequency) {
        if(!Float.isFinite(amplitude) || !Float.isFinite(frequency))
            throw new IllegalArgumentException("vfx_perlin_source_parameters_unbound");
        this.amplitude=amplitude;this.frequency=frequency;
    }
    public void start(boolean restarting,int currentRandomOffset) {
        requireCurrent();
        if(restarting) {
            if(!started)throw new IllegalStateException("vfx_perlin_restart_without_source_start");
            return;
        }
        if(currentRandomOffset<0 || currentRandomOffset>=255)
            throw new IllegalArgumentException("vfx_perlin_current_rng_input_missing");
        initial=current=currentRandomOffset;started=true;
    }
    public float update(float sourceDelta,float amplitudeMultiplier,float frequencyMultiplier) {
        requireStarted();
        if(!Float.isFinite(sourceDelta) || !Float.isFinite(amplitudeMultiplier)
                || !Float.isFinite(frequencyMultiplier))
            throw new IllegalArgumentException("vfx_perlin_current_inputs_nonfinite");
        float total=amplitude*amplitudeMultiplier;
        if(!Float.isFinite(total))throw new IllegalArgumentException("vfx_perlin_amplitude_overflow");
        if(total==0)return 0;
        float next=current+sourceDelta*frequency*frequencyMultiplier;
        float result=total*SolumVfxSourceNoise1D.sample(next);
        if(!Float.isFinite(result))throw new IllegalArgumentException("vfx_perlin_output_overflow");
        current=next;return result;
    }
    public float scrub(float absoluteTime,float amplitudeMultiplier,float frequencyMultiplier) {
        requireStarted();float previous=current;current=initial;
        try { return update(absoluteTime,amplitudeMultiplier,frequencyMultiplier); }
        catch(RuntimeException failure) { current=previous;throw failure; }
    }
    public float phase() { requireStarted();return current; }
    private void requireStarted() {
        requireCurrent();
        if(!started)throw new IllegalStateException("vfx_perlin_source_start_missing");
    }
    private void requireCurrent() {
        if(Thread.currentThread()!=thread || released)
            throw new IllegalStateException("vfx_perlin_wrong_thread_or_released");
    }
    @Override public void close() {
        if(Thread.currentThread()!=thread)throw new IllegalStateException("vfx_perlin_close_wrong_thread");
        released=true;
    }
}
