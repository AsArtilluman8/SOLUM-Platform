package com.solum.engine.vfx;

import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

/** One aggregate cold/JNI/provider contract,not GPU or visual acceptance. */
public final class SolumVfxCoreBridgeCheck {
    private static void need(boolean value,String reason){if(!value)throw new AssertionError(reason);}
    private static void near(float actual,float expected,String reason){need(Math.abs(actual-expected)<.00002f,reason);}
    public static void main(String[] args)throws Exception {
        String json=new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8);
        byte[] packet=SolumVfxNativeStageCompiler.compile(json,3);
        need(new String(packet,0,8,StandardCharsets.US_ASCII).equals("SVXSTG04"),"TYPED_ABI4");
        SolumVfxStageProgramme programme=SolumVfxStageProgramme.decode(packet);
        programme.admit(SolumVfxNativeStageCompiler.compilerOrNull());
        need(Arrays.equals(packet,SolumVfxNativeStageCompiler.compile(json,3)),"SOURCE_PACKET_DETERMINISTIC");
        final int[] revision={0};
        SolumVfxParameterSource.Resolver provider=new SolumVfxParameterSource.Resolver(){
            public float resolve(String key,float fallback){
                if(key.startsWith("Engine.SourceWorldOrigin.Tile."))return key.endsWith(".X")?524288:0;
                if(key.startsWith("Engine.SourceWorldOrigin.OffsetCm."))return 0;
                return fallback;
            }
            public int resolveInteger(String key){return key.endsWith("Min")?Integer.MIN_VALUE:key.endsWith("Max")?Integer.MAX_VALUE:0x7fc01234+revision[0];}
            public boolean resolveBoolean(String key){return key.endsWith("True");}
        };
        SolumVfxFrameContext.OwnerValues owner=new SolumVfxFrameContext.OwnerValues();
        SolumVfxSpacePose first=new SolumVfxSpacePose("owner",1,SolumVfxSpacePose.Availability.LIVE,1,2,3,2,0,0,0,3,0,0,0,4);
        owner.bind(new SolumVfxFrameContext(1,.01f,true,null,0,0,0,0,0,-1,0,0,0,provider),first);
        float[] ring=new float[128];programme.resolveFrameInputs(owner,ring,0);
        need((int)ring[0]==0&&(int)ring[1]==32768,"INT_MIN_EXACT_HALVES");
        need((int)ring[4]==65535&&(int)ring[5]==32767,"INT_MAX_EXACT_HALVES");
        need((int)ring[8]==0x1234&&(int)ring[9]==0x7fc0,"RAW_NAN_PATTERN_PRESERVED_AS_INTEGER");
        need(ring[12]==1&&ring[16]==0,"BOOLEAN_NOT_DEFAULT_FLOAT");
        near(ring[20],-300,"LWC_POSITION_X");near(ring[21],100,"POSITION_Y");near(ring[22],200,"POSITION_Z");
        revision[0]=2;
        owner.bind(new SolumVfxFrameContext(2,.01f,true,null,0,0,0,0,0,-1,0,0,0,provider),
            new SolumVfxSpacePose("owner",2,SolumVfxSpacePose.Availability.LIVE,2,3,4,2,0,0,0,3,0,0,0,4));
        programme.resolveFrameInputs(owner,ring,64);
        need(ring[8]==0x1234&&ring[72]==0x1236,"PENDING_TYPED_SNAPSHOTS_INDEPENDENT");
        near(ring[84],-400,"MOVING_POSITION_X");near(ring[85],200,"MOVING_POSITION_Y");near(ring[86],300,"MOVING_POSITION_Z");
        for(int axis=0;axis<3;axis++)for(int component=0;component<3;component++)
            near(owner.resolve("Engine.Owner.System"+"XYZ".charAt(axis)+"Axis."+"XYZ".charAt(component),Float.NaN),
                axis==component?1:0,"SCALED_OWNER_UNIT_AXIS_LWC");
        boolean missing=false;
        try{programme.resolveFrameInputs((key,fallback)->fallback,new float[64],0);}catch(IllegalStateException expected){missing=true;}
        need(missing,"MISSING_TYPED_PROVIDER_REJECTS");
        boolean rebased=false;
        try{owner.resolve("Engine.Owner.SystemLocalToWorld.M00",Float.NaN);}catch(IllegalStateException expected){rebased=expected.getMessage().equals("VFX_OWNER_MATRIX_LWC_PROFILE_UNAVAILABLE");}
        need(rebased,"UNPROVEN_LWC_MATRIX_NOT_IDENTITY");
        SolumVfxParameterSource.Resolver zeroOrigin=(key,fallback)->key.startsWith("Engine.SourceWorldOrigin.")?0:fallback;
        owner.bind(new SolumVfxFrameContext(3,.01f,true,null,0,0,0,0,0,-1,0,0,0,zeroOrigin),first);
        String[] names={"SystemLocalToWorld","SystemWorldToLocal","SystemLocalToWorldNoScale","SystemWorldToLocalNoScale"};
        double[][] expected={{4,0,0,0,0,2,0,0,0,0,3,0,-300,100,200,1},
            {.25,0,0,0,0,.5,0,0,0,0,1./3,0,75,-50,-200./3,1},
            {1,0,0,0,0,1,0,0,0,0,1,0,-300,100,200,1},
            {1,0,0,0,0,1,0,0,0,0,1,0,300,-100,-200,1}};
        for(int n=0;n<4;n++)for(int r=0;r<4;r++)for(int c=0;c<4;c++)
            near(owner.resolve("Engine.Owner."+names[n]+".M"+r+c,Float.NaN),(float)expected[n][r*4+c],"OWNER_MATRIX_COMPONENT");
        owner.bind(new SolumVfxFrameContext(4,.01f,true),new SolumVfxSpacePose("owner",4,
            SolumVfxSpacePose.Availability.LIVE,2,3,4,0,0,-2,0,3,0,4,0,0));
        float[][] axes={{0,-1,0},{1,0,0},{0,0,1}};
        for(int axis=0;axis<3;axis++)for(int component=0;component<3;component++)
            near(owner.resolve("Engine.Owner.System"+"XYZ".charAt(axis)+"Axis."+"XYZ".charAt(component),Float.NaN),
                axes[axis][component],"ROTATED_UNIT_AXIS_WITHOUT_ORIGIN_PROVIDER");
        byte[] old=Files.readAllBytes(Paths.get(args[1],"programme.bin"));
        String oldJson=new String(Files.readAllBytes(Paths.get(args[1],"source.json")),StandardCharsets.UTF_8);
        need(Arrays.equals(old,SolumVfxNativeStageCompiler.compile(oldJson,3)),"ABI3_GOLDEN_UNCHANGED");
        Files.write(Paths.get(args[2]),packet);
        System.out.println("{\"status\":\"CORE_BRIDGE_JNI_PROVIDER_PASS_NOT_GPU\",\"owner_matrix_components\":64,\"typed_snapshots\":2,\"legacy_abi3_byte_identical\":true}");
    }
}
