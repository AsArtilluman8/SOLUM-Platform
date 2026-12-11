package com.solum.engine.vfx;

import java.io.FileInputStream;
import java.util.LinkedHashMap;
import java.util.Map;
import com.solum.engine.vfx.SolumVfxBirthProgram.Field;
import com.solum.engine.vfx.SolumVfxBirthProgram.State;

/** Existing source pool transport validation of a whole saved interval.
 * Not a simulation, renderer, visual or parity acceptance test. */
public final class SolumVfxRecordedTransportProof {
    public static void main(String[] args) throws Exception {
        if(args.length<3 || args.length%2!=1)throw new IllegalArgumentException("packet then cache/source pairs required");
        Map<String,String> mapping=new LinkedHashMap<>();
        for(int i=1;i<args.length;i+=2)if(mapping.put(args[i],args[i+1])!=null)
            throw new IllegalArgumentException("duplicate cache mapping");
        SolumVfxRecordedSource source;
        try(FileInputStream input=new FileInputStream(args[0])){source=new SolumVfxRecordedSource(input,mapping);}
        long particles=0,ribbon=0,light=0,collected=0,nativeGroups=0,nativePoints=0,nativeQuads=0;
        boolean nativePrepare="1".equals(System.getenv("SOLUM_VFX_TRANSPORT_NATIVE_PREPARE"));
        boolean nativeEmit="1".equals(System.getenv("SOLUM_VFX_TRANSPORT_NATIVE_EMIT"));
        boolean sourceUV="1".equals(System.getenv("SOLUM_VFX_TRANSPORT_SOURCE_UV"));
        for(String emitter:mapping.values()) {
            int capacity=1;
            for(int f=0;f<source.recordedFrameCount();f++)capacity=Math.max(capacity,source.sample(emitter,source.recordedTimeAt(f)).count);
            State[] current=new State[capacity],initial=new State[capacity];
            for(int i=0;i<capacity;i++){current[i]=new State();initial[i]=new State();}
            SolumVfxRuntime.SourceParticleStep pool=new SolumVfxRuntime.SourceParticleStep(17,current,initial,0,capacity);
            pool.bindRecordedSource(emitter);
            SolumVfxSourceRibbonBuffers ribbonBuffers=null;
            SolumVfxIndexedMeshBatch ribbonTarget=null;
            float[] unusedMaterial=new float[18]; // Transport test only, NOT source material execution.
            for(int f=0;f<source.recordedFrameCount();f++) {
                SolumVfxRuntime.SourceParticleStep.RecordedFrame frame=source.sample(emitter,source.recordedTimeAt(f));
                pool.stepRecorded(17,f,frame);
                if(ribbonBuffers!=null)ribbonBuffers.beginFrame();
                if(pool.aliveCount()!=frame.count)throw new AssertionError("recorded population changed");
                for(int i=0;i<frame.count;i++) {
                    particles++;
                    if(current[i].has(Field.RIBBON_ID)){
                        current[i].getInt(Field.RIBBON_ID,0);current[i].getInt(Field.RIBBON_ID,1);ribbon++;
                        if(ribbonBuffers==null) {
                            ribbonBuffers=new SolumVfxSourceRibbonBuffers(
                            new SolumVfxSourceRibbonProfile("CONTROLLED_TRANSPORT_ONLY",Field.NORMALIZED_AGE,true,
                                current[i].has(Field.RIBBON_TWIST),false,SolumVfxSourceRibbonProfile.Tessellation.AUTOMATIC,
                                0,1,16,.2617994f,.002f,false,true,sourceUV?0:1,100,1,1,0,0,sourceUV,sourceUV,.5f),capacity);
                            if(nativeEmit) {
                                int quads=(int)Math.max(1,ribbonBuffers.profile.maximumQuads(capacity));
                                ribbonTarget=new SolumVfxIndexedMeshBatch(java.nio.FloatBuffer.allocate(quads*4*42),
                                    java.nio.IntBuffer.allocate(quads*6),quads*4,quads*6,true,true);
                            }
                        }
                        ribbonBuffers.append(current[i],unusedMaterial);collected++;
                        int row=ribbonBuffers.count-1;
                        if(ribbonBuffers.identities.getInt(row*8)!=current[i].getInt(Field.RIBBON_ID,0)
                                || ribbonBuffers.identities.getInt(row*8+4)!=current[i].getInt(Field.RIBBON_ID,1)
                                || ribbonBuffers.positions.getFloat(row*12+8)!=-current[i].get(Field.POSITION,0))
                            throw new AssertionError("collector source ID/coordinates changed");
                    }
                    if(current[i].has(Field.LIGHT_ENABLED)){float enabled=current[i].get(Field.LIGHT_ENABLED,0);
                        if(enabled!=0 && enabled!=1)throw new AssertionError("light bool invalid");light++;}
                }
                if((nativePrepare || nativeEmit) && ribbonBuffers!=null) {
                    if(nativeEmit) {
                        ribbonTarget.reset();
                        // Explicit controlled WORLD pose/view, NOT the source proxy/view
                        // or an artist/material matching claim. Exercises native emitter.
                        nativeQuads+=ribbonBuffers.emit(ribbonTarget,null,false,0,0,10,0,1,true);
                    } else ribbonBuffers.preparePaths();
                    nativeGroups+=ribbonBuffers.groups;nativePoints+=ribbonBuffers.pathCount;
                    if(ribbonBuffers.pathCount>ribbonBuffers.count)throw new AssertionError("native preparation invented particles");
                }
            }
        }
        System.out.println("RECORDED_TRANSPORT=PASS FRAMES="+source.recordedFrameCount()+" TRACKS="+mapping.size()
            +" PARTICLE_SAMPLES="+particles+" RIBBON_ID_SAMPLES="+ribbon+" COLLECTED_RIBBON_ROWS="+collected
            +" NATIVE_GROUP_SAMPLES="+nativeGroups+" NATIVE_POINT_SAMPLES="+nativePoints
            +" NATIVE_EMITTED_QUADS="+nativeQuads
            +" LIGHT_BOOL_SAMPLES="+light+" PROFILE=CONTROLLED_TRANSPORT_ONLY MATERIAL_BINDINGS=NOT_EXECUTED RENDERER_PROOF=NO");
    }
}
