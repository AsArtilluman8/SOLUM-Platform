package com.solum.engine.physics;
import java.io.*;

/** Cold immutable SI recipe. C++ owns validation, constitutive laws and demonstration defaults. */
public final class SolumDeformablePanelSpec {
    private final double[] profile;
    public final int cells;
    public final float width,x,y,z;
    public final boolean separable;
    public SolumDeformablePanelSpec(double[] profile,int cells,float width,float x,float y,float z){
        this(profile,cells,width,x,y,z,true);
    }
    public SolumDeformablePanelSpec(double[] profile,int cells,float width,float x,float y,float z,boolean separable){
        if(profile==null||!Float.isFinite(x)||!Float.isFinite(y)||!Float.isFinite(z))
            throw new IllegalArgumentException("PANEL_RECIPE_REQUIRED");
        SolumJoltPhysicsBackend.validatePanel(profile,cells,width);
        this.profile=profile.clone();this.cells=cells;this.width=width;this.x=x;this.y=y;this.z=z;
        this.separable=separable;
    }
    double[] nativeProfile(){return profile.clone();}
    public static SolumDeformablePanelSpec example(int index,float x,float y,float z){
        return new SolumDeformablePanelSpec(SolumJoltPhysicsBackend.panelExample(index),index==1?12:6,1.6f,x,y,z,index!=1);
    }
    public void write(DataOutput out)throws IOException{
        out.writeInt(3);for(double v:profile)out.writeDouble(v);out.writeInt(cells);out.writeFloat(width);
        out.writeFloat(x);out.writeFloat(y);out.writeFloat(z);
        out.writeBoolean(separable);
    }
    public static SolumDeformablePanelSpec read(DataInput in)throws IOException{
        int version=in.readInt();if(version!=2&&version!=3)throw new IOException("PANEL_SCHEMA_UNSUPPORTED");
        double[] p=new double[8];for(int i=0;i<8;i++)p[i]=in.readDouble();
        int cells=in.readInt();float width=in.readFloat(),x=in.readFloat(),y=in.readFloat(),z=in.readFloat();
        boolean separable=version==2||in.readBoolean();
        try{return new SolumDeformablePanelSpec(p,cells,width,x,y,z,separable);}
        catch(IllegalArgumentException invalid){throw new IOException("PANEL_VALUES_INVALID",invalid);}
    }
}
