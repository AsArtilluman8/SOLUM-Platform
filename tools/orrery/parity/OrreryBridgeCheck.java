package com.solum.engine.environment.p63;
import java.nio.file.*;
import java.util.*;
/** End-to-end check of the Orrery JNI bridge on the host: the real Java controller (same sweep as
 *  tools/orrery/study_orrery.cpp) -> SolumOrreryNative -> C++ light layer. Prints the same JSON lines as the
 *  C++ study so the two can be compared. args: <solum_environment_runtime.json> */
public final class OrreryBridgeCheck {
    static SolumEnvironmentController make(SolumEnvironmentPackage pkg) {
        SolumEnvironmentController c = new SolumEnvironmentController(pkg);
        c.getCelestialControls().weatherDrivesSky = true; c.setCelestialOnlyMode(true); return c;
    }
    static final float[] IN = new float[SolumOrreryNative.INPUT_COUNT], OUT = new float[SolumOrreryNative.OUTPUT_COUNT];
    static String f3(float a, float b, float c) { return "[" + a + "," + b + "," + c + "]"; }
    static void frame(SolumEnvironmentController c, String scenario, double x) {
        SolumOrreryNative.packInputs(c.getState(), c.getCelestialControls(), c.getCameraY(), true, IN);
        if (!SolumOrreryNative.evaluate(IN, OUT)) throw new IllegalStateException("bridge: " + SolumOrreryNative.loadReason());
        SolumEnvironmentLightingState l = c.getState().lighting;
        System.out.println("{\"scenario\":\"" + scenario + "\",\"x\":" + x
            + ",\"p63Sun\":" + f3(l.sunLux * l.sunColor[0], l.sunLux * l.sunColor[1], l.sunLux * l.sunColor[2])
            + ",\"orrSun\":" + f3(OUT[0] * OUT[1], OUT[0] * OUT[2], OUT[0] * OUT[3])
            + ",\"orrMoon\":" + f3(OUT[4] * OUT[5], OUT[4] * OUT[6], OUT[4] * OUT[7])
            + ",\"orrShaft\":" + f3(OUT[11] * OUT[8], OUT[11] * OUT[9], OUT[11] * OUT[10]) + "}");
    }
    public static void main(String[] a) throws Exception {
        System.err.println("native: " + SolumOrreryNative.loadReason());
        SolumEnvironmentPackage pkg = SolumEnvironmentPackageLoader.parse(new String(Files.readAllBytes(Paths.get(a[0])), "UTF-8"));
        List<String> ids = new ArrayList<>(); for (SolumWeatherState w : pkg.getPresets()) ids.add(w.id);
        SolumEnvironmentController c = make(pkg);
        c.setTimePaused(true); c.selectWeather(ids.get(0), 0.0f);
        for (int i = 0; i < 4; i++) c.update(1.0f / 30);
        for (int t = 0; t <= 2400; t += 10) { c.setTime(t); c.update(1.0f / 30); frame(c, "day", t); }
        for (double t = 500; t <= 640; t += 100.0 / 60) { c.setTime((float) t); c.update(1.0f / 30); frame(c, "twilight_dawn", t); }
        for (double t = 1720; t <= 1900; t += 100.0 / 60) { c.setTime((float) t); c.update(1.0f / 30); frame(c, "twilight_dusk", t); }
    }
}
