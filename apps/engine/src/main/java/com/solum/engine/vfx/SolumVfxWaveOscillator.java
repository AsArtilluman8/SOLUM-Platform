package com.solum.engine.vfx;

/** Source-derived UE 5.1 wave channel, in source units (cm / degrees / FOV).
 * This is a stateful numerical primitive, not a camera manager or renderer.
 * Caller owns source start/restart, duration/blending, RNG and final view pose.
 * No class defaults or random offsets are inferred from an asset name.
 * Authority: GameplayCameras/Private/WaveOscillatorCameraShakePattern.cpp,
 * bd14f12b6ec2153ef168a4ae958be8f68d3cd68b, SHA256
 * 32260c7e71cb690ee522cff56de8aabfa3ed8842b25bcf0a86bb88e12059fe64.
 */
public final class SolumVfxWaveOscillator implements AutoCloseable {
    public enum InitialOffset { ZERO, RANDOM }
    private static final float TAU=(float)(2.0*Math.PI);
    private final Thread thread=Thread.currentThread();
    private final float amplitude,frequency;
    private final InitialOffset initialOffset;
    private float initial,current;
    private boolean started,released;

    public SolumVfxWaveOscillator(float amplitude,float frequency,InitialOffset initialOffset) {
        if(!Float.isFinite(amplitude) || !Float.isFinite(frequency) || initialOffset==null)
            throw new IllegalArgumentException("vfx_wave_source_parameters_unbound");
        this.amplitude=amplitude;this.frequency=frequency;this.initialOffset=initialOffset;
    }
    /** Source FRand output is mandatory only for a RANDOM non-restart. The
     * owning pattern must perform its original RNG calls, even for zero-amplitude
     * channels. A restart keeps BOTH initial and accumulated phase unchanged.
     */
    public void start(boolean restarting,float currentRandomUnit) {
        requireCurrent();
        if(restarting) {
            if(!started)throw new IllegalStateException("vfx_wave_restart_without_source_start");
            return;
        }
        if(initialOffset==InitialOffset.RANDOM) {
            if(!Float.isFinite(currentRandomUnit) || currentRandomUnit<0 || currentRandomUnit>1)
                throw new IllegalArgumentException("vfx_wave_current_rng_input_missing");
            initial=currentRandomUnit*TAU;
        } else initial=0;
        current=initial;started=true;
    }
    /** Unclipped source delta, not the presenter's clamped cosmetic delta.
     * Negative finite time is legal at this raw arithmetic boundary (scrubbing);
     * world/component admission of an ordinary tick belongs to its caller.
     */
    public float update(float sourceDelta,float amplitudeMultiplier,float frequencyMultiplier) {
        requireStarted();
        if(!Float.isFinite(sourceDelta) || !Float.isFinite(amplitudeMultiplier)
                || !Float.isFinite(frequencyMultiplier))
            throw new IllegalArgumentException("vfx_wave_current_inputs_nonfinite");
        float totalAmplitude=amplitude*amplitudeMultiplier;
        if(!Float.isFinite(totalAmplitude))throw new IllegalArgumentException("vfx_wave_amplitude_overflow");
        // Exact native branch: zero amplitude does NOT advance the offset.
        if(totalAmplitude==0)return 0;
        float next=current+sourceDelta*frequency*frequencyMultiplier*TAU;
        if(!Float.isFinite(next))throw new IllegalArgumentException("vfx_wave_phase_overflow");
        float result=totalAmplitude*(float)Math.sin(next);
        if(!Float.isFinite(result))throw new IllegalArgumentException("vfx_wave_output_overflow");
        current=next;
        return result;
    }
    public float scrub(float sourceAbsoluteTime,float amplitudeMultiplier,float frequencyMultiplier) {
        requireStarted();float previous=current;current=initial;
        try { return update(sourceAbsoluteTime,amplitudeMultiplier,frequencyMultiplier); }
        catch(RuntimeException failure) { current=previous;throw failure; }
    }
    public float phase() { requireStarted();return current; }
    private void requireStarted() {
        requireCurrent();
        if(!started)throw new IllegalStateException("vfx_wave_source_start_missing");
    }
    private void requireCurrent() {
        if(Thread.currentThread()!=thread || released)
            throw new IllegalStateException("vfx_wave_wrong_thread_or_released");
    }
    @Override public void close() {
        if(Thread.currentThread()!=thread)
            throw new IllegalStateException("vfx_wave_close_wrong_thread");
        released=true;
    }
}
