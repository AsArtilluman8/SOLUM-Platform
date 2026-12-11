package org.json;
import java.util.*;
/** Test-only JVM shim of the Android org.json subset used by SOLUM's environment loaders (Android semantics:
 *  optString -> "" , optInt -> 0, optDouble -> NaN, numbers coerced, strings parsed for numeric getters). */
public class JSONObject {
    final LinkedHashMap<String, Object> map = new LinkedHashMap<>();
    public static final Object NULL = new Object() { public String toString() { return "null"; } };
    public JSONObject() { }
    public JSONObject(String text) throws JSONException { Object v = new Parser(text).value(); if (!(v instanceof JSONObject)) throw new JSONException("not an object"); map.putAll(((JSONObject) v).map); }
    public boolean has(String k) { return map.containsKey(k); }
    public boolean isNull(String k) { Object v = map.get(k); return v == null || v == NULL; }
    public int length() { return map.size(); }
    public Iterator<String> keys() { return map.keySet().iterator(); }
    public JSONArray names() { if (map.isEmpty()) return null; JSONArray a = new JSONArray(); a.list.addAll(map.keySet()); return a; }
    public Object get(String k) throws JSONException { Object v = map.get(k); if (v == null) throw new JSONException("No value for " + k); return v; }
    public Object opt(String k) { return map.get(k); }
    public JSONObject put(String k, Object v) { map.put(k, v); return this; }
    static Double num(Object v) {
        if (v instanceof Number) return ((Number) v).doubleValue();
        if (v instanceof String) try { return Double.valueOf((String) v); } catch (NumberFormatException e) { return null; }
        return null;
    }
    static Boolean bool(Object v) {
        if (v instanceof Boolean) return (Boolean) v;
        if (v instanceof String) { String s = (String) v; if (s.equalsIgnoreCase("true")) return true; if (s.equalsIgnoreCase("false")) return false; }
        return null;
    }
    static String str(Object v) {
        if (v == null || v == NULL) return null;
        if (v instanceof Double) { double d = (Double) v; if (d == Math.rint(d) && Math.abs(d) < 1e15) return Long.toString((long) d); }
        return v.toString();
    }
    public String optString(String k) { return optString(k, ""); }
    public String optString(String k, String fb) { String s = str(map.get(k)); return s == null ? fb : s; }
    public String getString(String k) throws JSONException { String s = str(get(k)); if (s == null) throw new JSONException(k); return s; }
    public int optInt(String k) { return optInt(k, 0); }
    public int optInt(String k, int fb) { Double d = num(map.get(k)); return d == null ? fb : d.intValue(); }
    public int getInt(String k) throws JSONException { Double d = num(get(k)); if (d == null) throw new JSONException(k); return d.intValue(); }
    public long optLong(String k) { return optLong(k, 0L); }
    public long optLong(String k, long fb) { Double d = num(map.get(k)); return d == null ? fb : d.longValue(); }
    public double optDouble(String k) { return optDouble(k, Double.NaN); }
    public double optDouble(String k, double fb) { Double d = num(map.get(k)); return d == null ? fb : d; }
    public double getDouble(String k) throws JSONException { Double d = num(get(k)); if (d == null) throw new JSONException(k); return d; }
    public boolean optBoolean(String k) { return optBoolean(k, false); }
    public boolean optBoolean(String k, boolean fb) { Boolean b = bool(map.get(k)); return b == null ? fb : b; }
    public boolean getBoolean(String k) throws JSONException { Boolean b = bool(get(k)); if (b == null) throw new JSONException(k); return b; }
    public JSONObject optJSONObject(String k) { Object v = map.get(k); return v instanceof JSONObject ? (JSONObject) v : null; }
    public JSONObject getJSONObject(String k) throws JSONException { Object v = get(k); if (!(v instanceof JSONObject)) throw new JSONException(k); return (JSONObject) v; }
    public JSONArray optJSONArray(String k) { Object v = map.get(k); return v instanceof JSONArray ? (JSONArray) v : null; }
    public JSONArray getJSONArray(String k) throws JSONException { Object v = get(k); if (!(v instanceof JSONArray)) throw new JSONException(k); return (JSONArray) v; }

    static final class Parser {
        final String s; int i;
        Parser(String s) { this.s = s; }
        void ws() { while (i < s.length() && Character.isWhitespace(s.charAt(i))) i++; }
        Object value() throws JSONException {
            ws(); if (i >= s.length()) throw new JSONException("eof");
            char c = s.charAt(i);
            if (c == '{') { i++; JSONObject o = new JSONObject(); ws(); if (s.charAt(i) == '}') { i++; return o; }
                while (true) { ws(); String k = (String) value(); ws(); expect(':'); o.map.put(k, value()); ws(); if (s.charAt(i) == ',') { i++; continue; } expect('}'); return o; } }
            if (c == '[') { i++; JSONArray a = new JSONArray(); ws(); if (s.charAt(i) == ']') { i++; return a; }
                while (true) { a.list.add(value()); ws(); if (s.charAt(i) == ',') { i++; continue; } expect(']'); return a; } }
            if (c == '"') { i++; StringBuilder b = new StringBuilder();
                while (true) { char d = s.charAt(i++); if (d == '"') return b.toString();
                    if (d == '\\') { char e = s.charAt(i++); switch (e) { case 'n': b.append('\n'); break; case 't': b.append('\t'); break; case 'r': b.append('\r'); break; case 'b': b.append('\b'); break; case 'f': b.append('\f'); break;
                        case 'u': b.append((char) Integer.parseInt(s.substring(i, i + 4), 16)); i += 4; break; default: b.append(e); } } else b.append(d); } }
            if (s.startsWith("true", i)) { i += 4; return Boolean.TRUE; }
            if (s.startsWith("false", i)) { i += 5; return Boolean.FALSE; }
            if (s.startsWith("null", i)) { i += 4; return NULL; }
            int st = i; while (i < s.length() && "+-0123456789.eE".indexOf(s.charAt(i)) >= 0) i++;
            String n = s.substring(st, i);
            if (n.isEmpty()) throw new JSONException("bad value at " + st);
            if (n.indexOf('.') < 0 && n.indexOf('e') < 0 && n.indexOf('E') < 0) { long l = Long.parseLong(n); if (l == (int) l) return (int) l; return l; }
            return Double.valueOf(n);
        }
        void expect(char c) throws JSONException { ws(); if (s.charAt(i) != c) throw new JSONException("expected " + c + " at " + i); i++; }
    }
}
