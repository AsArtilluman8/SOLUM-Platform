package com.solum.engine.editor;

import com.solum.engine.coliseum.SolumColiseumController;
import com.solum.engine.runtime.assets.SolumAssetRegistryV1;

import java.io.File;
import java.util.LinkedHashMap;

/** Thin Node09 adapters; existing domain owners still validate and execute their own truth. */
public final class SolumAuthoringAdaptersV1 {
    public static final SolumAuthoringOperationV1.OperationKey TRANSFORM_SET =
        new SolumAuthoringOperationV1.OperationKey("scene.transform.set/v1");
    public static final SolumAuthoringOperationV1.OperationKey CONTENT_PLACE =
        new SolumAuthoringOperationV1.OperationKey("scene.content.place/v1");
    public static final String PERMISSION_SCENE_EDIT = "scene.edit";
    public static final SolumAuthoringOperationV1.OperationKey ASSET_INSPECT =
        new SolumAuthoringOperationV1.OperationKey("asset.inspect/v1");
    public static final SolumAuthoringOperationV1.OperationKey ASSET_RENAME =
        new SolumAuthoringOperationV1.OperationKey("asset.rename/v1");
    public static final SolumAuthoringOperationV1.OperationKey ASSET_LIST =
        new SolumAuthoringOperationV1.OperationKey("asset.list/v1");
    public static final SolumAuthoringOperationV1.OperationKey DOCUMENT_INSPECT =
        new SolumAuthoringOperationV1.OperationKey("scene.document.inspect/v1");
    public static final SolumAuthoringOperationV1.OperationKey DOCUMENT_SAVE =
        new SolumAuthoringOperationV1.OperationKey("scene.document.save/v1");
    public static final SolumAuthoringOperationV1.OperationKey DOCUMENT_RELOAD =
        new SolumAuthoringOperationV1.OperationKey("scene.document.reload/v1");
    public static final String PERMISSION_DOCUMENT_READ = "scene.document.read";
    public static final String PERMISSION_DOCUMENT_WRITE = "scene.document.write";

    private SolumAuthoringAdaptersV1() { }

