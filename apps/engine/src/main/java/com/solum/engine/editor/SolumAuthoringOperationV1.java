package com.solum.engine.editor;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;

/**
 * Typed, bounded and renderer-agnostic authoring operation boundary.
 * UI, MCP and future Blueprint adapters submit the same Request; domain owners retain validation,
 * mutation, revision and actual-state truth.
 */
public final class SolumAuthoringOperationV1 {
    public static final String OWNER = "SolumAuthoringOperationV1";
    public static final int MAX_OPERATIONS = 64;
    public static final int MAX_RECEIPTS = 128;

    public enum ValueType {
        STRING, FLOAT, FLOAT3, BOOLEAN, ASSET_ID, ENTITY_ID
    }

    public static final class Value {
        public final ValueType type;
        private final String text;
        private final float[] vector;
        private final boolean flag;

        private Value(ValueType type, String text, float[] vector, boolean flag) {
            this.type = type;
            this.text = text;
            this.vector = vector == null ? null : vector.clone();
            this.flag = flag;
        }

        public static Value string(String value) {
            return new Value(ValueType.STRING, requireText(value, "string"), null, false);
        }
        public static Value assetId(String value) {
            return new Value(ValueType.ASSET_ID, requireId(value, "asset_id"), null, false);
        }
        public static Value entityId(String value) {
            return new Value(ValueType.ENTITY_ID, requireId(value, "entity_id"), null, false);
        }
        public static Value number(float value) {
            requireFinite(value, "float");
            return new Value(ValueType.FLOAT, null, new float[] {value}, false);
        }
        public static Value float3(float x, float y, float z) {
            requireFinite(x, "float3_x"); requireFinite(y, "float3_y");
            requireFinite(z, "float3_z");
            return new Value(ValueType.FLOAT3, null, new float[] {x, y, z}, false);
        }
        public static Value bool(boolean value) {
            return new Value(ValueType.BOOLEAN, null, null, value);
        }
        public String text() {
            if (type != ValueType.STRING && type != ValueType.ASSET_ID
                    && type != ValueType.ENTITY_ID) throw new IllegalStateException("value_not_text");
            return text;
        }
        public float number() {
            if (type != ValueType.FLOAT) throw new IllegalStateException("value_not_float");
            return vector[0];
        }
        public float[] float3() {
            if (type != ValueType.FLOAT3) throw new IllegalStateException("value_not_float3");
            return vector.clone();
        }
        public boolean bool() {
            if (type != ValueType.BOOLEAN) throw new IllegalStateException("value_not_boolean");
            return flag;
        }
        String fingerprint() {
            if (text != null) return type.name() + ":" + text;
            if (vector != null) {
                StringBuilder out = new StringBuilder(type.name());
                for (float item : vector) out.append(':').append(Float.floatToIntBits(item));
                return out.toString();
            }
            return type.name() + ":" + flag;
        }
    }

    /** Canonical property identity; editor presentation is deliberately separate. */
    public static final class PropertyKey {
        public final String key;
        public final ValueType type;
        public final boolean readOnly;

        public PropertyKey(String key, ValueType type, boolean readOnly) {
            this.key = requireId(key, "property_key");
            if (type == null) throw new IllegalArgumentException("property_type_missing");
            this.type = type;
            this.readOnly = readOnly;
        }
    }

    /** Optional UI metadata. It is not consulted by Dispatcher correctness logic. */
    public static final class EditorHint {
        public final String label;
        public final String widget;
        public final Float minimum;
        public final Float maximum;
        public final Float step;

        public EditorHint(String label, String widget, Float minimum,
                Float maximum, Float step) {
            this.label = clean(label, "");
            this.widget = clean(widget, "AUTO");
            this.minimum = minimum;
            this.maximum = maximum;
            this.step = step;
        }
    }

    public static final class OperationKey {
        public final String key;
        public OperationKey(String key) { this.key = requireId(key, "operation_key"); }
    }

    public static final class Authority {
        public final String principal;
        public final boolean readOnly;
        public final Set<String> permissions;

        public Authority(String principal, boolean readOnly, Set<String> permissions) {
            this.principal = requireId(principal, "principal");
            this.readOnly = readOnly;
            LinkedHashSet<String> copy = new LinkedHashSet<>();
            if (permissions != null) {
                for (String permission : permissions) copy.add(requireId(permission, "permission"));
            }
            this.permissions = Collections.unmodifiableSet(copy);
        }

