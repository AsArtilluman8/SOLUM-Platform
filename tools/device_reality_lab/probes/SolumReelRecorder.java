package com.solum.engine.vfx;

import com.google.android.filament.Engine;
import com.google.android.filament.SwapChain;
import com.google.android.filament.SwapChainFlags;
import java.io.File;

/** Probe recording owner: same engine/view, bounded codec queue, three validation readbacks. */
final class SolumReelRecorder implements AutoCloseable {
    final SwapChain swap;
    private final Engine engine;
    private final SolumReelEncoder encoder;
    private final int first,end;
    private final int fps;
    private int submitted;
    private final long start=System.nanoTime();
    SolumReelRecorder(Engine engine,File root,int width,int height,int first,int end) throws Exception {
        this(engine,root,width,height,first,end,8_000_000,Long.MAX_VALUE);
    }
    SolumReelRecorder(Engine engine,File root,int width,int height,int first,int end,
                      int bitRate,long maxPayloadBytes) throws Exception {
        this(engine,root,width,height,first,end,bitRate,maxPayloadBytes,60);
    }
    SolumReelRecorder(Engine engine,File root,int width,int height,int first,int end,
                      int bitRate,long maxPayloadBytes,int fps) throws Exception {
        this.engine=engine;this.first=first;this.end=end;this.fps=fps;
        encoder=new SolumReelEncoder(new File(root,"reel.mp4"),width,height,bitRate,maxPayloadBytes,fps);
        SwapChain created;
        try {created=engine.createSwapChain(encoder.surface(),SwapChainFlags.CONFIG_READABLE);}
        catch(Exception failure) {encoder.close();throw failure;}
        swap=created;
        System.out.println("REEL_OWNER=ACTIVE CODEC="+encoder.codecName+" FIRST="+first+" END="+end);
    }
    boolean sample(int frame) {return frame==first || frame==first+(end-first)/2 || frame==end-1;}
    void submitted(int frame) throws Exception {
        if(frame!=first+submitted)throw new IllegalStateException("REEL_SUBMIT_ORDER");
        submitted++;encoder.drain(false);
        // A stalled codec cannot accumulate arbitrarily many queued surfaces.
        // A healthy asynchronous hardware codec can briefly return TRY_AGAIN_LATER.
        // Stop producing and drain within a bounded budget before declaring it stalled.
        long deadline=System.nanoTime()+500_000_000L;
        while(submitted-encoder.packets()>4&&System.nanoTime()<deadline){
            encoder.drain(false);
            if(submitted-encoder.packets()>4)Thread.sleep(2);
        }
        if(submitted-encoder.packets()>4)throw new IllegalStateException("REEL_ENCODER_BACKPRESSURE");
    }
    void finish() throws Exception {
        encoder.finish(end-first);
        if(submitted!=end-first)throw new IllegalStateException("REEL_SUBMIT_COUNT");
        System.out.println("REEL_OWNER=COMPLETE SUBMITTED="+submitted+" ENCODED="+encoder.packets()
            +" WALL_MS="+(System.nanoTime()-start)/1_000_000L+" PIXEL_SCOPE=FIRST_MIDDLE_LAST"
            +" PTS_POLICY=FIXED_CAPTURE_CLOCK_"+fps+"HZ_B_FRAMES_ZERO");
    }
    @Override public void close() {
        engine.destroySwapChain(swap);engine.flushAndWait();encoder.close();
    }
}
