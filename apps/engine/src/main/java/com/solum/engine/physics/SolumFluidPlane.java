package com.solum.engine.physics;
import com.solum.engine.matter.SolumMatterNative;

/** Immutable SI authoring DTO. Infinite horizontal plane, no waves/finite basin simulation. */
public final class SolumFluidPlane {
    public final double surfaceY,densityKgM3;
    public final float linearDrag,angularDrag;
    public SolumFluidPlane(double y,double density,float linear,float angular){
        SolumMatterNative.requireReady();SolumMatterNative.validateFluidPlane(y,density,linear,angular);
        surfaceY=y;densityKgM3=density;linearDrag=linear;angularDrag=angular;
    }
}
