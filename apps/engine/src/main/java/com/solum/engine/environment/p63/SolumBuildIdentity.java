package com.solum.engine.environment.p63;

import android.content.Context;
import android.content.pm.PackageInfo;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Locale;

/** Runtime view of the immutable identity asset generated immediately before the Android build. */
public final class SolumBuildIdentity {
    public static final String ASSET_PATH = "solum_build_identity.json";
    public static final String SCHEMA = "solum.build_identity/v1";

    private final JSONObject source;
    private final String packageName;
    private final String versionName;
    private final long versionCode;
    private final String sourceDir;
    private String installedApkSha256;
    private String installedApkHashStatus = "not_requested";

    private SolumBuildIdentity(
            JSONObject source,
            String packageName,
            String versionName,
            long versionCode,
            String sourceDir) {
        this.source = source == null ? new JSONObject() : source;
        this.packageName = safe(packageName);
        this.versionName = safe(versionName);
        this.versionCode = versionCode;
        this.sourceDir = safe(sourceDir);
    }

    public static SolumBuildIdentity load(Context context) {
        if (context == null) {
            return unavailable("context_missing");
        }
        JSONObject identity = new JSONObject();
        try {
            identity = new JSONObject(readAsset(context, ASSET_PATH));
        } catch (Throwable error) {
            try {
                identity.put("schema", SCHEMA);
                identity.put("status", "UNAVAILABLE_" + safe(error.getMessage()));
            } catch (Throwable ignored) { }
        }
        String versionName = "UNKNOWN";
        long versionCode = -1L;
        try {
            PackageInfo info = context.getPackageManager().getPackageInfo(
                context.getPackageName(), 0);
            versionName = info.versionName == null ? "UNKNOWN" : info.versionName;
            versionCode = android.os.Build.VERSION.SDK_INT >= 28
                ? info.getLongVersionCode() : info.versionCode;
        } catch (Throwable ignored) { }
        String sourceDir = context.getApplicationInfo() == null
            ? "" : context.getApplicationInfo().sourceDir;
        return new SolumBuildIdentity(
            identity, context.getPackageName(), versionName, versionCode, sourceDir);
    }

    private static SolumBuildIdentity unavailable(String reason) {
        JSONObject identity = new JSONObject();
        try {
            identity.put("schema", SCHEMA);
            identity.put("status", "UNAVAILABLE_" + safe(reason));
        } catch (Throwable ignored) { }
        return new SolumBuildIdentity(
            identity, "UNKNOWN", "UNKNOWN", -1L, "");
    }

    public synchronized String requireInstalledApkSha256() {
        if (installedApkSha256 != null) return installedApkSha256;
        if (sourceDir.isEmpty()) {
            installedApkHashStatus = "source_dir_missing";
            installedApkSha256 = "UNAVAILABLE";
            return installedApkSha256;
        }
        try {
            installedApkSha256 = sha256(new File(sourceDir));
            installedApkHashStatus = "VERIFIED_RUNTIME_SOURCE_DIR";
        } catch (Throwable error) {
            installedApkHashStatus =
                "failed_" + safe(error.getClass().getSimpleName());
            installedApkSha256 = "UNAVAILABLE";
        }
        return installedApkSha256;
    }

    public JSONObject toJson(boolean includeInstalledApkHash) {
        JSONObject out;
        try {
            out = new JSONObject(source.toString());
            out.put("runtimePackage", packageName);
            out.put("runtimeVersionName", versionName);
            out.put("runtimeVersionCode", versionCode);
            out.put("runtimeSourceDirKind",
                sourceDir.isEmpty() ? "MISSING" : "INSTALLED_APK");
            if (includeInstalledApkHash) {
                out.put("installedApkSha256", requireInstalledApkSha256());
                out.put("installedApkHashStatus", installedApkHashStatus);
            } else {
                out.put("installedApkHashStatus", installedApkHashStatus);
            }
            return out;
        } catch (Throwable error) {
            JSONObject failed = new JSONObject();
            try {
                failed.put("schema", SCHEMA);
                failed.put("status", "UNAVAILABLE_JSON_" + safe(error.getMessage()));
            } catch (Throwable ignored) { }
            return failed;
        }
    }

    public String getBuildId() {
        return source.optString("buildId", "UNKNOWN");
    }

    public String getBranch() {
        return source.optString("branch", "UNKNOWN");
    }

    public String getCommit() {
        return source.optString("commit", "UNKNOWN");
    }

    public String getWorktreeFingerprint() {
        return source.optString("worktreeFingerprint", "UNKNOWN");
    }

    public boolean isSourceIdentityVerified() {
        return SCHEMA.equals(source.optString("schema", ""))
            && "VERIFIED".equals(source.optString("status", ""));
    }

    private static String readAsset(Context context, String path) throws Exception {
        try (InputStream input = context.getAssets().open(path);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] chunk = new byte[8192];
            int read;
            while ((read = input.read(chunk)) != -1) {
                output.write(chunk, 0, read);
            }
            return new String(output.toByteArray(), StandardCharsets.UTF_8);
        }
    }

    private static String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream input = new FileInputStream(file)) {
            byte[] chunk = new byte[64 * 1024];
            int read;
            while ((read = input.read(chunk)) != -1) {
                digest.update(chunk, 0, read);
            }
        }
        StringBuilder out = new StringBuilder(64);
        for (byte value : digest.digest()) {
            out.append(String.format(Locale.US, "%02x", value & 0xff));
        }
        return out.toString();
    }

    private static String safe(String value) {
        if (value == null || value.isEmpty()) return "UNKNOWN";
        return value.replace('\n', '_').replace('\r', '_');
    }
}
