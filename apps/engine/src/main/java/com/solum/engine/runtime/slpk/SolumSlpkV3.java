package com.solum.engine.runtime.slpk;

import android.content.res.AssetFileDescriptor;
import android.content.res.AssetManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.MappedByteBuffer;
import java.nio.channels.FileChannel;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.zip.CRC32;

/** Strict-exact, raw-only SLPK v3 mapped reader. */
public final class SolumSlpkV3 {
    public static final int HEADER_SIZE = 256;
    public static final int RESOURCE_SIZE = 32;
    public static final int CHUNK_SIZE = 40;
    public static final int ALTERNATIVE_SIZE = 40;
    public static final int DEPENDENCY_SIZE = 4;
    public static final int MINIMUM_PAGE_SHIFT = 12;
    public static final int MINIMUM_PAGE_SIZE = 1 << MINIMUM_PAGE_SHIFT;
    public static final int QUALITY_STRICT_EXACT = 0;
    public static final int CODEC_RAW = 0;

    private static final int ROOT_SHA256_OFFSET = 100;
    private static final int ROOT_SHA256_SIZE = 32;
    private static final int MAX_RESOURCE_COUNT = 1_000_000;
    private static final long MAX_RAW_RESOURCE_BYTES = 2L * 1024L * 1024L * 1024L;

    public static final class Resource {
        public final int handle;
        public final int defaultAlternative;
        public final int dependencyStart;
        public final int dependencyCount;
        public final int lane;
        public final int qualityContract;
        public final int flags;
        public final int stableType;
        public final long rawBytes;
        public final long payloadOffset;
        public final long integrity32;
        public final String name;
        public final List<Integer> dependencies;

        Resource(
                int handle,
                int defaultAlternative,
                int dependencyStart,
                int dependencyCount,
                int lane,
                int qualityContract,
                int flags,
                int stableType,
                long rawBytes,
                long payloadOffset,
                long integrity32,
                String name,
                List<Integer> dependencies) {
            this.handle = handle;
            this.defaultAlternative = defaultAlternative;
            this.dependencyStart = dependencyStart;
            this.dependencyCount = dependencyCount;
            this.lane = lane;
            this.qualityContract = qualityContract;
            this.flags = flags;
            this.stableType = stableType;
            this.rawBytes = rawBytes;
            this.payloadOffset = payloadOffset;
            this.integrity32 = integrity32;
            this.name = name;
            this.dependencies = Collections.unmodifiableList(dependencies);
        }

        public String stableTypeText() {
            byte[] bytes = new byte[] {
                (byte) (stableType & 0xff),
                (byte) ((stableType >>> 8) & 0xff),
                (byte) ((stableType >>> 16) & 0xff),
                (byte) ((stableType >>> 24) & 0xff)
            };
            return new String(bytes, java.nio.charset.StandardCharsets.US_ASCII);
        }
    }

    public static final class Package {
        private final MappedByteBuffer mapped;
        private final List<Resource> resources;
        private final JSONObject manifest;
        private final String rootSha256;
        private final String buildId;

        Package(
                MappedByteBuffer mapped,
                List<Resource> resources,
                JSONObject manifest,
                String rootSha256,
                String buildId) {
            this.mapped = mapped;
            this.resources = Collections.unmodifiableList(resources);
            this.manifest = manifest;
            this.rootSha256 = rootSha256;
            this.buildId = buildId;
        }

        public long mappedBytes() {
            return mapped.capacity();
        }

        public String rootSha256() {
            return rootSha256;
        }

        public String buildId() {
            return buildId;
        }

        public JSONObject manifest() {
            return manifest;
        }

        public List<Resource> resources() {
            return resources;
        }

        public Resource resource(int handle) throws IOException {
            if (handle < 0 || handle >= resources.size()) {
                throw error("ERR_RESOURCE_HANDLE", String.valueOf(handle));
            }
            return resources.get(handle);
        }

