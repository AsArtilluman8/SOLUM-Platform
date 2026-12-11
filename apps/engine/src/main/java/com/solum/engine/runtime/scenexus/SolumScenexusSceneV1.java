package com.solum.engine.runtime.scenexus;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Locale;

/** Generic read-only view over one fixed Scenexus SCENE payload. */
public final class SolumScenexusSceneV1 {
    public static final int MAJOR_VERSION = 1;
    public static final int MINOR_VERSION = 0;
    public static final int HEADER_BYTES = 128;
    public static final int RECORD_BYTES = 192;
    public static final int REPRESENTATION_BYTES = 96;
    public static final int DEPENDENCY_BYTES = 4;
    public static final int INVALID_HANDLE = -1;

    public static final int FLAG_STATIC = 1 << 0;
    public static final int FLAG_DYNAMIC = 1 << 1;
    public static final int FLAG_INTERACTION = 1 << 2;
    public static final int FLAG_SOURCE_ONLY = 1 << 3;
    public static final int FLAG_ALTERNATE_CAPABLE = 1 << 4;
    public static final int FLAG_VEGETATION = 1 << 5;
    public static final int FLAG_NON_VEGETATION = 1 << 6;
    public static final int FLAG_VALID = 1 << 7;

    public static final int REP_FLAG_SOURCE = 1 << 0;
    public static final int REP_FLAG_RUNTIME_ELIGIBLE = 1 << 1;
    public static final int REP_FLAG_FAIL_CLOSED_FALLBACK = 1 << 4;

    private static final int FINGERPRINT_OFFSET = 72;
    private static final int FINGERPRINT_BYTES = 32;

    public static final class FormatException extends IOException {
        public final String code;

        FormatException(String code, String detail) {
            super(code + ": " + detail);
            this.code = code;
        }
    }

    public static final class Summary {
        public final int schemaMajor;
        public final int schemaMinor;
        public final int recordCount;
        public final int vegetationRecordCount;
        public final int nonVegetationRecordCount;
        public final int sourceOnlyCount;
        public final int alternateCapableCount;
        public final int representationCount;
        public final int dependencyCount;
        public final long packageGeneration;
        public final String inventoryFingerprint;
        public final boolean healthy;
        public final boolean fallbackAvailable;

        Summary(
                int recordCount, int vegetationRecordCount,
                int nonVegetationRecordCount, int sourceOnlyCount,
                int alternateCapableCount, int representationCount,
                int dependencyCount, long packageGeneration,
                String inventoryFingerprint) {
            this.schemaMajor = MAJOR_VERSION;
            this.schemaMinor = MINOR_VERSION;
            this.recordCount = recordCount;
            this.vegetationRecordCount = vegetationRecordCount;
            this.nonVegetationRecordCount = nonVegetationRecordCount;
            this.sourceOnlyCount = sourceOnlyCount;
            this.alternateCapableCount = alternateCapableCount;
            this.representationCount = representationCount;
            this.dependencyCount = dependencyCount;
            this.packageGeneration = packageGeneration;
            this.inventoryFingerprint = inventoryFingerprint;
            this.healthy = true;
            this.fallbackAvailable = true;
        }
    }

    /** Lightweight indexed view; it owns no copy of the record. */
    public static final class RecordView {
        private final SolumScenexusSceneV1 owner;
        private final int index;

        RecordView(SolumScenexusSceneV1 owner, int index) {
            this.owner = owner;
            this.index = index;
        }

