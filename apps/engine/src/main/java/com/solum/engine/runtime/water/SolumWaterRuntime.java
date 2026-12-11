package com.solum.engine.runtime.water;

import java.util.LinkedHashMap;
import java.util.Map;

/** Registry/query owner that prevents Swim from bypassing visible WaterBody ownership. */
public final class SolumWaterRuntime {
    public static final class Query {
        public final SolumWaterBody body;
        public final SolumWaterBody.Sample sample;
        public final String reason;

        private Query(SolumWaterBody body, SolumWaterBody.Sample sample, String reason) {
            this.body = body;
            this.sample = sample;
            this.reason = reason;
        }

        public boolean hasBody() { return body != null && sample != null; }
    }

    private final Map<String, SolumWaterBody> bodies = new LinkedHashMap<>();

    public void register(SolumWaterBody body) {
        if (body == null) throw new IllegalArgumentException("water_body_missing");
        if (!body.hasVisibleSurfaceOwner()) {
            throw new IllegalArgumentException("visible_surface_owner_missing");
        }
        if (bodies.put(body.id(), body) != null) {
            throw new IllegalArgumentException("water_body_duplicate_" + body.id());
        }
    }

    public void unregister(String id) { bodies.remove(id); }
    public void clear() { bodies.clear(); }
    public int bodyCount() { return bodies.size(); }

    public Query query(float x, float y, float z, float timeSeconds) {
        for (SolumWaterBody body : bodies.values()) {
            SolumWaterBody.Sample sample = body.sample(x, y, z, timeSeconds);
            if (sample.insideHorizontalBounds) {
                return new Query(body, sample, sample.reason);
            }
        }
        return new Query(null, null,
            bodies.isEmpty() ? "water_runtime_no_visible_body" : "outside_registered_water");
    }
}
