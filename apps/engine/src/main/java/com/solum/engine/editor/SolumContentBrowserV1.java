package com.solum.engine.editor;

import com.solum.engine.runtime.assets.SolumAssetRegistryV1;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Canonical read/query/operation model for the Node08 content browser.
 *
 * <p>The registry remains the sole asset identity, payload and persistence owner. This class
 * derives disposable browser rows and delegates scene placement to the existing document/scene
 * command boundary; it never imports payloads or writes renderer state itself.</p>
 */
public final class SolumContentBrowserV1 {
    public static final String OWNER = "SolumContentBrowserV1";
    public static final String FOLDER_ALL = "/All";
    public static final int DEFAULT_RESULT_LIMIT = 256;

    public enum Sort {
        NAME_ASC, TYPE_THEN_NAME, UPDATED_DESC
    }

    public enum ThumbnailState {
        NONE, DECLARED
    }

    /** Optional project metadata remains keyed by canonical AssetID. */
    public interface ProjectMetadata {
        List<String> tags(String assetId);
        List<String> usedBy(String assetId);
    }

    /** The only legal placement boundary; an Activity adapter must use canonical scene commands. */
    public interface PlacementHost {
        boolean supports(SolumAssetRegistryV1.AssetType type);
        PlacementActual place(String requestId, String assetId,
            SolumAssetRegistryV1.AssetType type, String validatedDerivedPath);
    }

    public static final class PlacementActual {
        public final boolean accepted;
        public final String reasonCode;
        public final String entityId;
        public final long revisionBefore;
        public final long revisionAfter;

        public PlacementActual(boolean accepted, String reasonCode, String entityId) {
            this(accepted, reasonCode, entityId, -1L, -1L);
        }

        public PlacementActual(boolean accepted, String reasonCode, String entityId,
                long revisionBefore, long revisionAfter) {
            this.accepted = accepted;
            this.reasonCode = clean(reasonCode, "UNKNOWN");
            this.entityId = clean(entityId, "NONE");
            this.revisionBefore = revisionBefore;
            this.revisionAfter = revisionAfter;
        }
    }

    public static final class Query {
        public final String search;
        public final String virtualFolder;
        public final SolumAssetRegistryV1.AssetType type;
        public final SolumAssetRegistryV1.ValidationState validation;
        public final List<String> requiredTags;
        public final Sort sort;
        public final int limit;

        public Query(String search, String virtualFolder,
                SolumAssetRegistryV1.AssetType type,
                SolumAssetRegistryV1.ValidationState validation,
                List<String> requiredTags, Sort sort, int limit) {
            this.search = clean(search, "").toLowerCase(Locale.US);
            this.virtualFolder = clean(virtualFolder, FOLDER_ALL);
            this.type = type;
            this.validation = validation;
            this.requiredTags = normalized(requiredTags);
            this.sort = sort == null ? Sort.TYPE_THEN_NAME : sort;
            this.limit = Math.max(1, Math.min(DEFAULT_RESULT_LIMIT, limit));
        }

        public static Query all() {
            return new Query("", FOLDER_ALL, null, null,
                Collections.emptyList(), Sort.TYPE_THEN_NAME, DEFAULT_RESULT_LIMIT);
        }
    }

    public static final class Item {
        public final String assetId;
        public final String displayName;
        public final SolumAssetRegistryV1.AssetType type;
        public final String virtualFolder;
        public final SolumAssetRegistryV1.ValidationState validation;
        public final List<String> tags;
        public final List<String> usedBy;
        public final List<String> dependencies;
        public final ThumbnailState thumbnailState;
        public final long revision;
        public final long updatedAtMs;

        private Item(SolumAssetRegistryV1.Entry entry,
                SolumAssetRegistryV1.ValidationState validation,
                List<String> tags, List<String> usedBy) {
            assetId = entry.assetId;
            displayName = entry.displayName;
            type = entry.type;
            virtualFolder = folderFor(entry.type);
            this.validation = validation;
            this.tags = tags;
            this.usedBy = usedBy;
            dependencies = entry.dependencies;
            thumbnailState = entry.thumbnail == null
                    || "NONE".equals(entry.thumbnail.derivedPath)
                ? ThumbnailState.NONE : ThumbnailState.DECLARED;
            revision = entry.revision;
            updatedAtMs = entry.updatedAtMs;
        }
    }

