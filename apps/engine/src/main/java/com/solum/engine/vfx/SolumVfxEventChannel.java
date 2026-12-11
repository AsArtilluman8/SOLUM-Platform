package com.solum.engine.vfx;

/**
 * Allocation-free bounded typed event stream shared by compatible VFX systems.
 * Gameplay/world remains authoritative; overflow drops oldest cosmetic work with a receipt.
 */
public final class SolumVfxEventChannel {
    public enum Type { IMPACT, FOOTSTEP, SPLASH, PROJECTILE, CUSTOM }

    public static final class Record {
        public long eventId;
        public Type type = Type.CUSTOM;
        public float positionX, positionY, positionZ;
        public float normalX, normalY = 1.0f, normalZ;
        public float energy;
        public long sourceEntity;
        public String surfaceSemanticId = "UNKNOWN";
        public String matterId = "UNKNOWN";
        public long timeNanos;
        public long revision;

        public void copyFrom(Record source) {
            eventId = source.eventId; type = source.type;
            positionX = source.positionX; positionY = source.positionY;
            positionZ = source.positionZ; normalX = source.normalX;
            normalY = source.normalY; normalZ = source.normalZ;
            energy = source.energy; sourceEntity = source.sourceEntity;
            surfaceSemanticId = source.surfaceSemanticId;
            matterId = source.matterId; timeNanos = source.timeNanos;
            revision = source.revision;
        }
    }

    private final Record[] records;
    private int head;
    private int size;
    private long published;
    private long consumed;
    private long overflowDropped;

    public SolumVfxEventChannel(int capacity) {
        int bounded = Math.max(1, Math.min(256, capacity));
        records = new Record[bounded];
        for (int index = 0; index < bounded; index++) records[index] = new Record();
    }

    public synchronized void publish(Record source) {
        if (source == null) return;
        int write;
        if (size == records.length) {
            write = head;
            head = (head + 1) % records.length;
            overflowDropped++;
        } else {
            write = (head + size) % records.length;
            size++;
        }
        records[write].copyFrom(source);
        published++;
    }

    /** Drains into caller-owned records to avoid per-event allocations. */
    public synchronized int drain(Record[] output, int maximum) {
        if (output == null) return 0;
        int count = Math.min(Math.min(size, maximum), output.length);
        for (int index = 0; index < count; index++) {
            if (output[index] == null) output[index] = new Record();
            output[index].copyFrom(records[(head + index) % records.length]);
        }
        head = (head + count) % records.length;
        size -= count;
        consumed += count;
        return count;
    }

    /** Clears pending cosmetic events when their recipe/channel owner changes or is disabled. */
    public synchronized void clear() {
        head = 0;
        size = 0;
    }

    public synchronized int size() { return size; }
    public synchronized long published() { return published; }
    public synchronized long consumed() { return consumed; }
    public synchronized long overflowDropped() { return overflowDropped; }
}
