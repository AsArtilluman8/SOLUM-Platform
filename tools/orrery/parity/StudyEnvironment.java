package com.solum.engine.environment.p63;
import java.lang.reflect.*;
import java.nio.file.*;
import java.util.*;
/** Behaviour study of SOLUM's verified UDS port through the real SolumEnvironmentController (JVM, no Android):
 *  every UDS module output + environment state per frame, as JSON lines.
 *  args: <solum_environment_runtime.json> */
public final class StudyEnvironment {
    static void put(StringBuilder s, String k, Object v) throws Exception {
        if (v == null) return;
        if (v instanceof Float || v instanceof Double) { double d = ((Number) v).doubleValue(); s.append(",\"").append(k).append("\":").append(Double.isFinite(d) ? Double.toString(d) : "null"); }
        else if (v instanceof Integer || v instanceof Long) s.append(",\"").append(k).append("\":").append(v);
        else if (v instanceof Boolean) s.append(",\"").append(k).append("\":").append(v);
        else if (v instanceof String) s.append(",\"").append(k).append("\":\"").append(((String) v).replace("\"", "'")).append('"');
        else if (v instanceof float[]) { float[] a = (float[]) v; s.append(",\"").append(k).append("\":["); for (int i = 0; i < a.length; i++) s.append(i > 0 ? "," : "").append(Float.isFinite(a[i]) ? Float.toString(a[i]) : "null"); s.append(']'); }
    }
    static void dumpObject(StringBuilder s, String prefix, Object o, int depth) throws Exception {
        if (o == null || depth > 2) return;
        for (Field f : o.getClass().getDeclaredFields()) {
            if (Modifier.isStatic(f.getModifiers())) continue;
            f.setAccessible(true);
            Object v = f.get(o);
            if (v != null && v.getClass().getName().startsWith("com.solum") && !(v instanceof Enum)) dumpObject(s, prefix + f.getName() + ".", v, depth + 1);
            else put(s, prefix + f.getName(), v);
        }
    }
    static String frame(SolumEnvironmentController c, String scenario, double x) throws Exception {
        StringBuilder s = new StringBuilder("{\"scenario\":\"" + scenario + "\",\"x\":" + x);
        for (Field f : SolumEnvironmentController.class.getDeclaredFields()) {
            if (!f.getType().getName().contains("SolumUds") || !f.getType().getSimpleName().equals("Output")) continue;
            f.setAccessible(true);
            dumpObject(s, f.getName() + ".", f.get(c), 0);
        }
        dumpObject(s, "state.", c.getState(), 0);
        return s.append('}').toString();
    }
    static SolumEnvironmentController make(SolumEnvironmentPackage pkg) {
        SolumEnvironmentController c = new SolumEnvironmentController(pkg);
        c.getCelestialControls().weatherDrivesSky = true;   // integrated P63 path: weather drives the UDS sky chain
        c.setCelestialOnlyMode(true);
        return c;
    }
    public static void main(String[] a) throws Exception {
        SolumEnvironmentPackage pkg = SolumEnvironmentPackageLoader.parse(new String(Files.readAllBytes(Paths.get(a[0])), "UTF-8"));
        List<String> ids = new ArrayList<>();
        for (SolumWeatherState w : pkg.getPresets()) ids.add(w.id);
        System.err.println("weather presets: " + ids);
        // A: day cycle, clear weather
        SolumEnvironmentController c = make(pkg);
        c.setTimePaused(true);
        c.selectWeather(ids.get(0), 0.0f);
        for (int k = 0; k < 4; k++) c.update(1.0f / 30);
        for (int t = 0; t <= 2400; t += 10) { c.setTime(t); c.update(1.0f / 30); System.out.println(frame(c, "day_" + ids.get(0), t)); }
        // A2: twilight at 1 game-minute resolution (UDS time units: 100 = 1 hour)
        for (double t = 500; t <= 640; t += 100.0 / 60) { c.setTime((float) t); c.update(1.0f / 30); System.out.println(frame(c, "twilight_dawn", t)); }
        for (double t = 1720; t <= 1900; t += 100.0 / 60) { c.setTime((float) t); c.update(1.0f / 30); System.out.println(frame(c, "twilight_dusk", t)); }
        // B: every weather at 4 times of day, settled
        for (String id : ids) for (int t : new int[]{700, 1200, 1830, 2300}) {
            SolumEnvironmentController w = make(pkg);
            w.setTimePaused(true); w.setTime(t); w.selectWeather(id, 0.0f);
            for (int k = 0; k < 90; k++) w.update(1.0f / 30);
            System.out.println(frame(w, "weather_" + id, t));
        }
        // C: transition clear -> last preset over 20 s at 15:00
        SolumEnvironmentController tr = make(pkg);
        tr.setTimePaused(true); tr.setTime(1500); tr.selectWeather(ids.get(0), 0.0f);
        for (int k = 0; k < 10; k++) tr.update(1.0f / 30);
        tr.selectWeather(ids.get(ids.size() - 1), 20.0f);
        for (int k = 0; k <= 30 * 24; k++) { tr.update(1.0f / 30); if (k % 6 == 0) System.out.println(frame(tr, "transition_" + ids.get(0) + "_to_" + ids.get(ids.size() - 1), k / 30.0)); }
    }
}