        private int offset() { return owner.recordOffset + index * RECORD_BYTES; }
        public int index() { return index; }
        public long stableId() { return owner.data.getLong(offset()); }
        public long sourceEntityId() { return owner.data.getLong(offset() + 8); }
        public long parentId() { return owner.data.getLong(offset() + 16); }
        public float centerX() { return owner.data.getFloat(offset() + 24); }
        public float centerY() { return owner.data.getFloat(offset() + 28); }
        public float centerZ() { return owner.data.getFloat(offset() + 32); }
        public float extentX() { return owner.data.getFloat(offset() + 36); }
        public float extentY() { return owner.data.getFloat(offset() + 40); }
        public float extentZ() { return owner.data.getFloat(offset() + 44); }
        public int flags() { return owner.data.getInt(offset() + 48); }
        public int kind() { return owner.u16(offset() + 52); }
        public int coverageClass() { return owner.u16(offset() + 54); }
        public int materialClass() { return owner.u16(offset() + 56); }
        public int representationCount() { return owner.u16(offset() + 58); }
        public int representationStart() { return owner.data.getInt(offset() + 60); }
        public int dependencyStart() { return owner.data.getInt(offset() + 64); }
        public int dependencyCount() { return owner.u16(offset() + 68); }
        public long sourcePrimitiveCount() { return owner.u32(offset() + 72); }
        public long sourcePrimitivesPerInstance() { return owner.u32(offset() + 76); }
        public long sourceInstanceCount() { return owner.u32(offset() + 80); }
        public int sourceGeometryHandle() { return owner.data.getInt(offset() + 84); }
        public int sourceMaterialHandle() { return owner.data.getInt(offset() + 88); }
        public long validityGeneration() { return owner.u32(offset() + 92); }
        public int materialTemplateId() { return owner.data.getInt(offset() + 96); }
        public int materialFeatureMask() { return owner.data.getInt(offset() + 100); }
        public int parameterBlockId() { return owner.data.getInt(offset() + 104); }
        public int textureSetId() { return owner.data.getInt(offset() + 108); }
        public int shaderVariantId() { return owner.data.getInt(offset() + 112); }
        public int materialCostClass() { return owner.data.getInt(offset() + 116); }
        public float sourceBoundingRadiusMeters() {
            return owner.data.getFloat(offset() + 124);
        }
        public float maximumUniformScale() { return owner.data.getFloat(offset() + 128); }
        public float importanceScale() { return owner.data.getFloat(offset() + 132); }
        public float enterErrorPixels() { return owner.data.getFloat(offset() + 136); }
        public float exitErrorPixels() { return owner.data.getFloat(offset() + 140); }
        public float enterFootprintPixels() { return owner.data.getFloat(offset() + 144); }
        public float exitFootprintPixels() { return owner.data.getFloat(offset() + 148); }
        public float interactionPromotionRadiusMeters() {
            return owner.data.getFloat(offset() + 152);
        }
        public float localCenterX() { return owner.data.getFloat(offset() + 156); }
        public float localCenterY() { return owner.data.getFloat(offset() + 160); }
        public float localCenterZ() { return owner.data.getFloat(offset() + 164); }
        public float localExtentX() { return owner.data.getFloat(offset() + 168); }
        public float localExtentY() { return owner.data.getFloat(offset() + 172); }
        public float localExtentZ() { return owner.data.getFloat(offset() + 176); }
        public boolean sourceOnly() { return (flags() & FLAG_SOURCE_ONLY) != 0; }
        public boolean alternateCapable() {
            return (flags() & FLAG_ALTERNATE_CAPABLE) != 0;
        }
        public RepresentationView representation(int relativeIndex) {
            if (relativeIndex < 0 || relativeIndex >= representationCount()) {
                throw new IndexOutOfBoundsException("representation=" + relativeIndex);
            }
            return owner.representation(representationStart() + relativeIndex);
        }
        public int dependency(int relativeIndex) {
            if (relativeIndex < 0 || relativeIndex >= dependencyCount()) {
                throw new IndexOutOfBoundsException("dependency=" + relativeIndex);
            }
            return owner.dependency(dependencyStart() + relativeIndex);
        }
        public RepresentationView source() { return representation(0); }
    }

    /** Lightweight indexed view; it owns no copy of representation metadata. */
    public static final class RepresentationView {
        private final SolumScenexusSceneV1 owner;
        private final int index;

        RepresentationView(SolumScenexusSceneV1 owner, int index) {
            this.owner = owner;
            this.index = index;
        }