        /** Returns a zero-copy, read-only view into the mapped package. */
        public ByteBuffer resourceBuffer(int handle) throws IOException {
            Resource resource = resource(handle);
            if (resource.payloadOffset > Integer.MAX_VALUE
                    || resource.rawBytes > Integer.MAX_VALUE) {
                throw error("ERR_RESOURCE_TOO_LARGE", String.valueOf(handle));
            }
            ByteBuffer view = mapped.asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN);
            view.position((int) resource.payloadOffset);
            view.limit((int) (resource.payloadOffset + resource.rawBytes));
            return view.slice().order(ByteOrder.LITTLE_ENDIAN).asReadOnlyBuffer();
        }
    }

    private static final class Header {
        int resourceCount;
        int chunkCount;
        int alternativeCount;
        int dependencyCount;
        long resourceTableOffset;
        long chunkTableOffset;
        long alternativeTableOffset;
        long dependencyTableOffset;
        long manifestOffset;
        long coldIntegrityTableOffset;
        long fileSize;
        long buildId;
        byte[] rootSha256;
    }

    private static final class Alternative {
        int group;
        long offsetPages;
        long storedBytes;
        long rawBytes;
        int codec;
        int quality;
        long integrity32;
    }

    private SolumSlpkV3() {
    }

    public static Package openAsset(AssetManager assets, String path) throws IOException {
        if (assets == null) throw error("ERR_ASSET_MANAGER_MISSING", path);
        try (AssetFileDescriptor descriptor = assets.openFd(path);
             FileInputStream input = descriptor.createInputStream();
             FileChannel channel = input.getChannel()) {
            long length = descriptor.getDeclaredLength();
            if (length <= 0L || length > Integer.MAX_VALUE) {
                throw error("ERR_PACKAGE_SIZE", String.valueOf(length));
            }
            MappedByteBuffer mapped = channel.map(
                FileChannel.MapMode.READ_ONLY,
                descriptor.getStartOffset(),
                length);
            mapped.order(ByteOrder.LITTLE_ENDIAN);
            return validate(mapped);
        } catch (java.io.FileNotFoundException compressedAsset) {
            throw error(
                "ERR_ASSET_NOT_MAPPABLE",
                path + " (package must be stored with aapt noCompress slpk)");
        }
    }

    public static Package openFile(File file) throws IOException {
        if (file == null || !file.isFile()) {
            throw error("ERR_PACKAGE_MISSING", String.valueOf(file));
        }
        long length = file.length();
        if (length <= 0L || length > Integer.MAX_VALUE) {
            throw error("ERR_PACKAGE_SIZE", String.valueOf(length));
        }
        try (FileInputStream input = new FileInputStream(file);
             FileChannel channel = input.getChannel()) {
            MappedByteBuffer mapped = channel.map(
                FileChannel.MapMode.READ_ONLY, 0L, length);
            mapped.order(ByteOrder.LITTLE_ENDIAN);
            return validate(mapped);
        }
    }

    private static Package validate(MappedByteBuffer mapped) throws IOException {
        ByteBuffer data = mapped.asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN);
        Header header = readHeader(data);
        if (header.fileSize != data.capacity()) {
            throw error(
                "ERR_FILE_SIZE",
                "header=" + header.fileSize + " actual=" + data.capacity());
        }
        byte[] calculatedRoot = digestWithZeroedRoot(data);
        if (!MessageDigest.isEqual(calculatedRoot, header.rootSha256)) {
            throw error("ERR_ROOT_SHA256", "package digest mismatch");
        }

        checkedRange(
            header.resourceTableOffset,
            (long) header.resourceCount * RESOURCE_SIZE,
            header.fileSize,
            "resource_table");
        checkedRange(
            header.chunkTableOffset,
            (long) header.chunkCount * CHUNK_SIZE,
            header.fileSize,
            "chunk_table");
        checkedRange(
            header.alternativeTableOffset,
            (long) header.alternativeCount * ALTERNATIVE_SIZE,
            header.fileSize,
            "alternative_table");
        checkedRange(
            header.dependencyTableOffset,
            (long) header.dependencyCount * DEPENDENCY_SIZE,
            header.fileSize,
            "dependency_table");
        checkedRange(
            header.coldIntegrityTableOffset,
            (long) header.resourceCount * 32L,
            header.fileSize,
            "cold_integrity_table");

        JSONObject manifest = readManifest(data, header);
        JSONArray manifestResources = manifest.optJSONArray("resources");
        if (manifestResources == null
                || manifestResources.length() != header.resourceCount) {
            throw error("ERR_MANIFEST_RESOURCES", "count mismatch");
        }

        int[] dependencies = new int[header.dependencyCount];
        for (int index = 0; index < dependencies.length; index++) {
            dependencies[index] = data.getInt(toInt(
                header.dependencyTableOffset + (long) index * DEPENDENCY_SIZE));
            if (dependencies[index] < 0
                    || dependencies[index] >= header.resourceCount) {
                throw error(
                    "ERR_DEPENDENCY_HANDLE",
                    String.valueOf(dependencies[index]));
            }
        }

        Alternative[] alternatives = new Alternative[header.alternativeCount];
        for (int index = 0; index < alternatives.length; index++) {
            int offset = toInt(
                header.alternativeTableOffset + (long) index * ALTERNATIVE_SIZE);
            Alternative alternative = new Alternative();
            alternative.group = data.getInt(offset);
            alternative.offsetPages = u32(data.getInt(offset + 4));
            alternative.storedBytes = u32(data.getInt(offset + 8));
            alternative.rawBytes = u32(data.getInt(offset + 12));
            alternative.codec = data.get(offset + 22) & 0xff;
            alternative.quality = data.get(offset + 23) & 0xff;
            alternative.integrity32 = u32(data.getInt(offset + 24));
            if (alternative.group < 0
                    || alternative.group >= header.resourceCount) {
                throw error("ERR_ALTERNATIVE_GROUP", String.valueOf(index));
            }
            if (alternative.codec != CODEC_RAW) {
                throw error("ERR_UNSUPPORTED_CODEC", String.valueOf(index));
            }
            if (alternative.quality != QUALITY_STRICT_EXACT) {
                throw error("ERR_NON_EXACT_BASELINE", String.valueOf(index));
            }
            if (alternative.storedBytes != alternative.rawBytes) {
                throw error("ERR_RAW_SIZE_MISMATCH", String.valueOf(index));
            }
            checkedRange(
                alternative.offsetPages << MINIMUM_PAGE_SHIFT,
                alternative.storedBytes,
                header.fileSize,
                "alternative_" + index);
            alternatives[index] = alternative;
        }

        boolean[] chunkForResource = new boolean[header.resourceCount];
        long previousEnd = -1L;
        for (int index = 0; index < header.chunkCount; index++) {
            int offset = toInt(
                header.chunkTableOffset + (long) index * CHUNK_SIZE);
            int resourceHandle = data.getInt(offset);
            int alternativeIndex = data.getInt(offset + 4);
            long fileOffset = data.getLong(offset + 8);
            long storedBytes = u32(data.getInt(offset + 16));
            long rawBytes = u32(data.getInt(offset + 20));
            long integrity32 = u32(data.getInt(offset + 24));
            int codec = data.get(offset + 34) & 0xff;
            int quality = data.get(offset + 35) & 0xff;
            if (resourceHandle < 0 || resourceHandle >= header.resourceCount) {
                throw error("ERR_CHUNK_RESOURCE_HANDLE", String.valueOf(index));
            }
            if (alternativeIndex < 0
                    || alternativeIndex >= alternatives.length) {
                throw error("ERR_CHUNK_ALTERNATIVE", String.valueOf(index));
            }
            if ((fileOffset & (MINIMUM_PAGE_SIZE - 1L)) != 0L) {
                throw error("ERR_CHUNK_ALIGNMENT", String.valueOf(index));
            }
            checkedRange(fileOffset, storedBytes, header.fileSize, "chunk_" + index);
            Alternative alternative = alternatives[alternativeIndex];
            if (alternative.group != resourceHandle
                    || (alternative.offsetPages << MINIMUM_PAGE_SHIFT) != fileOffset
                    || alternative.storedBytes != storedBytes
                    || alternative.rawBytes != rawBytes
                    || alternative.integrity32 != integrity32
                    || alternative.codec != codec
                    || alternative.quality != quality) {
                throw error(
                    "ERR_CHUNK_ALTERNATIVE_MISMATCH", String.valueOf(index));
            }
            if (fileOffset < previousEnd) {
                throw error("ERR_CHUNK_OVERLAP", String.valueOf(index));
            }
            previousEnd = fileOffset + storedBytes;
            chunkForResource[resourceHandle] = true;
        }

        ArrayList<Resource> resources = new ArrayList<>(header.resourceCount);
        for (int handle = 0; handle < header.resourceCount; handle++) {
            int offset = toInt(
                header.resourceTableOffset + (long) handle * RESOURCE_SIZE);
            int defaultAlternative = data.getInt(offset);
            int dependencyStart = data.getInt(offset + 4);
            long rawBytes = u32(data.getInt(offset + 12));
            int dependencyCount = data.getShort(offset + 16) & 0xffff;
            int lane = data.get(offset + 18) & 0xff;
            int quality = data.get(offset + 19) & 0xff;
            int flags = data.getInt(offset + 20);
            int stableType = data.getInt(offset + 24);
            long integrity32 = u32(data.getInt(offset + 28));
            if (defaultAlternative < 0
                    || defaultAlternative >= alternatives.length) {
                throw error("ERR_DEFAULT_ALTERNATIVE", String.valueOf(handle));
            }
            if (dependencyStart < 0
                    || dependencyStart + dependencyCount > dependencies.length) {
                throw error("ERR_RESOURCE_DEPENDENCIES", String.valueOf(handle));
            }
            if (rawBytes <= 0L || rawBytes > MAX_RAW_RESOURCE_BYTES) {
                throw error("ERR_RESOURCE_RAW_BYTES", String.valueOf(handle));
            }
            if (quality != QUALITY_STRICT_EXACT || !chunkForResource[handle]) {
                throw error("ERR_RESOURCE_QUALITY_OR_CHUNK", String.valueOf(handle));
            }
            Alternative alternative = alternatives[defaultAlternative];
            long payloadOffset = alternative.offsetPages << MINIMUM_PAGE_SHIFT;
            if (alternative.group != handle || alternative.rawBytes != rawBytes) {
                throw error(
                    "ERR_RESOURCE_ALTERNATIVE_MISMATCH", String.valueOf(handle));
            }
            ByteBuffer payload = slice(data, payloadOffset, rawBytes);
            if (crc32(payload) != integrity32) {
                throw error("ERR_RESOURCE_INTEGRITY32", String.valueOf(handle));
            }
            int coldOffset = toInt(header.coldIntegrityTableOffset + handle * 32L);
            byte[] expectedSha = bytes(data, coldOffset, 32);
            byte[] payloadSha = sha256(payload);
            if (!MessageDigest.isEqual(expectedSha, payloadSha)) {
                throw error("ERR_RESOURCE_SHA256", String.valueOf(handle));
            }
            JSONObject manifestResource = manifestResources.optJSONObject(handle);
            if (manifestResource == null
                    || !hex(expectedSha).equals(
                        manifestResource.optString("sourceSha256"))) {
                throw error(
                    "ERR_MANIFEST_RESOURCE_SHA256", String.valueOf(handle));
            }
            ArrayList<Integer> resourceDependencies =
                new ArrayList<>(dependencyCount);
            for (int index = 0; index < dependencyCount; index++) {
                resourceDependencies.add(
                    dependencies[dependencyStart + index]);
            }
            resources.add(new Resource(
                handle,
                defaultAlternative,
                dependencyStart,
                dependencyCount,
                lane,
                quality,
                flags,
                stableType,
                rawBytes,
                payloadOffset,
                integrity32,
                manifestResource.optString("name", ""),
                resourceDependencies));
        }

        return new Package(
            mapped,
            resources,
            manifest,
            hex(header.rootSha256),
            String.format(Locale.US, "%016x", header.buildId));
    }

    private static Header readHeader(ByteBuffer data) throws IOException {
        if (data.capacity() < HEADER_SIZE) {
            throw error("ERR_TRUNCATED_HEADER", String.valueOf(data.capacity()));
        }
        if (data.get(0) != 'S' || data.get(1) != 'L'
                || data.get(2) != 'P' || data.get(3) != '3') {
            throw error("ERR_BAD_MAGIC", "expected SLP3");
        }
        int major = data.getShort(4) & 0xffff;
        int minor = data.getShort(6) & 0xffff;
        int minimumPageShift = data.get(8) & 0xff;
        int preferredPageShift = data.get(9) & 0xff;
        if (major != 3 || minor > 0) {
            throw error(
                "ERR_UNSUPPORTED_VERSION", major + "." + minor);
        }
        if (minimumPageShift != MINIMUM_PAGE_SHIFT
                || preferredPageShift < minimumPageShift) {
            throw error(
                "ERR_PAGE_SHIFT",
                minimumPageShift + "/" + preferredPageShift);
        }
        Header header = new Header();
        header.resourceCount = data.getInt(12);
        header.chunkCount = data.getInt(16);
        header.alternativeCount = data.getInt(20);
        header.dependencyCount = data.getInt(24);
        header.resourceTableOffset = data.getLong(28);
        header.chunkTableOffset = data.getLong(36);
        header.alternativeTableOffset = data.getLong(44);
        header.dependencyTableOffset = data.getLong(52);
        header.manifestOffset = data.getLong(60);
        header.coldIntegrityTableOffset = data.getLong(68);
        header.fileSize = data.getLong(76);
        header.buildId = data.getLong(84);
        header.rootSha256 = bytes(data, ROOT_SHA256_OFFSET, ROOT_SHA256_SIZE);
        if (header.resourceCount <= 0
                || header.resourceCount > MAX_RESOURCE_COUNT
                || header.chunkCount < 0
                || header.alternativeCount < 0
                || header.dependencyCount < 0) {
            throw error("ERR_TABLE_COUNT", String.valueOf(header.resourceCount));
        }
        for (int index = 132; index < HEADER_SIZE; index++) {
            if (data.get(index) != 0) {
                throw error("ERR_RESERVED_NONZERO", String.valueOf(index));
            }
        }
        return header;
    }

    private static JSONObject readManifest(ByteBuffer data, Header header)
            throws IOException {
        checkedRange(header.manifestOffset, 4L, header.fileSize, "manifest_size");
        int offset = toInt(header.manifestOffset);
        long length = u32(data.getInt(offset));
        checkedRange(
            header.manifestOffset + 4L, length, header.fileSize, "manifest");
        byte[] bytes = bytes(data, offset + 4, toInt(length));
        try {
            JSONObject manifest = new JSONObject(
                new String(bytes, java.nio.charset.StandardCharsets.UTF_8));
            if (!"solum.slpk.manifest/v3".equals(
                    manifest.optString("schema"))) {
                throw error(
                    "ERR_MANIFEST_SCHEMA",
                    manifest.optString("schema", "missing"));
            }
            if (!"STRICT_EXACT".equals(
                    manifest.optString("qualityContract"))) {
                throw error(
                    "ERR_MANIFEST_QUALITY",
                    manifest.optString("qualityContract", "missing"));
            }
            return manifest;
        } catch (org.json.JSONException jsonError) {
            throw error("ERR_MANIFEST_JSON", jsonError.getMessage());
        }
    }

    private static ByteBuffer slice(ByteBuffer data, long offset, long size)
            throws IOException {
        int start = toInt(offset);
        int end = toInt(offset + size);
        ByteBuffer view = data.asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN);
        view.position(start);
        view.limit(end);
        return view.slice().order(ByteOrder.LITTLE_ENDIAN).asReadOnlyBuffer();
    }

    private static byte[] digestWithZeroedRoot(ByteBuffer data)
            throws IOException {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            digest.update(slice(data, 0, ROOT_SHA256_OFFSET));
            digest.update(new byte[ROOT_SHA256_SIZE]);
            digest.update(slice(
                data,
                ROOT_SHA256_OFFSET + ROOT_SHA256_SIZE,
                data.capacity() - ROOT_SHA256_OFFSET - ROOT_SHA256_SIZE));
            return digest.digest();
        } catch (java.security.GeneralSecurityException error) {
            throw error("ERR_SHA256_UNAVAILABLE", error.getMessage());
        }
    }

    private static byte[] sha256(ByteBuffer data) throws IOException {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            digest.update(data.asReadOnlyBuffer());
            return digest.digest();
        } catch (java.security.GeneralSecurityException error) {
            throw error("ERR_SHA256_UNAVAILABLE", error.getMessage());
        }
    }

    private static long crc32(ByteBuffer data) {
        CRC32 crc = new CRC32();
        ByteBuffer copy = data.asReadOnlyBuffer();
        byte[] buffer = new byte[Math.min(
            64 * 1024, Math.max(1, copy.remaining()))];
        while (copy.hasRemaining()) {
            int count = Math.min(copy.remaining(), buffer.length);
            copy.get(buffer, 0, count);
            crc.update(buffer, 0, count);
        }
        return crc.getValue();
    }

    private static byte[] bytes(ByteBuffer data, int offset, int length) {
        byte[] result = new byte[length];
        ByteBuffer copy = data.asReadOnlyBuffer();
        copy.position(offset);
        copy.get(result);
        return result;
    }

    private static void checkedRange(
            long offset, long size, long fileSize, String label)
            throws IOException {
        if (offset < 0L || size < 0L || offset > fileSize
                || size > fileSize - offset) {
            throw error(
                "ERR_RANGE_OOB",
                label + " offset=" + offset + " size=" + size
                    + " file=" + fileSize);
        }
    }

    private static int toInt(long value) throws IOException {
        if (value < 0L || value > Integer.MAX_VALUE) {
            throw error("ERR_INTEGER_RANGE", String.valueOf(value));
        }
        return (int) value;
    }

    private static long u32(int value) {
        return value & 0xffffffffL;
    }

    private static String hex(byte[] data) {
        StringBuilder result = new StringBuilder(data.length * 2);
        for (byte value : data) {
            result.append(String.format(Locale.US, "%02x", value & 0xff));
        }
        return result.toString();
    }

    private static IOException error(String code, String detail) {
        return new IOException(
            code + ": " + (detail == null ? "unknown" : detail));
    }
}
