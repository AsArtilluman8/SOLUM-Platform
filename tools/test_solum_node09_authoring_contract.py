#!/usr/bin/env python3
"""Executable host proof for Node09 typed authoring operation boundary."""

import os
import shutil
import subprocess
import tempfile
import textwrap
import base64
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "apps/engine/src/main/java/com/solum/engine"
SOURCES = [
    JAVA / "runtime/assets/SolumAssetRegistryV1.java",
    JAVA / "runtime/locomotion/SolumTraversalObstacle.java",
    JAVA / "physics/SolumPhysicsDocumentOwner.java",
    JAVA / "coliseum/SolumColiseumController.java",
    JAVA / "editor/SolumContentBrowserV1.java",
    JAVA / "editor/SolumAuthoringOperationV1.java",
    JAVA / "editor/SolumAuthoringAdaptersV1.java",
    JAVA / "editor/SolumAuthoringWireV1.java",
    JAVA / "editor/SolumAuthoringLocalBridgeV1.java",
]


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
    package com.solum.engine.coliseum;

    import com.solum.engine.editor.SolumAuthoringAdaptersV1;
    import com.solum.engine.editor.SolumAuthoringOperationV1;
    import com.solum.engine.editor.SolumContentBrowserV1;
    import com.solum.engine.editor.SolumAuthoringWireV1;
    import com.solum.engine.runtime.assets.SolumAssetRegistryV1;
    import java.io.ByteArrayInputStream;
    import java.io.File;
    import java.lang.reflect.Field;
    import java.nio.charset.StandardCharsets;
    import java.nio.file.Files;
    import java.util.Collections;
    import java.util.LinkedHashMap;
    import java.util.LinkedHashSet;

    public final class SolumAuthoringOperationHostTest {
        private static final class Sink implements SolumColiseumController.TransformSink {
            int applies;
            @Override public boolean apply(String fixtureId, int entity,
                    SolumColiseumController.Transform local,
                    SolumColiseumController.Transform world) {
                applies++;
                return true;
            }
            @Override public void selectionChanged(SolumColiseumController.Fixture fixture) { }
        }
        private static final class Store implements SolumAssetRegistryV1.AtomicStore {
            byte[] bytes;
            boolean failNext;
            @Override public boolean exists() { return bytes != null; }
            @Override public byte[] read() { return bytes.clone(); }
            @Override public void write(byte[] value) {
                if (failNext) { failNext = false; throw new IllegalStateException("WRITE_INJECTED"); }
                bytes = value.clone();
            }
        }
        private static final class Placement implements SolumContentBrowserV1.PlacementHost {
            int calls;
            @Override public boolean supports(SolumAssetRegistryV1.AssetType type) {
                return type == SolumAssetRegistryV1.AssetType.MODEL;
            }
            @Override public SolumContentBrowserV1.PlacementActual place(String requestId,
                    String assetId, SolumAssetRegistryV1.AssetType type, String path) {
                calls++;
                return new SolumContentBrowserV1.PlacementActual(
                    true, "DOCUMENT_ENTITY_CREATED", "entity:asset:stable-1", 8L, 9L);
            }
        }
        private static void check(boolean value, String reason) {
            if (!value) throw new AssertionError(reason);
        }
        @SuppressWarnings("unchecked")
        private static void addFixture(SolumColiseumController owner, String id, int entity)
                throws Exception {
            SolumColiseumController.Module module = new SolumColiseumController.Module(
                "MODULE_" + id, "STAND", 1f, 1f, 1f);
            SolumColiseumController.Fixture fixture = new SolumColiseumController.Fixture(
                id, "NODE_" + id, "LAB_HUB", module, "", true, false,
                SolumColiseumController.BodyMotion.STATIC,
                SolumColiseumController.CollisionRole.SOLID,
                1, -1, "NONE", new SolumColiseumController.Transform(
                    0f, 0f, 0f, 0f, 0f, 0f, 1f, 1f, 1f));
            Field field = SolumColiseumController.class.getDeclaredField("fixtures");
            field.setAccessible(true);
            ((LinkedHashMap<String, SolumColiseumController.Fixture>) field.get(owner))
                .put(id, fixture);
            check(owner.bindEntity(id, entity), "fixture_bind");
        }
        private static SolumAuthoringOperationV1.Authority editor(boolean readOnly) {
            LinkedHashSet<String> permissions = new LinkedHashSet<>();
            permissions.add(SolumAuthoringAdaptersV1.PERMISSION_SCENE_EDIT);
            return new SolumAuthoringOperationV1.Authority(
                readOnly ? "viewer" : "editor", readOnly, permissions);
        }
        private static LinkedHashMap<String, SolumAuthoringOperationV1.Value> transform(
                float x) {
            LinkedHashMap<String, SolumAuthoringOperationV1.Value> out = new LinkedHashMap<>();
            out.put("entityId", SolumAuthoringOperationV1.Value.entityId("FIXTURE"));
            out.put("position", SolumAuthoringOperationV1.Value.float3(x, 0f, 0f));
            out.put("rotation", SolumAuthoringOperationV1.Value.float3(0f, 0f, 0f));
            out.put("scale", SolumAuthoringOperationV1.Value.float3(1f, 1f, 1f));
            return out;
        }
        private static void wireText(java.io.DataOutputStream out, String value) throws Exception {
            byte[] bytes = value.getBytes(StandardCharsets.UTF_8);
            out.writeInt(bytes.length); out.write(bytes);
        }
        private static byte[] renameWire(String assetId, long generation) throws Exception {
            java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
            java.io.DataOutputStream out = new java.io.DataOutputStream(bytes);
            out.writeInt(SolumAuthoringWireV1.MAGIC); out.writeByte(2);
            wireText(out, "wire-rename"); wireText(out, "asset.rename/v1");
            out.writeLong(generation); out.writeInt(2);
            wireText(out, "assetId"); wireText(out, "ASSET_ID"); wireText(out, assetId);
            wireText(out, "displayName"); wireText(out, "STRING"); wireText(out, "Wire Name");
            return bytes.toByteArray();
        }
        private static void testAssetList(SolumAuthoringOperationV1.Authority viewer) throws Exception {
            Store store = new Store();
            File root = Files.createTempDirectory("solum-list-").toFile();
            SolumAssetRegistryV1 registry = SolumAssetRegistryV1.open(root, store, 1024);
            check(registry.list("ALL", "*", 8, "NONE", 0).items.isEmpty(), "empty_list");
            for (int index = 0; index < 19; index++) {
                check(registry.importAsset(null, index % 2 == 0
                    ? SolumAssetRegistryV1.AssetType.MODEL : SolumAssetRegistryV1.AssetType.TEXTURE,
                    "content://list/" + index, "Модель " + index, ".bin",
                    new ByteArrayInputStream(new byte[]{(byte) index}),
                    Collections.emptyList(), null).accepted, "list_fixture_import");
            }
            long generation = registry.generation();
            byte[] persisted = store.bytes.clone();
            java.util.List<String> expected = new java.util.ArrayList<>();
            for (SolumAssetRegistryV1.Entry entry : registry.entries()) expected.add(entry.assetId);
            Collections.sort(expected);
            for (int limit = 1; limit <= 8; limit++) {
                java.util.List<String> visited = new java.util.ArrayList<>();
                String cursor = "NONE";
                do {
                    SolumAssetRegistryV1.Page page = registry.list("ALL", "*", limit, cursor, generation);
                    check(page.accepted && page.generation == generation
                        && page.items.size() <= limit, "list_page_bounds");
                    for (SolumAssetRegistryV1.Entry entry : page.items) visited.add(entry.assetId);
                    cursor = page.nextCursor;
                    check(visited.size() <= 19, "list_termination");
                } while (!"NONE".equals(cursor));
                check(visited.equals(expected), "list_complete_sorted_unique_" + limit);
            }
            SolumAssetRegistryV1.Page page = registry.list("ALL", "*", 8, "NONE", 0);
            try { page.items.clear(); throw new AssertionError("mutable_page"); }
            catch (UnsupportedOperationException expectedError) { }
            check(registry.list("MODEL", "МОДЕЛЬ", 8, "NONE", generation).items.size() == 8,
                "unicode_type_filter");
            check(registry.list("TEXTURE", "МОДЕЛЬ 18", 8, "NONE", generation).items.isEmpty(),
                "combined_filters");
            check(registry.list("ALL", expected.get(0), 8, "NONE", generation).items.size() == 1,
                "id_filter");
            check(!registry.list("ALL", "other", 8, page.nextCursor, generation).accepted,
                "cursor_query_binding");
            check(!registry.list("MODEL", "*", 8, page.nextCursor, generation).accepted,
                "cursor_type_binding");
            for (String bad : new String[]{"bad", "v1/no/ALL/2a/id", "v1/1/ALL/2a/missing"})
                check(!registry.list("ALL", "*", 8, bad, generation).accepted, "bad_cursor");
            check(!registry.list("ALL", "*", 0, "NONE", 0).accepted
                && !registry.list("BAD", "*", 8, "NONE", 0).accepted
                && !registry.list("ALL", "*", 9, "NONE", 0).accepted, "list_bad_inputs");
            check(java.util.Arrays.equals(persisted, store.bytes)
                && generation == registry.generation(), "list_no_persistence_mutation");
            check(SolumAssetRegistryV1.open(root, store, 1024).list("ALL", "*", 8,
                page.nextCursor, generation).accepted, "cursor_reopen_same_snapshot");
            SolumAssetRegistryV1.Entry first = page.items.get(0);
            registry.rename(first.assetId, first.displayName, generation);
            check(registry.list("ALL", "*", 8, page.nextCursor, generation).accepted,
                "noop_preserves_cursor");
            store.failNext = true;
            check(!registry.rename(first.assetId, "Failure", generation).accepted
                && registry.list("ALL", "*", 8, page.nextCursor, generation).accepted,
                "failed_write_preserves_cursor");
            registry.rename(first.assetId, "Changed", generation);
            SolumAssetRegistryV1.Page stale = registry.list("ALL", "*", 8, page.nextCursor, generation);
            check(!stale.accepted && stale.items.isEmpty()
                && stale.reasonCode.equals("REGISTRY_GENERATION_CONFLICT"), "stale_cursor_fail_closed");
            check(!registry.list("ALL", "*", 8, "NONE", generation).accepted,
                "first_page_explicit_generation_checked");
            SolumAuthoringOperationV1.Dispatcher dispatcher = new SolumAuthoringOperationV1.Dispatcher();
            SolumAuthoringAdaptersV1.registerAssets(dispatcher, registry);
            LinkedHashMap<String, SolumAuthoringOperationV1.Value> args = new LinkedHashMap<>();
            args.put("assetType", SolumAuthoringOperationV1.Value.string("ALL"));
            args.put("query", SolumAuthoringOperationV1.Value.string("*"));
            args.put("limit", SolumAuthoringOperationV1.Value.number(8));
            args.put("cursor", SolumAuthoringOperationV1.Value.string("NONE"));
            SolumAuthoringOperationV1.Receipt receipt = dispatcher.execute(new SolumAuthoringOperationV1.Request(
                "list-valid", SolumAuthoringAdaptersV1.ASSET_LIST, 0, viewer, args));
            check(receipt.accepted && !receipt.changed && receipt.actualValues.size() == 44
                && receipt.actualValues.get("hasMore").bool(), "typed_list_readonly_bounded");
            check(!dispatcher.execute(new SolumAuthoringOperationV1.Request("list-denied",
                SolumAuthoringAdaptersV1.ASSET_LIST, 0, editor(false), args)).accepted,
                "list_permission_checked");
            for (float limit : new float[]{0, 9, 1.5f, Float.MAX_VALUE}) {
                args.put("limit", SolumAuthoringOperationV1.Value.number(limit));
                check(!dispatcher.execute(new SolumAuthoringOperationV1.Request("list-bad-" + limit,
                    SolumAuthoringAdaptersV1.ASSET_LIST, 0, viewer, args)).accepted,
                    "typed_list_limit_rejected");
            }
            java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
            java.io.DataOutputStream out = new java.io.DataOutputStream(bytes);
            out.writeInt(SolumAuthoringWireV1.MAGIC); out.writeByte(2);
            wireText(out, "list-wire"); wireText(out, "asset.list/v1"); out.writeLong(0); out.writeInt(4);
            for (String[] pair : new String[][]{{"assetType", "ALL"}, {"query", "*"}, {"cursor", "NONE"}}) {
                wireText(out, pair[0]); wireText(out, "STRING"); wireText(out, pair[1]);
            }
            wireText(out, "limit"); wireText(out, "FLOAT"); out.writeFloat(8);
            byte[] response = SolumAuthoringWireV1.handle(bytes.toByteArray(), dispatcher, viewer);
            check(response[4] == 2 && response.length < SolumAuthoringWireV1.MAX_FRAME, "list_wire_bounds");
            System.out.println("WIRE_ASSET_LIST=" + java.util.Base64.getEncoder().encodeToString(response));
            System.out.println("ASSET_LIST_FILTER_PAGING_GENERATION=PASS");
        }
        private static void testSceneDocuments() throws Exception {
            SolumColiseumController owner = new SolumColiseumController();
            owner.attach(new Sink(), null); addFixture(owner, "DOC_FIXTURE", 21);
            File file = new File(Files.createTempDirectory("solum-doc-adapter-").toFile(), "layout.json");
            SolumAuthoringOperationV1.Dispatcher d = new SolumAuthoringOperationV1.Dispatcher();
            SolumAuthoringAdaptersV1.registerColiseumDocument(d, owner, file);
            SolumAuthoringOperationV1.Authority writer = new SolumAuthoringOperationV1.Authority(
                "doc-writer", false, new LinkedHashSet<>(java.util.Arrays.asList(
                    SolumAuthoringAdaptersV1.PERMISSION_DOCUMENT_READ,
                    SolumAuthoringAdaptersV1.PERMISSION_DOCUMENT_WRITE)));
            SolumAuthoringOperationV1.Authority viewer = new SolumAuthoringOperationV1.Authority(
                "doc-viewer", true, writer.permissions);
            check(d.registeredCount() == 3 && d.catalog(writer).size() == 3
                && d.catalog(viewer).size() == 1, "document_catalog_permission_readonly");
            SolumColiseumController.Readback initial = owner.readback();
            SolumAuthoringOperationV1.Receipt inspected = d.execute(new SolumAuthoringOperationV1.Request(
                "doc-inspect", SolumAuthoringAdaptersV1.DOCUMENT_INSPECT, 0, viewer, Collections.emptyMap()));
            check(inspected.accepted && !inspected.changed && "NONE".equals(inspected.entityId)
                && initial.documentId.equals(inspected.actualValues.get("documentId").text())
                && inspected.revisionAfter == initial.revision
                && SolumColiseumController.DOCUMENT_SCHEMA.equals(inspected.actualValues.get("schema").text()),
                "document_real_owner_readback_not_scene_identity");
            LinkedHashMap<String, SolumAuthoringOperationV1.Value> arguments = new LinkedHashMap<>();
            arguments.put("documentId", SolumAuthoringOperationV1.Value.string(initial.documentId));
            SolumAuthoringOperationV1.Receipt denied = d.execute(new SolumAuthoringOperationV1.Request(
                "doc-readonly", SolumAuthoringAdaptersV1.DOCUMENT_SAVE, initial.revision, viewer, arguments));
            check(!denied.accepted && !file.exists(), "document_readonly_no_io");
            check(!d.execute(new SolumAuthoringOperationV1.Request("doc-denied",
                SolumAuthoringAdaptersV1.DOCUMENT_SAVE, initial.revision, editor(false), arguments)).accepted,
                "scene_edit_does_not_implicitly_grant_document_write");
            arguments.put("documentId", SolumAuthoringOperationV1.Value.string("other-document"));
            SolumAuthoringOperationV1.Receipt wrongId = d.execute(new SolumAuthoringOperationV1.Request(
                "doc-target", SolumAuthoringAdaptersV1.DOCUMENT_SAVE, initial.revision, writer, arguments));
            check(!wrongId.accepted && "SCENE_DOCUMENT_ID_CONFLICT".equals(wrongId.reasonCode)
                && owner.readback().status.equals(initial.status), "document_identity_guard_before_owner_io");
            arguments.put("documentId", SolumAuthoringOperationV1.Value.string(initial.documentId));
            SolumAuthoringOperationV1.Receipt stale = d.execute(new SolumAuthoringOperationV1.Request(
                "doc-stale", SolumAuthoringAdaptersV1.DOCUMENT_SAVE, initial.revision+1, writer, arguments));
            check(!stale.accepted && "SCENE_DOCUMENT_OWNER_REVISION_CONFLICT".equals(stale.reasonCode)
                && !file.exists(), "document_owner_revision_guard");
            arguments.put("path", SolumAuthoringOperationV1.Value.string("untrusted.json"));
            check(!d.execute(new SolumAuthoringOperationV1.Request("doc-path",
                SolumAuthoringAdaptersV1.DOCUMENT_SAVE, initial.revision, writer, arguments)).accepted,
                "document_client_path_not_allowed");
            arguments.remove("path");
            check(owner.selectFixture("DOC_FIXTURE") && owner.beginDrag(), "document_preview_fixture");
            SolumAuthoringOperationV1.Request savePreview = new SolumAuthoringOperationV1.Request(
                "doc-preview-save", SolumAuthoringAdaptersV1.DOCUMENT_SAVE,
                owner.readback().revision, writer, arguments);
            SolumAuthoringOperationV1.Receipt blocked = d.execute(savePreview);
            check(!blocked.accepted && blocked.revisionBefore == -1 && blocked.revisionAfter == -1
                && blocked.actualValues.get("ownerStatus").text().contains("ACTIVE_PREVIEW")
                && !file.exists(), "document_actual_owner_preview_rejection_not_fake_rollback");
            check(d.execute(savePreview).duplicate, "document_rejection_dedup");
            check(owner.cancelDrag(), "document_preview_cancel");
            long documentRevisionBeforeMode = owner.readback().documentRevision;
            check(owner.setEditorMode(SolumColiseumController.EditorMode.PLAY)
                && owner.setEditorMode(SolumColiseumController.EditorMode.EDIT)
                && owner.readback().documentRevision == documentRevisionBeforeMode,
                "mode_changes_owner_revision_not_document_revision");
            check(owner.applyTransformCommand(new SolumColiseumController.TransformCommand(
                "doc-dirty-transform", "DOC_FIXTURE", owner.readback().revision,
                new SolumColiseumController.Transform(1,0,0,0,0,0,1,1,1))).accepted,
                "document_dirty_real_transform");
            SolumColiseumController.Readback dirty = owner.readback();
            check(dirty.dirty && dirty.revision != dirty.documentRevision, "document_revision_domains_distinct");
            SolumAuthoringOperationV1.Receipt wrongDomain = d.execute(new SolumAuthoringOperationV1.Request(
                "doc-wrong-revision-domain", SolumAuthoringAdaptersV1.DOCUMENT_SAVE,
                dirty.documentRevision, writer, arguments));
            check(!wrongDomain.accepted
                && wrongDomain.reasonCode.equals("SCENE_DOCUMENT_OWNER_REVISION_CONFLICT")
                && !file.exists(), "document_revision_not_accepted_as_owner_revision");
            arguments.put("discardChanges", SolumAuthoringOperationV1.Value.bool(false));
            SolumAuthoringOperationV1.Receipt dirtyBlocked = d.execute(new SolumAuthoringOperationV1.Request(
                "doc-dirty-reload", SolumAuthoringAdaptersV1.DOCUMENT_RELOAD, dirty.revision, writer, arguments));
            check(!dirtyBlocked.accepted && dirtyBlocked.reasonCode.equals("SCENE_DOCUMENT_DIRTY_DISCARD_REQUIRED")
                && owner.readback().status.equals(dirty.status), "document_dirty_guard_before_reload");
            arguments.put("discardChanges", SolumAuthoringOperationV1.Value.bool(true));
            SolumAuthoringOperationV1.Receipt missing = d.execute(new SolumAuthoringOperationV1.Request(
                "doc-missing-reload", SolumAuthoringAdaptersV1.DOCUMENT_RELOAD, dirty.revision, writer, arguments));
            check(!missing.accepted && missing.revisionAfter == -1
                && missing.actualValues.get("ownerStatus").text().contains("RELOAD_MISSING"),
                "document_real_owner_missing_file_no_fake_persistence");
            System.out.println("SCENE_DOCUMENT_TYPED_OWNER_GUARDS=PASS");
            System.out.println("SCENE_DOCUMENT_SUCCESSFUL_ANDROID_IO=UNAVAILABLE_NOT_RUN");
        }

        public static void main(String[] args) throws Exception {
            testSceneDocuments();
            SolumColiseumController controller = new SolumColiseumController();
            Sink sink = new Sink(); controller.attach(sink, null); addFixture(controller, "FIXTURE", 7);
            File root = Files.createTempDirectory("solum-node09-").toFile();
            Store store = new Store();
            SolumAssetRegistryV1 registry = SolumAssetRegistryV1.open(
                root, store, 1024L * 1024L);
            SolumAssetRegistryV1.Entry model = registry.importAsset(null,
                SolumAssetRegistryV1.AssetType.MODEL, "content://model/tool.glb",
                "Tool Model", ".glb", new ByteArrayInputStream(
                    "model".getBytes(StandardCharsets.UTF_8)),
                Collections.emptyList(), null).entry;
            Placement placement = new Placement();
            SolumContentBrowserV1 browser = new SolumContentBrowserV1(
                registry, null, placement);
            SolumAuthoringOperationV1.Dispatcher dispatcher =
                new SolumAuthoringOperationV1.Dispatcher();
            SolumAuthoringAdaptersV1.registerColiseumTransform(dispatcher, controller);
            SolumAuthoringAdaptersV1.registerContentPlacement(dispatcher, browser);
            check(dispatcher.registeredCount() == 2, "two_domains_registered");
            SolumAuthoringAdaptersV1.registerAssets(dispatcher, registry);
            check(dispatcher.registeredCount() == 5, "asset_operations_registered");
            SolumAuthoringOperationV1.Authority assetEditor =
                new SolumAuthoringOperationV1.Authority("asset-editor", false,
                    new LinkedHashSet<>(java.util.Arrays.asList("asset.read", "asset.edit")));
            SolumAuthoringOperationV1.Authority assetViewer =
                new SolumAuthoringOperationV1.Authority("asset-viewer", true,
                    new LinkedHashSet<>(java.util.Arrays.asList("asset.read", "asset.edit")));
            LinkedHashMap<String, SolumAuthoringOperationV1.Value> assetArgs = new LinkedHashMap<>();
            assetArgs.put("assetId", SolumAuthoringOperationV1.Value.assetId(model.assetId));
            long generation = registry.generation();
            SolumAuthoringOperationV1.Receipt inspected = dispatcher.execute(
                new SolumAuthoringOperationV1.Request("asset-read",
                    SolumAuthoringAdaptersV1.ASSET_INSPECT, generation, assetViewer, assetArgs));
            check(inspected.accepted && !inspected.changed
                && inspected.revisionAfter == generation
                && "NONE".equals(inspected.entityId), "asset_read_no_scene_identity");
            assetArgs.put("displayName", SolumAuthoringOperationV1.Value.string("New Name"));
            SolumAuthoringOperationV1.Request rename = new SolumAuthoringOperationV1.Request(
                "asset-rename", SolumAuthoringAdaptersV1.ASSET_RENAME,
                generation, assetEditor, assetArgs);
            SolumAuthoringOperationV1.Receipt renamed = dispatcher.execute(rename);
            check(renamed.accepted && renamed.changed && registry.generation() == generation + 1
                && registry.find(model.assetId).derivedPath.equals(model.derivedPath)
                && renamed.actualValues.get("assetId").text().equals(model.assetId),
                "asset_rename_identity_payload_retained");
            check(dispatcher.execute(rename).duplicate && registry.generation() == generation + 1,
                "asset_rename_idempotent");
            check(!dispatcher.execute(new SolumAuthoringOperationV1.Request("asset-stale",
                SolumAuthoringAdaptersV1.ASSET_RENAME, generation, assetEditor, assetArgs)).accepted,
                "asset_stale_generation_rejected");
            check(!dispatcher.execute(new SolumAuthoringOperationV1.Request("asset-readonly",
                SolumAuthoringAdaptersV1.ASSET_RENAME, registry.generation(), assetViewer,
                assetArgs)).accepted, "asset_readonly_rejected");
            check(!dispatcher.execute(new SolumAuthoringOperationV1.Request("asset-no-permission",
                SolumAuthoringAdaptersV1.ASSET_RENAME, registry.generation(), editor(false),
                assetArgs)).accepted, "asset_permission_rejected");
            assetArgs.put("displayName", SolumAuthoringOperationV1.Value.string("Failed Name"));
            store.failNext = true;
            SolumAuthoringOperationV1.Receipt failedRename = dispatcher.execute(
                new SolumAuthoringOperationV1.Request("asset-write-failure",
                    SolumAuthoringAdaptersV1.ASSET_RENAME, registry.generation(), assetEditor,
                    assetArgs));
            check(!failedRename.accepted && registry.generation() == generation + 1
                && "New Name".equals(registry.find(model.assetId).displayName),
                "asset_failed_write_retains_owner");
            SolumAssetRegistryV1 restored = SolumAssetRegistryV1.open(root, store, 1024L * 1024L);
            check("New Name".equals(restored.find(model.assetId).displayName)
                && restored.generation() == registry.generation(), "asset_rename_reopened");
            check(dispatcher.catalog(assetEditor).size() == 3
                && dispatcher.catalog(assetViewer).size() == 2
                && dispatcher.catalog(assetViewer).get(0).key.equals("asset.inspect/v1"),
                "catalog_actual_schema_permission_filtered");
            try {
                dispatcher.catalog(assetViewer).get(0).arguments.clear();
                throw new AssertionError("mutable_catalog");
            } catch (UnsupportedOperationException expected) { }
            assetArgs.put("displayName", SolumAuthoringOperationV1.Value.string("New Name"));
            SolumAuthoringOperationV1.Receipt noChange = dispatcher.execute(
                new SolumAuthoringOperationV1.Request("asset-no-change",
                    SolumAuthoringAdaptersV1.ASSET_RENAME, registry.generation(), assetEditor,
                    assetArgs));
            check(noChange.accepted && !noChange.changed
                && registry.generation() == generation + 1, "asset_noop_keeps_revision");
            SolumAuthoringOperationV1.OperationKey throwing =
                new SolumAuthoringOperationV1.OperationKey("test.throw/v1");
            dispatcher.register(new SolumAuthoringOperationV1.Spec(throwing, "asset.edit", true,
                SolumAuthoringOperationV1.schema(),
                request -> SolumAuthoringOperationV1.Validation.accept(),
                request -> { throw new IllegalStateException("after_possible_mutation"); }));
            SolumAuthoringOperationV1.Receipt unknownReceipt = dispatcher.execute(
                new SolumAuthoringOperationV1.Request("throwing-domain", throwing,
                    registry.generation(), assetEditor, Collections.emptyMap()));
            check(!unknownReceipt.accepted && unknownReceipt.revisionBefore == -1L
                && unknownReceipt.revisionAfter == -1L
                && unknownReceipt.diagnostic.contains("DOWNSTREAM_STATE_UNKNOWN_FAIL_CLOSED"),
                "exception_does_not_claim_rollback");
            byte[] wire = renameWire(model.assetId, registry.generation());
            long beforeWire = registry.generation();
            byte[] trailing = java.util.Arrays.copyOf(wire, wire.length + 1);
            byte[] rejected = SolumAuthoringWireV1.handle(trailing, dispatcher, assetEditor);
            check(rejected[4] == 0 && registry.generation() == beforeWire,
                "wire_trailing_bytes_no_mutation");
            for (int index = 0; index < wire.length; index++) {
                byte[] truncated = java.util.Arrays.copyOf(wire, index);
                check(SolumAuthoringWireV1.handle(truncated, dispatcher, assetEditor)[4] == 0
                    && registry.generation() == beforeWire, "wire_every_truncation_safe");
            }
            byte[] actualWire = SolumAuthoringWireV1.handle(wire, dispatcher, assetEditor);
            check(actualWire[4] == 2 && registry.generation() == beforeWire + 1
                && "Wire Name".equals(registry.find(model.assetId).displayName),
                "wire_real_registry_rename");
            SolumAuthoringWireV1.handle(wire, dispatcher, assetEditor);
            check(registry.generation() == beforeWire + 1, "wire_duplicate_no_reexecution");
            System.out.println("WIRE_ACTUAL_RENAME=" + java.util.Base64.getEncoder()
                .encodeToString(actualWire));
            if (args.length > 0) System.out.println("WIRE_PYTHON_REQUEST="
                + java.util.Base64.getEncoder().encodeToString(SolumAuthoringWireV1.handle(
                    java.util.Base64.getDecoder().decode(args[0]), dispatcher, assetEditor)));
            System.out.println("BOUNDED_AUTHORING_WIRE=PASS");
            System.out.println("ASSET_TYPED_OPERATIONS_AND_PERSISTENCE=PASS");
            System.out.println("AUTHORING_CATALOG_AND_UNKNOWN_STATE=PASS");
            testAssetList(assetViewer);

            long revision = controller.readback().revision;
            SolumAuthoringOperationV1.Request move = new SolumAuthoringOperationV1.Request(
                "request-transform-1", SolumAuthoringAdaptersV1.TRANSFORM_SET,
                revision, editor(false), transform(2f));
            int beforeApply = sink.applies;
            SolumAuthoringOperationV1.Receipt moved = dispatcher.execute(move);
            check(moved.accepted && moved.changed && moved.revisionAfter > revision
                    && "FIXTURE".equals(moved.entityId)
                    && controller.fixture("FIXTURE").localTransform().x == 2f,
                "transform_domain_actual_receipt");
            int afterApply = sink.applies;
            SolumAuthoringOperationV1.Receipt replay = dispatcher.execute(move);
            check(replay.accepted && replay.duplicate && sink.applies == afterApply
                    && replay.reasonCode.startsWith("IDEMPOTENT_REPLAY_OF_"),
                "generic_idempotent_no_reexecution");
            SolumAuthoringOperationV1.Receipt conflict = dispatcher.execute(
                new SolumAuthoringOperationV1.Request("request-transform-1",
                    SolumAuthoringAdaptersV1.TRANSFORM_SET, revision,
                    editor(false), transform(3f)));
            check(!conflict.accepted && "REQUEST_ID_CONFLICT".equals(conflict.reasonCode)
                    && sink.applies == afterApply, "request_conflict_no_mutation");
            SolumAuthoringOperationV1.Receipt readOnly = dispatcher.execute(
                new SolumAuthoringOperationV1.Request("request-read-only",
                    SolumAuthoringAdaptersV1.TRANSFORM_SET,
                    controller.readback().revision, editor(true), transform(3f)));
            check(!readOnly.accepted && "AUTHORITY_READ_ONLY".equals(readOnly.reasonCode)
                    && sink.applies == afterApply, "read_only_no_mutation");
            LinkedHashMap<String, SolumAuthoringOperationV1.Value> missing = transform(3f);
            missing.remove("scale");
            SolumAuthoringOperationV1.Receipt badSchema = dispatcher.execute(
                new SolumAuthoringOperationV1.Request("request-bad-schema",
                    SolumAuthoringAdaptersV1.TRANSFORM_SET,
                    controller.readback().revision, editor(false), missing));
            check(!badSchema.accepted
                    && "ARGUMENT_KEYS_MISMATCH".equals(badSchema.reasonCode)
                    && sink.applies == afterApply, "typed_schema_no_mutation");
            LinkedHashMap<String, SolumAuthoringOperationV1.Value> unknown = transform(3f);
            unknown.put("entityId", SolumAuthoringOperationV1.Value.entityId("MISSING"));
            SolumAuthoringOperationV1.Receipt domainRejected = dispatcher.execute(
                new SolumAuthoringOperationV1.Request("request-domain-reject",
                    SolumAuthoringAdaptersV1.TRANSFORM_SET,
                    controller.readback().revision, editor(false), unknown));
            check(!domainRejected.accepted && "TARGET_MISSING".equals(domainRejected.reasonCode)
                    && sink.applies == afterApply, "domain_validator_no_mutation");

            LinkedHashMap<String, SolumAuthoringOperationV1.Value> content =
                new LinkedHashMap<>();
            content.put("assetId", SolumAuthoringOperationV1.Value.assetId(model.assetId));
            SolumAuthoringOperationV1.Receipt placed = dispatcher.execute(
                new SolumAuthoringOperationV1.Request("request-place-1",
                    SolumAuthoringAdaptersV1.CONTENT_PLACE, registry.generation(),
                    editor(false), content));
            check(placed.accepted && placed.changed && placement.calls == 1
                    && "entity:asset:stable-1".equals(placed.entityId)
                    && placed.revisionBefore == 8L && placed.revisionAfter == 9L
                    && placed.actualValues.get("assetId").text().equals(model.assetId),
                "second_domain_same_envelope");

            SolumAuthoringOperationV1.PropertyKey property =
                new SolumAuthoringOperationV1.PropertyKey(
                    "scene.transform.position", SolumAuthoringOperationV1.ValueType.FLOAT3, false);
            SolumAuthoringOperationV1.EditorHint hint =
                new SolumAuthoringOperationV1.EditorHint("Position", "VECTOR3", null, null, .25f);
            check("scene.transform.position".equals(property.key)
                    && "VECTOR3".equals(hint.widget), "editor_hint_separate_from_property_truth");
            check(beforeApply < sink.applies, "transform_executed_once");

            System.out.println("NODE09_AUTHORING_OPERATION_CORE=PASS");
            System.out.println("TYPED_SCHEMA_VALIDATION=PASS");
            System.out.println("PERMISSION_READ_ONLY_FAIL_CLOSED=PASS");
            System.out.println("IDEMPOTENT_RECEIPT=PASS");
            System.out.println("TRANSFORM_DOMAIN_ADAPTER=PASS");
            System.out.println("CONTENT_PLACE_DOMAIN_ADAPTER=PASS");
            System.out.println("EDITOR_HINTS_SEPARATE=PASS");
        }
    }
