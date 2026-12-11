package com.solum.engine.runtime.scenexus;

import android.content.res.AssetManager;

import com.solum.engine.runtime.slpk.SolumSlpkV3;

import java.io.File;
import java.io.IOException;
import java.util.HashSet;
import java.util.Set;

/** Maps one SCNX resource from an existing SLPK v3 package; it is not a renderer. */
public final class SolumScenexusProvider {
    public enum Status {
        READY,
        INVALID_PACKAGE,
        SCHEMA_MISMATCH,
        MISSING_RESOURCE,
        CORRUPT
    }

    public static final class LoadResult {
        public final Status status;
        public final SolumScenexusProvider provider;
        public final boolean fallbackAvailable;
        public final String detail;

        LoadResult(
                Status status, SolumScenexusProvider provider,
                boolean fallbackAvailable, String detail) {
            this.status = status;
            this.provider = provider;
            this.fallbackAvailable = fallbackAvailable;
            this.detail = detail == null ? "unknown" : detail;
        }

        public boolean ready() { return status == Status.READY && provider != null; }
    }

    private final SolumSlpkV3.Package packageOwner;
    private final int sceneResourceHandle;
    private final SolumScenexusSceneV1 scene;

    private SolumScenexusProvider(
            SolumSlpkV3.Package packageOwner, int sceneResourceHandle,
            SolumScenexusSceneV1 scene) {
        this.packageOwner = packageOwner;
        this.sceneResourceHandle = sceneResourceHandle;
        this.scene = scene;
    }

    public static LoadResult loadAsset(
            AssetManager assets, String path, boolean pinnedFallbackAvailable) {
        try {
            return loadPackage(
                SolumSlpkV3.openAsset(assets, path), pinnedFallbackAvailable);
        } catch (IOException error) {
            return failure(classifyPackageError(error), pinnedFallbackAvailable, error);
        }
    }

    public static LoadResult loadFile(File file, boolean pinnedFallbackAvailable) {
        try {
            return loadPackage(
                SolumSlpkV3.openFile(file), pinnedFallbackAvailable);
        } catch (IOException error) {
            return failure(classifyPackageError(error), pinnedFallbackAvailable, error);
        }
    }

    public static LoadResult loadPackage(
            SolumSlpkV3.Package packageOwner, boolean pinnedFallbackAvailable) {
        if (packageOwner == null) {
            return new LoadResult(
                Status.INVALID_PACKAGE, null, pinnedFallbackAvailable,
                "package_missing");
        }
        try {
            int sceneHandle = -1;
            for (SolumSlpkV3.Resource resource : packageOwner.resources()) {
                if (resource.lane == 1
                        && "SCNX".equals(resource.stableTypeText().trim())) {
                    if (sceneHandle >= 0) {
                        return new LoadResult(
                            Status.CORRUPT, null, pinnedFallbackAvailable,
                            "multiple_scenexus_scene_resources");
                    }
                    sceneHandle = resource.handle;
                }
            }
            if (sceneHandle < 0) {
                return new LoadResult(
                    Status.MISSING_RESOURCE, null, pinnedFallbackAvailable,
                    "scenexus_scene_resource_missing");
            }
            SolumScenexusSceneV1 scene = SolumScenexusSceneV1.open(
                packageOwner.resourceBuffer(sceneHandle),
                packageOwner.resources().size());
            validateGeometryClosure(packageOwner, sceneHandle, scene);
            SolumScenexusProvider provider = new SolumScenexusProvider(
                packageOwner, sceneHandle, scene);
            return new LoadResult(
                Status.READY, provider, pinnedFallbackAvailable,
                "SCENEXUS_READY_MAPPED_NOT_RENDER_AUTHORITY");
        } catch (SolumScenexusSceneV1.FormatException error) {
            Status status = error.code.startsWith("ERR_SCHEMA")
                ? Status.SCHEMA_MISMATCH : Status.CORRUPT;
            return failure(status, pinnedFallbackAvailable, error);
        } catch (IOException error) {
            return failure(Status.CORRUPT, pinnedFallbackAvailable, error);
        }
    }

    public SolumScenexusSceneV1 scene() { return scene; }
    public SolumScenexusSceneV1.Summary summary() { return scene.summary(); }
    public int sceneResourceHandle() { return sceneResourceHandle; }
    public long mappedPackageBytes() { return packageOwner.mappedBytes(); }
    public String packageBuildId() { return packageOwner.buildId(); }
    public String packageRootSha256() { return packageOwner.rootSha256(); }

    private static void validateGeometryClosure(
            SolumSlpkV3.Package packageOwner, int sceneHandle,
            SolumScenexusSceneV1 scene) throws IOException {
        Set<Integer> declared = new HashSet<>(
            packageOwner.resource(sceneHandle).dependencies);
        for (int recordIndex = 0; recordIndex < scene.recordCount(); recordIndex++) {
            SolumScenexusSceneV1.RecordView record = scene.record(recordIndex);
            for (int dependencyIndex = 0;
                    dependencyIndex < record.dependencyCount(); dependencyIndex++) {
                int handle = record.dependency(dependencyIndex);
                SolumSlpkV3.Resource resource = packageOwner.resource(handle);
                if (resource.lane != 2 || !declared.contains(handle)) {
                    throw new IOException(
                        "ERR_SCENEXUS_GEOMETRY_CLOSURE: record=" + recordIndex
                            + " handle=" + handle);
                }
            }
        }
    }

    private static LoadResult failure(
            Status status, boolean fallbackAvailable, Exception error) {
        return new LoadResult(
            status, null, fallbackAvailable,
            error == null ? "unknown" : String.valueOf(error.getMessage()));
    }

    private static Status classifyPackageError(IOException error) {
        String detail = String.valueOf(error.getMessage());
        if (detail.startsWith("ERR_ROOT_SHA256")
                || detail.startsWith("ERR_RESOURCE_INTEGRITY")
                || detail.startsWith("ERR_RESOURCE_SHA256")) {
            return Status.CORRUPT;
        }
        return Status.INVALID_PACKAGE;
    }

    private SolumScenexusProvider() {
        packageOwner = null;
        sceneResourceHandle = -1;
        scene = null;
    }

}
