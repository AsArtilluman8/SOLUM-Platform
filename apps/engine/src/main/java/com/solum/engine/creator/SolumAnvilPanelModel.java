package com.solum.engine.creator;

import java.nio.charset.StandardCharsets;

/** Android-free model behind the editor's Anvil panel. The native recipe session
 * (SolumAnvilRecipeEditor) owns the recipe and its undo/redo history; this class only
 * turns panel buttons into the same action JSON as anvil.mesh.edit and parses the
 * evaluated preview mesh. It is also driven by tools/creator_core/CheckAnvilPanel.java.
 */
public final class SolumAnvilPanelModel implements AutoCloseable {
    public static final String[] BASES = {"box", "cylinder", "grid"};
    /** Stable ids of the step buttons, in panel order. */
    public static final String[] STEPS = {
        "op.subdivide", "op.crease", "op.inset_top", "op.extrude_top",
        "mod.mirror_x", "mod.solidify", "mod.array_z", "mod.subdivide"
    };

    public static final class Mesh {
        public final float[] positions;
        public final int[] indices;
        public final long verts, faces, triangles;
        public final boolean closed;
        public final double evalMs;
        Mesh(float[] positions, int[] indices, long verts, long faces, long triangles,
                boolean closed, double evalMs) {
            this.positions = positions;
            this.indices = indices;
            this.verts = verts;
            this.faces = faces;
            this.triangles = triangles;
            this.closed = closed;
            this.evalMs = evalMs;
        }
    }

    private static final boolean NATIVE;
    private static final String NATIVE_REASON;
    static {
        boolean ready = false;
        String reason = "ANVIL_NATIVE_READY";
        try {
            System.loadLibrary("solum_creator_core");
            ready = true;
        } catch (LinkageError | SecurityException unavailable) {
            reason = "ANVIL_NATIVE_LIBRARY_UNAVAILABLE";
        }
        NATIVE = ready;
        NATIVE_REASON = reason;
    }

    public static boolean nativeAvailable() { return NATIVE; }
    public static String nativeReason() { return NATIVE_REASON; }

    private SolumAnvilRecipeEditor editor;
    private String base = BASES[0];
    private int depth;          // applied edits not undone yet (UI hint only)
    private int redoDepth;
    private Mesh mesh;
    private String lastError;

    public SolumAnvilPanelModel() { reset(BASES[0]); }

    public String base() { return base; }
    public Mesh mesh() { return mesh; }
    public String lastError() { return lastError; }
    public boolean canUndo() { return depth > 0; }
    public boolean canRedo() { return redoDepth > 0; }

    /** Bases sit on the +X side touching (box, grid) or near (cylinder) the X=0 plane, so
     * "Mirror X" builds a symmetric whole instead of doubling geometry onto itself. */
    public static String initialRecipe(String base) {
        String shape;
        switch (base) {
            case "cylinder":
                shape = "{\"primitive\":\"cylinder\",\"radius\":0.5,\"height\":1,\"segments\":24,\"base\":[0.6,-0.5,0]}";
                break;
            case "grid":
                shape = "{\"primitive\":\"grid\",\"size\":[1,1],\"divisions\":[4,4],\"center\":[0.5,0,0]}";
                break;
            default:
                shape = "{\"primitive\":\"box\",\"size\":[1,1,1],\"center\":[0.5,0,0]}";
        }
        return "{\"schema\":\"solum.anvil.mesh_recipe\",\"version\":1,\"base\":" + shape
            + ",\"ops\":[],\"modifiers\":[]}";
    }

    /** Opens a fresh native session on a base primitive; history starts empty. */
    public boolean reset(String newBase) {
        closeEditor();
        base = newBase;
        depth = 0;
        redoDepth = 0;
        mesh = null;
        if (!NATIVE) { lastError = NATIVE_REASON; return false; }
        try {
            editor = new SolumAnvilRecipeEditor(initialRecipe(newBase).getBytes(StandardCharsets.UTF_8));
            return evaluate();
        } catch (RuntimeException error) {
            lastError = reason(error);
            return false;
        }
    }

