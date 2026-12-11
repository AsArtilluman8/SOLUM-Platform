package com.solum.engine.environment.p63;

import java.lang.reflect.*;
import java.util.*;

/** Generic Java side of the Orrery/UDS parity bench.
 *  SCHEMA mode: prints Input/Output fields (declaration order, type, Java default) of each class.
 *  CASES mode : random inputs (incl. NaN/Inf/edges) -> exact outputs (hex), or EXC <message>. */
public final class ParityUds {
    static Class<?> nested(Class<?> c, String... names) {
        for (String n : names) for (Class<?> k : c.getDeclaredClasses()) if (k.getSimpleName().equals(n)) return k;
        return null;
    }
    static List<Field> fields(Class<?> k) {
        List<Field> r = new ArrayList<>();
        for (Field f : k.getDeclaredFields()) if (Modifier.isPublic(f.getModifiers()) && !Modifier.isStatic(f.getModifiers())) r.add(f);
        return r;
    }
    static String type(Field f) { return f.getType().isArray() ? f.getType().getComponentType().getName() + "[]" : f.getType().getName(); }
    static String val(Object v) {
        if (v == null) return "null";
        if (v instanceof Float) return Float.toHexString((Float) v);
        if (v instanceof Double) return Double.toHexString((Double) v);
        if (v instanceof float[]) { StringBuilder s = new StringBuilder(); for (float x : (float[]) v) s.append(s.length() > 0 ? "," : "").append(Float.toHexString(x)); return "[" + s + "]"; }
        if (v instanceof double[]) { StringBuilder s = new StringBuilder(); for (double x : (double[]) v) s.append(s.length() > 0 ? "," : "").append(Double.toHexString(x)); return "[" + s + "]"; }
        if (v instanceof int[]) return Arrays.toString((int[]) v).replace(" ", "");
        if (v instanceof Boolean) return ((Boolean) v) ? "1" : "0";
        if (v instanceof String) return "\"" + v + "\"";
        return v.toString();
    }
    static double rnd(Random r, double d) {
        double p = r.nextDouble();
        if (p < 0.20) return d;
        if (p < 0.40) return d * 2 * r.nextDouble();
        if (p < 0.55) return r.nextDouble() * 2 - 1;
        if (p < 0.70) return r.nextDouble();
        if (p < 0.80) return r.nextDouble() * 20 - 10;
        if (p < 0.85) return r.nextDouble() * 3000;
        if (p < 0.95) return new double[]{0, 1, -1, 0.5, 2, 3}[r.nextInt(6)];
        if (p < 0.98) return Double.NaN;
        return r.nextBoolean() ? Double.POSITIVE_INFINITY : Double.NEGATIVE_INFINITY;
    }
    static void randomize(Object o, Random r) throws Exception {
        for (Field f : fields(o.getClass())) {
            Class<?> t = f.getType();
            Object cur = f.get(o);
            if (t == float.class) { if (!Modifier.isFinal(f.getModifiers())) f.setFloat(o, (float) rnd(r, f.getFloat(o))); }
            else if (t == double.class) { if (!Modifier.isFinal(f.getModifiers())) f.setDouble(o, rnd(r, f.getDouble(o))); }
            else if (t == int.class) { if (!Modifier.isFinal(f.getModifiers())) f.setInt(o, r.nextDouble() < 0.4 ? f.getInt(o) : r.nextInt(14) - 3); }
            else if (t == long.class) { if (!Modifier.isFinal(f.getModifiers())) f.setLong(o, r.nextDouble() < 0.4 ? f.getLong(o) : r.nextInt(1000)); }
            else if (t == boolean.class) { if (!Modifier.isFinal(f.getModifiers())) f.setBoolean(o, r.nextBoolean()); }
            else if (cur instanceof float[]) { float[] a = (float[]) cur; for (int i = 0; i < a.length; i++) a[i] = (float) (r.nextDouble() < 0.3 ? a[i] : rnd(r, a[i])); }
            else if (cur instanceof double[]) { double[] a = (double[]) cur; for (int i = 0; i < a.length; i++) a[i] = r.nextDouble() < 0.3 ? a[i] : rnd(r, a[i]); }
            else if (t == String.class) { if (!Modifier.isFinal(f.getModifiers()) && r.nextDouble() < 0.7) f.set(o, new String[]{"Low", "Medium", "High", "Epic", "Cinematic", ""}[r.nextInt(6)]); }
            else throw new IllegalStateException("unsupported field " + o.getClass().getName() + "." + f.getName() + " " + t);
        }
    }
    static String dump(Object o) throws Exception {
        StringBuilder s = new StringBuilder();
        for (Field f : fields(o.getClass())) s.append(' ').append(val(f.get(o)));
        return s.toString();
    }
    static boolean fuzzable(Method m) {
        if (!Modifier.isPublic(m.getModifiers()) || !Modifier.isStatic(m.getModifiers())) return false;
        for (Class<?> p : m.getParameterTypes())
            if (!(p.isPrimitive() || p == String.class || p == float[].class || p == double[].class || p.getSimpleName().equals("Output"))) return false;
        if (m.getName().equals("evaluate") && m.getParameterCount() == 2 && m.getParameterTypes()[0].getSimpleName().startsWith("Input")) return false;
        Class<?> r = m.getReturnType();
        return r.isPrimitive() || r == String.class;
    }
    static String sig(Method m) {
        StringBuilder s = new StringBuilder(m.getName()).append('(');
        for (Class<?> p : m.getParameterTypes()) s.append(p == String.class ? "S" : p == float[].class ? "F[" : p == double[].class ? "D[" : p.isPrimitive() ? p.getName().substring(0, 1).toUpperCase() : "O");
        return s.append(')').append(m.getReturnType() == String.class ? "S" : m.getReturnType().getName().substring(0, 1).toUpperCase()).toString();
    }
    static void fuzz(Class<?> c, String cls, int n, Random r) throws Exception {
        Method[] ms = c.getDeclaredMethods();
        Arrays.sort(ms, Comparator.comparing(ParityUds::sig));
        for (Method m : ms) {
            if (!fuzzable(m)) continue;
            System.out.println("SIG " + cls + " " + sig(m));
            for (int i = 0; i < n; i++) {
                Class<?>[] pt = m.getParameterTypes(); Object[] args = new Object[pt.length];
                StringBuilder in = new StringBuilder();
                for (int k = 0; k < pt.length; k++) {
                    Class<?> p = pt[k];
                    if (p == float.class) args[k] = (float) rnd(r, 0.5);
                    else if (p == double.class) args[k] = rnd(r, 0.5);
                    else if (p == int.class) args[k] = r.nextInt(12) - 3;
                    else if (p == boolean.class) args[k] = r.nextBoolean();
                    else if (p == String.class) args[k] = new String[]{"Low", "Medium", "High", "Epic", "Anamorphic", "35mm Prime", "Zoom Chromatic", ""}[r.nextInt(8)];
                    else if (p == float[].class) { float[] v = new float[16]; for (int j = 0; j < 16; j++) v[j] = (float) (r.nextDouble() < 0.9 ? r.nextDouble() * 4 - 2 : rnd(r, 0.5)); args[k] = v; }
                    else if (p == double[].class) { double[] v = new double[16]; for (int j = 0; j < 16; j++) v[j] = r.nextDouble() < 0.9 ? r.nextDouble() * 4 - 2 : rnd(r, 0.5); args[k] = v; }
                    else args[k] = p.getDeclaredConstructor().newInstance();
                    if (args[k] instanceof String) in.append(" \"").append(args[k]).append('"'); else in.append(' ').append(val(args[k]));
                }
                String res;
                try {
                    Object ret = m.invoke(null, args);
                    StringBuilder o = new StringBuilder("OK ").append(m.getReturnType() == void.class ? "-" : val(ret));
                    for (Object x : args) {
                        if (x instanceof float[] || x instanceof double[]) o.append(' ').append(val(x));
                        else if (x != null && x.getClass().getSimpleName().equals("Output")) o.append(dump(x));
                    }
                    res = o.toString();
                } catch (InvocationTargetException e) { res = "EXC " + e.getCause().getMessage(); }
                System.out.println("CALL " + cls + " " + sig(m) + in + " | " + res);
            }
        }
    }
    public static void main(String[] a) throws Exception {
        String mode = a[0];
        if (mode.equals("FUZZ")) {
            for (int k = 2; k < a.length; k++) fuzz(Class.forName("com.solum.engine.environment.p63." + a[k]), a[k], Integer.parseInt(a[1]), new Random(0xF022 + k));
            return;
        }
        int n = Integer.parseInt(a[1]);
        for (int k = 2; k < a.length; k++) {
            Class<?> c = Class.forName("com.solum.engine.environment.p63." + a[k]);
            Class<?> in = nested(c, "Input", "Inputs"), out = nested(c, "Output");
            if (mode.equals("SCHEMA")) {
                for (Class<?> x : new Class<?>[]{in, out}) {
                    if (x == null) continue;
                    Object def = x.getDeclaredConstructor().newInstance();
                    for (Field f : fields(x)) System.out.println("SCHEMA " + a[k] + " " + x.getSimpleName() + " " + f.getName() + " " + type(f) + " " + val(f.get(def)));
                }
                continue;
            }
            Method ev = c.getMethod("evaluate", in, out);
            Random r = new Random(0x5017 + k);
            for (int i = 0; i < n; i++) {
                Object ii = in.getDeclaredConstructor().newInstance(), oo = out.getDeclaredConstructor().newInstance();
                randomize(ii, r);
                String inDump = dump(ii);
                String res;
                try { ev.invoke(null, ii, oo); res = "OK" + dump(oo); }
                catch (InvocationTargetException e) { res = "EXC " + e.getCause().getMessage(); }
                System.out.println("CASE " + a[k] + inDump + " | " + res);
            }
        }
    }
}