    public static final class QueryResult {
        public final long registryGeneration;
        public final int totalRegistryItems;
        public final int matchedItems;
        public final boolean truncated;
        public final List<Item> items;

        private QueryResult(long generation, int total, int matched,
                boolean truncated, List<Item> items) {
            registryGeneration = generation;
            totalRegistryItems = total;
            matchedItems = matched;
            this.truncated = truncated;
            this.items = Collections.unmodifiableList(items);
        }
    }

    public static final class OperationReceipt {
        public final boolean accepted;
        public final boolean changed;
        public final String reasonCode;
        public final String assetId;
        public final String entityId;
        public final long registryGeneration;
        public final long downstreamRevisionBefore;
        public final long downstreamRevisionAfter;
        public final String diagnostic;

        private OperationReceipt(boolean accepted, boolean changed, String reasonCode,
                String assetId, String entityId, long registryGeneration,
                long downstreamRevisionBefore, long downstreamRevisionAfter,
                String input, String expected, String actual, String action) {
            this.accepted = accepted;
            this.changed = changed;
            this.reasonCode = reasonCode;
            this.assetId = clean(assetId, "NONE");
            this.entityId = clean(entityId, "NONE");
            this.registryGeneration = registryGeneration;
            this.downstreamRevisionBefore = downstreamRevisionBefore;
            this.downstreamRevisionAfter = downstreamRevisionAfter;
            diagnostic = "OWNER=" + OWNER + " REASON_CODE=" + reasonCode
                + " INPUT_STATE=" + input + " EXPECTED=" + expected
                + " ACTUAL=" + actual + " ACTION_TAKEN=" + action;
        }
    }

    private static final ProjectMetadata EMPTY_METADATA = new ProjectMetadata() {
        @Override public List<String> tags(String assetId) {
            return Collections.emptyList();
        }
        @Override public List<String> usedBy(String assetId) {
            return Collections.emptyList();
        }
    };

    private final SolumAssetRegistryV1 registry;
    private final ProjectMetadata metadata;
    private final PlacementHost placementHost;

    public SolumContentBrowserV1(SolumAssetRegistryV1 registry,
            ProjectMetadata metadata, PlacementHost placementHost) {
        if (registry == null) throw new IllegalArgumentException("asset_registry_missing");
        this.registry = registry;
        this.metadata = metadata == null ? EMPTY_METADATA : metadata;
        this.placementHost = placementHost;
    }

    public QueryResult query(Query query, boolean verifyHashes) {
        Query actualQuery = query == null ? Query.all() : query;
        ArrayList<Item> matched = new ArrayList<>();
        List<SolumAssetRegistryV1.Entry> entries = registry.entries();
        for (SolumAssetRegistryV1.Entry entry : entries) {
            SolumAssetRegistryV1.ValidationState validation =
                registry.validate(entry.assetId, verifyHashes).state;
            List<String> tags = normalized(metadata.tags(entry.assetId));
            List<String> usedBy = normalized(metadata.usedBy(entry.assetId));
            Item item = new Item(entry, validation, tags, usedBy);
            if (!matches(item, actualQuery)) continue;
            matched.add(item);
        }
        matched.sort(comparator(actualQuery.sort));
        int matchedCount = matched.size();
        boolean truncated = matchedCount > actualQuery.limit;
        if (truncated) matched.subList(actualQuery.limit, matched.size()).clear();
        return new QueryResult(registry.generation(), entries.size(), matchedCount,
            truncated, matched);
    }

    public OperationReceipt rename(String assetId, String displayName) {
        SolumAssetRegistryV1.Receipt receipt = registry.rename(assetId, displayName);
        return new OperationReceipt(receipt.accepted, receipt.changed, receipt.reasonCode,
            receipt.entry == null ? assetId : receipt.entry.assetId, "NONE",
            receipt.registryGeneration, -1L, -1L, receipt.inputState, receipt.expected,
            receipt.actual, receipt.actionTaken);
    }