        String fingerprint() {
            ArrayList<String> sorted = new ArrayList<>(permissions);
            Collections.sort(sorted);
            return principal + ':' + readOnly + ':' + sorted;
        }
    }

    public static final class Request {
        public final String requestId;
        public final OperationKey operation;
        public final long expectedRevision;
        public final Authority authority;
        public final Map<String, Value> arguments;

        public Request(String requestId, OperationKey operation, long expectedRevision,
                Authority authority, Map<String, Value> arguments) {
            this.requestId = requireId(requestId, "request_id");
            if (operation == null || authority == null || arguments == null) {
                throw new IllegalArgumentException("operation_request_missing_owner");
            }
            this.operation = operation;
            this.expectedRevision = expectedRevision;
            this.authority = authority;
            this.arguments = Collections.unmodifiableMap(new LinkedHashMap<>(arguments));
        }

        String fingerprint() {
            ArrayList<String> keys = new ArrayList<>(arguments.keySet());
            Collections.sort(keys);
            StringBuilder out = new StringBuilder(operation.key).append('|')
                .append(expectedRevision).append('|').append(authority.fingerprint());
            for (String key : keys) {
                Value value = arguments.get(key);
                out.append('|').append(key).append('=').append(value == null
                    ? "NULL" : value.fingerprint());
            }
            return out.toString();
        }
    }

    public static final class Validation {
        public final boolean accepted;
        public final String reasonCode;
        private Validation(boolean accepted, String reasonCode) {
            this.accepted = accepted;
            this.reasonCode = clean(reasonCode, accepted ? "VALID" : "INVALID");
        }
        public static Validation accept() { return new Validation(true, "VALID"); }
        public static Validation reject(String reasonCode) {
            return new Validation(false, reasonCode);
        }
    }

    public interface DomainValidator {
        Validation validate(Request request);
    }

    public interface DomainExecutor {
        DomainResult execute(Request request);
    }

    public static final class DomainResult {
        public final boolean accepted;
        public final boolean changed;
        public final String reasonCode;
        public final long revisionBefore;
        public final long revisionAfter;
        public final String entityId;
        public final Map<String, Value> actualValues;

        public DomainResult(boolean accepted, boolean changed, String reasonCode,
                long revisionBefore, long revisionAfter, String entityId,
                Map<String, Value> actualValues) {
            this.accepted = accepted;
            this.changed = changed;
            this.reasonCode = clean(reasonCode, "UNKNOWN");
            this.revisionBefore = revisionBefore;
            this.revisionAfter = revisionAfter;
            this.entityId = clean(entityId, "NONE");
            this.actualValues = actualValues == null ? Collections.emptyMap()
                : Collections.unmodifiableMap(new LinkedHashMap<>(actualValues));
        }
    }

    public static final class Spec {
        public final OperationKey key;
        public final String permission;
        public final boolean mutating;
        public final Map<String, ValueType> arguments;
        public final DomainValidator validator;
        public final DomainExecutor executor;

        public Spec(OperationKey key, String permission, boolean mutating,
                Map<String, ValueType> arguments, DomainValidator validator,
                DomainExecutor executor) {
            if (key == null || validator == null || executor == null || arguments == null) {
                throw new IllegalArgumentException("operation_spec_missing_owner");
            }
            this.key = key;
            this.permission = requireId(permission, "operation_permission");
            this.mutating = mutating;
            this.arguments = Collections.unmodifiableMap(new LinkedHashMap<>(arguments));
            this.validator = validator;
            this.executor = executor;
        }
    }

    public static final class Receipt {
        public final String requestId;
        public final String operationKey;
        public final boolean accepted;
        public final boolean changed;
        public final boolean duplicate;
        public final String reasonCode;
        public final long revisionBefore;
        public final long revisionAfter;
        public final String entityId;
        public final Map<String, Value> actualValues;
        public final String diagnostic;

