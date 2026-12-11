#!/usr/bin/env python3
"""Bounded host proof for Node07 stable AssetID and atomic registry ownership."""

import os
import hashlib
import json
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "apps/engine/src/main/java/com/solum/engine"
REGISTRY = JAVA / "runtime/assets/SolumAssetRegistryV1.java"


def require(value, reason):
    if not value:
        raise AssertionError(reason)


def android_jar():
    candidates = []
    for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        value = os.environ.get(key)
        if value:
            candidates.extend((Path(value) / "platforms").glob("android-*/android.jar"))
    candidates.extend(Path("/data/data/com.termux/files/home/android-sdk/platforms").glob(
        "android-*/android.jar"))
    require(candidates, "android_jar_missing")
    return sorted(candidates)[-1]


HARNESS = textwrap.dedent(r"""
    package com.solum.engine.runtime.assets;

    import java.io.ByteArrayInputStream;
    import java.io.File;
    import java.nio.charset.StandardCharsets;
    import java.nio.file.Files;
    import java.util.Arrays;
    import java.util.Collections;

    public final class SolumAssetRegistryHostTest {
        private static final class MemoryAtomicStore
                implements SolumAssetRegistryV1.AtomicStore {
            byte[] data;
            boolean failNext;
            int writes;
            @Override public boolean exists() { return data != null; }
            @Override public byte[] read() { return data.clone(); }
            @Override public void write(byte[] payload) throws Exception {
                if (failNext) {
                    failNext = false;
                    throw new Exception("INJECTED_ATOMIC_WRITE_FAILURE");
                }
                data = payload.clone();
                writes++;
            }
        }

        private static void check(boolean value, String reason) {
            if (!value) throw new AssertionError(reason);
        }

        private static ByteArrayInputStream bytes(String value) {
            return new ByteArrayInputStream(value.getBytes(StandardCharsets.UTF_8));
        }

        private static void dependencyClosureChecks() throws Exception {
            File root = Files.createTempDirectory("solum-dependency-").toFile();
            MemoryAtomicStore store = new MemoryAtomicStore();
            SolumAssetRegistryV1 registry = SolumAssetRegistryV1.open(root, store, 1024);
            SolumAssetRegistryV1.Entry texture = registry.importAsset(null,
                SolumAssetRegistryV1.AssetType.TEXTURE, "content://texture", "Texture", ".bin",
                bytes("texture"), Collections.emptyList(), null).entry;
            SolumAssetRegistryV1.Entry material = registry.importAsset(null,
                SolumAssetRegistryV1.AssetType.MATERIAL, "content://material", "Material", ".bin",
                bytes("material"), Arrays.asList(texture.assetId), null).entry;
            SolumAssetRegistryV1.Entry model = registry.importAsset(null,
                SolumAssetRegistryV1.AssetType.MODEL, "content://model", "Model", ".bin",
                bytes("model"), Arrays.asList(material.assetId), null).entry;
            long generation = registry.generation(); int writes = store.writes;
            SolumAssetRegistryV1.Receipt self = registry.importAsset(null,
                model.type, model.sourceLocator, model.displayName, ".bin", bytes("changed"),
                Arrays.asList(model.assetId), null);
            check(!self.accepted && registry.generation() == generation && store.writes == writes,
                "source_resolved_self_dependency_rejected_before_publish");
            check(!registry.importAsset(null, SolumAssetRegistryV1.AssetType.TEXTURE,
                model.sourceLocator, "Wrong type", ".bin", bytes("wrong"),
                Collections.emptyList(), null).accepted && store.writes == writes,
                "source_resolved_type_mismatch_rejected");
            SolumAssetRegistryV1.ClosureReceipt closure = registry.validateClosure(
                Arrays.asList(model.assetId, texture.assetId), true, 8, generation);
            check(closure.accepted && closure.checked.size() == 3 && store.writes == writes,
                "transitive_closure_unique_read_only");
            try { closure.checked.clear(); throw new AssertionError("mutable_closure"); }
            catch (UnsupportedOperationException expected) { }
            check(!registry.validateClosure(Arrays.asList(model.assetId), true, 1, generation).accepted,
                "closure_budget_not_pass");
            check(!registry.validateClosure(Arrays.asList(model.assetId), true, 8, generation - 1).accepted,
                "closure_stale_generation_rejected");
            check(!registry.validateClosure(Arrays.asList("../bad"), true, 8, generation).accepted,
                "closure_invalid_id_rejected");
            Files.write(new File(texture.derivedPath).toPath(), "TEXTURE".getBytes(StandardCharsets.UTF_8));
            SolumAssetRegistryV1.ClosureReceipt tampered = registry.validateClosure(
                Arrays.asList(model.assetId, "unknown"), true, 8, generation);
            check(!tampered.accepted && tampered.checked.size() == 4,
                "closure_finds_transitive_hash_failure_and_continues_independent_roots");
            check(registry.validate(model.assetId, true).state == SolumAssetRegistryV1.ValidationState.VALID,
                "valid_root_does_not_prove_dependency");
            check(registry.validateClosure(Arrays.asList(model.assetId), false, 8, generation).accepted,
                "hash_disabled_means_size_only");
            Files.delete(new File(texture.derivedPath).toPath());
            check(!registry.validateClosure(Arrays.asList(model.assetId), false, 8, generation).accepted,
                "missing_nested_payload_rejected");
            SolumAssetRegistryV1.Entry a = registry.importAsset(null,
                SolumAssetRegistryV1.AssetType.OTHER, "content://a", "A", ".bin",
                bytes("A"), Collections.emptyList(), null).entry;
            SolumAssetRegistryV1.Entry b = registry.importAsset(null,
                SolumAssetRegistryV1.AssetType.OTHER, "content://b", "B", ".bin",
                bytes("B"), Arrays.asList(a.assetId), null).entry;
            check(registry.importAsset(a.assetId, a.type, a.sourceLocator, a.displayName, ".bin",
                bytes("A"), Arrays.asList(b.assetId), null).accepted, "existing_cycle_policy_retained");
            SolumAssetRegistryV1.ClosureReceipt cyclic = registry.validateClosure(
                Arrays.asList(a.assetId), true, 8, registry.generation());
            check(cyclic.accepted && cyclic.checked.size() == 2
                && cyclic.diagnostic().contains("OWNER=SolumAssetRegistryV1"),
                "cyclic_closure_terminates_without_duplicate_checks");
            System.out.println("SOURCE_ALIAS_DEPENDENCY_GUARDS=PASS");
            System.out.println("ASSET_TRANSITIVE_CLOSURE=PASS");
        }

        private static void verifiedSmallPayloadChecks() throws Exception {
            File root = Files.createTempDirectory("solum-verified-bytes-").toFile();
            MemoryAtomicStore store = new MemoryAtomicStore();
            SolumAssetRegistryV1 registry = SolumAssetRegistryV1.open(root, store, 8192);
            byte[] original = "graph-source".getBytes(StandardCharsets.UTF_8);
            SolumAssetRegistryV1.Entry entry = registry.importAsset(null,
                SolumAssetRegistryV1.AssetType.OTHER, "content://gameplay", "Graph", ".sgame",
                new ByteArrayInputStream(original), Collections.emptyList(), null).entry;
            long generation = registry.generation(); int writes = store.writes;
            SolumAssetRegistryV1.SmallPayloadReceipt receipt =
                registry.readSmallPayload(entry.assetId, generation, original.length);
            check(receipt.accepted && receipt.byteCount() == original.length
                && receipt.registryGeneration == generation && receipt.entry.assetId.equals(entry.assetId),
                "verified_payload_identity_generation");
            check(Arrays.equals(receipt.copyBytes(), original), "exact_hash_verified_returned_bytes");
            byte[] editedCopy = receipt.copyBytes(); editedCopy[0] = '!';
            check(Arrays.equals(receipt.copyBytes(), original), "caller_cannot_mutate_owned_snapshot");
            check(!registry.readSmallPayload(entry.assetId, generation, original.length - 1).accepted,
                "payload_caller_budget_before_read");
            check(!registry.readSmallPayload(entry.assetId, generation, 0).accepted
                && !registry.readSmallPayload(entry.assetId, generation,
                    SolumAssetRegistryV1.MAX_SMALL_PAYLOAD_BYTES + 1).accepted,
                "payload_global_argument_budget");
            check(registry.readSmallPayload(entry.assetId, generation - 1, 32).reasonCode
                .equals("REGISTRY_GENERATION_CONFLICT"), "payload_no_implicit_generation_discovery");
            check(registry.readSmallPayload("../outside", generation, 32).reasonCode
                .equals("SMALL_PAYLOAD_ASSET_ID_INVALID"), "payload_id_is_not_a_filename");
            check(!registry.readSmallPayload(null, generation, 32).accepted,
                "payload_null_id_rejected");
            SolumAssetRegistryV1.SmallPayloadReceipt missing =
                registry.readSmallPayload("asset:missing", generation, 32);
            check(!missing.accepted && missing.byteCount() == 0 && missing.reasonCode.equals("ASSET_MISSING"),
                "missing_payload_not_empty_success");
            try { missing.copyBytes(); throw new AssertionError("rejected_payload_copy"); }
            catch (IllegalStateException expected) {
                check(expected.getMessage().contains("NO_PAYLOAD_RETURNED"), "payload_causal_rejection");
            }
            byte[] corrupt = original.clone(); corrupt[0] = '!';
            Files.write(new File(entry.derivedPath).toPath(), corrupt);
            check(registry.readSmallPayload(entry.assetId, generation, 32).reasonCode
                .equals("DERIVED_HASH_MISMATCH"), "same_size_corruption_never_returned");
            check(Arrays.equals(receipt.copyBytes(), original), "old_immutable_snapshot_survives_file_change");
            Files.write(new File(entry.derivedPath).toPath(), new byte[]{1});
            check(registry.readSmallPayload(entry.assetId, generation, 32).reasonCode
                .equals("DERIVED_SIZE_MISMATCH"), "payload_truncation_rejected");
            Files.delete(new File(entry.derivedPath).toPath());
            check(registry.readSmallPayload(entry.assetId, generation, 32).reasonCode
                .equals("DERIVED_MISSING"), "payload_missing_file_rejected");
            check(registry.generation() == generation && store.writes == writes,
                "all_payload_reads_leave_registry_unchanged");
            Files.write(new File(entry.derivedPath).toPath(), original);
            check(registry.rename(entry.assetId, "Changed Name").accepted, "payload_fixture_rename");
            check(!registry.readSmallPayload(entry.assetId, generation, 32).accepted
                && registry.readSmallPayload(entry.assetId, registry.generation(), 32).accepted,
                "payload_revision_refresh_required");
            check(!com.solum.engine.creator.SolumGameplayCore.available(), "host_has_no_creator_shared_library");
            long before = registry.generation(); int beforeWrites = store.writes;
            try {
                com.solum.engine.creator.SolumGameplayAssets.open(registry, entry.assetId, before);
                throw new AssertionError("native_unavailable_must_not_fake_open");
            } catch (IllegalStateException expected) {
                check(expected.getMessage().contains("NO_JAVA_VM"), "asset_loader_no_java_semantic_fallback");
            }
            check(registry.generation() == before && store.writes == beforeWrites,
                "unavailable_native_keeps_registry_and_source");
            System.out.println("VERIFIED_SMALL_PAYLOAD_SNAPSHOT=PASS");
            System.out.println("GAMEPLAY_ASSET_LOADER_UNAVAILABLE_FAIL_CLOSED=PASS");
            System.out.println("GAMEPLAY_ASSET_ANDROID_NATIVE_OPEN=UNAVAILABLE_NOT_LINKED");
        }

        public static void main(String[] args) throws Exception {
            verifiedSmallPayloadChecks();
            dependencyClosureChecks();
            File root = Files.createTempDirectory("solum-asset-registry-").toFile();
            MemoryAtomicStore store = new MemoryAtomicStore();
            SolumAssetRegistryV1 registry = SolumAssetRegistryV1.open(
                root, store, 1024L * 1024L);
            check(registry.size() == 0 && registry.generation() == 0L,
                "empty_registry");

            SolumAssetRegistryV1.Receipt first = registry.importAsset(
                null, SolumAssetRegistryV1.AssetType.MODEL,
                "content://source/folder/hero.glb", "Hero Model", ".glb",
                bytes("payload-v1"), Collections.emptyList(),
                SolumAssetRegistryV1.ThumbnailMetadata.NONE);
            check(first.accepted && first.changed
                    && "IMPORT_COMMITTED".equals(first.reasonCode), "initial_import");
            String sceneAssetRef = first.entry.assetId;
            String firstPayload = first.entry.derivedPath;
            check(new File(firstPayload).isFile(), "first_payload_published");
            check(registry.validate(sceneAssetRef, true).state
                    == SolumAssetRegistryV1.ValidationState.VALID,
                "initial_hash_validation");

            SolumAssetRegistryV1.Receipt renamed = registry.rename(
                sceneAssetRef, "Hero Display Renamed");
            check(renamed.accepted && sceneAssetRef.equals(renamed.entry.assetId),
                "display_rename_keeps_asset_id");
            SolumAssetRegistryV1.Receipt moved = registry.relocateSource(
                sceneAssetRef, "content://new/folder/hero_renamed.glb", null);
            check(moved.accepted && sceneAssetRef.equals(moved.entry.assetId)
                    && moved.entry.derivedPath.equals(firstPayload),
                "source_move_keeps_identity_and_payload");

            SolumAssetRegistryV1.Receipt reimported = registry.importAsset(
                sceneAssetRef, SolumAssetRegistryV1.AssetType.MODEL,
                "content://new/folder/hero_renamed.glb", "Hero Display Renamed", ".glb",
                bytes("payload-v2-with-change"), Collections.emptyList(),
                new SolumAssetRegistryV1.ThumbnailMetadata(
                    "thumbs/hero.webp", "sha256:"
                        + "1".repeat(64), 2L));
            check(reimported.accepted && sceneAssetRef.equals(reimported.entry.assetId),
                "reimport_keeps_asset_id");
            check(!reimported.entry.derivedPath.equals(firstPayload)
                    && new File(reimported.entry.derivedPath).isFile(),
                "reimport_content_address_changed");
            check(!new File(firstPayload).exists(), "old_payload_pruned_after_commit");
            check(registry.find(sceneAssetRef).derivedPath.equals(
                    reimported.entry.derivedPath),
                "scene_reference_resolves_after_move_rename_reimport");

            SolumAssetRegistryV1 reopened = SolumAssetRegistryV1.open(
                root, store, 1024L * 1024L);
            check(reopened.size() == 1 && reopened.find(sceneAssetRef) != null
                    && reopened.find(sceneAssetRef).derivedPath.equals(
                        reimported.entry.derivedPath),
                "versioned_snapshot_reopen");
            String serialized = new String(store.data, StandardCharsets.UTF_8);
            check(serialized.contains("schemaVersion=1")
                    && serialized.contains("asset." + sceneAssetRef + ".dependencies="),
                "schema_and_dependency_contract_persisted");

            long noChangeGeneration = reopened.generation();
            SolumAssetRegistryV1.Receipt noChange = reopened.importAsset(
                sceneAssetRef, SolumAssetRegistryV1.AssetType.MODEL,
                "content://new/folder/hero_renamed.glb", "Hero Display Renamed", ".glb",
                bytes("payload-v2-with-change"), Collections.emptyList(), null);
            check(noChange.accepted && !noChange.changed
                    && "NO_CHANGE".equals(noChange.reasonCode)
                    && reopened.generation() == noChangeGeneration,
                "unchanged_startup_scan_does_not_republish");

            long stableGeneration = reopened.generation();
            String stablePath = reopened.find(sceneAssetRef).derivedPath;
            String stableHash = reopened.find(sceneAssetRef).derivedSha256;
            store.failNext = true;
            SolumAssetRegistryV1.Receipt rejected = reopened.importAsset(
                sceneAssetRef, SolumAssetRegistryV1.AssetType.MODEL,
                "content://new/folder/hero_renamed.glb", "Broken Reimport", ".glb",
                bytes("payload-v3-must-not-publish"), Collections.emptyList(), null);
            check(!rejected.accepted
                    && "IMPORT_TRANSACTION_REJECTED".equals(rejected.reasonCode),
                "failed_atomic_write_rejected");
            check(reopened.generation() == stableGeneration
                    && reopened.find(sceneAssetRef).derivedPath.equals(stablePath)
                    && reopened.find(sceneAssetRef).derivedSha256.equals(stableHash)
                    && new File(stablePath).isFile(),
                "failed_reimport_preserves_last_known_good");

            SolumAssetRegistryV1.Receipt missingDependency = reopened.importAsset(
                null, SolumAssetRegistryV1.AssetType.MATERIAL,
                "content://source/mat.json", "Material", ".json", bytes("material"),
                Arrays.asList("missing-dependency"), null);
            check(!missingDependency.accepted
                    && reopened.generation() == stableGeneration,
                "missing_dependency_fail_closed_before_publish");

            Files.write(new File(stablePath).toPath(),
                "tampered".getBytes(StandardCharsets.UTF_8));
            check(reopened.validate(sceneAssetRef, true).state
                    != SolumAssetRegistryV1.ValidationState.VALID,
                "tampered_derived_rejected");

            System.out.println("NODE07_ASSET_REGISTRY=PASS");
            System.out.println("STABLE_ASSET_ID=PASS");
            System.out.println("MOVE_RENAME_REIMPORT_IDENTITY=PASS");
            System.out.println("ATOMIC_LAST_KNOWN_GOOD=PASS");
            System.out.println("DEPENDENCY_VALIDATION=PASS");
            System.out.println("DERIVED_HASH_VALIDATION=PASS");
            System.out.println("SCENE_REFERENCE_RESOLUTION=PASS");
        }
    }
""")


