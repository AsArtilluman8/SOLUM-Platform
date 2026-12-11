package com.solum.engine.vfx;

/** Cold benchmark data shared by the device fixture and the host diagnostic.
 * Not an engine wave sampler or another terrain owner. */
final class OceanFixtureData {
    static final float MEAN_WATER_Y=3.25f;
    static final double RUNUP_BLEND_METRES=.55;
    static final double SURF_BLEND_METRES=.95;
    static final int BED_COLUMNS=256,BED_ROWS=256,OCEAN_SEGMENTS=128;

    static void applyLakeWind(double[] profile,float x,float z,float speed){
        if(!Float.isFinite(x)||!Float.isFinite(z)||!Float.isFinite(speed)||speed<=0||Math.hypot(x,z)<.001)
            throw new IllegalArgumentException("LAKE_WIND_STATE_UNAVAILABLE");
        profile[4]=.040+.069*speed;
        profile[12]=Math.atan2(z,x);
    }

    // Common small envelope for the Jolt surface and GPU geometry; the wind
    // direction and dispersion stay fixed so a gust cannot reset wave phase.
    static double lakeGustTarget(double base,float gust){
        if(!Float.isFinite(gust))throw new IllegalArgumentException("LAKE_WIND_GUST_UNAVAILABLE");
        return base*(.96+.10*Math.max(0f,Math.min(1f,gust)));
    }

    static double approachLakeGust(double previous,double target){
        // Approx. 0.9s response at 30Hz: no frame-wise noise or hard jump.
        return previous+.037*(target-previous);
    }

    static double[] surfaceProfile(){
        return new double[]{-1500,1500,-1494,1506,.65,150,180,1,1,0,0,2,Math.PI};
    }

    static double[] bedBounds(){return new double[]{-64,128,-500,400,2};}

    static double[] pondBounds(){return new double[]{-38,38,-42,34,.55};}
    static double[] terraceBounds(){return new double[]{-19,19,-20,20,.48};}
    static double[] mapLakeBounds(){return new double[]{-64,64,-85,48,.62};}

    static double[] mapLakeProfile(){
        return new double[]{-33,21,-28,15,.036,7,9,.79,.61,0,0,2,1.09};
    }

    static float[] authorMapLake(float waterY,double[] bounds){
        // P0 lake centre (-6,-7) and north forest / eastern river entry
        // preserved. Replace the placeholder flat lake meshes with one bed.
        float[] heights=new float[BED_COLUMNS*BED_ROWS];
        for(int z=0;z<BED_ROWS;z++)for(int x=0;x<BED_COLUMNS;x++){
            double px=bounds[0]+(bounds[1]-bounds[0])*x/(BED_COLUMNS-1);
            double pz=bounds[2]+(bounds[3]-bounds[2])*z/(BED_ROWS-1);
            double angle=Math.atan2(pz+7,px+6);
            double radius=Math.hypot((px+6)/25.1,(pz+7)/18.6);
            double rim=1+.047*Math.sin(4*angle-.6)+.032*Math.cos(7*angle+1.1);
            double q=radius/rim;
            double bowl=-3.36+2.05*smooth01(q)+1.67*smooth01((q-.75)/.29);
            double upland=smooth01((q-1.015)/.40);
            double north=smooth01((-pz-23)/25);
            double shaped=.57+.28*Math.sin(.135*px+.086*pz)+.24*Math.cos(.078*pz-.19*px);
            shaped+=north*(9*Math.exp(-Math.pow((px+17)/40,2)-Math.pow((pz+54)/33,2))
                +5*Math.exp(-Math.pow((px-42)/27,2)-Math.pow((pz+38)/34,2)));
            heights[z*BED_COLUMNS+x]=waterY+(float)(bowl+upland*shaped);
        }
        return heights;
    }

    static float[] authorPool(float waterY,double[] bounds){
        float[] heights=new float[BED_COLUMNS*BED_ROWS];
        for(int z=0;z<BED_ROWS;z++)for(int x=0;x<BED_COLUMNS;x++){
            double px=bounds[0]+(bounds[1]-bounds[0])*x/(BED_COLUMNS-1);
            double pz=bounds[2]+(bounds[3]-bounds[2])*z/(BED_ROWS-1);
            double edge=Math.max(Math.abs(px)/5.25,Math.abs(pz-.86)/6.25);
            double stair=smooth01((pz+5.25)/1.45);
            double recess=-1.38+.72*(1-stair)*(1-smooth01((px+2.3)/1.2));
            heights[z*BED_COLUMNS+x]=waterY+(float)(recess+(.27-recess)*smooth01((edge-.963)/.056));
        }
        return heights;
    }

    static double[] pondProfile(){
        return new double[]{-14,14,-12,15,.035,6,8,1,.82,0,0,2,.76};
    }

    static double[] terraceProfile(){
        // A sheltered rooftop pool, not the former open-pond slope and drag
        // input. The same profile drives the shader and the tangent-plane query.
        return new double[]{-14,14,-12,15,.014,6,8,.81,.71,0,0,2,.76};
    }

    static float[] authorPond(float waterY,double[] bounds){
        float[] height=new float[BED_COLUMNS*BED_ROWS];
        for(int z=0;z<BED_ROWS;z++)for(int x=0;x<BED_COLUMNS;x++){
            double px=bounds[0]+(bounds[1]-bounds[0])*x/(BED_COLUMNS-1);
            double pz=bounds[2]+(bounds[3]-bounds[2])*z/(BED_ROWS-1);
            double shell=Math.hypot((px+.8*Math.sin(.18*pz))/9.8,(pz-2.5)/10);
            double bed=-1.12+.84*smooth01(shell)+.65*smooth01((shell-.88)/.23);
            bed+=.045*Math.sin(.45*px+.16*pz)*Math.cos(.46*pz)*smooth01((1.12-shell)*2);
            height[z*BED_COLUMNS+x]=waterY+(float)bed;
        }
        return height;
    }

    private static double smooth01(double t){
        t=Math.max(0,Math.min(1,t));return t*t*(3-2*t);
    }

    static float[] authorBed(float waterY,boolean openShelf,double[] bounds){
        float[] samples=new float[BED_COLUMNS*BED_ROWS];
        for(int z=0;z<BED_ROWS;z++)for(int x=0;x<BED_COLUMNS;x++){
            double pz=bounds[2]+(bounds[3]-bounds[2])*z/(BED_ROWS-1);
            double px=bounds[0]+(bounds[1]-bounds[0])*x/(BED_COLUMNS-1);
            double shore=-16+3*Math.sin(pz*.025)+1.8*Math.sin(pz*.053),d=px-shore;
            // The offshore edges of this headland terminate below the optical range.
            double offshore=smooth01((px-28)/100);
            double alongshore=smooth01((-pz-110)/390);
            double shelf=openShelf?64*(1-(1-offshore)*(1-alongshore)):0;
            samples[z*BED_COLUMNS+x]=(float)(waterY-(d>0?.09*d:.06*d)-shelf);
        }
        return samples;
    }

    static void fillWaterGrid(float[] x,float[] z,boolean ocean){
        int segments=x.length-1;
        for(int i=0;i<=segments;i++){
            double q=2.0*i/segments-1;
            x[i]=ocean?-12+(float)(Math.copySign(Math.expm1(7*Math.abs(q))/Math.expm1(7),q)*(q<0?1488:1512)):-5+10f*i/segments;
            z[i]=ocean?20+(float)(Math.copySign(Math.expm1(7*Math.abs(q))/Math.expm1(7),q)*(q<0?1514:1486)):1+10f*i/segments;
        }
    }
}