        private Receipt(Request request, boolean accepted, boolean changed,
                boolean duplicate, String reasonCode, long revisionBefore,
                long revisionAfter, String entityId, Map<String, Value> actualValues,
                String expected, String actual, String action) {
            requestId = request == null ? "NONE" : request.requestId;
            operationKey = request == null || request.operation == null
                ? "NONE" : request.operation.key;
            this.accepted = accepted;
            this.changed = changed;
            this.duplicate = duplicate;
            this.reasonCode = reasonCode;
            this.revisionBefore = revisionBefore;
            this.revisionAfter = revisionAfter;
            this.entityId = clean(entityId, "NONE");
            this.actualValues = actualValues == null ? Collections.emptyMap()
                : Collections.unmodifiableMap(new LinkedHashMap<>(actualValues));
            diagnostic = "OWNER=" + OWNER + " REASON_CODE=" + reasonCode
                + " INPUT_STATE=requestId=" + requestId + ";operation=" + operationKey
                + " EXPECTED=" + expected + " ACTUAL=" + actual
                + " ACTION_TAKEN=" + action;
        }

    }

    private static final class Record {
        final String fingerprint;
        final Receipt receipt;
        Record(String fingerprint, Receipt receipt) {
            this.fingerprint = fingerprint;
            this.receipt = receipt;
        }
    }

    public static final class Dispatcher {
        /** Call on the owning domain thread; serialization does not transfer renderer ownership. */
        private final LinkedHashMap<String, Spec> specs = new LinkedHashMap<>();
        private final LinkedHashMap<String, Record> receipts = new LinkedHashMap<>();

        public void register(Spec spec) {
            if (spec == null) throw new IllegalArgumentException("operation_spec_missing");
            if (specs.containsKey(spec.key.key)) {
                throw new IllegalStateException("operation_already_registered_" + spec.key.key);
            }
            if (specs.size() >= MAX_OPERATIONS) throw new IllegalStateException("operation_limit");
            specs.put(spec.key.key, spec);
        }

        public int registeredCount() { return specs.size(); }
        public int receiptCount() { return receipts.size(); }

        /** Metadata only: never publish executable validators or domain owners to clients. */
        public java.util.List<OperationDescription> catalog(Authority authority) {
            if (authority == null) throw new IllegalArgumentException("catalog_authority_missing");
            ArrayList<OperationDescription> result = new ArrayList<>();
            for (Spec spec : specs.values()) {
                if (authority.permissions.contains(spec.permission)
                        && (!spec.mutating || !authority.readOnly))
                    result.add(new OperationDescription(spec));
            }
            return Collections.unmodifiableList(result);
        }

        public Receipt execute(Request request) {
            if (request == null) return reject(null, "REQUEST_MISSING",
                "typed_request", "null", "NO_MUTATION");
            String fingerprint = request.fingerprint();
            Record prior = receipts.get(request.requestId);
            if (prior != null) {
                if (prior.fingerprint.equals(fingerprint)) return duplicate(prior.receipt, request);
                return reject(request, "REQUEST_ID_CONFLICT", "same_payload",
                    "different_payload", "NO_MUTATION");
            }
            Spec spec = specs.get(request.operation.key);
            if (spec == null) return remember(request, fingerprint,
                reject(request, "OPERATION_UNKNOWN", "registered_operation",
                    request.operation.key, "NO_MUTATION"));
            if (spec.mutating && request.authority.readOnly) return remember(request, fingerprint,
                reject(request, "AUTHORITY_READ_ONLY", "mutable_authority", "read_only",
                    "NO_MUTATION"));
            if (!request.authority.permissions.contains(spec.permission)) {
                return remember(request, fingerprint, reject(request, "PERMISSION_DENIED",
                    spec.permission, request.authority.permissions.toString(), "NO_MUTATION"));
            }
            String schemaError = schemaError(spec, request);
            if (schemaError != null) return remember(request, fingerprint,
                reject(request, schemaError, spec.arguments.toString(),
                    request.arguments.keySet().toString(), "NO_MUTATION"));
            Validation validation;
            try { validation = spec.validator.validate(request); }
            catch (Throwable error) {
                validation = Validation.reject("DOMAIN_VALIDATOR_EXCEPTION_"
                    + error.getClass().getSimpleName());
            }
            if (validation == null || !validation.accepted) return remember(request, fingerprint,
                reject(request, validation == null ? "DOMAIN_VALIDATOR_NO_RECEIPT"
                    : validation.reasonCode, "domain_valid", "rejected", "NO_MUTATION"));
            DomainResult actual;
            try { actual = spec.executor.execute(request); }
            catch (Throwable error) {
                // An arbitrary executor may already have changed its owner before throwing.
                // Do not promise rollback or echo an expected revision as observed truth.
                return remember(request, fingerprint, new Receipt(request, false, false, false,
                    "DOMAIN_EXECUTOR_EXCEPTION_" + error.getClass().getSimpleName(),
                    -1L, -1L, "NONE", null, "downstream_actual_receipt",
                    "state_and_revision_unavailable", "DOWNSTREAM_STATE_UNKNOWN_FAIL_CLOSED"));
            }
            Receipt receipt = actual == null
                ? reject(request, "DOMAIN_EXECUTOR_NO_RECEIPT", "downstream_receipt", "null",
                    "DOWNSTREAM_STATE_UNKNOWN_FAIL_CLOSED")
                : new Receipt(request, actual.accepted, actual.changed, false,
                    actual.reasonCode, actual.revisionBefore, actual.revisionAfter,
                    actual.entityId, actual.actualValues, "downstream_actual_receipt",
                    actual.reasonCode, actual.accepted ? "PUBLISH_ACTUAL" : "RETAIN_STATE");
            return remember(request, fingerprint, receipt);
        }

