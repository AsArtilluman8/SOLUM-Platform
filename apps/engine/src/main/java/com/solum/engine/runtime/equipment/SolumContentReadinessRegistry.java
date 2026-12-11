package com.solum.engine.runtime.equipment;

import android.content.res.AssetManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/** Immutable runtime view of the generated Character Content Readiness Gate. */
public final class SolumContentReadinessRegistry {
    public enum Status { READY, PARTIAL_DEBUG_ONLY, BLOCKED_CONTENT, BLOCKED_DECODER, DEFERRED }

    public static final class Entry {
        public final String id;
        public final Status status;
        public final boolean normalPlayUi;

        private Entry(String id, Status status, boolean normalPlayUi) {
            this.id = id;
            this.status = status;
            this.normalPlayUi = normalPlayUi;
            if (normalPlayUi && status != Status.READY) {
                throw new IllegalArgumentException("content_readiness_exposure_violation_" + id);
            }
        }
    }

    private final Map<String, Entry> entries;

    private SolumContentReadinessRegistry(Map<String, Entry> entries) {
        this.entries = Collections.unmodifiableMap(new LinkedHashMap<>(entries));
    }

    public static SolumContentReadinessRegistry load(AssetManager assets, String path)
            throws Exception {
        if (assets == null) throw new IllegalArgumentException("content_readiness_assets_missing");
        JSONObject root = new JSONObject(readUtf8(assets, path));
        if (!"solum.character-content-readiness/v1".equals(root.optString("schema"))) {
            throw new IllegalArgumentException("content_readiness_schema_invalid");
        }
        JSONArray values = root.getJSONArray("entries");
        LinkedHashMap<String, Entry> result = new LinkedHashMap<>();
        for (int index = 0; index < values.length(); index++) {
            JSONObject value = values.getJSONObject(index);
            Entry entry = new Entry(
                value.getString("id"),
                Status.valueOf(value.getString("status")),
                value.getBoolean("normalPlayUi"));
            if (result.put(entry.id, entry) != null) {
                throw new IllegalArgumentException("content_readiness_duplicate_" + entry.id);
            }
        }
        return new SolumContentReadinessRegistry(result);
    }

    public Entry require(String id) {
        Entry value = entries.get(id);
        if (value == null) throw new IllegalArgumentException("content_readiness_unknown_" + id);
        return value;
    }

    public boolean normalPlayUi(String id) {
        return require(id).normalPlayUi;
    }

    public Status status(String id) {
        return require(id).status;
    }

    private static String readUtf8(AssetManager assets, String path) throws Exception {
        try (InputStream stream = assets.open(path);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            for (int read; (read = stream.read(buffer)) >= 0;) {
                output.write(buffer, 0, read);
            }
            return new String(output.toByteArray(), StandardCharsets.UTF_8);
        }
    }
}
