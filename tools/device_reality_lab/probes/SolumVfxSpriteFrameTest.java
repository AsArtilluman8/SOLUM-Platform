package com.solum.engine.vfx;

/** Host-only current-view transport checks;not GPU/visual evidence. */
public final class SolumVfxSpriteFrameTest {
    private static void near(float actual,float expected){if(!Float.isFinite(actual)||Math.abs(actual-expected)>1e-5f)throw new AssertionError(actual+" != "+expected);}
    private static SolumVfxFrameContext frame(float fx,float fy,float fz,float ux,float uy,float uz) {
        return new SolumVfxFrameContext(1,0,true,null,0,0,10,fx,fy,fz,ux,uy,uz,0,0,0,(k,f)->f);
    }
    public static void main(String[] args) {
        SolumVfxFrameContext.OwnerValues values=new SolumVfxFrameContext.OwnerValues();
        float[] matrix={2,0,0,0,0,3,0,0,0,0,4,0,50,-20,90,1};
        values.bind(frame(0,0,-1,0,1,0),matrix);
        near(values.resolve("SOLUM.View.RightWorld.X",Float.NaN),1);
        near(values.resolve("SOLUM.View.UpWorld.Y",Float.NaN),1);
        near(values.resolve("SOLUM.View.RightLocal.X",Float.NaN),.5f);
        near(values.resolve("SOLUM.View.UpLocal.Y",Float.NaN),1f/3);
        values.bind(frame(-1,0,0,0,1,0),matrix);
        near(values.resolve("SOLUM.View.RightWorld.Z",Float.NaN),-1);
        near(values.resolve("SOLUM.View.RightLocal.Z",Float.NaN),-.25f);
        values.bind(frame(0,0,-1,1,0,0),matrix);
        near(values.resolve("SOLUM.View.RightWorld.Y",Float.NaN),-1);
        near(values.resolve("SOLUM.View.UpWorld.X",Float.NaN),1);
        int rejects=0;
        values.bind(frame(0,0,-1,0,0,-1),matrix);
        try{values.resolve("SOLUM.View.UpWorld.Y",Float.NaN);}catch(IllegalStateException good){rejects++;}
        matrix[0]=0;values.bind(frame(0,0,-1,0,1,0),matrix);
        try{values.resolve("SOLUM.View.RightLocal.X",Float.NaN);}catch(IllegalArgumentException|IllegalStateException good){rejects++;}
        values.bind(frame(0,0,-1,Float.NaN,Float.NaN,Float.NaN),matrix);
        try{values.resolve("SOLUM.View.RightWorld.X",Float.NaN);}catch(IllegalStateException good){rejects++;}
        if(rejects!=3)throw new AssertionError("Missing camera/singular owner was defaulted");
        System.out.println("SPRITE_FRAME_TRANSPORT_PASS checks=11 GPU=false");
    }
}
