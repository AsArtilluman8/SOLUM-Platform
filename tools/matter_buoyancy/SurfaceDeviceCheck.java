package com.solum.engine.physics;
import com.solum.engine.matter.*;
/** Executes the existing Jolt owner,not trajectory playback. */
public final class SurfaceDeviceCheck {
    public static void main(String[] args){try{run();System.exit(0);}catch(Throwable e){e.printStackTrace();System.exit(2);}}
    static void run(){
        SolumMatterProfile oak=SolumMatterCatalog.require("solum.wood.oak.dry").profile;
        try(SolumJoltPhysicsBackend b=new SolumJoltPhysicsBackend()){
            BuoyancyDeviceCheck.check(b.isReady(),"native_world");
            double[] field={-2,2,-2,2,.05,1,1,1.1,.8,0,0};
            boolean failed=false;try{b.setFluidSurface(field);}catch(IllegalStateException e){failed=true;}
            BuoyancyDeviceCheck.check(failed,"surface_without_fluid_rejected");
            b.setFluidPlane(new SolumFluidPlane(0,1000,.5f,.05f));b.setFluidSurface(field);
            SolumPhysicsSceneBridge.BodyRef wet=b.createFixture(BuoyancyDeviceCheck.spec("wet",0,oak,0,false,0));
            SolumPhysicsSceneBridge.BodyRef dry=b.createFixture(BuoyancyDeviceCheck.spec("dry",4,oak,0,false,0));
            failed=false;try{b.setFluidSurface(new double[11]);}catch(IllegalStateException e){failed=true;}
            BuoyancyDeviceCheck.check(failed,"invalid_surface_rejected_preserves_prior");
            BuoyancyDeviceCheck.check(b.readFluidState(wet)[2]>.4,"wet_submerged");
            BuoyancyDeviceCheck.check(b.readFluidState(dry)[2]==0,"outside_surface_dry");
            BuoyancyDeviceCheck.ticks(b,120);
            float wy=b.readCommittedSnapshot(wet).transform.matrix[13],dy=b.readCommittedSnapshot(dry).transform.matrix[13];
            BuoyancyDeviceCheck.check(wy>-.7&&wy<.3,"wood_floating_native_waves");
            BuoyancyDeviceCheck.check(dy<-3,"outside_body_free_fall");
            double[] spectrum=java.util.Arrays.copyOf(field,12);spectrum[11]=1;b.setFluidSurface(spectrum);
            failed=false;spectrum[11]=1.5;try{b.setFluidSurface(spectrum);}catch(IllegalStateException e){failed=true;}
            BuoyancyDeviceCheck.check(failed,"invalid_spectrum_preserves_owner");
            BuoyancyDeviceCheck.ticks(b,60);
            wy=b.readCommittedSnapshot(wet).transform.matrix[13];
            BuoyancyDeviceCheck.check(wy>-.7&&wy<.3,"wood_floating_native_spectrum");
            BuoyancyDeviceCheck.check(b.readFluidState(dry)[2]==0,"spectrum_outside_still_dry");
            double[] choppy=java.util.Arrays.copyOf(field,13);choppy[11]=2;choppy[12]=Math.PI;
            b.setFluidSurface(choppy);
            double[] bedBounds={-20,20,-20,20,2};
            b.setFluidBed(2,2,bedBounds,new float[]{-4,-4,-4,-4});
            BuoyancyDeviceCheck.ticks(b,60);
            wy=b.readCommittedSnapshot(wet).transform.matrix[13];
            BuoyancyDeviceCheck.check(wy>-.7&&wy<.3,"choppy_bed_field_actual_jolt_float");
            double before=b.readFluidState(wet)[2];failed=false;
            try{b.setFluidBed(2,2,bedBounds,new float[]{Float.NaN,-4,-4,-4});}catch(IllegalStateException expected){failed=true;}
            BuoyancyDeviceCheck.check(failed&&b.readFluidState(wet)[2]==before,"invalid_bed_retains_native_field");
            failed=false;try{b.setFluidBed(512,513,bedBounds,new float[4]);}catch(IllegalStateException expected){failed=true;}
            BuoyancyDeviceCheck.check(failed,"oversized_bed_rejected_before_copy");
            b.setFluidBed(2,2,bedBounds,new float[]{4,4,4,4});
            BuoyancyDeviceCheck.check(b.readFluidState(wet)[2]==0,"bed_above_surface_is_dry");
            b.setFluidPlane(new SolumFluidPlane(0,1000,.5f,.05f));
            BuoyancyDeviceCheck.check(b.readFluidState(dry)[2]>.9,"legacy_plane_resets_bounds");
        }
        System.out.println("SURFACE_JOLT_PASS checks="+BuoyancyDeviceCheck.checks);
    }
}