    /** Cold authoring only: the registry remains the sole identity/persistence owner. */
    public static void registerAssets(SolumAuthoringOperationV1.Dispatcher dispatcher,
            SolumAssetRegistryV1 registry) {
        if (dispatcher == null || registry == null)
            throw new IllegalArgumentException("asset_adapter_owner_missing");
        dispatcher.register(new SolumAuthoringOperationV1.Spec(
            ASSET_INSPECT, "asset.read", false,
            SolumAuthoringOperationV1.schema("assetId",
                SolumAuthoringOperationV1.ValueType.ASSET_ID),
            request -> SolumAuthoringOperationV1.Validation.accept(),
            request -> {
                synchronized (registry) {
                    long generation = registry.generation();
                    SolumAssetRegistryV1.Entry entry = registry.find(
                        request.arguments.get("assetId").text());
                    return assetResult(entry != null, false,
                        entry == null ? "ASSET_MISSING" : "ASSET_INSPECTED",
                        generation, generation, entry);
                }
            }));
        dispatcher.register(new SolumAuthoringOperationV1.Spec(
            ASSET_RENAME, "asset.edit", true,
            SolumAuthoringOperationV1.schema("assetId",
                SolumAuthoringOperationV1.ValueType.ASSET_ID,
                "displayName", SolumAuthoringOperationV1.ValueType.STRING),
            request -> SolumAuthoringOperationV1.Validation.accept(),
            request -> {
                synchronized (registry) {
                    long before = registry.generation();
                    SolumAssetRegistryV1.Receipt receipt = registry.rename(
                        request.arguments.get("assetId").text(),
                        request.arguments.get("displayName").text(), request.expectedRevision);
                    return assetResult(receipt.accepted, receipt.changed, receipt.reasonCode,
                        before, receipt.registryGeneration, receipt.entry);
                }
            }));
        dispatcher.register(new SolumAuthoringOperationV1.Spec(
            ASSET_LIST, "asset.read", false,
            SolumAuthoringOperationV1.schema("assetType", SolumAuthoringOperationV1.ValueType.STRING,
                "query", SolumAuthoringOperationV1.ValueType.STRING,
                "limit", SolumAuthoringOperationV1.ValueType.FLOAT,
                "cursor", SolumAuthoringOperationV1.ValueType.STRING),
            request -> {
                float limit = request.arguments.get("limit").number();
                return limit >= 1 && limit <= SolumAssetRegistryV1.MAX_PAGE_SIZE
                        && limit == (int) limit
                    ? SolumAuthoringOperationV1.Validation.accept()
                    : SolumAuthoringOperationV1.Validation.reject("ASSET_LIST_LIMIT_INVALID");
            },
            request -> {
                SolumAssetRegistryV1.Page page = registry.list(
                    request.arguments.get("assetType").text(), request.arguments.get("query").text(),
                    (int) request.arguments.get("limit").number(),
                    request.arguments.get("cursor").text(), request.expectedRevision);
                LinkedHashMap<String, SolumAuthoringOperationV1.Value> values = new LinkedHashMap<>();
                values.put("generation", SolumAuthoringOperationV1.Value.string(Long.toString(page.generation)));
                values.put("count", SolumAuthoringOperationV1.Value.string(Integer.toString(page.items.size())));
                values.put("nextCursor", SolumAuthoringOperationV1.Value.string(page.nextCursor));
                values.put("hasMore", SolumAuthoringOperationV1.Value.bool(!"NONE".equals(page.nextCursor)));
                for (int index = 0; index < page.items.size(); index++) {
                    SolumAssetRegistryV1.Entry entry = page.items.get(index);
                    String prefix = "items." + index + ".";
                    values.put(prefix + "assetId", SolumAuthoringOperationV1.Value.assetId(entry.assetId));
                    values.put(prefix + "displayName", SolumAuthoringOperationV1.Value.string(entry.displayName));
                    values.put(prefix + "assetType", SolumAuthoringOperationV1.Value.string(entry.type.name()));
                    values.put(prefix + "revision", SolumAuthoringOperationV1.Value.string(Long.toString(entry.revision)));
                    values.put(prefix + "derivedBytes", SolumAuthoringOperationV1.Value.string(Long.toString(entry.derivedBytes)));
                }
                return new SolumAuthoringOperationV1.DomainResult(page.accepted, false,
                    page.reasonCode, page.generation, page.generation, null, values);
            }));
    }

    /** Same resident scene owner and fixed host-owned file; invoke on the owner's serial thread.
     * expectedRevision is Readback.revision, NOT documentRevision (which can rewind on reload).
     * No client path, serializer, scene store, history owner or generic ProjectSession is added.
     */
    public static void registerColiseumDocument(SolumAuthoringOperationV1.Dispatcher dispatcher,
            SolumColiseumController controller, File documentFile) {
        if (dispatcher == null || controller == null || documentFile == null)
            throw new IllegalArgumentException("document_adapter_owner_or_file_missing");
        dispatcher.register(new SolumAuthoringOperationV1.Spec(DOCUMENT_INSPECT,
            PERMISSION_DOCUMENT_READ, false, SolumAuthoringOperationV1.schema(),
            request -> SolumAuthoringOperationV1.Validation.accept(), request -> {
                SolumColiseumController.Readback state = controller.readback();
                return documentResult(true, false, "SCENE_DOCUMENT_INSPECTED",
                    state.revision, state.revision, state);
            }));
        dispatcher.register(new SolumAuthoringOperationV1.Spec(DOCUMENT_SAVE,
            PERMISSION_DOCUMENT_WRITE, true,
            SolumAuthoringOperationV1.schema("documentId", SolumAuthoringOperationV1.ValueType.STRING),
            request -> SolumAuthoringOperationV1.Validation.accept(),
            request -> executeDocument(controller, documentFile, request, false)));
        dispatcher.register(new SolumAuthoringOperationV1.Spec(DOCUMENT_RELOAD,
            PERMISSION_DOCUMENT_WRITE, true,
            SolumAuthoringOperationV1.schema("documentId", SolumAuthoringOperationV1.ValueType.STRING,
                "discardChanges", SolumAuthoringOperationV1.ValueType.BOOLEAN),
            request -> SolumAuthoringOperationV1.Validation.accept(),
            request -> executeDocument(controller, documentFile, request, true)));
    }