    /** Action JSON for a step id, appended at the end of its stack. */
    public static String stepAction(String step, int opCount, int modifierCount) {
        String value;
        boolean op = step.startsWith("op.");
        switch (step) {
            case "op.subdivide": value = "{\"op\":\"subdivide\",\"levels\":1}"; break;
            case "op.crease": value = "{\"op\":\"crease_by_angle\",\"degrees\":30}"; break;
            case "op.inset_top":
                value = "{\"op\":\"inset\",\"faces\":{\"normal\":[0,1,0],\"min_dot\":0.9},\"amount\":0.12}";
                break;
            case "op.extrude_top":
                value = "{\"op\":\"extrude\",\"faces\":{\"normal\":[0,1,0],\"min_dot\":0.9},"
                    + "\"distance\":0.25,\"individual\":false}";
                break;
            case "mod.mirror_x": value = "{\"kind\":\"mirror\",\"axis\":0}"; break;
            case "mod.solidify": value = "{\"kind\":\"solidify\",\"thickness\":0.08}"; break;
            case "mod.array_z": value = "{\"kind\":\"array\",\"count\":3,\"offset\":[0,0,1.2]}"; break;
            case "mod.subdivide": value = "{\"kind\":\"subdivide\",\"levels\":1}"; break;
            default: throw new IllegalArgumentException("ANVIL_PANEL_STEP_UNKNOWN " + step);
        }
        return "{\"action\":\"add\",\"target\":\"" + (op ? "ops" : "modifiers") + "\",\"index\":"
            + (op ? opCount : modifierCount) + ",\"value\":" + value + "}";
    }

    public boolean addStep(String step) {
        if (editor == null) return false;
        String recipe = recipeJson();
        String action = stepAction(step, countArray(recipe, "ops"), countArray(recipe, "modifiers"));
        if (!applyAndEvaluate(action)) return false;
        depth++;
        redoDepth = 0;
        return true;
    }

    public boolean undo() {
        if (editor == null || !applyAndEvaluate("{\"action\":\"undo\"}")) return false;
        depth = Math.max(0, depth - 1);
        redoDepth++;
        return true;
    }

    public boolean redo() {
        if (editor == null || !applyAndEvaluate("{\"action\":\"redo\"}")) return false;
        depth++;
        redoDepth = Math.max(0, redoDepth - 1);
        return true;
    }

    public String recipeJson() {
        return editor == null ? initialRecipe(base)
            : new String(editor.readRecipe(), StandardCharsets.UTF_8);
    }

    /** Short human summary of the current stacks for the panel's status line. */
    public String stackSummary() {
        String recipe = recipeJson();
        return "ops " + countArray(recipe, "ops") + " · modifiers " + countArray(recipe, "modifiers");
    }

    private boolean applyAndEvaluate(String action) {
        try {
            editor.apply(action.getBytes(StandardCharsets.UTF_8));
        } catch (RuntimeException error) {
            lastError = reason(error);
            return false;
        }
        if (evaluate()) return true;
        // Keep the panel consistent: a step that cannot evaluate is rolled back.
        try { editor.apply("{\"action\":\"undo\"}".getBytes(StandardCharsets.UTF_8)); }
        catch (RuntimeException ignored) { }
        String error = lastError;
        evaluate();
        lastError = error;
        return false;
    }

    private boolean evaluate() {
        try {
            mesh = parseResult(new String(editor.evaluateMesh(), StandardCharsets.UTF_8));
            lastError = null;
            return true;
        } catch (RuntimeException error) {
            lastError = reason(error);
            return false;
        }
    }

    static String reason(RuntimeException error) {
        String message = String.valueOf(error.getMessage());
        int at = message.indexOf("REASON_CODE=");
        if (at < 0) return message;
        int end = message.indexOf(' ', at);
        return message.substring(at + 12, end < 0 ? message.length() : end);
    }

    // ---- minimal parsing of the fixed native result shape (no org.json on the host check) ----

    public static Mesh parseResult(String json) {
        int meshAt = json.indexOf("\"mesh\":");
        if (meshAt < 0) throw new IllegalStateException("ANVIL_RESULT_MESH_MISSING");
        String meshJson = json.substring(meshAt);
        double[] pos = numbers(meshJson, "positions");
        double[] idx = numbers(meshJson, "indices");
        float[] positions = new float[pos.length];
        for (int i = 0; i < pos.length; i++) positions[i] = (float) pos[i];
        int[] indices = new int[idx.length];
        for (int i = 0; i < idx.length; i++) indices[i] = (int) idx[i];
        return new Mesh(positions, indices, (long) scalar(json, "verts"), (long) scalar(json, "faces"),
            (long) scalar(json, "triangles"), json.contains("\"closed\":true"), scalar(json, "eval_ms"));
    }

