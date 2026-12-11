package com.solum.engine.environment.p63;
import java.io.*;
import java.lang.reflect.*;
import java.nio.file.*;
import java.util.*;
/** Oracle for the C++ environment port: drives the real SolumEnvironmentController with a random but seeded
 *  script of public calls and control-field writes, and dumps the COMPLETE controller state (every instance
 *  field, private included, recursively) after every step, floats as raw bits.
 *  args: <solum_environment_runtime.json> <seed> <steps> <out_dir>  -> pkg.txt script.txt java_dump.txt */
public final class ParityEnv {
    static final Set<String> SKIP = new HashSet<>(Arrays.asList("envPackage"));
    static void dump(PrintWriter w, String path, Object v) throws Exception {
        if (v == null) { w.println(path + "\tnull"); return; }
        Class<?> c = v.getClass();
        if (v instanceof Float) w.println(path + "\tf" + Integer.toHexString(Float.floatToIntBits((Float) v)));
        else if (v instanceof Double) w.println(path + "\td" + Long.toHexString(Double.doubleToLongBits((Double) v)));
        else if (v instanceof Integer || v instanceof Long) w.println(path + "\ti" + v);
        else if (v instanceof Boolean) w.println(path + "\tb" + ((Boolean) v ? 1 : 0));
        else if (v instanceof String) w.println(path + "\ts" + ((String) v).replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t"));
        else if (v instanceof Enum) w.println(path + "\te" + ((Enum<?>) v).ordinal());
        else if (v instanceof float[]) { float[] a = (float[]) v; for (int i = 0; i < a.length; i++) dump(w, path + "[" + i + "]", a[i]); w.println(path + "\tn" + a.length); }
        else if (v instanceof int[]) { int[] a = (int[]) v; for (int i = 0; i < a.length; i++) dump(w, path + "[" + i + "]", a[i]); w.println(path + "\tn" + a.length); }
        else if (v instanceof List) { List<?> l = (List<?>) v; for (int i = 0; i < l.size(); i++) dump(w, path + "[" + i + "]", l.get(i)); w.println(path + "\tn" + l.size()); }
        else if (v instanceof Map) { for (Map.Entry<?, ?> e : ((Map<?, ?>) v).entrySet()) dump(w, path + "{" + e.getKey() + "}", e.getValue()); w.println(path + "\tn" + ((Map<?, ?>) v).size()); }
        else if (c.getName().startsWith("com.solum")) {
            for (Class<?> k = c; k != null && k != Object.class; k = k.getSuperclass())
                for (Field f : k.getDeclaredFields()) {
                    if (Modifier.isStatic(f.getModifiers()) || f.isSynthetic() || SKIP.contains(f.getName())) continue;
                    f.setAccessible(true);
                    dump(w, path.isEmpty() ? f.getName() : path + "." + f.getName(), f.get(v));
                }
        } else throw new IllegalStateException("unhandled type " + c + " at " + path);
    }
    static String fmt(float f) { return "f" + Integer.toHexString(Float.floatToRawIntBits(f)); }
    static final String[] SUN_PRESETS = {"Custom", "Physical Noon", "UDS Dawn", "UDS Dusk", "UDS Noon"};
    static final String[] CLOUD_PRESETS = {"Clear", "Cloudy", "Light Clouds", "Night Clouds", "Partly Cloudy", "Sunset Clouds", "UDS Source Default"};
    static final String[] SCENARIO_PRESETS = {"Aurora Night", "Civil Twilight", "Clear Midnight", "Clear Noon", "Crescent Moon", "Full Moon", "Golden Hour", "Light Clouds", "Milky Way Night", "Night Clouds", "Overcast", "Partly Cloudy", "Quarter Moon", "Sunset Clouds", "Sunset"};
    static final String[] FLARE_PRESETS = {"Off", "Zoom Chromatic", "Anamorphic", "35mm Prime"};
    static final String[] TIMES = {"0", "450", "560", "600", "610", "960", "1200", "1750", "1800", "1830", "2300", "2400"};
    public static void main(String[] a) throws Exception {
        SolumEnvironmentPackage pkg = SolumEnvironmentPackageLoader.parse(new String(Files.readAllBytes(Paths.get(a[0])), "UTF-8"));
        long seed = Long.parseLong(a[1]); int steps = Integer.parseInt(a[2]); File dir = new File(a[3]);
        try (PrintWriter p = new PrintWriter(new File(dir, "pkg.txt"), "UTF-8")) {
            for (Field f : SolumEnvironmentPackage.class.getDeclaredFields()) {
                if (Modifier.isStatic(f.getModifiers()) || !Modifier.isPublic(f.getModifiers())) continue;
                dump(p, "pkg." + f.getName(), f.get(pkg));
            }
            for (SolumWeatherState w : pkg.getPresets()) { p.println("PRESET"); dump(p, "preset", w); }
            for (SolumEnvironmentQuality q : pkg.getQualities().values()) { p.println("QUALITY"); dump(p, "quality", q); }
            for (String id : new String[]{"Rain", "Snow", "Dust"}) {
                com.solum.engine.vfx.SolumVfxContract.SystemDefinition d = pkg.getVfxContract().findParticleSystem(id);
                p.println("VFX\t" + id + "\t" + (d != null && d.isDispatchable() ? 1 : 0));
            }
        }
        List<String> ids = new ArrayList<>(); for (SolumWeatherState w : pkg.getPresets()) ids.add(w.id);
        // writable public instance fields of the control state (fuzz targets)
        List<Field> ctl = new ArrayList<>();
        for (Field f : SolumCelestialControlState.class.getDeclaredFields()) {
            int m = f.getModifiers();
            if (Modifier.isStatic(m) || Modifier.isFinal(m) || !Modifier.isPublic(m)) continue;
            Class<?> t = f.getType();
            if (t == float.class || t == int.class || t == boolean.class || t == String.class) ctl.add(f);
        }
        String[] weatherFields = {"cloudCoverage", "cloudDensity", "fogDensity", "rain", "snow", "dust", "windSpeed", "windDirectionDeg", "lightningPotential", "wetnessTarget", "snowTarget", "humidity", "bogusField"};
        String[] qualities = {"Low", "Medium", "High", "High Experimental", "Epic", "nonsense"};
        String[] profiles = {"Temperate North", "Temperate South", "Arid", "Cold", "Tropical", "Mars"};
        Random r = new Random(seed);
        SolumEnvironmentController c = new SolumEnvironmentController(pkg);
        try (PrintWriter s = new PrintWriter(new File(dir, "script.txt"), "UTF-8");
             PrintWriter d = new PrintWriter(new BufferedWriter(new OutputStreamWriter(new FileOutputStream(new File(dir, "java_dump.txt")), "UTF-8"), 1 << 20))) {
            d.println("STEP -1 init"); dump(d, "", c);
            for (int step = 0; step < steps; step++) {
                String cmd; int k = r.nextInt(100);
                if (k < 40) { float[] dts = {1f / 30, 1f / 60, 0.25f, 0f, 1.0f, 0.004f}; cmd = "update\t" + fmt(dts[r.nextInt(dts.length)]); }
                else if (k < 50) cmd = "setTime\t" + fmt(r.nextInt(4) == 0 ? Float.parseFloat(TIMES[r.nextInt(TIMES.length)]) : r.nextFloat() * 2600f - 100f);
                else if (k < 55) cmd = "selectWeather\ts" + ids.get(r.nextInt(ids.size())) + "\t" + fmt(r.nextInt(3) == 0 ? 0f : r.nextFloat() * 20f);
                else if (k < 57) cmd = "nextWeather\t" + fmt(r.nextFloat() * 5f);
                else if (k < 58) cmd = "setQuality\ts" + qualities[r.nextInt(qualities.length)];
                else if (k < 60) cmd = "setCelestialOnlyMode\tb" + (r.nextInt(3) != 0 ? 1 : 0);
                else if (k < 62) cmd = "setTimePaused\tb" + r.nextInt(2);
                else if (k < 63) cmd = "setTimeSpeed\t" + fmt(r.nextFloat() * 200f - 20f);
                else if (k < 64) cmd = "transitionTime\t" + fmt(r.nextFloat() * 2400f) + "\t" + fmt(r.nextFloat() * 10f);
                else if (k < 65) cmd = "setWeatherValue\ts" + weatherFields[r.nextInt(weatherFields.length)] + "\t" + fmt(r.nextFloat() * 1.4f - 0.2f);
                else if (k < 66) cmd = "setClimateProfile\ts" + profiles[r.nextInt(profiles.length)];
                else if (k < 67) cmd = "setCameraPosition\t" + fmt(r.nextFloat() * 20f - 10f) + "\t" + fmt(r.nextFloat() * 6f) + "\t" + fmt(r.nextFloat() * 20f - 10f);
                else if (k < 68) cmd = "triggerLightning";
                else if (k < 69) cmd = "resetManualOverrides";
                else if (k < 70) cmd = "takeManualCloudControl";
                else if (k < 72) {
                    String[] fs = {"setSunScale", "setSunDiskScale", "setMoonScale", "setMoonDiskScale", "setStarBrightness", "setStarDensity", "setCloudSpeedScale", "setIblIntensityScale", "setManualPuddle", "setManualSnowCover", "setManualIce", "setMoonPhase", "setAudioVolume", "setDayLengthMinutes"};
                    cmd = fs[r.nextInt(fs.length)] + "\t" + fmt(r.nextInt(8) == 0 ? Float.NaN : r.nextFloat() * 3f - 0.5f);
                }
                else if (k < 73) { String[] fs = {"setSunTintMode", "setMoonTintMode", "setCloudTintMode"}; cmd = fs[r.nextInt(3)] + "\ti" + (r.nextInt(6) - 1); }
                else if (k < 74) cmd = (r.nextBoolean() ? "setAudioMuted" : "setSmartWeatherEnabled") + "\tb" + r.nextInt(2);
                else if (k < 80) {
                    int q = r.nextInt(10);
                    if (q < 4) { String[][] ps = {SUN_PRESETS, CLOUD_PRESETS, SCENARIO_PRESETS, FLARE_PRESETS}; String[] ms = {"applySunPreset", "applyCloudPreset", "applyScenarioPreset", "applyLensFlarePreset"};
                        int w = r.nextInt(4); cmd = "ctlS\t" + ms[w] + "\ts" + (r.nextInt(8) == 0 ? "Not A Preset" : ps[w][r.nextInt(ps[w].length)]); }
                    else if (q < 6) { String[] ms = {"setLensFlareTint", "setLightShaftTint", "setSunTint", "setSunLightTint", "setMoonTint", "setMoonLightTint", "setStarTint", "setUdsStarColor", "setCloudTint", "setSkyArtTint", "setUdsAuroraColor1", "setUdsAuroraColor2", "setUdsAuroraColor3"};
                        cmd = "ctl3\t" + ms[r.nextInt(ms.length)] + "\t" + fmt(r.nextFloat() * 1.4f - 0.2f) + "\t" + fmt(r.nextInt(10) == 0 ? Float.NaN : r.nextFloat()) + "\t" + fmt(r.nextFloat() * 3f); }
                    else if (q < 8) { String[] ms = {"applyExactQaStageDefaults", "applyPremiumProjectFirstRunDefaults", "reset", "resetSun", "resetMoon", "resetStars", "resetClouds", "resetPostProcess", "sanitize"}; cmd = "ctl0\t" + ms[r.nextInt(ms.length)]; }
                    else if (q < 9) cmd = "ctlL\tapplyDeterministicQaCloudFormation\ti" + (r.nextInt(2000) - 1000);
                    else cmd = "applyCanonicalComparisonFixtureV1";
                }
                else {
                    Field f = ctl.get(r.nextInt(ctl.size())); Class<?> t = f.getType(); String v;
                    if (t == float.class) { float cur = f.getFloat(c.getCelestialControls()); int m = r.nextInt(10);
                        v = fmt(m == 0 ? Float.NaN : m == 1 ? Float.POSITIVE_INFINITY : m < 5 ? cur * (0.5f + r.nextFloat()) : m < 7 ? r.nextFloat() : (r.nextFloat() * 2f - 1f) * Math.max(1f, Math.abs(cur) * 3f)); }
                    else if (t == int.class) v = "i" + (r.nextInt(8) - 2);
                    else if (t == boolean.class) v = "b" + r.nextInt(2);
                    else { String cur = (String) f.get(c.getCelestialControls()); v = "s" + (r.nextInt(4) == 0 ? "not-a-valid-option" : cur); }
                    cmd = "control\t" + f.getName() + "\t" + v;
                }
                String res = "ok";
                try { apply(c, cmd); } catch (RuntimeException e) { res = "EXC " + e.getClass().getSimpleName(); }
                if (cmd.startsWith("ctl0\tapply")) {
                    // these call reset(), which re-enables udsRandomizeCloudFormationOnRun, and then draw the cloud
                    // formation from ThreadLocalRandom (non-deterministic by design): record what Java drew, C++ replays it
                    SolumCelestialControlState cs = c.getCelestialControls();
                    cmd += "\t" + fmt(cs.udsCloudPositionXCm) + "\t" + fmt(cs.udsCloudPositionYCm) + "\t" + fmt(cs.udsCloudPositionZCm);
                }
                s.println(cmd);
                d.println("STEP " + step + " " + res);
                dump(d, "", c);
                aux(d, c.getState());
            }
        }
    }
    /** Renderer/adapter-side pure functions over the frame state (not called by the controller itself). */
    static void aux(PrintWriter d, SolumEnvironmentState st) throws Exception {
        float[] from = SolumDynamicDiffuseIrradiance.from(st);
        dump(d, "aux.from", from);
        dump(d, "aux.bands", SolumDynamicDiffuseIrradiance.bandsFor(from));
        dump(d, "aux.quantizedFingerprint", SolumDynamicDiffuseIrradiance.quantizedFingerprint(from));
        SolumDynamicDiffuseIrradiance.DreamProfile prof = SolumDynamicDiffuseIrradiance.selectDreamProfile(st);
        dump(d, "aux.profile", prof.ordinal());
        float[] dream = new float[SolumDynamicDiffuseIrradiance.DREAM_BANDS * SolumDynamicDiffuseIrradiance.DREAM_BANDS * 3];
        SolumDynamicDiffuseIrradiance.writeDreamRealityFrom(st, dream);
        dump(d, "aux.dream", dream);
        float[] par = new float[SolumDynamicDiffuseIrradiance.DREAM_PARAMETER_COUNT];
        SolumDynamicDiffuseIrradiance.writeAppliedParameterVector(st, (st.frameRevision & 1) == 0, prof, par);
        dump(d, "aux.param", par);
        dump(d, "aux.paramFingerprint", SolumDynamicDiffuseIrradiance.parameterFingerprint(par));
        float[] sun = new float[3];
        SolumDynamicDiffuseIrradiance.writeDreamSunColor(st.lighting.sunColor, prof, sun);
        dump(d, "aux.sun", sun);
        int h = SolumTimeSystem.clockHour(st.timeOfDay), m = SolumTimeSystem.clockMinute(st.timeOfDay);
        dump(d, "aux.clock", h * 100 + m);
        dump(d, "aux.fromClock", SolumTimeSystem.fromClock(h + (int) (st.frameRevision % 7) - 3, m + (int) (st.frameRevision % 90) - 15));
        dump(d, "aux.qualityIndex", SolumAnalyticSkyMaterial.qualityIndex(st.quality));
    }
    static float pf(String s) { return Float.intBitsToFloat((int) Long.parseLong(s.substring(1), 16)); }
    static void apply(SolumEnvironmentController c, String cmd) throws RuntimeException {
        String[] p = cmd.split("\t", -1);
        try {
            switch (p[0]) {
                case "control": {
                    Field f = SolumCelestialControlState.class.getField(p[1]); Object o = c.getCelestialControls(); String v = p[2];
                    switch (v.charAt(0)) { case 'f': f.setFloat(o, pf(v)); break; case 'i': f.setInt(o, Integer.parseInt(v.substring(1))); break;
                        case 'b': f.setBoolean(o, v.equals("b1")); break; default: f.set(o, v.substring(1)); }
                    return;
                }
                case "update": c.update(pf(p[1])); return;
                case "ctlS": SolumCelestialControlState.class.getMethod(p[1], String.class).invoke(c.getCelestialControls(), p[2].substring(1)); return;
                case "ctl3": SolumCelestialControlState.class.getMethod(p[1], float.class, float.class, float.class).invoke(c.getCelestialControls(), pf(p[2]), pf(p[3]), pf(p[4])); return;
                case "ctl0": SolumCelestialControlState.class.getMethod(p[1]).invoke(c.getCelestialControls()); return;
                case "ctlL": c.getCelestialControls().applyDeterministicQaCloudFormation(Long.parseLong(p[2].substring(1))); return;
                case "applyCanonicalComparisonFixtureV1": c.applyCanonicalComparisonFixtureV1(); return;
                case "selectWeather": c.selectWeather(p[1].substring(1), pf(p[2])); return;
                case "setWeatherValue": c.setWeatherValue(p[1].substring(1), pf(p[2])); return;
                case "setCameraPosition": c.setCameraPosition(pf(p[1]), pf(p[2]), pf(p[3])); return;
                case "transitionTime": c.transitionTime(pf(p[1]), pf(p[2])); return;
                case "triggerLightning": c.triggerLightning(); return;
                case "resetManualOverrides": c.resetManualOverrides(); return;
                case "takeManualCloudControl": c.takeManualCloudControl(); return;
                default: {
                    String v = p[1];
                    Method m;
                    switch (v.charAt(0)) {
                        case 'f': m = SolumEnvironmentController.class.getMethod(p[0], float.class); m.invoke(c, pf(v)); return;
                        case 'i': m = SolumEnvironmentController.class.getMethod(p[0], int.class); m.invoke(c, Integer.parseInt(v.substring(1))); return;
                        case 'b': m = SolumEnvironmentController.class.getMethod(p[0], boolean.class); m.invoke(c, v.equals("b1")); return;
                        default: m = SolumEnvironmentController.class.getMethod(p[0], String.class); m.invoke(c, v.substring(1));
                    }
                }
            }
        } catch (InvocationTargetException e) {
            if (e.getCause() instanceof RuntimeException) throw (RuntimeException) e.getCause();
            throw new RuntimeException(e.getCause());
        } catch (ReflectiveOperationException e) { throw new IllegalStateException(e); }
    }
}
