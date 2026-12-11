package com.solum.engine.matter;

import java.io.DataInput;
import java.io.DataOutput;
import java.io.IOException;

/** Immutable authored substance data in SI units. Not a visual material or a solver. */
public final class SolumMatterProfile {
    public static final int SCHEMA = 1;
    public final String id, provenance;
    public final long revision;
    public final double densityKgM3;
    /** This initial portable profile deliberately supports [0,1], without clamping. */
    public final float friction, restitution;

    public SolumMatterProfile(String id, long revision, double densityKgM3,
            float friction, float restitution, String provenance) {
        SolumMatterNative.requireReady();
        SolumMatterNative.validateProfile(id, revision, densityKgM3, friction, restitution, provenance);
        this.id = id; this.revision = revision; this.densityKgM3 = densityKgM3;
        this.friction = friction; this.restitution = restitution; this.provenance = provenance;
    }

    public SolumMatterProfile edited(double density, float friction, float restitution) {
        return new SolumMatterProfile(id, SolumMatterNative.nextRevision(revision), density, friction, restitution, provenance);
    }

    public void write(DataOutput out) throws IOException {
        out.writeInt(SCHEMA); out.writeUTF(id); out.writeLong(revision);
        out.writeDouble(densityKgM3); out.writeFloat(friction); out.writeFloat(restitution);
        out.writeUTF(provenance);
    }

    public static SolumMatterProfile read(DataInput in) throws IOException {
        if (in.readInt() != SCHEMA) throw new IOException("MATTER_SCHEMA_UNSUPPORTED");
        try {
            return new SolumMatterProfile(in.readUTF(), in.readLong(), in.readDouble(),
                in.readFloat(), in.readFloat(), in.readUTF());
        } catch (IllegalArgumentException error) {
            throw new IOException("MATTER_DECODE_INVALID", error);
        }
    }

}
