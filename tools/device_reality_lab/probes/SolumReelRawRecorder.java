package com.solum.engine.vfx;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;

/** Recording transport only: one existing readback buffer, synchronous bounded FIFO. */
final class SolumReelRawRecorder implements AutoCloseable {
    private final FileOutputStream stream;
    private final FileChannel channel;
    private final int first,end,bytes;
    private int submitted;
    SolumReelRawRecorder(File pipe,int width,int height,int first,int end) throws Exception {
        int mode=((Number)Files.getAttribute(pipe.toPath(),"unix:mode")).intValue();
        if((mode&0170000)!=0010000)throw new IllegalArgumentException("REEL_INPUT_NOT_FIFO");
        if(first<0||end<=first||end-first>3000||width<=0||height<=0||width>1280||height>1280)
            throw new IllegalArgumentException("REEL_RAW_RANGE");
        this.first=first;this.end=end;bytes=width*height*4;
        stream=new FileOutputStream(pipe);channel=stream.getChannel();
    }
    boolean sample(int frame) {return frame==first||frame==first+(end-first)/2||frame==end-1;}
    void write(int frame,ByteBuffer pixels) throws Exception {
        if(frame!=first+submitted||pixels.remaining()!=bytes)throw new IllegalStateException("REEL_RAW_ORDER_OR_SIZE");
        while(pixels.hasRemaining()) {
            if(channel.write(pixels)<=0)throw new IllegalStateException("REEL_RAW_PIPE_NO_PROGRESS");
        }
        submitted++;
        if(submitted%60==0||frame==end-1) {
            System.out.println("REEL_RAW_SUBMITTED="+submitted+" NEXT_FRAME="+(frame+1));System.out.flush();
        }
    }
    void finish() {
        if(submitted!=end-first)throw new IllegalStateException("REEL_RAW_INCOMPLETE");
        System.out.println("REEL_RAW_COMPLETE="+submitted+" BYTE_ORDER=RGBA8 FRAME_CLOCK=60HZ");
    }
    @Override public void close() throws Exception {stream.close();}
}
