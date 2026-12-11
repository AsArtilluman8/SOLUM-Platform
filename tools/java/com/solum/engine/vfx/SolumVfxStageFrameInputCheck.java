package com.solum.engine.vfx;

import java.nio.file.Files;
import java.nio.file.Paths;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

/** Cold source/cache/provider boundary only;not GPU or source-UE parity. */
public final class SolumVfxStageFrameInputCheck {
    private static void need(boolean ok,String code){if(!ok)throw new AssertionError(code);}
    public static void main(String[] args)throws Exception {
        String source=new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8);
        byte[] first=SolumVfxNativeStageCompiler.compile(source,3);
        need(new String(first,0,8,StandardCharsets.US_ASCII).equals("SVXSTG03"),"FRAME_ABI3");
        need(Arrays.equals(first,SolumVfxNativeStageCompiler.compile(source,3)),"FRAME_PACKET_DETERMINISM");
        SolumVfxStageProgramme programme=SolumVfxStageProgramme.decode(first);
        programme.admit(SolumVfxNativeStageCompiler.compilerOrNull());
        need(programme.hasFrameInputs()&&Arrays.equals(first,programme.encode()),"FRAME_SAVE_REOPEN");
        float[] ring=new float[128];final int[] revision={0};
        SolumVfxParameterSource.Resolver provider=(key,fallback)->{
            if(!key.startsWith("Test.Value"))return fallback;
            return revision[0]+Float.parseFloat(key.substring(10));
        };
        programme.resolveFrameInputs(provider,ring,0);revision[0]=100;
        programme.resolveFrameInputs(provider,ring,64);
        // Input names a..e produce scalar,vec2,vec3,vec4,matrix slots.
        for(int row=0;row<8;row++)for(int lane=0;lane<4;lane++) {
            int width=row==0?1:row==1?2:row==2?3:4;
            float expected=lane<width?row*4+lane+1:0;
            need(ring[row*4+lane]==expected,"FRAME_FIRST_SNAPSHOT");
            need(ring[64+row*4+lane]==(lane<width?expected+100:0),"FRAME_SECOND_SNAPSHOT");
        }
        for(int lane=32;lane<64;lane++)need(ring[lane]==0&&ring[64+lane]==0,"FRAME_PADDING");
        for(int kind=0;kind<3;kind++) {
            final int k=kind;boolean rejected=false;
            try {programme.resolveFrameInputs(k==0?null:(key,fallback)->k==1?fallback:Float.POSITIVE_INFINITY,new float[64],0);}
            catch(IllegalArgumentException|IllegalStateException expected){rejected=true;}
            need(rejected,"FRAME_MISSING_NONFINITE_REJECTION");
        }
        System.out.println("FRAME_SOURCE_PACKET_PROVIDER_SNAPSHOTS_PASS_NOT_GPU");
    }
}