    private static SolumAuthoringOperationV1.DomainResult executeDocument(
            SolumColiseumController controller, File file,
            SolumAuthoringOperationV1.Request request, boolean reload) {
        SolumColiseumController.Readback before = controller.readback();
        String reason = null;
        if (!before.documentId.equals(request.arguments.get("documentId").text()))
            reason = "SCENE_DOCUMENT_ID_CONFLICT";
        else if (before.revision != request.expectedRevision)
            reason = "SCENE_DOCUMENT_OWNER_REVISION_CONFLICT";
        else if (reload && before.dirty && !request.arguments.get("discardChanges").bool())
            reason = "SCENE_DOCUMENT_DIRTY_DISCARD_REQUIRED";
        if (reason != null)
            return documentResult(false, false, reason, before.revision, before.revision, before);
        boolean accepted = reload ? controller.reload(file) : controller.save(file);
        SolumColiseumController.Readback after = controller.readback();
        // A boolean rejection does not prove full downstream rollback (physics restoration can
        // fail). Keep real readback, but never turn that into a no-mutation/exact-revision promise.
        return documentResult(accepted, accepted,
            accepted ? reload ? "SCENE_DOCUMENT_RELOADED" : "SCENE_DOCUMENT_SAVED"
                : "SCENE_DOCUMENT_OWNER_REJECTED_STATE_REINSPECT_REQUIRED",
            accepted ? before.revision : -1L, accepted ? after.revision : -1L, after);
    }

    private static SolumAuthoringOperationV1.DomainResult documentResult(boolean accepted,
            boolean changed, String reason, long before, long after,
            SolumColiseumController.Readback state) {
        LinkedHashMap<String, SolumAuthoringOperationV1.Value> values = new LinkedHashMap<>();
        values.put("documentId", SolumAuthoringOperationV1.Value.string(state.documentId));
        values.put("schema", SolumAuthoringOperationV1.Value.string(SolumColiseumController.DOCUMENT_SCHEMA));
        values.put("ownerRevision", SolumAuthoringOperationV1.Value.string(Long.toString(state.revision)));
        values.put("documentRevision", SolumAuthoringOperationV1.Value.string(Long.toString(state.documentRevision)));
        values.put("savedDocumentRevision", SolumAuthoringOperationV1.Value.string(Long.toString(state.savedDocumentRevision)));
        values.put("saveRevision", SolumAuthoringOperationV1.Value.string(Long.toString(state.saveRevision)));
        values.put("dirty", SolumAuthoringOperationV1.Value.bool(state.dirty));
        values.put("editorMode", SolumAuthoringOperationV1.Value.string(state.editorMode));
        values.put("documentStatus", SolumAuthoringOperationV1.Value.string(state.documentStatus));
        values.put("ownerStatus", SolumAuthoringOperationV1.Value.string(state.status));
        return new SolumAuthoringOperationV1.DomainResult(accepted, changed, reason,
            before, after, null, values);
    }

    private static SolumAuthoringOperationV1.DomainResult assetResult(boolean accepted,
            boolean changed, String reason, long before, long after,
            SolumAssetRegistryV1.Entry entry) {
        LinkedHashMap<String, SolumAuthoringOperationV1.Value> values = new LinkedHashMap<>();
        if (entry != null) {
            values.put("assetId", SolumAuthoringOperationV1.Value.assetId(entry.assetId));
            values.put("displayName", SolumAuthoringOperationV1.Value.string(entry.displayName));
            values.put("assetType", SolumAuthoringOperationV1.Value.string(entry.type.name()));
        }
        // Asset identity is not a scene entity; do not forge an entityId.
        return new SolumAuthoringOperationV1.DomainResult(accepted, changed, reason,
            before, after, null, values);
    }

