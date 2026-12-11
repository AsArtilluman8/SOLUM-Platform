package com.solum.engine.vfx;

import com.solum.engine.matter.SolumBodyMatterBinding;
import com.solum.engine.matter.SolumMatterProfile;
import com.solum.engine.physics.SolumBuoyantBox;
import com.solum.engine.physics.SolumPhysicsSceneBridge;

/** One authoring spec for the lake rig and its headless Jolt check. */
final class LakeBoatFixture {
    static final float LINEAR_DRAG=1.12f,ANGULAR_DRAG=4.5f;
    static final int PREROLL_FRAMES=40;

    static SolumPhysicsSceneBridge.FixtureSpec spec(float waterY){
        float yaw=1.63f,c=(float)Math.cos(yaw),s=(float)Math.sin(yaw);
        float[] initial={c,0,-s,0,0,1,0,0,s,0,c,0,13.42f,waterY+.23f,-3.05f,1};
        SolumPhysicsSceneBridge.BoxCollider shape=new SolumPhysicsSceneBridge.BoxCollider(.68f,.32f,2.23f);
        SolumMatterProfile shell=new SolumMatterProfile("lake.boat.composite",1,1260,.53f,.11f,"visual-scale sealed hull proxy");
        SolumBuoyantBox buoyancy=new SolumBuoyantBox(.023f,false,1000);
        double mass=buoyancy.properties(shape,shell.densityKgM3)[0];
        String id="water.preview.lake.speedboat";
        return new SolumPhysicsSceneBridge.FixtureSpec(id,id,SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
            new SolumPhysicsSceneBridge.RigidTransform(initial),shape,shell,SolumBodyMatterBinding.explicit(shell,mass),buoyancy);
    }
}
