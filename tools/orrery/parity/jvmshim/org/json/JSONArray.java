package org.json;
import java.util.*;
/** Test-only JVM shim (see JSONObject). */
public class JSONArray {
    final ArrayList<Object> list = new ArrayList<>();
    public JSONArray() { }
    public JSONArray(String text) throws JSONException { Object v = new JSONObject.Parser(text).value(); if (!(v instanceof JSONArray)) throw new JSONException("not an array"); list.addAll(((JSONArray) v).list); }
    public int length() { return list.size(); }
    public Object get(int i) throws JSONException { if (i < 0 || i >= list.size()) throw new JSONException("index " + i); return list.get(i); }
    public Object opt(int i) { return i >= 0 && i < list.size() ? list.get(i) : null; }
    public boolean isNull(int i) { Object v = opt(i); return v == null || v == JSONObject.NULL; }
    public JSONArray put(Object v) { list.add(v); return this; }
    public String optString(int i) { return optString(i, ""); }
    public String optString(int i, String fb) { String s = JSONObject.str(opt(i)); return s == null ? fb : s; }
    public String getString(int i) throws JSONException { String s = JSONObject.str(get(i)); if (s == null) throw new JSONException("" + i); return s; }
    public int optInt(int i) { return optInt(i, 0); }
    public int optInt(int i, int fb) { Double d = JSONObject.num(opt(i)); return d == null ? fb : d.intValue(); }
    public int getInt(int i) throws JSONException { Double d = JSONObject.num(get(i)); if (d == null) throw new JSONException("" + i); return d.intValue(); }
    public double optDouble(int i) { return optDouble(i, Double.NaN); }
    public double optDouble(int i, double fb) { Double d = JSONObject.num(opt(i)); return d == null ? fb : d; }
    public double getDouble(int i) throws JSONException { Double d = JSONObject.num(get(i)); if (d == null) throw new JSONException("" + i); return d; }
    public boolean optBoolean(int i) { Boolean b = JSONObject.bool(opt(i)); return b != null && b; }
    public boolean getBoolean(int i) throws JSONException { Boolean b = JSONObject.bool(get(i)); if (b == null) throw new JSONException("" + i); return b; }
    public JSONObject optJSONObject(int i) { Object v = opt(i); return v instanceof JSONObject ? (JSONObject) v : null; }
    public JSONObject getJSONObject(int i) throws JSONException { Object v = get(i); if (!(v instanceof JSONObject)) throw new JSONException("" + i); return (JSONObject) v; }
    public JSONArray optJSONArray(int i) { Object v = opt(i); return v instanceof JSONArray ? (JSONArray) v : null; }
    public JSONArray getJSONArray(int i) throws JSONException { Object v = get(i); if (!(v instanceof JSONArray)) throw new JSONException("" + i); return (JSONArray) v; }
}