    public static void registerColiseumTransform(
            SolumAuthoringOperationV1.Dispatcher dispatcher,
            SolumColiseumController controller) {
        if (dispatcher == null || controller == null) {
            throw new IllegalArgumentException("transform_adapter_owner_missing");
        }
        dispatcher.register(new SolumAuthoringOperationV1.Spec(
            TRANSFORM_SET, PERMISSION_SCENE_EDIT, true,
            SolumAuthoringOperationV1.schema(
                "entityId", SolumAuthoringOperationV1.ValueType.ENTITY_ID,
                "position", SolumAuthoringOperationV1.ValueType.FLOAT3,
                "rotation", SolumAuthoringOperationV1.ValueType.FLOAT3,
                "scale", SolumAuthoringOperationV1.ValueType.FLOAT3),
            request -> controller.fixture(request.arguments.get("entityId").text()) == null
                ? SolumAuthoringOperationV1.Validation.reject("TARGET_MISSING")
                : SolumAuthoringOperationV1.Validation.accept(),
            request -> {
                String fixtureId = request.arguments.get("entityId").text();
                float[] position = request.arguments.get("position").float3();
                float[] rotation = request.arguments.get("rotation").float3();
                float[] scale = request.arguments.get("scale").float3();
                SolumColiseumController.TransformReceipt receipt =
                    controller.applyTransformCommand(
                        new SolumColiseumController.TransformCommand(request.requestId,
                            fixtureId, request.expectedRevision,
                            new SolumColiseumController.Transform(
                                position[0], position[1], position[2],
                                rotation[0], rotation[1], rotation[2],
                                scale[0], scale[1], scale[2])));
                LinkedHashMap<String, SolumAuthoringOperationV1.Value> actual =
                    new LinkedHashMap<>();
                if (receipt.actualTransform != null) {
                    SolumColiseumController.Transform value = receipt.actualTransform;
                    actual.put("position", SolumAuthoringOperationV1.Value.float3(
                        value.x, value.y, value.z));
                    actual.put("rotation", SolumAuthoringOperationV1.Value.float3(
                        value.rotationX, value.rotationY, value.rotationZ));
                    actual.put("scale", SolumAuthoringOperationV1.Value.float3(
                        value.scaleX, value.scaleY, value.scaleZ));
                }
                return new SolumAuthoringOperationV1.DomainResult(
                    receipt.accepted, receipt.accepted && "APPLIED".equals(receipt.reasonCode),
                    receipt.reasonCode, receipt.revisionBefore, receipt.revisionAfter,
                    fixtureId, actual);
            }));
    }

    /** Registers content placement without moving its validation/execution truth into the core. */
    public static void registerContentPlacement(
            SolumAuthoringOperationV1.Dispatcher dispatcher,
            SolumContentBrowserV1 browser) {
        if (dispatcher == null || browser == null) {
            throw new IllegalArgumentException("content_adapter_owner_missing");
        }
        dispatcher.register(new SolumAuthoringOperationV1.Spec(
            CONTENT_PLACE, PERMISSION_SCENE_EDIT, true,
            SolumAuthoringOperationV1.schema(
                "assetId", SolumAuthoringOperationV1.ValueType.ASSET_ID),
            request -> SolumAuthoringOperationV1.Validation.accept(),
            request -> {
                String assetId = request.arguments.get("assetId").text();
                SolumContentBrowserV1.OperationReceipt receipt =
                    browser.place(request.requestId, assetId);
                LinkedHashMap<String, SolumAuthoringOperationV1.Value> actual =
                    new LinkedHashMap<>();
                actual.put("assetId", SolumAuthoringOperationV1.Value.assetId(assetId));
                return new SolumAuthoringOperationV1.DomainResult(
                    receipt.accepted, receipt.changed, receipt.reasonCode,
                    receipt.downstreamRevisionBefore, receipt.downstreamRevisionAfter,
                    receipt.entityId, actual);
            }));
    }
}
