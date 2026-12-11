package com.solum.engine.vfx;

import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import java.util.ArrayList;

/** Cold input lowering only. The resulting existing curve is the sole runtime truth. */
public final class SolumVfxGestureCurve {
    public static final int MAX_POINTS = 256;
    private SolumVfxGestureCurve() {}

    public static final class Mapping {
        private final double x0, x1, y0, y1, minimum, maximum;
        private final boolean actualValues;
        private Mapping(double x0, double x1, double y0, double y1,
                double minimum, double maximum, boolean actualValues) {
            if (!finite(x0,x1,y0,y1,minimum,maximum) || x1<=x0 || y0==y1
                    || maximum<=minimum || !Double.isFinite(x1-x0)
                    || !Double.isFinite(y1-y0) || !Double.isFinite(maximum-minimum)
                    || !Float.isFinite((float)minimum) || !Float.isFinite((float)maximum))
                throw new IllegalArgumentException("GESTURE_MAPPING_INVALID");
            this.x0=x0; this.x1=x1; this.y0=y0; this.y1=y1;
            this.minimum=minimum; this.maximum=maximum; this.actualValues=actualValues;
        }
        /** X/Y in0..1. Y increases upward; output values use explicit target units. */
        public static Mapping normalized(double minimum, double maximum) {
            return new Mapping(0,1,0,1,minimum,maximum,false);
        }
        /** X is actual seconds/distance, Y is already in target units. */
        public static Mapping time(double start, double end, double minimum, double maximum) {
            return new Mapping(start,end,minimum,maximum,minimum,maximum,true);
        }
        /** Android top-left pixels. X is time/distance and upward Y increases value. */
        public static Mapping screen(double left,double top,double width,double height,
                double minimum,double maximum) {
            if (!finite(left,top,width,height) || width<=0 || height<=0)
                throw new IllegalArgumentException("GESTURE_SCREEN_RECT_INVALID");
            return new Mapping(left,left+width,top+height,top,minimum,maximum,false);
        }
    }

    /** No sorting, endpoint stretching, decimation or hidden coordinate inference. */
    public static SolumCurveAssetV1 prepare(String id,long revision,
            double[] horizontal,double[] vertical,Mapping mapping,
            double smoothing,double maximumValueDeviation) {
        if (mapping==null || horizontal==null || vertical==null
                || horizontal.length!=vertical.length || horizontal.length<2
                || horizontal.length>MAX_POINTS || !finite(smoothing,maximumValueDeviation)
                || smoothing<0 || smoothing>1 || maximumValueDeviation<0)
            throw new IllegalArgumentException("GESTURE_INPUT_OR_BUDGET_INVALID");
        int count=horizontal.length;
        double[] times=new double[count], values=new double[count];
        for(int i=0;i<count;i++) {
            if(!finite(horizontal[i],vertical[i]))
                throw new IllegalArgumentException("GESTURE_POINT_NONFINITE");
            double t=(horizontal[i]-mapping.x0)/(mapping.x1-mapping.x0);
            double y=(vertical[i]-mapping.y0)/(mapping.y1-mapping.y0);
            if(!finite(t,y) || t<0 || t>1 || y<0 || y>1 || i>0&&t<=times[i-1])
                throw new IllegalArgumentException("GESTURE_POINT_DOMAIN_OR_ORDER_INVALID");
            times[i]=t;
            values[i]=mapping.actualValues?vertical[i]:mapping.minimum+y*(mapping.maximum-mapping.minimum);
            if(!Float.isFinite((float)values[i]))
                throw new IllegalArgumentException("GESTURE_VALUE_OVERFLOW");
        }
        ArrayList<SolumCurveAssetV1.Key> keys=new ArrayList<>(count);
        for(int i=0;i<count;i++) {
            double value=values[i];
            if(i>0 && i<count-1 && smoothing>0) {
                double alpha=(times[i]-times[i-1])/(times[i+1]-times[i-1]);
                double line=values[i-1]+(values[i+1]-values[i-1])*alpha;
                double delta=(line-value)*smoothing;
                value+=Math.max(-maximumValueDeviation,Math.min(maximumValueDeviation,delta));
            }
            keys.add(new SolumCurveAssetV1.Key(times[i],value,0,0,SolumCurveAssetV1.Interpolation.LINEAR));
        }
        return new SolumCurveAssetV1(id,revision,keys);
    }

    private static boolean finite(double... values) {
        for(double value:values)if(!Double.isFinite(value))return false;
        return true;
    }

    /** Cold admission: include cubic interior extrema, not just four preview samples. */
    static boolean finiteNormalized(SolumCurveAssetV1 curve) {
        for(int i=0;i<curve.keys.size();i++) {
            SolumCurveAssetV1.Key key=curve.keys.get(i);
            if(key.time<0 || key.time>1 || !Float.isFinite((float)key.value))return false;
            if(i+1==curve.keys.size() || key.interpolation!=SolumCurveAssetV1.Interpolation.CUBIC)continue;
            SolumCurveAssetV1.Key next=curve.keys.get(i+1);
            double dt=next.time-key.time,m0=key.leaveTangent*dt,m1=next.arriveTangent*dt;
            double a=3*(2*key.value-2*next.value+m0+m1);
            double b=2*(-3*key.value+3*next.value-2*m0-m1),c=m0;
            if(!finite(a,b,c))return false;
            if(a==0) {
                if(b!=0 && !finiteAt(curve,key.time,dt,-c/b))return false;
                continue;
            }
            double discriminant=b*b-4*a*c;
            if(!Double.isFinite(discriminant))return false;
            if(discriminant<0)continue;
            double q=-.5*(b+Math.copySign(Math.sqrt(discriminant),b));
            if(!finiteAt(curve,key.time,dt,q/a))return false;
            if(q!=0 && !finiteAt(curve,key.time,dt,c/q))return false;
        }
        return true;
    }
    private static boolean finiteAt(SolumCurveAssetV1 curve,double start,double dt,double root) {
        return !(root>0 && root<1) || Float.isFinite(curve.sample(start+root*dt));
    }
}
