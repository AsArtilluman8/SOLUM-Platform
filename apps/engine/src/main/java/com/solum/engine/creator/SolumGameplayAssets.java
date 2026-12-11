package com.solum.engine.creator;

import com.solum.engine.runtime.assets.SolumAssetRegistryV1;

/** Cold AssetID -> existing registry bytes -> canonical native compiler/runtime. No graph parser. */
public final class SolumGameplayAssets {
    private SolumGameplayAssets() { }

    public static final class Loaded implements AutoCloseable {
        public final SolumGameplayCore core;
        public final String assetId;
        public final String sha256;
        public final long registryGeneration;
        public final long assetRevision;
        private Loaded(SolumGameplayCore core, SolumAssetRegistryV1.SmallPayloadReceipt source) {
            this.core = core;
            assetId = source.entry.assetId;
            sha256 = source.entry.derivedSha256;
            registryGeneration = source.registryGeneration;
            assetRevision = source.entry.revision;
        }
        @Override public void close() { core.close(); }
    }

    public static Loaded open(SolumAssetRegistryV1 registry, String assetId, long expectedGeneration) {
        // No file read/host registry creation when native library is unavailable.
        SolumGameplayCore.requireAvailable();
        if (registry == null) throw new IllegalArgumentException("CREATOR_ASSET_OWNER_MISSING");
        SolumAssetRegistryV1.SmallPayloadReceipt source =
            registry.readSmallPayload(assetId, expectedGeneration, 1024 * 1024);
        if (!source.accepted) throw new IllegalArgumentException(source.diagnostic());
        // Registry v1 has no GAMEPLAY enum: do not change its persisted enum behind old readers.
        if (source.entry.type != SolumAssetRegistryV1.AssetType.OTHER)
            throw new IllegalArgumentException("OWNER=GameplayAssets REASON_CODE=ASSET_ROLE_MISMATCH"
                + " INPUT_STATE=REGISTERED_ASSET EXPECTED=OTHER_WITH_NATIVE_GAMEPLAY_SCHEMA"
                + " ACTUAL=OTHER_ROLE ACTION_TAKEN=KEEP_SOURCE_NO_NATIVE_SESSION");
        SolumAssetRegistryV1.ClosureReceipt closure = registry.validateClosure(
            java.util.Collections.singletonList(assetId), true, 128, expectedGeneration);
        if (!closure.accepted) throw new IllegalArgumentException(closure.diagnostic());
        // Native codec remains the only gameplay schema/type/access/admission owner.
        return new Loaded(SolumGameplayCore.openBytes(source.copyBytes()), source);
    }
}
