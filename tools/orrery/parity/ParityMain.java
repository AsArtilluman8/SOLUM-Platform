package com.solum.engine.environment.p63;
public final class ParityMain {
    public static void main(String[] a) {
        double[] pitches = {0, 30, 55, -20}; double[] yaws = {0, 45, -130}; double[] ext = {0, 1.5, 5};
        for (double tod = 0; tod <= 2400; tod += 13.7)
          for (double p : pitches) for (double y : yaws) for (double e : ext) for (int dst = 0; dst < 2; dst++) {
            SolumUdsSunTrajectory.Inputs in = new SolumUdsSunTrajectory.Inputs();
            in.timeOfDay = tod; in.sunPitchDegrees = p; in.sunYawDegrees = y; in.extendDawnAndDusk = e;
            in.daylightSavingsTime = dst == 1; in.sunVerticalOffset = 0.1 * dst; in.actorYawDegrees = 7 * dst;
            SolumUdsSunTrajectory.Output o = new SolumUdsSunTrajectory.Output();
            SolumUdsSunTrajectory.evaluate(in, o);
            System.out.println(tod + " " + p + " " + y + " " + e + " " + dst + " " + o.filamentLightDirection[0] + " " + o.filamentLightDirection[1] + " " + o.filamentLightDirection[2] + " " + o.timeCycleDegrees + " " + (o.daytime ? 1 : 0) + " " + o.extendDawnDuskZ);
          }
        for (double cyc = 0; cyc < 360; cyc += 7.3)
          for (double p : new double[]{35, 10, -40}) for (double y : new double[]{15, -70}) for (double vo : new double[]{0.04, 0.3})
            for (double oo : new double[]{0, 0.37}) for (double tr : new double[]{0, 33}) for (double ez : new double[]{1, 0.4}) {
              SolumUdsMoonTrajectory.Inputs in = new SolumUdsMoonTrajectory.Inputs();
              in.timeCycleDegrees = cyc; in.moonPitchDegrees = p; in.moonYawDegrees = y; in.moonVerticalOffset = vo;
              in.moonOrbitOffset = oo; in.moonTextureRotationDegrees = tr; in.extendDawnDuskZ = ez; in.actorYawDegrees = 3;
              SolumUdsMoonTrajectory.Output o = new SolumUdsMoonTrajectory.Output();
              SolumUdsMoonTrajectory.evaluate(in, o);
              System.out.println("M " + cyc + " " + p + " " + y + " " + vo + " " + oo + " " + tr + " " + ez + " " + o.filamentLightDirection[0] + " " + o.filamentLightDirection[1] + " " + o.filamentLightDirection[2] + " " + o.ueMoonAlignment[0] + " " + o.ueMoonAlignment[1] + " " + o.ueMoonAlignment[2] + " " + o.cycleDegrees);
            }
    }
}
