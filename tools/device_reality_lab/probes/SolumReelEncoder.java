package com.solum.engine.vfx;

import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.media.MediaMuxer;
import android.view.Surface;
import java.io.File;
import java.nio.ByteBuffer;

/** Opt-in PROBE: bounded Surface transport; not the production recorder. */
final class SolumReelEncoder implements AutoCloseable {
    private MediaCodec codec;
    private MediaMuxer muxer;
    private Surface surface;
    private int track=-1, packets;
    private boolean muxerStarted, started, finished;
    private long previousPts=-1;
    private long writtenBytes;
    private final long maxPayloadBytes;
    private final int fps;
    final String codecName;

    SolumReelEncoder(File target, int width, int height) throws Exception {
        this(target,width,height,8_000_000,Long.MAX_VALUE);
    }
    SolumReelEncoder(File target,int width,int height,int bitRate,long maxPayloadBytes) throws Exception {
        this(target,width,height,bitRate,maxPayloadBytes,60);
    }
    SolumReelEncoder(File target,int width,int height,int bitRate,long maxPayloadBytes,int fps) throws Exception {
        this.maxPayloadBytes=maxPayloadBytes;
        this.fps=fps;
        if(fps!=30&&fps!=60)throw new IllegalArgumentException("REEL_CAPTURE_CLOCK_UNSUPPORTED");
        if(target.exists() || width<2 || height<2 || width>1280 || height>1280
                || (width&1)!=0 || (height&1)!=0) throw new IllegalArgumentException("REEL_TARGET_OR_SIZE");
        String name=null;
        try {
            codec=MediaCodec.createEncoderByType("video/avc");
            name=codec.getName();
            if(!codec.getCodecInfo().isHardwareAccelerated()) throw new IllegalStateException("REEL_NOT_HARDWARE:"+name);
            MediaFormat format=MediaFormat.createVideoFormat("video/avc",width,height);
            format.setInteger(MediaFormat.KEY_COLOR_FORMAT,MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
            format.setInteger(MediaFormat.KEY_BIT_RATE,bitRate);
            format.setInteger(MediaFormat.KEY_FRAME_RATE,fps);
            // Actual MTK control: positive interval yielded 3I/177P on180frames.
            // Negative interval yielded ALL-I despite expected API semantics.
            // Preserve proven positive GOP; never infer vendor behavior from theory.
            format.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL,1);
            // No B frames: per-input receipt ordering is explicit.
            format.setInteger(MediaFormat.KEY_MAX_B_FRAMES,0);
            codec.configure(format,null,null,MediaCodec.CONFIGURE_FLAG_ENCODE);
            surface=codec.createInputSurface();
            muxer=new MediaMuxer(target.getAbsolutePath(),MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
            codec.start();started=true;
        } catch(Exception failure) {
            close();throw failure;
        }
        codecName=name;
    }
    Surface surface() {return surface;}
    int packets() {return packets;}

    /** Drain every submitted frame; no growing Java queue or unbounded codec polling. */
    void drain(boolean eos) throws Exception {
        long deadline=System.nanoTime()+(eos?8_000_000_000L:100_000_000L);
        MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
        do {
            int index=codec.dequeueOutputBuffer(info,eos?10000:1000);
            if(index==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                if(muxerStarted)throw new IllegalStateException("REEL_SECOND_FORMAT");
                track=muxer.addTrack(codec.getOutputFormat());muxer.start();muxerStarted=true;
            } else if(index>=0) {
                boolean ended=(info.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0;
                try {
                    if(info.size>0 && (info.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)==0) {
                        if(!muxerStarted || info.presentationTimeUs<=previousPts)
                            throw new IllegalStateException("REEL_FORMAT_OR_PTS");
                        if(info.size>maxPayloadBytes-writtenBytes)
                            throw new IllegalStateException("REEL_PAYLOAD_BUDGET:"+writtenBytes+"+"+info.size+"/"+maxPayloadBytes);
                        ByteBuffer buffer=codec.getOutputBuffer(index);
                        buffer.position(info.offset);buffer.limit(info.offset+info.size);
                        previousPts=info.presentationTimeUs;
                        // Accepted Vulkan backend setPresentationTime is a no-op. With B=0,
                        // validated one-packet-per-frame, retime to deterministic capture clock.
                        // Finish rejects drops; never call a wall-clock recording scene parity.
                        info.presentationTimeUs=packets*1_000_000L/fps;
                        muxer.writeSampleData(track,buffer,info);
                        writtenBytes+=info.size;
                        packets++;
                    }
                } finally {codec.releaseOutputBuffer(index,false);}
                if(ended) {finished=true;return;}
            } else if(index==MediaCodec.INFO_TRY_AGAIN_LATER && !eos) {return;}
        } while(System.nanoTime()<deadline);
        if(eos)throw new IllegalStateException("REEL_EOS_TIMEOUT");
    }
    void finish(int expected) throws Exception {
        codec.signalEndOfInputStream();drain(true);
        if(!finished || packets!=expected)throw new IllegalStateException("REEL_FRAME_COUNT:"+packets+"/"+expected);
        muxer.stop();muxerStarted=false;
    }
    @Override public void close() {
        if(codec!=null) {
            try {if(started)codec.stop();} catch(Exception ignored) {}
            try {codec.release();} catch(Exception ignored) {}
            codec=null;
        }
        if(surface!=null) {surface.release();surface=null;}
        if(muxer!=null) {
            try {if(muxerStarted)muxer.stop();} catch(Exception ignored) {}
            try {muxer.release();} catch(Exception ignored) {}
            muxer=null;
        }
    }
}
