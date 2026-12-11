package com.solum.engine.vfx;

import java.io.*;
import java.nio.*;
import java.util.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;

/** Independent packet reader compares every admitted canonical field/row.
 * This proves Java admission, not GPU rendering or original material parity.
 * Fixture emitter labels are explicit test identities, not production bindings.
 */
public final class SolumVfxRecordedSourceHostCheck {
    private static void skipFully(DataInputStream input,long bytes) throws Exception {
        while(bytes>0) {
            long skipped=input.skip(bytes);
            if(skipped==0) {if(input.read()==-1)throw new EOFException();skipped=1;}
            bytes-=skipped;
        }
    }
    private static String text(DataInputStream in) throws Exception {
        byte[] b=new byte[in.readInt()];in.readFully(b);return new String(b,"UTF-8");
    }
    public static void main(String[] args) throws Exception {
        if(args.length<1 || args.length>32)throw new IllegalArgumentException("recorded_control_packet_count_invalid");
        if(args.length>1) {
            for(String packet:args)main(new String[]{packet});
            return;
        }
        System.out.println("RECORDED_PACKET="+new File(args[0]).getName());
        Map<String,String> bindings=new HashMap<>();
        try(DataInputStream in=new DataInputStream(new FileInputStream(args[0]))) {
            skipFully(in,8);text(in);text(in);int tracks=in.readInt();
            for(int t=0;t<tracks;t++) {
                String cache=text(in);bindings.put(cache,"fixture."+cache+".EmitterUpdateScript");
                int samples=in.readInt();
                for(int f=0;f<samples;f++) {
                    in.readDouble();in.readLong();in.readInt();int fields=in.readInt();
                    for(int i=0;i<fields;i++)text(in);skipFully(in,in.readInt());
                }
            }
        }
        SolumVfxRecordedSource playback;
        try(InputStream in=new FileInputStream(args[0])) {playback=new SolumVfxRecordedSource(in,bindings);}
        for(Map.Entry<String,String> binding:bindings.entrySet())
            playback.bindLayer("fixture.layer."+binding.getKey(),binding.getValue());
        String firstCache=bindings.keySet().iterator().next();
        if(!playback.recordedEmitterForLayer("fixture.layer."+firstCache).equals(bindings.get(firstCache)))
            throw new AssertionError("layer source identity diverged");
        try {
            playback.bindLayer("late.layer",bindings.get(firstCache));
            throw new AssertionError("consumed layer map was mutable");
        } catch(IllegalArgumentException expected) { }
        long samples=0,particles=0,lanes=0;int poses=0;
        try(DataInputStream in=new DataInputStream(new FileInputStream(args[0]))) {
            byte[] magic=new byte[8];in.readFully(magic);
            boolean owner="SVRP0002".equals(new String(magic,"UTF-8"));
            text(in);text(in);int tracks=in.readInt();
            for(int t=0;t<tracks;t++) {
                String cache=text(in),source=bindings.get(cache);int count=in.readInt();
                State[] state=new State[4096],initial=new State[4096];
                for(int i=0;i<state.length;i++){state[i]=new State();initial[i]=new State();}
                SolumVfxRuntime.SourceParticleStep pool=new SolumVfxRuntime.SourceParticleStep(t+1,state,initial,0,state.length);
                pool.bindRecordedSource(source);
                for(int f=0;f<count;f++) {
                    double time=in.readDouble();long step=in.readLong();int rows=in.readInt(),n=in.readInt();
                    Field[] fields=new Field[n];for(int i=0;i<n;i++)fields[i]=Field.source(text(in));
                    byte[] b=new byte[in.readInt()];in.readFully(b);ByteBuffer bytes=ByteBuffer.wrap(b).order(ByteOrder.LITTLE_ENDIAN);
                    SolumVfxRuntime.SourceParticleStep.RecordedFrame frame=playback.sample(source,time);
                    playback.selectRecordedFrame(f+1,f);
                    float exactAge=playback.recordedPlaybackAge(f+1);
                    if(playback.recordedLayerFrame("fixture.layer."+cache,f+1,exactAge)!=frame)
                        throw new AssertionError("selected frame changed under float clock conversion");
                    try {
                        playback.recordedLayerFrame("fixture.layer."+cache,f+2,exactAge);
                        throw new AssertionError("stale selection accepted");
                    } catch(IllegalStateException expected) { }
                    if(frame.captureStep!=step)throw new AssertionError("wrong capture step");
                    pool.stepRecorded(t+1,f,frame);
                    if(pool.aliveCount()!=rows)throw new AssertionError("row count diverged");
                    for(int row=0;row<rows;row++)for(int i=0;i<n;i++)for(int k=0;k<fields[i].width;k++) {
                        int at=row*n*16+i*16+k*4;Field field=fields[i];
                        if(field.kind==Kind.INT) {
                            if(state[row].getInt(field)!=bytes.getInt(at))throw new AssertionError("int diverged");
                        } else if(Float.floatToRawIntBits(state[row].get(field,k))!=Float.floatToRawIntBits(bytes.getFloat(at)))
                            throw new AssertionError("float diverged:"+field.sourceName);
                        lanes++;
                    }
                    samples++;particles+=rows;
                }
            }
            if(owner) {
                if(!text(in).equals(playback.componentInstance))throw new AssertionError("component identity diverged");
                int count=in.readInt();
                if(count!=playback.recordedFrameCount())throw new AssertionError("component clock diverged");
                float[] actual=new float[3];
                for(int i=0;i<count;i++) {
                    boolean exists=in.readBoolean(),active=in.readBoolean(),complete=in.readBoolean();
                    playback.selectRecordedFrame(i+1,i);
                    SolumVfxSpacePose pose=playback.recordedComponentPose(i+1);
                    if(playback.recordedComponentActive(i+1)!=active || playback.recordedComponentComplete(i+1)!=complete)
                        throw new AssertionError("component lifecycle diverged");
                    if(!exists) {if(pose.isLive())throw new AssertionError("missing owner fabricated");continue;}
                    double x=in.readDouble(),y=in.readDouble(),z=in.readDouble();
                    double sx=in.readDouble(),sy=in.readDouble(),sz=in.readDouble();
                    double qx=in.readDouble(),qy=in.readDouble(),qz=in.readDouble(),qw=in.readDouble();
                    if(Math.abs(pose.positionX-y*.01)>1e-4 || Math.abs(pose.positionY-z*.01)>1e-4 || Math.abs(pose.positionZ+x*.01)>1e-4)
                        throw new AssertionError("source translation diverged");
                    // Independent quaternion-vector formulation, not the loader's matrix expansion.
                    double vx=sx,vy=2*sy,vz=3*sz;
                    double cx=qy*vz-qz*vy,cy=qz*vx-qx*vz,cz=qx*vy-qy*vx;
                    double ux=vx+2*(qw*cx+qy*cz-qz*cy);
                    double uy=vy+2*(qw*cy+qz*cx-qx*cz);
                    double uz=vz+2*(qw*cz+qx*cy-qy*cx);
                    pose.transformSourceVector(2,3,-1,actual);
                    if(Math.abs(actual[0]-uy)>1e-3 || Math.abs(actual[1]-uz)>1e-3 || Math.abs(actual[2]+ux)>1e-3)
                        throw new AssertionError("source TRS vector diverged");
                    poses++;
                }
                if(in.read()!=-1)throw new AssertionError("owner trailing bytes");
            }
        }
        System.out.println("RECORDED_HOST_ADMISSION_PASS samples="+samples+" particles="+particles+" lanes="+lanes
            +" componentPoses="+poses+";DEVICE_RENDER_NOT_TESTED");
    }
}
