package com.solum.engine.environment.p63;

import com.google.android.filament.Engine;
import com.google.android.filament.Texture;
import com.google.android.filament.TextureSampler;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.concurrent.Future;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.SynchronousQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/** Bounded native sky-lighting cache. Filament sky remains the only compositor. */
final class SolumOrreryCloudDome {
    static final int WIDTH = 256, HEIGHT = 96;
    private static final long MIN_INTERVAL = TimeUnit.SECONDS.toNanos(7);
    // At most one active job across viewer lifecycles; never queue snapshots during pause or resize.
    private static final ThreadPoolExecutor WORKER = new ThreadPoolExecutor(0, 1, 15, TimeUnit.SECONDS,
            new SynchronousQueue<>(), job -> {
                Thread thread = new Thread(job, "SolumOrreryCloudWorker");
                thread.setDaemon(true);
                thread.setPriority(Thread.MIN_PRIORITY);
                return thread;
            });
    final TextureSampler sampler = new TextureSampler(
            TextureSampler.MinFilter.LINEAR, TextureSampler.MagFilter.LINEAR,
            TextureSampler.WrapMode.REPEAT, TextureSampler.WrapMode.CLAMP_TO_EDGE,
            TextureSampler.WrapMode.CLAMP_TO_EDGE);
    Texture color, depth;
    private Future<Pixels> work;
    private Pixels resident;
    private final float[] current = new float[28];
    private long nextRequest;
    private boolean failed;
    private long version;
    private String status = "OFF_SOURCE";

    private static final class Pixels {
        final float[] input;
        final ByteBuffer color = direct(4), depth = direct(1);
        Pixels(float[] input) { this.input = input; }
        private static ByteBuffer direct(int channels) {
            return ByteBuffer.allocateDirect(WIDTH*HEIGHT*channels*Float.BYTES).order(ByteOrder.nativeOrder());
        }
    }

    boolean update(Engine engine, SolumAnalyticSkyState state, boolean enabled) {
        if (!enabled) {
            if (work != null) { work.cancel(false); work = null; }
            resident = null;
            nextRequest = 0;
            failed = false;
            status = "OFF_SOURCE";
            return false;
        }
        if (!SolumOrreryNative.isReady()) { status = "NATIVE_UNAVAILABLE_SOURCE"; return false; }
        if (failed) return false;
        if (state.cloudCoverage <= .001f || state.orreryCloudDensity <= .001f) {
            status = "ORRERY_INTENTIONAL_CLEAR";
            if (work != null) { work.cancel(false); work = null; }
            resident = null;
            nextRequest = 0;
            return true;
        }
        long now = System.nanoTime();
        pack(state, current);
        try {
            if (work != null && work.isDone()) {
                Pixels pixels = work.get();
                work = null;
                if (pixels == null) throw new IllegalStateException("ORRERY_NATIVE_RESULT_REJECTED");
                if (sameWeather(pixels.input, current)) {
                    if (color == null) color = create(engine, Texture.InternalFormat.RGBA16F);
                    if (depth == null) depth = create(engine, Texture.InternalFormat.R16F);
                    color.setImage(engine, 0, new Texture.PixelBufferDescriptor(
                            pixels.color, Texture.Format.RGBA, Texture.Type.FLOAT, 1));
                    depth.setImage(engine, 0, new Texture.PixelBufferDescriptor(
                            pixels.depth, Texture.Format.R, Texture.Type.FLOAT, 1));
                    resident = pixels;
                    version++;
                }
            }
            if (work == null && now >= nextRequest &&
                    (resident == null || lightChanged(resident.input,current) || authoredWeatherChanged(resident.input,current)
                     || Math.abs(current[3]-resident.input[3]) >= 12f)) {
                final float[] snapshot = current.clone();
                nextRequest = now + MIN_INTERVAL;
                work = WORKER.submit(() -> {
                    try {
                        Pixels pixels = new Pixels(snapshot);
                        return SolumOrreryNative.renderCloudDome(snapshot,pixels.color,pixels.depth) ? pixels : null;
                    } catch (LinkageError error) { return null; }
                });
            }
        } catch (RejectedExecutionException busy) {
            nextRequest = now + TimeUnit.SECONDS.toNanos(1);
        } catch (Exception error) {
            work = null;
            resident = null;
            failed = true;
            status = "DOME_" + error.getClass().getSimpleName() + "_SOURCE";
            android.util.Log.w("SolumOrreryDome",
                "OWNER=SolumOrreryCloudDome REASON_CODE=" + status
                + " INPUT_STATE=DOME_REQUESTED EXPECTED=FINITE_HDR ACTUAL=UNAVAILABLE ACTION_TAKEN=USE_SOURCE");
            return false;
        }
        boolean visible = resident != null && sameWeather(resident.input,current) && !largeLightJump(resident.input,current);
        status = visible ? "ORRERY_NATIVE_WORLD_DOME" : "WAITING_DOME_SOURCE";
        return visible;
    }