    public OperationReceipt place(String requestId, String assetId) {
        String request = clean(requestId, "");
        if (request.isEmpty()) return reject("PLACE_REQUEST_ID_MISSING", assetId,
            "requestId=missing", "non_empty_request_id", "missing", "NO_SCENE_MUTATION");
        SolumAssetRegistryV1.Entry entry = registry.find(assetId);
        if (entry == null) return reject("PLACE_ASSET_MISSING", assetId,
            "assetId=" + clean(assetId, "NONE"), "registered_asset", "missing",
            "NO_SCENE_MUTATION");
        SolumAssetRegistryV1.ValidationReceipt validation = registry.validate(assetId, true);
        if (validation.state != SolumAssetRegistryV1.ValidationState.VALID) {
            return reject("PLACE_ASSET_INVALID_" + validation.state.name(), assetId,
                "assetId=" + assetId, "VALID", validation.state.name(),
                "NO_SCENE_MUTATION");
        }
        if (placementHost == null || !placementHost.supports(entry.type)) {
            return reject("PLACE_EXECUTOR_UNSUPPORTED", assetId,
                "assetId=" + assetId + ";type=" + entry.type.name(),
                "canonical_placement_executor", "unavailable", "NO_SCENE_MUTATION");
        }
        PlacementActual actual = placementHost.place(request, entry.assetId,
            entry.type, entry.derivedPath);
        if (actual == null || !actual.accepted) {
            return reject("PLACE_REJECTED_" + (actual == null ? "NO_RECEIPT"
                    : actual.reasonCode), assetId,
                "requestId=" + request + ";assetId=" + assetId,
                "accepted_downstream_receipt", actual == null ? "null" : actual.reasonCode,
                "DOWNSTREAM_STATE_RETAINED");
        }
        return new OperationReceipt(true, true, "PLACE_COMMITTED", entry.assetId,
            actual.entityId, registry.generation(), actual.revisionBefore, actual.revisionAfter,
            "requestId=" + request + ";assetId=" + assetId,
            "canonical_downstream_receipt", actual.reasonCode,
            "SCENE_OPERATION_ACCEPTED");
    }

    public static String folderFor(SolumAssetRegistryV1.AssetType type) {
        if (type == null) return "/Other";
        String lower = type.name().toLowerCase(Locale.US);
        return "/" + Character.toUpperCase(lower.charAt(0)) + lower.substring(1);
    }

    private OperationReceipt reject(String reason, String assetId, String input,
            String expected, String actual, String action) {
        return new OperationReceipt(false, false, reason, assetId, "NONE",
            registry.generation(), -1L, -1L, input, expected, actual, action);
    }

    private static boolean matches(Item item, Query query) {
        if (!FOLDER_ALL.equals(query.virtualFolder)
                && !item.virtualFolder.equalsIgnoreCase(query.virtualFolder)) return false;
        if (query.type != null && item.type != query.type) return false;
        if (query.validation != null && item.validation != query.validation) return false;
        if (!query.search.isEmpty()) {
            String haystack = (item.displayName + " " + item.assetId + " "
                + item.type.name()).toLowerCase(Locale.US);
            if (!haystack.contains(query.search)) return false;
        }
        if (!item.tags.containsAll(query.requiredTags)) return false;
        return true;
    }

    private static Comparator<Item> comparator(Sort sort) {
        Comparator<Item> byName = Comparator
            .comparing((Item item) -> item.displayName.toLowerCase(Locale.US))
            .thenComparing(item -> item.assetId);
        if (sort == Sort.NAME_ASC) return byName;
        if (sort == Sort.UPDATED_DESC) return Comparator
            .comparingLong((Item item) -> item.updatedAtMs).reversed()
            .thenComparing(byName);
        return Comparator.comparing((Item item) -> item.type.name()).thenComparing(byName);
    }

    private static List<String> normalized(List<String> values) {
        if (values == null || values.isEmpty()) return Collections.emptyList();
        Set<String> unique = new LinkedHashSet<>();
        for (String value : values) {
            String clean = clean(value, "").toLowerCase(Locale.US);
            if (!clean.isEmpty()) unique.add(clean);
        }
        ArrayList<String> out = new ArrayList<>(unique);
        Collections.sort(out);
        return Collections.unmodifiableList(out);
    }

    private static String clean(String value, String fallback) {
        if (value == null) return fallback;
        String out = value.trim();
        return out.isEmpty() ? fallback : out;
    }
}
