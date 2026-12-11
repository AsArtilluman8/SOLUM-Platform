package com.solum.engine.physics;
import com.solum.engine.matter.SolumMatterNative;

/** Sealed outer collider envelope, solid(wall=0) or concentric shell; empty/full payload only. */
public final class SolumBuoyantBox {
    public final float wallM;
    public final boolean full;
    public final double contentsDensityKgM3;
    public SolumBuoyantBox(float wall,boolean full,double contentsDensity){
        // Full geometry/profile validation is deliberately native at FixtureSpec construction.
        wallM=wall;this.full=full;contentsDensityKgM3=contentsDensity;
    }
    public double[] properties(SolumPhysicsSceneBridge.BoxCollider c,double density){
        SolumMatterNative.requireReady();
        return SolumMatterNative.boxConstruction(c.halfExtentX,c.halfExtentY,c.halfExtentZ,density,
            wallM,full,contentsDensityKgM3);
    }
}