    private static Texture create(Engine engine, Texture.InternalFormat format) {
        return new Texture.Builder().width(WIDTH).height(HEIGHT).levels(1)
                .sampler(Texture.Sampler.SAMPLER_2D).format(format)
                .usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE).build(engine);
    }

    private static boolean sameWeather(float[] a,float[] b) {
        return Math.abs(a[0]-b[0]) <= .12f && Math.abs(a[1]-b[1]) <= .22f
                && Math.abs(a[2]-b[2]) <= .15f;
    }

    private static boolean authoredWeatherChanged(float[] a,float[] b) {
        return Math.abs(a[0]-b[0]) > .005f || Math.abs(a[1]-b[1]) > .005f || Math.abs(a[2]-b[2]) > .01f;
    }

    private static boolean lightChanged(float[] a,float[] b) {
        for (int i=4; i<a.length; ++i) if (Math.abs(a[i]-b[i]) > .05f) return true;
        return false;
    }

    private static boolean largeLightJump(float[] a,float[] b) {
        return a[4]*b[4]+a[5]*b[5]+a[6]*b[6] < .92f
                || Math.abs(a[10]-b[10]) > Math.max(12f,.4f*Math.max(a[10],b[10]));
    }

    private static void pack(SolumAnalyticSkyState s, float[] out) {
        out[0] = s.cloudCoverage; out[1] = s.orreryCloudDensity;
        out[2] = s.udsExactCloudValues ? (s.cloudCoverage > .78f ? .12f : .5f)
                : s.cloudTypeIndex == 1f ? .2f : s.cloudTypeIndex == 3f ? 1f : .5f;
        out[3] = s.elapsedSeconds * Math.max(0f, s.cloudWindSpeed);
        out[10] = s.sunLightLux; out[17] = s.moonLightLux;
        for (int i=0;i<3;i++) {
            out[4+i]=s.sunDirection[i]; out[7+i]=s.sunLightTint[i];
            out[11+i]=s.moonDirection[i]; out[14+i]=s.moonLightTint[i];
            out[18+i]=s.udsAtmosphereRayleighCoefficients[i];
            out[21+i]=s.udsAtmosphereMieCoefficients[i];
            out[24+i]=s.udsAtmosphereAbsorptionColor[i]*s.udsAtmosphereAbsorptionIntensity;
        }
        out[27]=s.udsCurrentMieAnisotropy;
    }

    float transmittance(float[] direction) {
        if (resident == null || direction[1] < -.06f) return 1f;
        double az = Math.atan2(direction[0],-direction[2])/(2*Math.PI);
        double u = (az - Math.floor(az))*WIDTH-.5;
        double v = Math.max(0,Math.min(HEIGHT-1,Math.sqrt(Math.min(1,(direction[1]+.06)/1.06))*HEIGHT-.5));
        int x=(int)Math.floor(u), y=(int)v;
        float fx=(float)(u-x), fy=(float)(v-y);
        float p = (1-fx)*opacity(x,y)+fx*opacity(x+1,y);
        float q = (1-fx)*opacity(x,Math.min(y+1,HEIGHT-1))+fx*opacity(x+1,Math.min(y+1,HEIGHT-1));
        return 1 - ((1-fy)*p+fy*q);
    }

    private float opacity(int x, int y) {
        return resident.color.getFloat(((y*WIDTH+Math.floorMod(x, WIDTH))*4+3)*Float.BYTES);
    }

    String status() { return status; }
    boolean hasTexture() { return resident!=null && color!=null && depth!=null; }
    long version() { return version; }

    void release(Engine engine) {
        if (work != null) { work.cancel(false); work = null; }
        resident = null;
        if (color != null) { engine.destroyTexture(color); color = null; }
        if (depth != null) { engine.destroyTexture(depth); depth = null; }
    }
}
