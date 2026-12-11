package com.solum.engine.physics;

import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;

/** Immutable cold input. C++ owns defaults, validation, partition rules and mass. */
public final class SolumFractureSlabSpec {
    private final double[] profile;
    public final float width,height,x,y,z;
    public final int seed;
    public SolumFractureSlabSpec(double[] profile,float width,float height,float x,float y,float z,int seed){
        if(profile==null||profile.length!=6)throw new IllegalArgumentException("FRACTURE_PROFILE_REQUIRED");
        this.profile=profile.clone();this.width=width;this.height=height;this.x=x;this.y=y;this.z=z;this.seed=seed;
    }
    double[] nativeProfile(){return profile.clone();}
    public static SolumFractureSlabSpec example(int index,float x,float y,float z,int seed){
        return new SolumFractureSlabSpec(SolumJoltPhysicsBackend.fractureExample(index),1.6f,1.6f,x,y,z,seed);
    }
    /** Lossless authoring transport only; C++ still admits the physical profile. */
    public void write(DataOutputStream out)throws IOException{
        for(double value:profile){if(!Double.isFinite(value))throw new IOException("FRACTURE_NONFINITE_PROFILE");out.writeDouble(value);}
        for(float value:new float[]{width,height,x,y,z}){
            if(!Float.isFinite(value))throw new IOException("FRACTURE_NONFINITE_POSE");out.writeFloat(value);
        }
        out.writeInt(seed);
    }
    public static SolumFractureSlabSpec read(DataInputStream in)throws IOException{
        double[] profile=new double[6];for(int i=0;i<6;i++){
            profile[i]=in.readDouble();if(!Double.isFinite(profile[i]))throw new IOException("FRACTURE_NONFINITE_PROFILE");
        }
        float[] pose=new float[5];for(int i=0;i<5;i++){
            pose[i]=in.readFloat();if(!Float.isFinite(pose[i]))throw new IOException("FRACTURE_NONFINITE_POSE");
        }
        return new SolumFractureSlabSpec(profile,pose[0],pose[1],pose[2],pose[3],pose[4],in.readInt());
    }
}
