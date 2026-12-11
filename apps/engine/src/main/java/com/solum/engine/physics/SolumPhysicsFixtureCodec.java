package com.solum.engine.physics;

import com.solum.engine.matter.SolumBodyMatterBinding;
import com.solum.engine.matter.SolumMatterProfile;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;

/** Bounded per-body authoring record, NOT a scene/project serializer or solver snapshot.
 * The caller's document/storage owner controls atomic publication. Inline profile snapshot
 * preserves custom values and revisions; reopening never substitutes current preset defaults.
 * Geometry-derived mass is recalculated, while explicit overrides remain explicit.
 */
public final class SolumPhysicsFixtureCodec {
    private static final int MAGIC = 0x534d4231; // SMB1
    private static final int SCHEMA = 2;
    public static final int MAX_BYTES = 16384;
    private SolumPhysicsFixtureCodec() { }

    public static byte[] encode(SolumPhysicsSceneBridge.FixtureSpec spec) throws IOException {
        if (spec == null) throw new IOException("MATTER_BODY_SPEC_REQUIRED");
        // Revalidate mutable public transform array before publishing any bytes.
        new SolumPhysicsSceneBridge.RigidTransform(spec.initialTransform.matrix);
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        DataOutputStream out = new DataOutputStream(buffer);
        out.writeInt(MAGIC); out.writeInt(SCHEMA);
        out.writeUTF(spec.stableId); out.writeUTF(spec.rendererFixtureId);
        out.writeUTF(spec.bodyKind.name()); spec.matterProfile.write(out);
        out.writeFloat(spec.collider.halfExtentX); out.writeFloat(spec.collider.halfExtentY);
        out.writeFloat(spec.collider.halfExtentZ);
        for (float value : spec.initialTransform.matrix) out.writeFloat(value);
        SolumBodyMatterBinding binding = spec.dynamicMatterBinding;
        out.writeUTF(binding == null ? "NONE" : binding.massPolicy.name());
        if (binding != null && binding.massPolicy == SolumBodyMatterBinding.MassPolicy.EXPLICIT_KG)
            out.writeDouble(binding.massKg);
        out.writeBoolean(spec.buoyancy!=null);
        if(spec.buoyancy!=null){
            out.writeFloat(spec.buoyancy.wallM);out.writeBoolean(spec.buoyancy.full);
            out.writeDouble(spec.buoyancy.contentsDensityKgM3);
        }
        out.flush();
        if (buffer.size() > MAX_BYTES) throw new IOException("MATTER_BODY_BYTE_BUDGET");
        return buffer.toByteArray();
    }

    public static SolumPhysicsSceneBridge.FixtureSpec decode(byte[] bytes) throws IOException {
        if (bytes == null || bytes.length > MAX_BYTES) throw new IOException("MATTER_BODY_BYTE_BUDGET");
        DataInputStream in = new DataInputStream(new ByteArrayInputStream(bytes));
        if (in.readInt() != MAGIC) throw new IOException("MATTER_BODY_MAGIC_INVALID");
        int schema=in.readInt();
        if (schema<1||schema>SCHEMA) throw new IOException("MATTER_BODY_SCHEMA_UNSUPPORTED");
        try {
            String id = in.readUTF(), rendererId = in.readUTF();
            SolumPhysicsSceneBridge.BodyKind kind = SolumPhysicsSceneBridge.BodyKind.valueOf(in.readUTF());
            SolumMatterProfile profile = SolumMatterProfile.read(in);
            SolumPhysicsSceneBridge.BoxCollider collider = new SolumPhysicsSceneBridge.BoxCollider(
                in.readFloat(), in.readFloat(), in.readFloat());
            float[] matrix = new float[16];
            for (int i = 0; i < matrix.length; i++) matrix[i] = in.readFloat();
            String policy = in.readUTF();
            SolumBodyMatterBinding binding;
            if ("NONE".equals(policy)) binding = null;
            else if ("EXPLICIT_KG".equals(policy)) binding = SolumBodyMatterBinding.explicit(profile, in.readDouble());
            else if ("SOLID_COLLIDER_VOLUME".equals(policy))
                binding = SolumBodyMatterBinding.solid(profile, collider.solidVolumeM3(), true);
            else throw new IOException("MATTER_BODY_MASS_POLICY_UNSUPPORTED");
            SolumBuoyantBox buoyancy=null;
            if(schema>=2&&in.readBoolean())buoyancy=new SolumBuoyantBox(in.readFloat(),in.readBoolean(),in.readDouble());
            SolumPhysicsSceneBridge.FixtureSpec result = new SolumPhysicsSceneBridge.FixtureSpec(
                id, rendererId, kind, new SolumPhysicsSceneBridge.RigidTransform(matrix), collider,
                profile, binding,buoyancy);
            if (in.available() != 0) throw new IOException("MATTER_BODY_TRAILING_BYTES");
            return result;
        } catch (IllegalArgumentException invalid) {
            throw new IOException("MATTER_BODY_VALUES_INVALID", invalid);
        }
    }
}
