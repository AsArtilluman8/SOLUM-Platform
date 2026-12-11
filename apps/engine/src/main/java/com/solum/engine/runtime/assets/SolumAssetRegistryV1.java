package com.solum.engine.runtime.assets;

import android.util.AtomicFile;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;

/**
 * Canonical V1 identity and persistence owner for imported SOLUM assets.
 *
 * Display names and source/derived paths are mutable metadata. AssetID is the only identity that
 * documents and editor operations may retain. Payloads are staged, content-addressed, validated,
 * then published by one atomic registry write; a rejected write leaves the previous snapshot and
 * payload alive.
 */
public final class SolumAssetRegistryV1 {
    public static final String SCHEMA = "solum.asset_registry/v1";
    public static final int SCHEMA_VERSION = 1;
    public static final long DEFAULT_MAX_IMPORT_BYTES = 1536L * 1024L * 1024L;
    public static final String OWNER = "SolumAssetRegistryV1";
    public static final int MAX_SMALL_PAYLOAD_BYTES = 8 * 1024 * 1024;

    public enum AssetType {
        MODEL, IBL, MATERIAL, TEXTURE, ANIMATION, VFX, SCENE, OTHER
    }

    public enum ValidationState {
        VALID, DERIVED_MISSING, DERIVED_SIZE_MISMATCH, DERIVED_HASH_MISMATCH
    }

    /** Atomic snapshot persistence boundary; production uses Android AtomicFile. */
    public interface AtomicStore {
        boolean exists();
        byte[] read() throws Exception;
        void write(byte[] payload) throws Exception;
    }

    public static final class AndroidAtomicStore implements AtomicStore {
        private final AtomicFile file;

        public AndroidAtomicStore(File path) {
            if (path == null) throw new IllegalArgumentException("registry_path_missing");
            File parent = path.getParentFile();
            if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
                throw new IllegalStateException("registry_parent_create_failed");
            }
            file = new AtomicFile(path);
        }

        @Override public boolean exists() {
            return file.getBaseFile().isFile()
                || new File(file.getBaseFile().getPath() + ".bak").isFile();
        }

        @Override public byte[] read() throws Exception {
            return file.readFully();
        }