    static int countArray(String json, String key) {
        int at = json.indexOf("\"" + key + "\":[");
        if (at < 0) return 0;
        int depthLevel = 0, count = 0;
        boolean inString = false, any = false;
        for (int i = json.indexOf('[', at); i < json.length(); i++) {
            char c = json.charAt(i);
            if (inString) {
                if (c == '\\') i++;
                else if (c == '"') inString = false;
                continue;
            }
            if (c == '"') { inString = true; any = true; }
            else if (c == '[' || c == '{') {
                depthLevel++;
                if (depthLevel == 2) any = true;
            } else if (c == ']' || c == '}') {
                depthLevel--;
                if (depthLevel == 0) return any ? count + 1 : 0;
            } else if (c == ',' && depthLevel == 1) count++;
            else if (!Character.isWhitespace(c) && depthLevel == 1) any = true;
        }
        return 0;
    }

    private static double scalar(String json, String key) {
        int at = json.indexOf("\"" + key + "\":");
        if (at < 0) return 0;
        int start = at + key.length() + 3, end = start;
        while (end < json.length() && "+-.0123456789eE".indexOf(json.charAt(end)) >= 0) end++;
        return end > start ? Double.parseDouble(json.substring(start, end)) : 0;
    }

    private static double[] numbers(String json, String key) {
        int at = json.indexOf("\"" + key + "\":[");
        if (at < 0) return new double[0];
        int start = json.indexOf('[', at) + 1, end = json.indexOf(']', start);
        String body = json.substring(start, end).trim();
        if (body.isEmpty()) return new double[0];
        String[] parts = body.split(",");
        double[] out = new double[parts.length];
        for (int i = 0; i < parts.length; i++) out[i] = Double.parseDouble(parts[i]);
        return out;
    }

    // ---- shared wireframe projection (Android view and host frame use the same math) ----

    /** Unique triangle edges projected to a w×h viewport, 4 floats per segment (x0,y0,x1,y1). */
    public static float[] wireframe(Mesh mesh, int width, int height, double yawDeg, double pitchDeg) {
        if (mesh == null || mesh.indices.length == 0) return new float[0];
        float[] p = mesh.positions;
        int vertexCount = p.length / 3;
        double cy = Math.cos(Math.toRadians(yawDeg)), sy = Math.sin(Math.toRadians(yawDeg));
        double cp = Math.cos(Math.toRadians(pitchDeg)), sp = Math.sin(Math.toRadians(pitchDeg));
        double[] sx = new double[vertexCount], syv = new double[vertexCount];
        double minX = Double.MAX_VALUE, minY = Double.MAX_VALUE, maxX = -Double.MAX_VALUE, maxY = -Double.MAX_VALUE;
        for (int v = 0; v < vertexCount; v++) {
            double x = p[v * 3], y = p[v * 3 + 1], z = p[v * 3 + 2];
            double rx = cy * x + sy * z, rz = -sy * x + cy * z;
            double ry = cp * y - sp * rz;
            sx[v] = rx;
            syv[v] = -ry;
            minX = Math.min(minX, rx); maxX = Math.max(maxX, rx);
            minY = Math.min(minY, -ry); maxY = Math.max(maxY, -ry);
        }
        double span = Math.max(1e-6, Math.max(maxX - minX, maxY - minY));
        double scale = 0.86 * Math.min(width, height) / span;
        double ox = width * 0.5 - scale * (minX + maxX) * 0.5;
        double oy = height * 0.5 - scale * (minY + maxY) * 0.5;
        java.util.HashSet<Long> seen = new java.util.HashSet<>();
        float[] out = new float[mesh.indices.length * 4];
        int n = 0;
        for (int t = 0; t + 2 < mesh.indices.length; t += 3) {
            for (int e = 0; e < 3; e++) {
                int a = mesh.indices[t + e], b = mesh.indices[t + (e + 1) % 3];
                if (a < 0 || b < 0 || a >= vertexCount || b >= vertexCount) continue;
                long key = Math.min(a, b) * 4294967296L + Math.max(a, b);
                if (!seen.add(key)) continue;
                out[n++] = (float) (ox + scale * sx[a]);
                out[n++] = (float) (oy + scale * syv[a]);
                out[n++] = (float) (ox + scale * sx[b]);
                out[n++] = (float) (oy + scale * syv[b]);
            }
        }
        return java.util.Arrays.copyOf(out, n);
    }

    private void closeEditor() {
        if (editor != null) {
            try { editor.close(); } catch (RuntimeException ignored) { }
            editor = null;
        }
    }

    @Override public void close() { closeEditor(); }
}