        private Receipt remember(Request request, String fingerprint, Receipt receipt) {
            receipts.put(request.requestId, new Record(fingerprint, receipt));
            while (receipts.size() > MAX_RECEIPTS) {
                receipts.remove(receipts.keySet().iterator().next());
            }
            return receipt;
        }

        private static String schemaError(Spec spec, Request request) {
            if (!request.arguments.keySet().equals(spec.arguments.keySet())) {
                return "ARGUMENT_KEYS_MISMATCH";
            }
            for (Map.Entry<String, ValueType> row : spec.arguments.entrySet()) {
                Value value = request.arguments.get(row.getKey());
                if (value == null || value.type != row.getValue()) {
                    return "ARGUMENT_TYPE_MISMATCH_" + row.getKey();
                }
            }
            return null;
        }

        private static Receipt reject(Request request, String reason,
                String expected, String actual, String action) {
            long revision = request == null ? -1L : request.expectedRevision;
            return new Receipt(request, false, false, false, reason, revision, revision,
                "NONE", null, expected, actual, action);
        }

        private static Receipt duplicate(Receipt source, Request request) {
            return new Receipt(request, source.accepted, source.changed, true,
                "IDEMPOTENT_REPLAY_OF_" + source.reasonCode,
                source.revisionBefore, source.revisionAfter, source.entityId,
                source.actualValues, "same_request_payload", "same", "NO_REEXECUTION");
        }
    }

    public static final class OperationDescription {
        public final String key;
        public final String permission;
        public final boolean mutating;
        public final Map<String, ValueType> arguments;
        private OperationDescription(Spec spec) {
            key = spec.key.key;
            permission = spec.permission;
            mutating = spec.mutating;
            arguments = Collections.unmodifiableMap(new LinkedHashMap<>(spec.arguments));
        }
    }

    public static LinkedHashMap<String, ValueType> schema(Object... pairs) {
        if (pairs == null || (pairs.length & 1) != 0) {
            throw new IllegalArgumentException("schema_pairs_invalid");
        }
        LinkedHashMap<String, ValueType> out = new LinkedHashMap<>();
        for (int index = 0; index < pairs.length; index += 2) {
            String key = requireId((String) pairs[index], "argument_key");
            ValueType type = (ValueType) pairs[index + 1];
            if (type == null || out.put(key, type) != null) {
                throw new IllegalArgumentException("argument_schema_invalid_" + key);
            }
        }
        return out;
    }

    private static String requireId(String value, String owner) {
        String out = clean(value, "");
        if (out.isEmpty() || out.length() > 160
                || !out.matches("[A-Za-z0-9._:/-]+")) {
            throw new IllegalArgumentException(owner + "_invalid");
        }
        return out;
    }

    private static String requireText(String value, String owner) {
        String out = clean(value, "");
        if (out.isEmpty() || out.length() > 4096 || out.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException(owner + "_invalid");
        }
        return out;
    }

    private static void requireFinite(float value, String owner) {
        if (!Float.isFinite(value)) throw new IllegalArgumentException(owner + "_invalid");
    }

    private static String clean(String value, String fallback) {
        if (value == null) return fallback;
        String out = value.trim();
        return out.isEmpty() ? fallback : out;
    }
}
