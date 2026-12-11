package com.solum.engine.vfx;

import com.solum.engine.physics.SolumFluidPlane;
import com.solum.engine.physics.SolumJoltPhysicsBackend;
import com.solum.engine.physics.SolumPhysicsSceneBridge;
import java.util.Locale;

/** Device CPU check: exact lake bed, hull and wind snapshot; no renderer or encoder. */
public final class LakeMotionDeviceCheck {
    private static final int LAST_TICK=677;
    private static final float SOURCE_ANGULAR_DRAG=1.7f;

    public static void main(String[] args){
        try {
            double[] profile=OceanFixtureData.mapLakeProfile();
            double angle=1.0000736423003787;
            OceanFixtureData.applyLakeWind(profile,(float)Math.cos(angle),(float)Math.sin(angle),.61f);
            if(Math.abs(profile[4]-.08209000098705292)>1e-7||Math.abs(profile[12]-angle)>1e-7)
                throw new IllegalStateException("LAKE_CHECK_WIND_BASELINE_MISMATCH");
            double[] bedBounds=OceanFixtureData.mapLakeBounds();
            float[] bed=OceanFixtureData.authorMapLake(OceanFixtureData.MEAN_WATER_Y,bedBounds);
            Motion source=sample(profile,bedBounds,bed,SOURCE_ANGULAR_DRAG,false);
            Motion patch=sample(profile,bedBounds,bed,LakeBoatFixture.ANGULAR_DRAG,true);
            System.out.println("LAKE_BOAT_SOURCE "+source);
            System.out.println("LAKE_BOAT_PATCH "+patch);
            if(patch.angularRms()>=source.angularRms()*.82 || patch.peakTilt>=source.peakTilt
                ||patch.minWet<=0||patch.heave()<.006||patch.peakTilt<.3)
                throw new IllegalStateException("LAKE_BOAT_DAMPING_NOT_VERIFIED");
            System.out.println("LAKE_MOTION_PASS samples="+patch.count+" RENDERER=NOT_STARTED");
            System.exit(0);
        }catch(Throwable e){e.printStackTrace();System.exit(2);}
    }

    private static Motion sample(double[] profile,double[] bounds,float[] bed,float angularDrag,boolean gusts){
        Motion result=new Motion();
        double[] waves=profile.clone();
        float gustPhase=0;
        try(SolumJoltPhysicsBackend backend=new SolumJoltPhysicsBackend()){
            float y=OceanFixtureData.MEAN_WATER_Y;
            backend.setFluidPlane(new SolumFluidPlane(y,1000,LakeBoatFixture.LINEAR_DRAG,angularDrag));
            backend.setFluidSurface(waves);
            backend.setFluidBed(OceanFixtureData.BED_COLUMNS,OceanFixtureData.BED_ROWS,bounds,bed);
            SolumPhysicsSceneBridge.BodyRef body=backend.createFixture(LakeBoatFixture.spec(y));
            for(int tick=1;tick<=LAST_TICK;tick++){
                if(gusts&&tick>2*LakeBoatFixture.PREROLL_FRAMES&&tick%2==1){
                    // Bounded test input replays the sinusoidal envelope of
                    // the authored UDS wind fixture, not device weather proof.
                    gustPhase+=(.45f+.61f*1.8f+.31f*.65f)/30f;
                    float gust=.58f*(.55f+.28f*(float)Math.sin(gustPhase)+.17f*(float)Math.sin(gustPhase*2.37f+1.1f));
                    double previous=waves[4];
                    waves[4]=OceanFixtureData.approachLakeGust(previous,OceanFixtureData.lakeGustTarget(profile[4],gust));
                    if(Math.abs(previous-waves[4])>.00032||waves[12]!=profile[12])
                        throw new IllegalStateException("LAKE_BOAT_GUST_JUMP_OR_PHASE_RESET");
                    backend.setFluidSurface(waves);
                    result.minAmp=Math.min(result.minAmp,waves[4]);result.maxAmp=Math.max(result.maxAmp,waves[4]);
                }
                backend.step(SolumPhysicsSceneBridge.FIXED_STEP_SECONDS);
                if(tick<2*LakeBoatFixture.PREROLL_FRAMES)continue;
                float[] pose=backend.readCommittedSnapshot(body).transform.matrix;
                double[] state=backend.readFluidState(body);
                double tilt=Math.toDegrees(Math.atan2(Math.hypot(pose[4],pose[6]),pose[5]));
                if(state[10]!=tick||!Double.isFinite(tilt)||!Float.isFinite(pose[13])
                    ||!Double.isFinite(state[9])||!Double.isFinite(state[2]))
                    throw new IllegalStateException("LAKE_BOAT_INVALID_COMMITTED_POSE_TICK_"+tick);
                result.add(pose[13],tilt,state[9],state[2]);
            }
        }
        if(gusts){
            if(result.maxAmp-result.minAmp<.001)throw new IllegalStateException("LAKE_TEST_GUST_NO_EFFECT");
            System.out.printf(Locale.ROOT,"LAKE_WIND_NATIVE_TEST_AMPLITUDE min=%.6f max=%.6f input=REPLAY%n",result.minAmp,result.maxAmp);
        }
        return result;
    }

    private static final class Motion {
        int count;
        double peakTilt,angularSquared,peakAngular;
        double minAmp=Double.POSITIVE_INFINITY,maxAmp=0;
        double minY=Double.POSITIVE_INFINITY,maxY=Double.NEGATIVE_INFINITY,minWet=Double.POSITIVE_INFINITY;
        void add(double y,double tilt,double angular,double wet){
            count++;peakTilt=Math.max(peakTilt,tilt);angularSquared+=angular*angular;
            peakAngular=Math.max(peakAngular,angular);minWet=Math.min(minWet,wet);
            minY=Math.min(minY,y);maxY=Math.max(maxY,y);
        }
        double heave(){return maxY-minY;}
        double angularRms(){return Math.sqrt(angularSquared/count);}
        @Override public String toString(){return String.format(Locale.ROOT,
            "tilt_peak_deg=%.4f angular_RMS_rad_s=%.5f angular_peak_rad_s=%.5f heave_m=%.5f min_submerged_m3=%.5f",
            peakTilt,angularRms(),peakAngular,heave(),minWet);}
    }
}