        @Override public void write(byte[] payload) throws Exception {
            FileOutputStream stream = file.startWrite();
            try {
                stream.write(payload);
                stream.flush();
                stream.getFD().sync();
                file.finishWrite(stream);
            } catch (Throwable error) {
                file.failWrite(stream);
                if (error instanceof Exception) throw (Exception) error;
                throw new IllegalStateException("registry_atomic_write_failed", error);
            }
        }
    }

    public static final class ThumbnailMetadata {
        public static final ThumbnailMetadata NONE =
            new ThumbnailMetadata("NONE", "NONE", 0L);

        public final String derivedPath;
        public final String sha256;
        public final long revision;

        public ThumbnailMetadata(String derivedPath, String sha256, long revision) {
            this.derivedPath = cleanOptional(derivedPath, "NONE");
            this.sha256 = cleanOptional(sha256, "NONE");
            this.revision = Math.max(0L, revision);
        }
    }

    public static final class Entry {
        public final String assetId;
        public final AssetType type;
        public final String displayName;
        public final String sourceLocator;
        public final String sourceSha256;
        public final String derivedPath;
        public final String derivedSha256;
        public final long derivedBytes;
        public final List<String> dependencies;
        public final ThumbnailMetadata thumbnail;
        public final long revision;
        public final long createdAtMs;
        public final long updatedAtMs;

        private Entry(String assetId, AssetType type, String displayName,
                String sourceLocator, String sourceSha256, String derivedPath,
                String derivedSha256, long derivedBytes, List<String> dependencies,
                ThumbnailMetadata thumbnail, long revision, long createdAtMs,
                long updatedAtMs) {
            this.assetId = assetId;
            this.type = type;
            this.displayName = displayName;
            this.sourceLocator = sourceLocator;
            this.sourceSha256 = sourceSha256;
            this.derivedPath = derivedPath;
            this.derivedSha256 = derivedSha256;
            this.derivedBytes = derivedBytes;
            this.dependencies = Collections.unmodifiableList(new ArrayList<>(dependencies));
            this.thumbnail = thumbnail;
            this.revision = revision;
            this.createdAtMs = createdAtMs;
            this.updatedAtMs = updatedAtMs;
        }
    }

    public static final class Receipt {
        public final boolean accepted;
        public final boolean changed;
        public final String reasonCode;
        public final String inputState;
        public final String expected;
        public final String actual;
        public final String actionTaken;
        public final long registryGeneration;
        public final Entry entry;

        private Receipt(boolean accepted, boolean changed, String reasonCode,
                String inputState, String expected, String actual, String actionTaken,
                long registryGeneration, Entry entry) {
            this.accepted = accepted;
            this.changed = changed;
            this.reasonCode = reasonCode;
            this.inputState = inputState;
            this.expected = expected;
            this.actual = actual;
            this.actionTaken = actionTaken;
            this.registryGeneration = registryGeneration;
            this.entry = entry;
        }

        public String diagnostic() {
            return "OWNER=" + OWNER + " REASON_CODE=" + reasonCode
                + " INPUT_STATE=" + inputState + " EXPECTED=" + expected
                + " ACTUAL=" + actual + " ACTION_TAKEN=" + actionTaken;
        }
    }

    public static final class ValidationReceipt {
        public final String assetId;
        public final ValidationState state;
        public final String expected;
        public final String actual;

        private ValidationReceipt(String assetId, ValidationState state,
                String expected, String actual) {
            this.assetId = assetId;
            this.state = state;
            this.expected = expected;
            this.actual = actual;
        }
    }

    /** Immutable, hash-verified bytes snapshot. Not a dependency-closure or file-lock promise. */
    public static final class SmallPayloadReceipt {
        public final boolean accepted;
        public final String reasonCode;
        public final long registryGeneration;
        public final Entry entry;
        private final byte[] payload;

        private SmallPayloadReceipt(boolean accepted, String reasonCode, long generation,
                Entry entry, byte[] ownedPayload) {
            this.accepted = accepted;
            this.reasonCode = reasonCode;
            this.registryGeneration = generation;
            this.entry = entry;
            this.payload = ownedPayload;
        }
        public int byteCount() { return payload == null ? 0 : payload.length; }
        public byte[] copyBytes() {
            if (!accepted || payload == null) throw new IllegalStateException(diagnostic());
            return payload.clone();
        }
        public String diagnostic() {
            return "OWNER=" + OWNER + " REASON_CODE=" + reasonCode
                + " INPUT_STATE=assetId=" + (entry == null ? "UNRESOLVED" : entry.assetId)
                + ";generation=" + registryGeneration
                + " EXPECTED=EXACT_RECORDED_SIZE_AND_SHA256_WITHIN_BUDGET ACTUAL="
                + (accepted ? "VERIFIED_IMMUTABLE_BYTES" : "NO_PAYLOAD_RETURNED")
                + " ACTION_TAKEN=READ_ONLY_KEEP_REGISTRY_AND_SOURCE";
        }
    }

    private final File assetRoot;
    private final AtomicStore store;
    private final long maxImportBytes;
    private LinkedHashMap<String, Entry> entries;
    private long generation;

    public static SolumAssetRegistryV1 openAndroid(File registryPath, File assetRoot)
            throws Exception {
        return open(assetRoot, new AndroidAtomicStore(registryPath),
            DEFAULT_MAX_IMPORT_BYTES);
    }

    public static SolumAssetRegistryV1 open(File assetRoot, AtomicStore store,
            long maxImportBytes) throws Exception {
        if (assetRoot == null || store == null) {
            throw new IllegalArgumentException("registry_owner_missing");
        }
        if (maxImportBytes <= 0L) throw new IllegalArgumentException("max_import_invalid");
        if (!assetRoot.isDirectory() && !assetRoot.mkdirs()) {
            throw new IllegalStateException("asset_root_create_failed");
        }
        SolumAssetRegistryV1 out = new SolumAssetRegistryV1(
            assetRoot.getCanonicalFile(), store, maxImportBytes);
        if (store.exists()) out.decode(store.read());
        return out;
    }

    private SolumAssetRegistryV1(File assetRoot, AtomicStore store, long maxImportBytes) {
        this.assetRoot = assetRoot;
        this.store = store;
        this.maxImportBytes = maxImportBytes;
        entries = new LinkedHashMap<>();
    }

    public synchronized long generation() { return generation; }

    public synchronized int size() { return entries.size(); }

    public synchronized Entry find(String assetId) { return entries.get(assetId); }

    public synchronized Entry findBySourceLocator(String sourceLocator) {
        if (sourceLocator == null) return null;
        for (Entry entry : entries.values()) {
            if (sourceLocator.equals(entry.sourceLocator)) return entry;
        }
        return null;
    }

    public synchronized Entry findByDerivedPath(String derivedPath) {
        if (derivedPath == null) return null;
        try {
            String canonical = managedFile(derivedPath).getCanonicalPath();
            for (Entry entry : entries.values()) {
                if (canonical.equals(entry.derivedPath)) return entry;
            }
        } catch (Throwable ignored) { }
        return null;
    }

    public synchronized List<Entry> entries() {
        return Collections.unmodifiableList(new ArrayList<>(entries.values()));
    }

    public static final int MAX_PAGE_SIZE = 8;

    /** Immutable metadata page, never a claim about payload validity. No retained cursor state. */
    public static final class Page {
        public final boolean accepted;
        public final String reasonCode;
        public final long generation;
        public final List<Entry> items;
        public final String nextCursor;

        private Page(boolean accepted, String reason, long generation,
                List<Entry> items, String nextCursor) {
            this.accepted = accepted;
            this.reasonCode = reason;
            this.generation = generation;
            this.items = Collections.unmodifiableList(new ArrayList<>(items));
            this.nextCursor = nextCursor;
        }
    }

    /**
     * Cold metadata discovery: ALL types, * query and NONE cursor are explicit wire sentinels.
     * Revision zero discovers the current generation only on the first page; continuation must
     * supply the observed generation. One instance lock covers validation and bounded selection.
     */
    public synchronized Page list(String assetType, String query, int limit,
            String cursor, long expectedGeneration) {
        if (assetType == null || query == null || cursor == null || query.length() > 128
                || query.indexOf('\u0000') >= 0 || query.trim().isEmpty()
                || limit < 1 || limit > MAX_PAGE_SIZE || expectedGeneration < 0) {
            return pageRejected("ASSET_LIST_INPUT_INVALID");
        }
        AssetType type = null;
        if (!"ALL".equals(assetType)) {
            try { type = AssetType.valueOf(assetType); }
            catch (IllegalArgumentException error) {
                return pageRejected("ASSET_LIST_TYPE_INVALID");
            }
        }
        String search = query.trim().toLowerCase(Locale.ROOT);
        String binding = "v1/" + generation + "/" + assetType + "/" + hex(search) + "/";
        String after = "";
        if (!"NONE".equals(cursor)) {
            if (cursor.length() > 2048) return pageRejected("ASSET_LIST_CURSOR_INVALID");
            String[] parts = cursor.split("/", -1);
            if (parts.length != 5 || !"v1".equals(parts[0]))
                return pageRejected("ASSET_LIST_CURSOR_INVALID");
            long cursorGeneration;
            try { cursorGeneration = Long.parseLong(parts[1]); }
            catch (NumberFormatException error) {
                return pageRejected("ASSET_LIST_CURSOR_INVALID");
            }
            if (cursorGeneration != generation || expectedGeneration != generation)
                return pageRejected("REGISTRY_GENERATION_CONFLICT");
            if (!cursor.startsWith(binding)) return pageRejected("ASSET_LIST_CURSOR_FILTER_CONFLICT");
            after = parts[4];
            Entry anchor = entries.get(after);
            if (anchor == null || !matchesList(anchor, type, search))
                return pageRejected("ASSET_LIST_CURSOR_INVALID");
        } else if (expectedGeneration != 0 && expectedGeneration != generation) {
            return pageRejected("REGISTRY_GENERATION_CONFLICT");
        }
        // Keep only limit+1 smallest IDs, not a copied/sorted snapshot of the entire registry.
        ArrayList<Entry> selected = new ArrayList<>(limit + 1);
        for (Entry entry : entries.values()) {
            if (entry.assetId.compareTo(after) <= 0 || !matchesList(entry, type, search)) continue;
            int index = 0;
            while (index < selected.size()
                    && selected.get(index).assetId.compareTo(entry.assetId) < 0) index++;
            if (index > limit) continue;
            selected.add(index, entry);
            if (selected.size() > limit + 1) selected.remove(limit + 1);
        }
        boolean more = selected.size() > limit;
        if (more) selected.remove(limit);
        return new Page(true, "ASSETS_LISTED", generation, selected,
            more ? binding + selected.get(selected.size() - 1).assetId : "NONE");
    }

    private static boolean matchesList(Entry entry, AssetType type, String search) {
        return (type == null || entry.type == type) && ("*".equals(search)
            || entry.displayName.toLowerCase(Locale.ROOT).contains(search)
            || entry.assetId.toLowerCase(Locale.ROOT).contains(search));
    }

    private Page pageRejected(String reason) {
        return new Page(false, reason, generation, Collections.emptyList(), "NONE");
    }

    /** New import when requestedAssetId is null; explicit reimport otherwise. */
    public synchronized Receipt importAsset(String requestedAssetId, AssetType type,
            String sourceLocator, String displayName, String extension, InputStream source,
            List<String> dependencies, ThumbnailMetadata thumbnail) {
        long beforeGeneration = generation;
        String targetId = requestedAssetId;
        File staged = null;
        File published = null;
        boolean publishedNewFile = false;
        try {
            if (type == null || source == null) {
                return reject("IMPORT_INPUT_MISSING", "type_or_stream_missing",
                    "type_and_stream", "missing", "SOURCE_RETAINED", null);
            }
            String locator = requireText(sourceLocator, "source_locator", 4096);
            String name = requireText(displayName, "display_name", 256);
            String ext = sanitizeExtension(extension);
            Entry previous = null;
            if (targetId == null || targetId.trim().isEmpty()) {
                Entry sameSource = findBySourceLocator(locator);
                targetId = sameSource == null ? UUID.randomUUID().toString()
                    : sameSource.assetId;
                previous = sameSource;
            } else {
                validateAssetId(targetId);
                previous = entries.get(targetId);
                if (previous == null) {
                    return reject("REIMPORT_TARGET_MISSING", "assetId=" + targetId,
                        "existing_asset", "missing", "SOURCE_RETAINED", null);
                }
            }
            validateAssetId(targetId);
            // Resolve source-based identity BEFORE validating type and self references.
            if (previous != null && previous.type != type) {
                return reject("REIMPORT_TYPE_MISMATCH", "assetId=" + targetId,
                    previous.type.name(), type.name(), "SOURCE_RETAINED", previous);
            }
            List<String> deps = validateDependencies(dependencies, targetId);

            File stagingDir = child(assetRoot, ".staging");
            if (!stagingDir.isDirectory() && !stagingDir.mkdirs()) {
                throw new IllegalStateException("staging_dir_create_failed");
            }
            staged = File.createTempFile("asset-", ".part", stagingDir);
            HashAndSize content = copyAndHash(source, staged, maxImportBytes);
            String digestName = content.sha256.substring("sha256:".length());
            File assetDir = child(child(assetRoot, "by-id"), targetId);
            if (!assetDir.isDirectory() && !assetDir.mkdirs()) {
                throw new IllegalStateException("asset_dir_create_failed");
            }
            published = child(assetDir, digestName + ext);
            if (published.isFile()) {
                HashAndSize existing = hash(published, maxImportBytes);
                if (existing.bytes != content.bytes || !existing.sha256.equals(content.sha256)) {
                    throw new IllegalStateException("content_address_collision");
                }
                if (!staged.delete()) staged.deleteOnExit();
                staged = null;
            } else {
                if (!staged.renameTo(published)) {
                    copyFile(staged, published, maxImportBytes);
                    if (!staged.delete()) staged.deleteOnExit();
                }
                staged = null;
                publishedNewFile = true;
            }

            ThumbnailMetadata nextThumbnail = thumbnail == null
                ? previous == null ? ThumbnailMetadata.NONE : previous.thumbnail
                : thumbnail;
            if (previous != null
                    && previous.displayName.equals(name)
                    && previous.sourceLocator.equals(locator)
                    && previous.derivedPath.equals(published.getCanonicalPath())
                    && previous.derivedSha256.equals(content.sha256)
                    && previous.dependencies.equals(deps)
                    && sameThumbnail(previous.thumbnail, nextThumbnail)) {
                return new Receipt(true, false, "NO_CHANGE", "assetId=" + targetId,
                    previous.derivedSha256, content.sha256, "IDENTITY_RETAINED",
                    generation, previous);
            }
            long now = System.currentTimeMillis();
            long revision = previous == null ? 1L : previous.revision + 1L;
            Entry next = new Entry(targetId, type, name, locator, content.sha256,
                published.getCanonicalPath(), content.sha256, content.bytes, deps,
                nextThumbnail, revision,
                previous == null ? now : previous.createdAtMs, now);
            LinkedHashMap<String, Entry> nextEntries = new LinkedHashMap<>(entries);
            nextEntries.put(targetId, next);
            long nextGeneration = generation + 1L;
            store.write(encode(nextEntries, nextGeneration));
            entries = nextEntries;
            generation = nextGeneration;
            if (previous != null && !previous.derivedPath.equals(next.derivedPath)) {
                safeDeleteOldPayload(previous.derivedPath);
            }
            return accept(previous == null ? "IMPORT_COMMITTED" : "REIMPORT_COMMITTED",
                "assetId=" + targetId, next);
        } catch (Throwable error) {
            if (staged != null && staged.isFile() && !staged.delete()) staged.deleteOnExit();
            if (publishedNewFile && published != null && published.isFile()
                    && generation == beforeGeneration && !published.delete()) {
                published.deleteOnExit();
            }
            return reject("IMPORT_TRANSACTION_REJECTED",
                "assetId=" + cleanOptional(targetId, "NEW"), "validated_atomic_commit",
                shortMessage(error), "SOURCE_RETAINED", entries.get(targetId));
        }
    }

    /** Compare-and-write within this registry owner; callers must share this owner instance. */
    public synchronized Receipt rename(String assetId, String displayName, long expectedGeneration) {
        if (expectedGeneration != generation) return reject("REGISTRY_GENERATION_CONFLICT",
            "assetId=" + assetId + ",expectedGeneration=" + expectedGeneration,
            Long.toString(expectedGeneration), Long.toString(generation),
            "SOURCE_RETAINED", entries.get(assetId));
        return rename(assetId, displayName);
    }

    public synchronized Receipt rename(String assetId, String displayName) {
        Entry previous = entries.get(assetId);
        if (previous == null) return reject("ASSET_MISSING", "assetId=" + assetId,
            "existing_asset", "missing", "SOURCE_RETAINED", null);
        try {
            String name = requireText(displayName, "display_name", 256);
            if (name.equals(previous.displayName)) {
                return new Receipt(true, false, "NO_CHANGE", "assetId=" + assetId,
                    previous.displayName, name, "IDENTITY_RETAINED", generation, previous);
            }
            return commitMetadata(previous, name, previous.sourceLocator,
                previous.thumbnail, "DISPLAY_NAME_UPDATED");
        } catch (Throwable error) {
            return reject("RENAME_REJECTED", "assetId=" + assetId,
                "valid_display_name", shortMessage(error), "SOURCE_RETAINED", previous);
        }
    }

    /** Updates only mutable source provenance; AssetID and managed derived payload stay fixed. */
    public synchronized Receipt relocateSource(String assetId, String sourceLocator,
            String displayName) {
        Entry previous = entries.get(assetId);
        if (previous == null) return reject("ASSET_MISSING", "assetId=" + assetId,
            "existing_asset", "missing", "SOURCE_RETAINED", null);
        try {
            String locator = requireText(sourceLocator, "source_locator", 4096);
            String name = displayName == null ? previous.displayName
                : requireText(displayName, "display_name", 256);
            if (locator.equals(previous.sourceLocator) && name.equals(previous.displayName)) {
                return new Receipt(true, false, "NO_CHANGE", "assetId=" + assetId,
                    previous.sourceLocator, locator, "IDENTITY_RETAINED", generation, previous);
            }
            return commitMetadata(previous, name, locator, previous.thumbnail,
                "SOURCE_RELOCATED");
        } catch (Throwable error) {
            return reject("SOURCE_RELOCATE_REJECTED", "assetId=" + assetId,
                "valid_source_locator", shortMessage(error), "SOURCE_RETAINED", previous);
        }
    }

    public synchronized Receipt updateThumbnail(String assetId, ThumbnailMetadata thumbnail) {
        Entry previous = entries.get(assetId);
        if (previous == null) return reject("ASSET_MISSING", "assetId=" + assetId,
            "existing_asset", "missing", "SOURCE_RETAINED", null);
        if (thumbnail == null) return reject("THUMBNAIL_INVALID", "assetId=" + assetId,
            "thumbnail_metadata", "null", "SOURCE_RETAINED", previous);
        return commitMetadata(previous, previous.displayName, previous.sourceLocator,
            thumbnail, "THUMBNAIL_METADATA_UPDATED");
    }

    public synchronized ValidationReceipt validate(String assetId, boolean verifyHash) {
        Entry entry = entries.get(assetId);
        if (entry == null) return new ValidationReceipt(assetId,
            ValidationState.DERIVED_MISSING, "registered_asset", "missing_registry_entry");
        try {
            File file = managedFile(entry.derivedPath);
            if (!file.isFile()) return new ValidationReceipt(assetId,
                ValidationState.DERIVED_MISSING, entry.derivedPath, "missing");
            if (file.length() != entry.derivedBytes) return new ValidationReceipt(assetId,
                ValidationState.DERIVED_SIZE_MISMATCH,
                Long.toString(entry.derivedBytes), Long.toString(file.length()));
            if (verifyHash) {
                HashAndSize actual = hash(file, maxImportBytes);
                if (!entry.derivedSha256.equals(actual.sha256)) {
                    return new ValidationReceipt(assetId,
                        ValidationState.DERIVED_HASH_MISMATCH,
                        entry.derivedSha256, actual.sha256);
                }
            }
            return new ValidationReceipt(assetId, ValidationState.VALID,
                entry.derivedSha256, entry.derivedSha256);
        } catch (Throwable error) {
            return new ValidationReceipt(assetId, ValidationState.DERIVED_MISSING,
                entry.derivedPath, shortMessage(error));
        }
    }

    /** Cold bounded load by identity. Hashes the RETURNED snapshot, not a preceding file check.
     * Does not resolve caller filenames or mutate metadata/generation. Not for per-frame access.
     */
    public synchronized SmallPayloadReceipt readSmallPayload(String assetId,
            long expectedGeneration, int maxBytes) {
        if (expectedGeneration < 0 || maxBytes < 1 || maxBytes > MAX_SMALL_PAYLOAD_BYTES)
            return smallPayload(false, "SMALL_PAYLOAD_ARGUMENT_INVALID", null, null);
        try { validateAssetId(assetId); }
        catch (IllegalArgumentException invalid) {
            return smallPayload(false, "SMALL_PAYLOAD_ASSET_ID_INVALID", null, null);
        }
        if (generation != expectedGeneration)
            return smallPayload(false, "REGISTRY_GENERATION_CONFLICT", null, null);
        Entry entry = entries.get(assetId);
        if (entry == null) return smallPayload(false, "ASSET_MISSING", null, null);
        if (entry.derivedBytes <= 0 || entry.derivedBytes > maxBytes)
            return smallPayload(false, "SMALL_PAYLOAD_SIZE_BUDGET", entry, null);
        try {
            File file = managedFile(entry.derivedPath);
            if (!file.isFile()) return smallPayload(false, "DERIVED_MISSING", entry, null);
            if (file.length() != entry.derivedBytes)
                return smallPayload(false, "DERIVED_SIZE_MISMATCH", entry, null);
            byte[] bytes = new byte[(int)entry.derivedBytes];
            try (FileInputStream input = new FileInputStream(file)) {
                int offset = 0;
                while (offset < bytes.length) {
                    int count = input.read(bytes, offset, bytes.length - offset);
                    if (count <= 0) return smallPayload(false, "DERIVED_SIZE_CHANGED_DURING_READ", entry, null);
                    offset += count;
                }
                if (input.read() != -1)
                    return smallPayload(false, "DERIVED_SIZE_CHANGED_DURING_READ", entry, null);
            }
            String hash = "sha256:" + hexDigest(MessageDigest.getInstance("SHA-256").digest(bytes));
            if (!entry.derivedSha256.equals(hash))
                return smallPayload(false, "DERIVED_HASH_MISMATCH", entry, null);
            return smallPayload(true, "SMALL_PAYLOAD_VERIFIED", entry, bytes);
        } catch (Exception error) {
            return smallPayload(false, "SMALL_PAYLOAD_IO_REJECTED_" + error.getClass().getSimpleName(), entry, null);
        }
    }

    private SmallPayloadReceipt smallPayload(boolean accepted, String reason, Entry entry, byte[] bytes) {
        return new SmallPayloadReceipt(accepted, reason, generation, entry, bytes);
    }

    /** Cold, bounded closure validation; the same registry and payload validator remain owners. */
    public static final class ClosureReceipt {
        public final boolean accepted;
        public final String reasonCode;
        public final long registryGeneration;
        public final List<ValidationReceipt> checked;
        private ClosureReceipt(boolean accepted, String reason, long generation,
                List<ValidationReceipt> checked) {
            this.accepted = accepted; this.reasonCode = reason; this.registryGeneration = generation;
            this.checked = Collections.unmodifiableList(new ArrayList<>(checked));
        }
        public String diagnostic() {
            return "OWNER=" + OWNER + ";REASON_CODE=" + reasonCode
                + ";INPUT_STATE=closure_generation_" + registryGeneration
                + ";EXPECTED=complete_valid_closure_within_requested_budget"
                + ";ACTUAL=accepted_" + accepted + "_checked_" + checked.size()
                + ";ACTION_TAKEN=READ_ONLY_NO_RESOURCE_MUTATION";
        }
    }

    public synchronized ClosureReceipt validateClosure(List<String> roots, boolean verifyHash,
            int maxAssets, long expectedGeneration) {
        ArrayList<ValidationReceipt> checked = new ArrayList<>();
        if (expectedGeneration != generation)
            return new ClosureReceipt(false, "REGISTRY_GENERATION_CONFLICT", generation, checked);
        if (roots == null || roots.isEmpty() || roots.size() > 64 || maxAssets < 1 || maxAssets > 4096)
            return new ClosureReceipt(false, "DEPENDENCY_CHECK_INPUT_INVALID", generation, checked);
        java.util.LinkedHashSet<String> discovered = new java.util.LinkedHashSet<>();
        java.util.ArrayDeque<String> pending = new java.util.ArrayDeque<>();
        for (String id : roots) {
            try { validateAssetId(id); }
            catch (IllegalArgumentException error) {
                return new ClosureReceipt(false, "DEPENDENCY_ASSET_ID_INVALID", generation, checked);
            }
            if (discovered.add(id)) pending.add(id);
        }
        if (discovered.size() > maxAssets)
            return new ClosureReceipt(false, "DEPENDENCY_CHECK_BUDGET_EXCEEDED", generation, checked);
        boolean valid = true;
        while (!pending.isEmpty()) {
            String id = pending.removeFirst();
            ValidationReceipt receipt = validate(id, verifyHash);
            checked.add(receipt);
            valid &= receipt.state == ValidationState.VALID;
            Entry entry = entries.get(id);
            if (entry == null) continue; // Continue other independent roots/dependencies.
            for (String dependency : entry.dependencies) {
                if (discovered.contains(dependency)) continue;
                if (discovered.size() == maxAssets)
                    return new ClosureReceipt(false, "DEPENDENCY_CHECK_BUDGET_EXCEEDED", generation, checked);
                discovered.add(dependency); pending.addLast(dependency);
            }
        }
        // Cycles are visited once, not silently interpreted as a new DAG-only asset contract.
        return new ClosureReceipt(valid, valid ? "DEPENDENCY_CLOSURE_VALID" : "DEPENDENCY_PAYLOAD_INVALID",
            generation, checked);
    }

    private Receipt commitMetadata(Entry previous, String displayName,
            String sourceLocator, ThumbnailMetadata thumbnail, String reason) {
        try {
            long now = System.currentTimeMillis();
            Entry next = new Entry(previous.assetId, previous.type, displayName,
                sourceLocator, previous.sourceSha256, previous.derivedPath,
                previous.derivedSha256, previous.derivedBytes, previous.dependencies,
                thumbnail, previous.revision + 1L, previous.createdAtMs, now);
            LinkedHashMap<String, Entry> nextEntries = new LinkedHashMap<>(entries);
            nextEntries.put(next.assetId, next);
            long nextGeneration = generation + 1L;
            store.write(encode(nextEntries, nextGeneration));
            entries = nextEntries;
            generation = nextGeneration;
            return accept(reason, "assetId=" + next.assetId, next);
        } catch (Throwable error) {
            return reject("REGISTRY_WRITE_REJECTED", "assetId=" + previous.assetId,
                "atomic_snapshot_commit", shortMessage(error), "SOURCE_RETAINED", previous);
        }
    }

    private Receipt accept(String reason, String input, Entry entry) {
        return new Receipt(true, true, reason, input, "validated_atomic_commit",
            "generation=" + generation, "PUBLISHED", generation, entry);
    }

    private Receipt reject(String reason, String input, String expected, String actual,
            String action, Entry entry) {
        return new Receipt(false, false, reason, input, expected, actual, action,
            generation, entry);
    }

    private List<String> validateDependencies(List<String> values, String targetId) {
        ArrayList<String> out = new ArrayList<>();
        if (values == null) return out;
        for (String value : values) {
            validateAssetId(value);
            if (value.equals(targetId)) throw new IllegalArgumentException("self_dependency");
            if (!entries.containsKey(value)) {
                throw new IllegalArgumentException("dependency_missing_" + value);
            }
            if (!out.contains(value)) out.add(value);
        }
        Collections.sort(out);
        return out;
    }

    private byte[] encode(Map<String, Entry> values, long snapshotGeneration)
            throws Exception {
        ArrayList<Entry> sorted = new ArrayList<>(values.values());
        Collections.sort(sorted, Comparator.comparing(entry -> entry.assetId));
        StringBuilder out = new StringBuilder(1024 + sorted.size() * 512);
        line(out, "schema", hex(SCHEMA));
        line(out, "schemaVersion", Integer.toString(SCHEMA_VERSION));
        line(out, "generation", Long.toString(snapshotGeneration));
        line(out, "assetCount", Integer.toString(sorted.size()));
        for (Entry entry : sorted) {
            String prefix = "asset." + entry.assetId + ".";
            line(out, prefix + "type", entry.type.name());
            line(out, prefix + "displayName", hex(entry.displayName));
            line(out, prefix + "sourceLocator", hex(entry.sourceLocator));
            line(out, prefix + "sourceSha256", entry.sourceSha256);
            line(out, prefix + "derivedPath", hex(entry.derivedPath));
            line(out, prefix + "derivedSha256", entry.derivedSha256);
            line(out, prefix + "derivedBytes", Long.toString(entry.derivedBytes));
            line(out, prefix + "dependencies", join(entry.dependencies));
            line(out, prefix + "thumbnailPath", hex(entry.thumbnail.derivedPath));
            line(out, prefix + "thumbnailSha256", entry.thumbnail.sha256);
            line(out, prefix + "thumbnailRevision", Long.toString(entry.thumbnail.revision));
            line(out, prefix + "revision", Long.toString(entry.revision));
            line(out, prefix + "createdAtMs", Long.toString(entry.createdAtMs));
            line(out, prefix + "updatedAtMs", Long.toString(entry.updatedAtMs));
        }
        return out.toString().getBytes(StandardCharsets.UTF_8);
    }

    private void decode(byte[] payload) throws Exception {
        java.util.Properties values = new java.util.Properties();
        values.load(new ByteArrayInputStream(payload));
        if (!SCHEMA.equals(unhex(requireProperty(values, "schema")))) {
            throw new IllegalArgumentException("registry_schema_invalid");
        }
        if (Integer.parseInt(requireProperty(values, "schemaVersion")) != SCHEMA_VERSION) {
            throw new IllegalArgumentException("registry_version_unsupported");
        }
        long loadedGeneration = Long.parseLong(requireProperty(values, "generation"));
        int expectedCount = Integer.parseInt(requireProperty(values, "assetCount"));
        LinkedHashMap<String, Entry> loaded = new LinkedHashMap<>();
        ArrayList<String> ids = new ArrayList<>();
        for (String key : values.stringPropertyNames()) {
            if (!key.startsWith("asset.") || !key.endsWith(".type")) continue;
            ids.add(key.substring("asset.".length(), key.length() - ".type".length()));
        }
        Collections.sort(ids);
        for (String id : ids) {
            validateAssetId(id);
            String prefix = "asset." + id + ".";
            List<String> dependencies = split(requireProperty(values,
                prefix + "dependencies"));
            Entry entry = new Entry(id,
                AssetType.valueOf(requireProperty(values, prefix + "type")),
                unhex(requireProperty(values, prefix + "displayName")),
                unhex(requireProperty(values, prefix + "sourceLocator")),
                requireHash(requireProperty(values, prefix + "sourceSha256")),
                managedFile(unhex(requireProperty(values, prefix + "derivedPath")))
                    .getCanonicalPath(),
                requireHash(requireProperty(values, prefix + "derivedSha256")),
                Long.parseLong(requireProperty(values, prefix + "derivedBytes")),
                dependencies,
                new ThumbnailMetadata(
                    unhex(requireProperty(values, prefix + "thumbnailPath")),
                    requireProperty(values, prefix + "thumbnailSha256"),
                    Long.parseLong(requireProperty(values, prefix + "thumbnailRevision"))),
                Long.parseLong(requireProperty(values, prefix + "revision")),
                Long.parseLong(requireProperty(values, prefix + "createdAtMs")),
                Long.parseLong(requireProperty(values, prefix + "updatedAtMs")));
            if (loaded.put(id, entry) != null) {
                throw new IllegalArgumentException("registry_duplicate_asset_id");
            }
        }
        if (loaded.size() != expectedCount) {
            throw new IllegalArgumentException("registry_asset_count_mismatch");
        }
        for (Entry entry : loaded.values()) {
            for (String dependency : entry.dependencies) {
                if (entry.assetId.equals(dependency) || !loaded.containsKey(dependency)) {
                    throw new IllegalArgumentException("registry_dependency_invalid_"
                        + entry.assetId);
                }
            }
        }
        entries = loaded;
        generation = loadedGeneration;
    }

    private File managedFile(String path) throws Exception {
        File candidate = new File(path).getCanonicalFile();
        String root = assetRoot.getCanonicalPath();
        String actual = candidate.getCanonicalPath();
        if (!actual.startsWith(root + File.separator)) {
            throw new IllegalArgumentException("derived_path_outside_registry_root");
        }
        return candidate;
    }

    private static File child(File parent, String name) throws Exception {
        File result = new File(parent, name).getCanonicalFile();
        String root = parent.getCanonicalPath();
        if (!result.getCanonicalPath().startsWith(root + File.separator)) {
            throw new IllegalArgumentException("managed_path_escape");
        }
        return result;
    }

    private static HashAndSize copyAndHash(InputStream source, File target, long limit)
            throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        long total = 0L;
        try (FileOutputStream output = new FileOutputStream(target, false)) {
            byte[] buffer = new byte[64 * 1024];
            for (int read; (read = source.read(buffer)) >= 0;) {
                if (read == 0) continue;
                total += read;
                if (total > limit) throw new IllegalArgumentException("import_size_limit");
                output.write(buffer, 0, read);
                digest.update(buffer, 0, read);
            }
            output.flush();
            output.getFD().sync();
        }
        if (total <= 0L) throw new IllegalArgumentException("import_empty");
        return new HashAndSize("sha256:" + hexDigest(digest.digest()), total);
    }

    private static HashAndSize hash(File file, long limit) throws Exception {
        try (InputStream input = new FileInputStream(file)) {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            long total = 0L;
            byte[] buffer = new byte[64 * 1024];
            for (int read; (read = input.read(buffer)) >= 0;) {
                if (read == 0) continue;
                total += read;
                if (total > limit) throw new IllegalArgumentException("asset_size_limit");
                digest.update(buffer, 0, read);
            }
            return new HashAndSize("sha256:" + hexDigest(digest.digest()), total);
        }
    }

    private static void copyFile(File source, File target, long limit) throws Exception {
        try (InputStream input = new FileInputStream(source)) {
            HashAndSize ignored = copyAndHash(input, target, limit);
        } catch (Throwable error) {
            if (target.isFile() && !target.delete()) target.deleteOnExit();
            if (error instanceof Exception) throw (Exception) error;
            throw new IllegalStateException(error);
        }
    }

    private void safeDeleteOldPayload(String path) {
        try {
            File old = managedFile(path);
            if (old.isFile() && !old.delete()) old.deleteOnExit();
        } catch (Throwable ignored) { }
    }

    private static String sanitizeExtension(String value) {
        String ext = cleanOptional(value, ".bin").toLowerCase(Locale.US);
        if (!ext.startsWith(".")) ext = "." + ext;
        if (!ext.matches("\\.[a-z0-9]{1,12}")) {
            throw new IllegalArgumentException("extension_invalid");
        }
        return ext;
    }

    private static boolean sameThumbnail(ThumbnailMetadata left, ThumbnailMetadata right) {
        return left.revision == right.revision
            && left.derivedPath.equals(right.derivedPath)
            && left.sha256.equals(right.sha256);
    }

    private static void validateAssetId(String value) {
        if (value == null || !value.matches("[A-Za-z0-9._:-]{1,128}")) {
            throw new IllegalArgumentException("asset_id_invalid");
        }
    }

    private static String requireText(String value, String owner, int maxLength) {
        String out = value == null ? "" : value.trim();
        if (out.isEmpty() || out.length() > maxLength || out.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException(owner + "_invalid");
        }
        return out;
    }

    private static String cleanOptional(String value, String fallback) {
        String out = value == null ? "" : value.trim();
        return out.isEmpty() ? fallback : out;
    }

    private static String requireHash(String value) {
        if (value == null || !value.matches("sha256:[0-9a-f]{64}")) {
            throw new IllegalArgumentException("sha256_invalid");
        }
        return value;
    }

    private static String requireProperty(java.util.Properties values, String key) {
        String value = values.getProperty(key);
        if (value == null) throw new IllegalArgumentException("registry_property_missing_" + key);
        return value;
    }

    private static void line(StringBuilder out, String key, String value) {
        out.append(key).append('=').append(value).append('\n');
    }

    private static String join(List<String> values) {
        StringBuilder out = new StringBuilder();
        for (String value : values) {
            if (out.length() > 0) out.append(',');
            out.append(value);
        }
        return out.toString();
    }

    private static List<String> split(String value) {
        ArrayList<String> out = new ArrayList<>();
        if (value == null || value.isEmpty()) return out;
        for (String item : value.split(",")) if (!item.isEmpty()) out.add(item);
        return out;
    }

    private static String hex(String value) {
        byte[] bytes = value.getBytes(StandardCharsets.UTF_8);
        StringBuilder out = new StringBuilder(bytes.length * 2);
        for (byte valueByte : bytes) {
            int v = valueByte & 0xff;
            out.append(Character.forDigit(v >>> 4, 16));
            out.append(Character.forDigit(v & 15, 16));
        }
        return out.toString();
    }

    private static String unhex(String value) {
        if (value == null || (value.length() & 1) != 0) {
            throw new IllegalArgumentException("hex_invalid");
        }
        byte[] bytes = new byte[value.length() / 2];
        for (int index = 0; index < bytes.length; index++) {
            int high = Character.digit(value.charAt(index * 2), 16);
            int low = Character.digit(value.charAt(index * 2 + 1), 16);
            if (high < 0 || low < 0) throw new IllegalArgumentException("hex_invalid");
            bytes[index] = (byte) ((high << 4) | low);
        }
        return new String(bytes, StandardCharsets.UTF_8);
    }

    private static String hexDigest(byte[] bytes) {
        StringBuilder out = new StringBuilder(bytes.length * 2);
        for (byte value : bytes) out.append(String.format(Locale.US, "%02x", value & 0xff));
        return out.toString();
    }

    private static String shortMessage(Throwable error) {
        if (error == null) return "unknown";
        String value = error.getMessage();
        if (value == null || value.trim().isEmpty()) value = error.getClass().getSimpleName();
        return value.replaceAll("[^A-Za-z0-9._:-]", "_");
    }

    private static final class HashAndSize {
        final String sha256;
        final long bytes;
        HashAndSize(String sha256, long bytes) {
            this.sha256 = sha256;
            this.bytes = bytes;
        }
    }
}