        private int offset() {
            return owner.representationOffset + index * REPRESENTATION_BYTES;
        }
        public int index() { return index; }
        public long stableId() { return owner.data.getLong(offset()); }
        public long ownerRecordId() { return owner.data.getLong(offset() + 8); }
        public int geometryHandle() { return owner.data.getInt(offset() + 16); }
        public int materialHandle() { return owner.data.getInt(offset() + 20); }
        public long trianglesPerInstance() { return owner.u32(offset() + 24); }
        public long verticesPerInstance() { return owner.u32(offset() + 28); }
        public long logicalGeometryBytes() { return owner.data.getLong(offset() + 32); }
        public long totalPrimitiveCost() { return owner.data.getLong(offset() + 40); }
        public float coverageCostRatio() { return owner.data.getFloat(offset() + 48); }
        public float overlapCostRatio() { return owner.data.getFloat(offset() + 52); }
        public float maximumObjectSpaceErrorMeters() {
            return owner.data.getFloat(offset() + 56);
        }
        public float maximumCoverageErrorMeters() {
            return owner.data.getFloat(offset() + 60);
        }
        public int flags() { return owner.data.getInt(offset() + 64); }
        public int geometryStrategy() { return owner.u16(offset() + 68); }
        public int coverageStrategy() { return owner.u16(offset() + 70); }
        public int thinSurfacePolicy() { return owner.u16(offset() + 72); }
        public int materialStrategy() { return owner.u16(offset() + 74); }
        public int lightingSupport() { return owner.u8(offset() + 76); }
        public int shadowSupport() { return owner.u8(offset() + 77); }
        public int windSupport() { return owner.u8(offset() + 78); }
        public int interactionSupport() { return owner.u8(offset() + 79); }
        public long materialTextureSamples() { return owner.u32(offset() + 80); }
        public long materialCostClass() { return owner.u32(offset() + 84); }
        public long validityGeneration() { return owner.u32(offset() + 88); }
        public boolean source() { return (flags() & REP_FLAG_SOURCE) != 0; }
    }

    private final ByteBuffer data;
    private final int resourceCount;
    private final int recordCount;
    private final int representationCount;
    private final int dependencyCount;
    private final int recordOffset;
    private final int representationOffset;
    private final int dependencyOffset;
    private final long generation;
    private final Summary summary;

