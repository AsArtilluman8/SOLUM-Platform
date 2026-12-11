package com.solum.engine.vfx;

/** Bounded Android JNI check; not visual or source-effect parity evidence. */
public final class SolumVfxMeshFacingNativeProof {
    public static void main(String[] args) {
        float[] r={1,0,0,0,1,0,0,0,1};
        SolumVfxMeshFacing.cameraPosition(r,0,0,1,0,0,0,null,false);
        if(Math.abs(r[8]+1)>1e-5f)throw new AssertionError("camera facing wrong");
        boolean rejected=false;
        try {SolumVfxMeshFacing.cameraPosition(r,0,0,0,0,0,0,null,false);}
        catch(IllegalStateException expected) {rejected=true;}
        if(!rejected)throw new AssertionError("coincident camera accepted");
        java.nio.ByteBuffer positions=java.nio.ByteBuffer.allocateDirect(36).order(java.nio.ByteOrder.nativeOrder());
        positions.asFloatBuffer().put(new float[]{0,0,0,1,0,0,1,1,0});
        java.nio.ByteBuffer order=java.nio.ByteBuffer.allocateDirect(12).order(java.nio.ByteOrder.nativeOrder());
        order.asIntBuffer().put(new int[]{0,1,2});
        java.nio.ByteBuffer output=java.nio.ByteBuffer.allocateDirect(72).order(java.nio.ByteOrder.nativeOrder());
        int count=SolumVfxMeshFacing.ribbonPath(positions,3,order,3,.01f,0,output);
        if(count!=3 || output.getInt(24)!=1 || output.getDouble(40)!=1 || output.getDouble(64)!=2)
            throw new AssertionError("native ribbon layout/path wrong");
        rejected=false;
        try {SolumVfxMeshFacing.ribbonPath(positions,3,order,3,.01f,0,
            java.nio.ByteBuffer.allocateDirect(8).order(java.nio.ByteOrder.nativeOrder()));}
        catch(IllegalArgumentException expected){rejected=true;}
        if(!rejected)throw new AssertionError("short ribbon buffer accepted");
        java.nio.ByteBuffer owner=buffer(60),camera=buffer(12),attrs=buffer(288),uv=buffer(20);
        owner.asFloatBuffer().put(new float[]{0,0,0,1,0,0,0,1,0,0,0,1,1,1,1});
        camera.asFloatBuffer().put(new float[]{0,0,1000});
        for(int i=0;i<3;i++){attrs.putFloat(i*96,2);attrs.putFloat(i*96+8,i==0?1:0);
            attrs.putFloat(i*96+16,i==0?0:1);attrs.putFloat(i*96+20,1);attrs.putFloat(i*96+24,2+i*4);}
        uv.asFloatBuffer().put(new float[]{1,1,0,0,.5f});
        java.nio.ByteBuffer corners=buffer(272),banks=buffer(288);
        SolumVfxMeshFacing.ribbonQuad(positions,3,output,3,0,0,0,1,owner,camera,attrs,uv,1,false,true,corners,banks);
        if(corners.getFloat(20)!=1 || banks.getFloat(0)!=2 || banks.getFloat(72)!=6)
            throw new AssertionError("ribbon source endpoints/material values lost");
        java.nio.FloatBuffer produced=corners.asFloatBuffer();produced.position(68);
        float[] perVertex=new float[72];banks.asFloatBuffer().get(perVertex);
        java.nio.FloatBuffer vertices=java.nio.FloatBuffer.allocate(4*42);
        java.nio.IntBuffer indices=java.nio.IntBuffer.allocate(6);
        SolumVfxIndexedMeshBatch batch=new SolumVfxIndexedMeshBatch(vertices,indices,4,6,true);
        if(batch.appendCurrentSourceRibbonQuad(produced,0,perVertex)!=0 || indices.position()!=6
                || vertices.get(21)!=2 || vertices.get(63)!=6)throw new AssertionError("native to indexed transport failed");
        rejected=false;
        try{SolumVfxMeshFacing.ribbonQuad(positions,3,output,3,0,0,0,1,owner,camera,attrs,uv,1,false,true,attrs,banks);}
        catch(IllegalArgumentException expected){rejected=true;}
        if(!rejected)throw new AssertionError("aliased output accepted");
        java.nio.ByteBuffer ids=buffer(32),keys=buffer(16),sorted=buffer(16);
        ids.asIntBuffer().put(new int[]{16777217,2,16777216,2,16777217,2,16777217,1});
        keys.asFloatBuffer().put(new float[]{.8f,.2f,.1f,.9f});
        SolumVfxMeshFacing.ribbonOrder(ids,keys,4,sorted);
        if(sorted.getInt(0)!=1 || sorted.getInt(4)!=3 || sorted.getInt(8)!=2 || sorted.getInt(12)!=0)
            throw new AssertionError("source full int2 ordering lost");
        rejected=false;keys.putFloat(0,.1f);
        try{SolumVfxMeshFacing.ribbonOrder(ids,keys,4,sorted);}catch(IllegalArgumentException expected){rejected=true;}
        if(!rejected)throw new AssertionError("ambiguous source tie accepted");
        java.nio.ByteBuffer stats=buffer(40),history=buffer(24);
        SolumVfxMeshFacing.ribbonStats(positions,3,output,3,attrs,true,1,stats);
        if(stats.getDouble(0)!=1 || stats.getDouble(8)!=1 || stats.getDouble(32)!=2)
            throw new AssertionError("source segment statistics wrong");
        int factor=SolumVfxMeshFacing.ribbonTessellation(stats,history,true,0,1,16,.2617994f,.002f,false,true,.5f);
        if(factor<1 || history.getDouble(16)!=1)throw new AssertionError("native renderer history wrong");
        rejected=false;float previousHistory=history.getFloat(0);
        try{SolumVfxMeshFacing.ribbonTessellation(stats,history,true,0,Float.NaN,16,.2617994f,.002f,false,true,.5f);}
        catch(IllegalArgumentException expected){rejected=true;}
        if(!rejected || history.getFloat(0)!=previousHistory)throw new AssertionError("invalid view updated history");
        rejected=false;
        try{SolumVfxMeshFacing.ribbonTessellation(stats,history,true,0,1,16,.2617994f,.002f,false,true,Float.NaN);}
        catch(IllegalArgumentException expected){rejected=true;}
        if(!rejected || history.getFloat(0)!=previousHistory)throw new AssertionError("invalid runtime error limit updated history");
        System.out.println("ANDROID_NATIVE_RIBBON_STATS_HISTORY=PASS");
        ids.asIntBuffer().put(new int[]{7,1,7,1,8,1,8,1});
        keys.asFloatBuffer().put(new float[]{.1f,.2f,.1f,.2f});
        java.nio.ByteBuffer groupPositions=buffer(48),groupAttrs=buffer(384),groupPaths=buffer(96),groupInfo=buffer(32);
        groupPositions.asFloatBuffer().put(new float[]{0,0,0,0,100,0,100,0,0,100,100,0});
        for(int i=0;i<4;i++)groupAttrs.putFloat(i*96,2);
        int groups=SolumVfxMeshFacing.ribbonPrepare(groupPositions,ids,keys,groupAttrs,4,1,0,false,
            sorted,groupPaths,groupInfo,stats);
        if(groups!=2 || groupInfo.getInt(0)!=0 || groupInfo.getInt(4)!=2
                || groupInfo.getInt(8)!=2 || groupInfo.getInt(12)!=2
                || groupPaths.getInt(0)!=0 || groupPaths.getInt(48)!=2)
            throw new AssertionError("native groups joined independent ribbons");
        System.out.println("ANDROID_NATIVE_RIBBON_BATCH_GROUPS=PASS");
        java.nio.ByteBuffer ages=buffer(16);ages.asFloatBuffer().put(new float[]{.1f,.3f,.7f,.9f});
        SolumVfxMeshFacing.ribbonUV(groupPaths,4,0,2,0,ages,4,true,true,100,1,1,0,0,uv);
        if(Math.abs(uv.getFloat(0)-2)>1.e-5f || Math.abs(uv.getFloat(8)+1)>1.e-5f)
            throw new AssertionError("source smooth leading UV wrong");
        SolumVfxMeshFacing.ribbonUV(groupPaths,4,2,2,0,ages,4,true,true,100,1,1,0,0,uv);
        if(Math.abs(uv.getFloat(0)-2)>1.e-5f || Math.abs(uv.getFloat(8))>1.e-5f)
            throw new AssertionError("source smooth trailing UV wrong");
        System.out.println("ANDROID_NATIVE_RIBBON_SMOOTH_UV=PASS");
        System.out.println("ANDROID_NATIVE_RIBBON_FULL_ID_ORDER=PASS");
        System.out.println("ANDROID_NATIVE_RIBBON_QUAD_TO_INDEXED=PASS GPU_DRAW=NOT_TESTED");
        System.out.println("ANDROID_NATIVE_RIBBON_PATH_JNI=PASS RENDERER_CONNECTED=NO");
        System.out.println("ANDROID_NATIVE_CAMERA_POSITION_JNI=PASS VISUAL_PARITY=NOT_TESTED");
    }
    private static java.nio.ByteBuffer buffer(int bytes) {
        return java.nio.ByteBuffer.allocateDirect(bytes).order(java.nio.ByteOrder.nativeOrder());
    }
}