""")


with tempfile.TemporaryDirectory(prefix="solum-node09-host-") as temp:
    temp_path = Path(temp)
    harness = temp_path / "SolumAuthoringOperationHostTest.java"
    harness.write_text(HARNESS)
    jar = android_jar()
    subprocess.run([
        "javac", "-source", "11", "-target", "11", "-proc:none",
        "-cp", str(jar), "-d", str(temp_path),
        *(str(path) for path in SOURCES), str(harness),
    ], check=True)
    sys.path.insert(0, str(ROOT / "tools/mcp_server"))
    import engine_tools
    python_request = engine_tools.request_bytes(dict(request_id='python-wire',
        operation='asset.unknown/v1', expected_revision=str(2**63-1), arguments={
            'text': dict(type='STRING', value='unicode тест'),
            'asset': dict(type='ASSET_ID', value='asset:missing'),
            'entity': dict(type='ENTITY_ID', value='entity:fixture'),
            'float': dict(type='FLOAT', value=.125),
            'vector': dict(type='FLOAT3', value=[1., 2., 3.]),
            'flag': dict(type='BOOLEAN', value=True)}))
    executed = subprocess.run([
        shutil.which("java") or "java", "-Djava.io.tmpdir=" + str(temp_path), "-cp", f"{temp_path}:{jar}",
        "com.solum.engine.coliseum.SolumAuthoringOperationHostTest",
        base64.b64encode(python_request).decode('ascii'),
    ], check=False, capture_output=True, text=True)
    if executed.returncode:
        raise RuntimeError(f"authoring_java_host_exit={executed.returncode}\n"
                           f"{executed.stdout}\n{executed.stderr}")
    for line in executed.stdout.splitlines():
        if line.startswith('WIRE_ACTUAL_RENAME='):
            result = engine_tools.decode(base64.b64decode(line.split('=', 1)[1]))
            require(result['ok'] and result['changed'] and result['actual_values']['displayName']
                    ['value'] == 'Wire Name', 'java_receipt_python_decode')
        elif line.startswith('WIRE_ASSET_LIST='):
            result = engine_tools.decode(base64.b64decode(line.split('=', 1)[1]))
            require(result['ok'] and not result['changed']
                    and result['actual_values']['count']['value'] == '8'
                    and result['actual_values']['hasMore']['value'] is True
                    and len(result['actual_values']) == 44, 'java_list_python_decode')
        elif line.startswith('WIRE_PYTHON_REQUEST='):
            result = engine_tools.decode(base64.b64decode(line.split('=', 1)[1]))
            require(not result['ok'] and result['reason_code'] == 'OPERATION_UNKNOWN'
                    and result['revision_before'] == str(2**63-1), 'python_java_int64_types')
        else:
            print(line)
    print('PYTHON_JAVA_WIRE_INTEROP=PASS')

core = (JAVA / "editor/SolumAuthoringOperationV1.java").read_text()
adapters = (JAVA / "editor/SolumAuthoringAdaptersV1.java").read_text()
activity = (JAVA / "FilamentGlbPreviewActivity.java").read_text()
require("RenderableManager" not in core and "ModelViewer" not in core,
        "generic_core_must_not_own_renderer")
require("registerColiseumTransform" in adapters and "registerContentPlacement" in adapters,
        "two_domain_adapters_missing")
numeric = activity[activity.index("private void applyColiseumNumericTransform"):
                   activity.index("private File coliseumLayoutFile")]
require("coliseumAuthoringDispatcher.execute(" in numeric
        and "SolumAuthoringAdaptersV1.TRANSFORM_SET" in numeric
        and "coliseumController.applyTransformCommand(" not in numeric,
        "activity_numeric_not_routed_through_authoring_dispatcher")
print("NODE09_ACTIVITY_NUMERIC_ADAPTER=PASS")
document_ui = activity[activity.index("private boolean runColiseumDocumentOperation"):
                       activity.index("private void applyColiseumNumericTransform")]
document_bind = activity[activity.index("private void runColiseumEdit(String action)"):
                         activity.index("private boolean runColiseumDocumentOperation")]
require("coliseumAuthoringDispatcher.execute(" in document_ui
        and "before.revision" in document_ui
        and "runColiseumDocumentOperation(action)" in document_bind
        and "coliseumController.save(" not in document_bind
        and "coliseumController.reload(" not in document_bind
        and "registerColiseumDocument(\n            coliseumAuthoringDispatcher, controller, coliseumLayoutFile())" in activity,
        "activity_document_commands_not_bound_to_shared_owner_dispatcher")
print("SCENE_DOCUMENT_ACTIVITY_SOURCE_ROUTING=PASS")
require('ApplicationInfo.FLAG_DEBUGGABLE' in activity
        and 'getBooleanExtra("solum_authoring_bridge", false)' in activity
        and 'getApplicationInfo("com.termux", 0).uid' in activity
        and 'authoringLocalBridge.close()' in activity,
        'activity_bridge_debug_opt_in_uid_and_release_missing')
print('AUTHORING_ACTIVITY_BRIDGE_SOURCE_GUARDS=PASS')
