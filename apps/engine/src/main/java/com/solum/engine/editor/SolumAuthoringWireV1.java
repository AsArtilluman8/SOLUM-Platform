package com.solum.engine.editor;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;

/** Bounded cold transport only. Invoke handle on the domain owner's thread. */
public final class SolumAuthoringWireV1 {
    public static final int MAGIC = 0x534c4131; // SLA1
    public static final int MAX_FRAME = 65536;
    private static final int MAX_TEXT = 4096;
    private SolumAuthoringWireV1() { }

    public static byte[] handle(byte[] payload, SolumAuthoringOperationV1.Dispatcher dispatcher,
            SolumAuthoringOperationV1.Authority authority) {
        try {
            if (payload == null || payload.length > MAX_FRAME)
                return error("FRAME_SIZE_REJECTED", "NO_MUTATION");
            DataInputStream in = new DataInputStream(new ByteArrayInputStream(payload));
            if (in.readInt() != MAGIC) return error("PROTOCOL_MISMATCH", "NO_MUTATION");
            int kind = in.readUnsignedByte();
            SolumAuthoringOperationV1.Request request = null;
            if (kind == 2) {
                String id = text(in), operation = text(in);
                long revision = in.readLong();
                if (revision < 0) return error("EXPECTED_REVISION_INVALID", "NO_MUTATION");
                LinkedHashMap<String, SolumAuthoringOperationV1.Value> arguments = values(in);
                request = new SolumAuthoringOperationV1.Request(id,
                    new SolumAuthoringOperationV1.OperationKey(operation), revision, authority,
                    arguments);
            } else if (kind != 1) return error("ACTION_UNKNOWN", "NO_MUTATION");
            // Validate the entire envelope before invoking any domain mutation.
            if (in.available() != 0) return error("TRAILING_BYTES", "NO_MUTATION");
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            DataOutputStream out = new DataOutputStream(bytes);
            out.writeInt(MAGIC); out.writeByte(kind);
            if (kind == 1) {
                java.util.List<SolumAuthoringOperationV1.OperationDescription> descriptions =
                    dispatcher.catalog(authority);
                out.writeInt(descriptions.size());
                for (SolumAuthoringOperationV1.OperationDescription description : descriptions) {
                    text(out, description.key); text(out, description.permission);
                    out.writeBoolean(description.mutating);
                    out.writeInt(description.arguments.size());
                    for (Map.Entry<String, SolumAuthoringOperationV1.ValueType> row
                            : description.arguments.entrySet()) {
                        text(out, row.getKey()); text(out, row.getValue().name());
                    }
                }
            } else {
                SolumAuthoringOperationV1.Receipt receipt = dispatcher.execute(request);
                text(out, receipt.requestId); text(out, receipt.operationKey);
                out.writeBoolean(receipt.accepted); out.writeBoolean(receipt.changed);
                out.writeBoolean(receipt.duplicate); text(out, receipt.reasonCode);
                out.writeLong(receipt.revisionBefore); out.writeLong(receipt.revisionAfter);
                text(out, receipt.entityId); values(out, receipt.actualValues);
                text(out, receipt.diagnostic);
            }
            out.flush();
            if (bytes.size() > MAX_FRAME)
                return error("RESPONSE_LIMIT", "STATE_UNKNOWN_REINSPECT_NO_AUTOMATIC_RETRY");
            return bytes.toByteArray();
        } catch (Exception error) {
            // Decoding failures precede execution. Serialization failures may follow it.
            return error("WIRE_REJECTED_" + error.getClass().getSimpleName(),
                "STATE_UNKNOWN_REINSPECT_NO_AUTOMATIC_RETRY");
        }
    }

    public static byte[] error(String reason, String action) {
        try {
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            DataOutputStream out = new DataOutputStream(bytes);
            out.writeInt(MAGIC); out.writeByte(0);
            text(out, "OWNER=SolumAuthoringWireV1 REASON_CODE=" + reason
                + " INPUT_STATE=local_request EXPECTED=bounded_owner_receipt ACTUAL=" + reason
                + " ACTION_TAKEN=" + action);
            return bytes.toByteArray();
        } catch (Exception impossible) { throw new IllegalStateException(impossible); }
    }

    private static String text(DataInputStream in) throws Exception {
        int count = in.readInt();
        if (count < 0 || count > MAX_TEXT || count > in.available())
            throw new IllegalArgumentException("text_limit");
        byte[] value = new byte[count]; in.readFully(value);
        return StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(value)).toString();
    }

    private static void text(DataOutputStream out, String value) throws Exception {
        byte[] bytes = value.getBytes(StandardCharsets.UTF_8);
        if (bytes.length > MAX_TEXT) throw new IllegalArgumentException("text_limit");
        out.writeInt(bytes.length); out.write(bytes);
    }

    private static LinkedHashMap<String, SolumAuthoringOperationV1.Value> values(DataInputStream in)
            throws Exception {
        int count = in.readInt();
        if (count < 0 || count > 64) throw new IllegalArgumentException("argument_limit");
        LinkedHashMap<String, SolumAuthoringOperationV1.Value> result = new LinkedHashMap<>();
        for (int index = 0; index < count; index++) {
            String key = text(in);
            SolumAuthoringOperationV1.ValueType type =
                SolumAuthoringOperationV1.ValueType.valueOf(text(in));
            SolumAuthoringOperationV1.Value value;
            switch (type) {
                case STRING: value = SolumAuthoringOperationV1.Value.string(text(in)); break;
                case ASSET_ID: value = SolumAuthoringOperationV1.Value.assetId(text(in)); break;
                case ENTITY_ID: value = SolumAuthoringOperationV1.Value.entityId(text(in)); break;
                case FLOAT: value = SolumAuthoringOperationV1.Value.number(in.readFloat()); break;
                case FLOAT3: value = SolumAuthoringOperationV1.Value.float3(
                    in.readFloat(), in.readFloat(), in.readFloat()); break;
                case BOOLEAN:
                    int flag = in.readUnsignedByte();
                    if (flag > 1) throw new IllegalArgumentException("boolean_invalid");
                    value = SolumAuthoringOperationV1.Value.bool(flag == 1); break;
                default: throw new IllegalArgumentException("type_unknown");
            }
            if (result.put(key, value) != null) throw new IllegalArgumentException("duplicate_argument");
        }
        return result;
    }

    private static void values(DataOutputStream out, Map<String, SolumAuthoringOperationV1.Value> values)
            throws Exception {
        out.writeInt(values.size());
        for (Map.Entry<String, SolumAuthoringOperationV1.Value> row : values.entrySet()) {
            text(out, row.getKey()); text(out, row.getValue().type.name());
            SolumAuthoringOperationV1.Value value = row.getValue();
            switch (value.type) {
                case STRING: case ASSET_ID: case ENTITY_ID: text(out, value.text()); break;
                case FLOAT: out.writeFloat(value.number()); break;
                case FLOAT3: for (float item : value.float3()) out.writeFloat(item); break;
                case BOOLEAN: out.writeBoolean(value.bool()); break;
                default: throw new IllegalArgumentException("type_unknown");
            }
        }
    }
}
