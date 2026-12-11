#!/usr/bin/env python3
"""Executable host contract for Node08 Content Browser V1 core ownership."""

import os
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "apps/engine/src/main/java/com/solum/engine"
REGISTRY = JAVA / "runtime/assets/SolumAssetRegistryV1.java"
BROWSER = JAVA / "editor/SolumContentBrowserV1.java"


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
    package com.solum.engine.editor;

    import com.solum.engine.runtime.assets.SolumAssetRegistryV1;
    import java.io.ByteArrayInputStream;
    import java.io.File;
    import java.nio.charset.StandardCharsets;
    import java.nio.file.Files;
    import java.util.Arrays;
    import java.util.Collections;
    import java.util.List;

    public final class SolumContentBrowserHostTest {
        private static final class Store implements SolumAssetRegistryV1.AtomicStore {
            byte[] bytes;
            @Override public boolean exists() { return bytes != null; }
            @Override public byte[] read() { return bytes.clone(); }
            @Override public void write(byte[] value) { bytes = value.clone(); }
        }
        private static final class Metadata
                implements SolumContentBrowserV1.ProjectMetadata {
            String modelId;
            @Override public List<String> tags(String assetId) {
                return assetId.equals(modelId)
                    ? Arrays.asList("Hero", " Gameplay ", "hero")
                    : Collections.singletonList("surface");
            }
            @Override public List<String> usedBy(String assetId) {
                return assetId.equals(modelId)
                    ? Arrays.asList("scene:coliseum", "fixture:hero_spawn")
                    : Collections.emptyList();
            }
        }
        private static final class Placement
                implements SolumContentBrowserV1.PlacementHost {
            int calls;
            String assetId;
            @Override public boolean supports(SolumAssetRegistryV1.AssetType type) {
                return type == SolumAssetRegistryV1.AssetType.MODEL;
            }
            @Override public SolumContentBrowserV1.PlacementActual place(
                    String requestId, String assetId,
                    SolumAssetRegistryV1.AssetType type, String path) {
                calls++;
                this.assetId = assetId;
                return new SolumContentBrowserV1.PlacementActual(
                    path.endsWith(".glb"), "CANONICAL_SCENE_RECEIPT", "entity:placed:1");
            }
        }
        private static void check(boolean value, String reason) {
            if (!value) throw new AssertionError(reason);
        }
        private static ByteArrayInputStream bytes(String value) {
            return new ByteArrayInputStream(value.getBytes(StandardCharsets.UTF_8));
        }
        public static void main(String[] args) throws Exception {
            File root = Files.createTempDirectory("solum-node08-").toFile();
            Store store = new Store();
            SolumAssetRegistryV1 registry = SolumAssetRegistryV1.open(
                root, store, 1024L * 1024L);
            SolumAssetRegistryV1.Entry texture = registry.importAsset(null,
                SolumAssetRegistryV1.AssetType.TEXTURE, "content://tex/hero.png",
                "Hero Surface", ".png", bytes("texture"), Collections.emptyList(),
                null).entry;
            SolumAssetRegistryV1.Entry model = registry.importAsset(null,
                SolumAssetRegistryV1.AssetType.MODEL, "content://model/hero.glb",
                "Hero Model", ".glb", bytes("model"),
                Collections.singletonList(texture.assetId),
                new SolumAssetRegistryV1.ThumbnailMetadata(
                    "thumbs/hero.webp", "sha256:" + "1".repeat(64), 1L)).entry;
            Metadata metadata = new Metadata(); metadata.modelId = model.assetId;
            Placement placement = new Placement();
            SolumContentBrowserV1 browser = new SolumContentBrowserV1(
                registry, metadata, placement);

            SolumContentBrowserV1.QueryResult all = browser.query(
                SolumContentBrowserV1.Query.all(), true);
            check(all.totalRegistryItems == 2 && all.matchedItems == 2
                    && !all.truncated, "all_query");
            SolumContentBrowserV1.Query query = new SolumContentBrowserV1.Query(
                "hero model", "/Model", SolumAssetRegistryV1.AssetType.MODEL,
                SolumAssetRegistryV1.ValidationState.VALID,
                Arrays.asList("gameplay", "hero"),
                SolumContentBrowserV1.Sort.NAME_ASC, 10);
            SolumContentBrowserV1.QueryResult found = browser.query(query, true);
            check(found.items.size() == 1 && found.items.get(0).assetId.equals(model.assetId)
                    && found.items.get(0).usedBy.size() == 2
                    && found.items.get(0).dependencies.equals(
                        Collections.singletonList(texture.assetId))
                    && found.items.get(0).thumbnailState
                        == SolumContentBrowserV1.ThumbnailState.DECLARED,
                "search_filter_tag_dependency_thumbnail");

            String stableId = model.assetId;
            SolumContentBrowserV1.OperationReceipt renamed = browser.rename(
                stableId, "Hero Display Renamed");
            check(renamed.accepted && renamed.changed && stableId.equals(renamed.assetId),
                "rename_keeps_identity");
            SolumContentBrowserV1.OperationReceipt placed = browser.place(
                "place-request-1", stableId);
            check(placed.accepted && "entity:placed:1".equals(placed.entityId)
                    && placement.calls == 1 && stableId.equals(placement.assetId),
                "canonical_placement_receipt");
            check(!browser.place("place-texture", texture.assetId).accepted
                    && placement.calls == 1, "unsupported_place_no_scene_mutation");

            SolumAssetRegistryV1 reopened = SolumAssetRegistryV1.open(
                root, store, 1024L * 1024L);
            SolumContentBrowserV1 reopenedBrowser = new SolumContentBrowserV1(
                reopened, metadata, placement);
            SolumContentBrowserV1.QueryResult reopenedResult = reopenedBrowser.query(
                new SolumContentBrowserV1.Query("renamed", "/Model", null,
                    SolumAssetRegistryV1.ValidationState.VALID,
                    Collections.emptyList(), SolumContentBrowserV1.Sort.NAME_ASC, 10), true);
            check(reopenedResult.items.size() == 1
                    && reopenedResult.items.get(0).assetId.equals(stableId),
                "reopen_search_stable_id");

            Files.write(new File(reopened.find(stableId).derivedPath).toPath(),
                "broken".getBytes(StandardCharsets.UTF_8));
            SolumContentBrowserV1.QueryResult broken = reopenedBrowser.query(
                new SolumContentBrowserV1.Query("", "/Model", null,
                    SolumAssetRegistryV1.ValidationState.DERIVED_SIZE_MISMATCH,
                    Collections.emptyList(), null, 10), false);
            check(broken.items.size() == 1 && broken.items.get(0).assetId.equals(stableId),
                "broken_state_visible");
            check(!reopenedBrowser.place("place-broken", stableId).accepted
                    && placement.calls == 1, "broken_asset_no_scene_mutation");

            System.out.println("NODE08_CONTENT_BROWSER_CORE=PASS");
            System.out.println("SEARCH_FILTER_TAG_STATUS=PASS");
            System.out.println("DEPENDENCY_USED_BY=PASS");
            System.out.println("RENAME_REOPEN_STABLE_ID=PASS");
            System.out.println("CANONICAL_PLACEMENT_BOUNDARY=PASS");
            System.out.println("BROKEN_ASSET_FAIL_CLOSED=PASS");
        }
    }
""")


with tempfile.TemporaryDirectory(prefix="solum-node08-host-") as temp:
    temp_path = Path(temp)
    harness = temp_path / "SolumContentBrowserHostTest.java"
    harness.write_text(HARNESS)
    jar = android_jar()
    subprocess.run([
        "javac", "-source", "11", "-target", "11", "-proc:none",
        "-cp", str(jar), "-d", str(temp_path),
        str(REGISTRY), str(BROWSER), str(harness),
    ], check=True)
    subprocess.run([
        shutil.which("java") or "java", "-cp", f"{temp_path}:{jar}",
        "com.solum.engine.editor.SolumContentBrowserHostTest",
    ], check=True)

source = BROWSER.read_text()
require("registry.importAsset(" not in source, "browser_must_not_import")
require("Material.Builder" not in source and "RenderableManager" not in source,
        "browser_must_not_write_renderer")
require("placementHost.place(" in source and "registry.validate(assetId, true)" in source,
        "canonical_validated_placement_boundary_missing")