with tempfile.TemporaryDirectory(prefix="solum-node07-host-") as temp:
    temp_path = Path(temp)
    harness = temp_path / "SolumAssetRegistryHostTest.java"
    harness.write_text(HARNESS)
    jar = android_jar()
    subprocess.run([
        "javac", "-source", "11", "-target", "11", "-proc:none",
        "-cp", str(jar), "-d", str(temp_path), str(REGISTRY),
        str(JAVA / "creator/SolumGameplayCore.java"), str(JAVA / "creator/SolumGameplayAssets.java"), str(harness),
    ], check=True)
    executed = subprocess.run([
        shutil.which("java") or "java", "-Djava.library.path=" + str(temp_path),
        "-Djava.io.tmpdir=" + str(temp_path), "-cp", f"{temp_path}:{jar}",
        "com.solum.engine.runtime.assets.SolumAssetRegistryHostTest",
    ], check=True, capture_output=True, text=True)
    print(executed.stdout, end='')

activity = (JAVA / "FilamentGlbPreviewActivity.java").read_text()
for needle in (
        "SolumAssetRegistryV1.openAndroid(",
        "registry.importAsset(",
        "PREF_ACTIVE_MODEL_ASSET_ID",
        "PREF_ACTIVE_IBL_ASSET_ID",
        'json.put("activeModelAssetId", activeModelAssetId)',
        'json.put("activeIblAssetId", activeIblAssetId)',
        "resolveRegisteredAsset(",
        'action=SOURCE_FALLBACK',
):
    require(needle in activity, "activity_registry_adapter:" + needle)

model_import = activity[activity.index("private void importModelFromUri"):
                        activity.index("private void importIblFromUri")]
ibl_import = activity[activity.index("private void importIblFromUri"):
                      activity.index("private void scanDownloadForAssets")]
require("copyUriToAssetFile(" not in model_import, "model_parallel_path_still_active")
require("copyUriToAssetFile(" not in ibl_import, "ibl_parallel_path_still_active")
print("NODE07_ACTIVITY_ADAPTER=PASS")
print("NODE07_NO_PARALLEL_PICKER_IMPORT=PASS")
evidence = ROOT / '_work/creator_core_checks/assets'
evidence.mkdir(parents=True, exist_ok=True)
(evidence / 'stdout.txt').write_text(executed.stdout)
sources = [Path(__file__).resolve(), REGISTRY, JAVA / 'creator/SolumGameplayCore.java',
           JAVA / 'creator/SolumGameplayAssets.java']
(evidence / 'receipt.json').write_text(json.dumps(dict(owner='AssetRegistry', status='PASS',
    checks=[line.split('=')[0] for line in executed.stdout.splitlines() if line.endswith('=PASS')],
    source_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
    apk_build=False, native_graph_asset_open='UNAVAILABLE_NOT_LINKED'), indent=2) + '\n')