    private SolumScenexusSceneV1(ByteBuffer source, int resourceCount)
            throws FormatException {
        this.data = source.asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN);
        this.resourceCount = resourceCount;
        if (data.remaining() < HEADER_BYTES) fail("ERR_TRUNCATED_HEADER", data.remaining());
        int base = data.position();
        if (data.get(base) != 'S' || data.get(base + 1) != 'C'
                || data.get(base + 2) != 'N' || data.get(base + 3) != 'X') {
            fail("ERR_MAGIC", "not_SCNX");
        }
        int major = u16(base + 4);
        int minor = u16(base + 6);
        if (major != MAJOR_VERSION || minor > MINOR_VERSION) {
            fail("ERR_SCHEMA_VERSION", major + "." + minor);
        }
        if (data.getInt(base + 8) != HEADER_BYTES
                || data.getInt(base + 12) != RECORD_BYTES
                || data.getInt(base + 16) != REPRESENTATION_BYTES
                || data.getInt(base + 20) != DEPENDENCY_BYTES) {
            fail("ERR_SCHEMA_SIZES", "fixed_abi_mismatch");
        }
        this.recordCount = positiveCount(data.getInt(base + 24), "records");
        this.representationCount = positiveCount(
            data.getInt(base + 28), "representations");
        this.dependencyCount = positiveCount(data.getInt(base + 32), "dependencies");
        if (data.getInt(base + 36) != 0) fail("ERR_HEADER_FLAGS", data.getInt(base + 36));
        this.recordOffset = exactInt(data.getLong(base + 40), "recordOffset");
        this.representationOffset = exactInt(
            data.getLong(base + 48), "representationOffset");
        this.dependencyOffset = exactInt(data.getLong(base + 56), "dependencyOffset");
        this.generation = data.getLong(base + 64);
        if (generation == 0L) fail("ERR_GENERATION", "zero");
        if (recordOffset != HEADER_BYTES
                || representationOffset != checkedAdd(
                    recordOffset, checkedMultiply(recordCount, RECORD_BYTES))
                || dependencyOffset != checkedAdd(
                    representationOffset,
                    checkedMultiply(representationCount, REPRESENTATION_BYTES))
                || data.limit() - base != checkedAdd(
                    dependencyOffset, checkedMultiply(dependencyCount, DEPENDENCY_BYTES))) {
            fail("ERR_TABLE_RANGES", data.limit() - base);
        }
        for (int offset = base + 104; offset < base + HEADER_BYTES; offset++) {
            if (data.get(offset) != 0) fail("ERR_HEADER_RESERVED", offset - base);
        }
        validateRecords();
        int vegetation = 0;
        int nonVegetation = 0;
        int sourceOnly = 0;
        int alternate = 0;
        for (int index = 0; index < recordCount; index++) {
            int flags = record(index).flags();
            if ((flags & FLAG_VEGETATION) != 0) vegetation++;
            if ((flags & FLAG_NON_VEGETATION) != 0) nonVegetation++;
            if ((flags & FLAG_SOURCE_ONLY) != 0) sourceOnly++;
            if ((flags & FLAG_ALTERNATE_CAPABLE) != 0) alternate++;
        }
        this.summary = new Summary(
            recordCount, vegetation, nonVegetation, sourceOnly, alternate,
            representationCount, dependencyCount, generation,
            hex(base + FINGERPRINT_OFFSET, FINGERPRINT_BYTES));
    }

    public static SolumScenexusSceneV1 open(ByteBuffer source, int resourceCount)
            throws FormatException {
        if (source == null) fail("ERR_BUFFER_MISSING", "null");
        if (resourceCount <= 0) fail("ERR_RESOURCE_COUNT", resourceCount);
        return new SolumScenexusSceneV1(source.slice(), resourceCount);
    }

    public Summary summary() { return summary; }
    public int recordCount() { return recordCount; }
    public int representationCount() { return representationCount; }
    public int dependencyCount() { return dependencyCount; }
    public long generation() { return generation; }

    public RecordView record(int index) {
        if (index < 0 || index >= recordCount) {
            throw new IndexOutOfBoundsException("record=" + index);
        }
        return new RecordView(this, index);
    }

    public RecordView recordByStableId(long stableId) {
        int low = 0;
        int high = recordCount - 1;
        while (low <= high) {
            int middle = (low + high) >>> 1;
            long candidate = record(middle).stableId();
            int comparison = Long.compareUnsigned(candidate, stableId);
            if (comparison < 0) low = middle + 1;
            else if (comparison > 0) high = middle - 1;
            else return record(middle);
        }
        return null;
    }

    public RepresentationView representation(int index) {
        if (index < 0 || index >= representationCount) {
            throw new IndexOutOfBoundsException("representation=" + index);
        }
        return new RepresentationView(this, index);
    }

    public int dependency(int index) {
        if (index < 0 || index >= dependencyCount) {
            throw new IndexOutOfBoundsException("dependency=" + index);
        }
        return data.getInt(dependencyOffset + index * DEPENDENCY_BYTES);
    }

    private void validateRecords() throws FormatException {
        long previous = 0L;
        for (int index = 0; index < recordCount; index++) {
            RecordView record = record(index);
            if (record.stableId() == 0L
                    || (index > 0 && Long.compareUnsigned(record.stableId(), previous) <= 0)) {
                fail("ERR_RECORD_ORDER_OR_ID", index);
            }
            previous = record.stableId();
            boolean sourceOnly = (record.flags() & FLAG_SOURCE_ONLY) != 0;
            boolean alternateCapable =
                (record.flags() & FLAG_ALTERNATE_CAPABLE) != 0;
            if ((record.flags() & FLAG_VALID) == 0
                    || sourceOnly == alternateCapable) {
                fail("ERR_RECORD_FLAGS", index);
            }
            finite(record.centerX(), "centerX", index);
            finite(record.centerY(), "centerY", index);
            finite(record.centerZ(), "centerZ", index);
            nonNegative(record.extentX(), "extentX", index);
            nonNegative(record.extentY(), "extentY", index);
            nonNegative(record.extentZ(), "extentZ", index);
            nonNegative(record.localExtentX(), "localExtentX", index);
            nonNegative(record.localExtentY(), "localExtentY", index);
            nonNegative(record.localExtentZ(), "localExtentZ", index);
            range(record.representationStart(), record.representationCount(),
                representationCount, "representation", index);
            range(record.dependencyStart(), record.dependencyCount(),
                dependencyCount, "dependency", index);
            RepresentationView source = record.source();
            if (!source.source() || source.ownerRecordId() != record.stableId()
                    || source.geometryHandle() != record.sourceGeometryHandle()
                    || (source.flags() & REP_FLAG_FAIL_CLOSED_FALLBACK) == 0) {
                fail("ERR_SOURCE_FALLBACK", index);
            }
            for (int relative = 0; relative < record.representationCount(); relative++) {
                RepresentationView representation = record.representation(relative);
                if (representation.ownerRecordId() != record.stableId()) {
                    fail("ERR_REP_OWNER", index + "/" + relative);
                }
                resourceHandle(representation.geometryHandle(), "geometry", index);
                boolean dependencyFound = false;
                for (int dependency = 0; dependency < record.dependencyCount(); dependency++) {
                    if (record.dependency(dependency) == representation.geometryHandle()) {
                        dependencyFound = true;
                        break;
                    }
                }
                if (!dependencyFound) fail("ERR_REP_DEPENDENCY", index + "/" + relative);
                finite(representation.coverageCostRatio(), "coverageRatio", index);
                finite(representation.overlapCostRatio(), "overlapRatio", index);
                nonNegative(representation.maximumObjectSpaceErrorMeters(),
                    "objectError", index);
                nonNegative(representation.maximumCoverageErrorMeters(),
                    "coverageError", index);
                for (int reserved = representationOffset
                        + representation.index() * REPRESENTATION_BYTES + 92;
                        reserved < representationOffset
                            + (representation.index() + 1) * REPRESENTATION_BYTES;
                        reserved++) {
                    if (data.get(reserved) != 0) fail("ERR_REP_RESERVED", reserved);
                }
            }
            for (int dependency = 0; dependency < record.dependencyCount(); dependency++) {
                resourceHandle(record.dependency(dependency), "dependency", index);
            }
            for (int reserved = recordOffset + index * RECORD_BYTES + 180;
                    reserved < recordOffset + (index + 1) * RECORD_BYTES; reserved++) {
                if (data.get(reserved) != 0) fail("ERR_RECORD_RESERVED", reserved);
            }
        }
    }

    private void resourceHandle(int handle, String label, int index)
            throws FormatException {
        if (handle < 0 || handle >= resourceCount) {
            fail("ERR_RESOURCE_HANDLE", label + "/" + index + "=" + handle);
        }
    }

    private int u8(int offset) { return data.get(offset) & 0xff; }
    private int u16(int offset) { return data.getShort(offset) & 0xffff; }
    private long u32(int offset) { return data.getInt(offset) & 0xffffffffL; }

    private String hex(int offset, int size) {
        StringBuilder result = new StringBuilder(size * 2);
        for (int index = 0; index < size; index++) {
            result.append(String.format(
                Locale.US, "%02x", data.get(offset + index) & 0xff));
        }
        return result.toString();
    }

    private static int positiveCount(int value, String label) throws FormatException {
        if (value <= 0) fail("ERR_TABLE_COUNT", label + "=" + value);
        return value;
    }

    private static int exactInt(long value, String label) throws FormatException {
        if (value < 0L || value > Integer.MAX_VALUE) fail("ERR_INTEGER_RANGE", label);
        return (int)value;
    }

    private static int checkedMultiply(int left, int right) throws FormatException {
        try { return Math.multiplyExact(left, right); }
        catch (ArithmeticException error) { fail("ERR_INTEGER_OVERFLOW", "multiply"); }
        return 0;
    }

    private static int checkedAdd(int left, int right) throws FormatException {
        try { return Math.addExact(left, right); }
        catch (ArithmeticException error) { fail("ERR_INTEGER_OVERFLOW", "add"); }
        return 0;
    }

    private static void range(int start, int count, int limit, String label, int index)
            throws FormatException {
        if (start < 0 || count <= 0 || (long)start + count > limit) {
            fail("ERR_RECORD_RANGE", label + "/" + index);
        }
    }

    private static void finite(float value, String label, int index)
            throws FormatException {
        if (!Float.isFinite(value)) fail("ERR_NONFINITE", label + "/" + index);
    }

    private static void nonNegative(float value, String label, int index)
            throws FormatException {
        finite(value, label, index);
        if (value < 0.0f) fail("ERR_NEGATIVE", label + "/" + index);
    }

    private static void fail(String code, Object detail) throws FormatException {
        throw new FormatException(code, String.valueOf(detail));
    }
}
