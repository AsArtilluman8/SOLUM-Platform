package com.solum.engine.vfx;

import java.io.BufferedWriter;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;

/** Writes the exact float height grid and wave parameters used by the capture.
 * Host-test input only; no alternate authoring logic. */
final class ShoreFixtureDump {
    public static void main(String[] args) {
        try(PrintWriter out=new PrintWriter(new BufferedWriter(new OutputStreamWriter(System.out)))){
            double[] bounds=OceanFixtureData.bedBounds();
            out.println(OceanFixtureData.BED_COLUMNS+" "+OceanFixtureData.BED_ROWS+" "+
                OceanFixtureData.MEAN_WATER_Y+" "+OceanFixtureData.SURF_BLEND_METRES);
            for(double p:bounds)out.println(p);
            for(double p:OceanFixtureData.surfaceProfile())out.println(p);
            for(float height:OceanFixtureData.authorBed(OceanFixtureData.MEAN_WATER_Y,true,bounds))out.println(height);
            if(out.checkError())throw new IllegalStateException("SHORE_FIXTURE_OUTPUT_FAILED");
        }
    }
}
