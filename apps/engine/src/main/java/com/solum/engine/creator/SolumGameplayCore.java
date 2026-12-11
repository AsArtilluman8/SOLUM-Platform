package com.solum.engine.creator;

import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;

/** Thin cold JNI/session adapter. All graph types, execution and access rules are C++ owned.
 * Not a scene/asset/project manager; no Java VM or automatic frame callback is introduced.
 */
public final class SolumGameplayCore implements AutoCloseable {
    public static final int ABI_VERSION = 2;
    private static final boolean AVAILABLE;
    private static final String LOAD_REASON;
    static {
        boolean ready = false;
        String reason = "CREATOR_NATIVE_READY";
        try {
            System.loadLibrary("solum_creator_core");
            ready = nAbiVersion() == ABI_VERSION;
            if (!ready) reason = "CREATOR_NATIVE_ABI_MISMATCH";
        } catch (LinkageError | SecurityException unavailable) {
            reason = "CREATOR_NATIVE_LIBRARY_UNAVAILABLE";
        }
        AVAILABLE = ready;
        LOAD_REASON = reason;
    }

    public static final class Result {
        public final boolean accepted;
        public final boolean stateChanged;
        public final String reasonCode;
        public final long steps;
        public final String diagnostic;
        private final byte[] outputUtf8;

        // Called by the ABI. Typed values are serialized only for cold inspection/Call results.
        private Result(boolean accepted, boolean stateChanged, String reasonCode, long steps,
                String diagnostic, byte[] outputUtf8) {
            this.accepted = accepted;
            this.stateChanged = stateChanged;
            this.reasonCode = reasonCode;
            this.steps = steps;
            this.diagnostic = diagnostic;
            this.outputUtf8 = outputUtf8 == null ? null : outputUtf8.clone();
        }
        public String outputJson() {
            return outputUtf8 == null ? null : new String(outputUtf8, StandardCharsets.UTF_8);
        }
    }

    private long handle;
    private SolumGameplayCore(long handle) { this.handle = handle; }

    public static boolean available() { return AVAILABLE; }
    public static String availabilityReason() { return LOAD_REASON; }
    public static SolumGameplayCore open(String documentJson) {
        requireAvailable();
        return openBytes(utf8(documentJson));
    }
    static void requireAvailable() {
        if (!AVAILABLE) throw new IllegalStateException("OWNER=CreatorNative REASON_CODE=" + LOAD_REASON
            + " INPUT_STATE=OPEN_GAMEPLAY EXPECTED=CREATOR_ABI_2 ACTUAL=UNAVAILABLE"
            + " ACTION_TAKEN=KEEP_SOURCE_NO_JAVA_VM");
    }
    static SolumGameplayCore openBytes(byte[] documentUtf8) {
        requireAvailable();
        long value = nOpen(documentUtf8);
        if (value <= 0) throw new IllegalStateException("OWNER=CreatorNative"
            + " REASON_CODE=NATIVE_HANDLE_NOT_PUBLISHED INPUT_STATE=OPEN_GAMEPLAY"
            + " EXPECTED=POSITIVE_HANDLE ACTUAL=NO_HANDLE ACTION_TAKEN=KEEP_SOURCE_NO_RETRY");
        return new SolumGameplayCore(value);
    }
    public synchronized long create(String graphId) { return nCreate(requireOpen(), utf8(graphId)); }
    public synchronized Result start(long instance) { return nStart(requireOpen(), instance); }
    public synchronized Result startAll(long[] instances) {
        if (instances == null || instances.length > 256)
            throw new IllegalArgumentException("CREATOR_START_GROUP_TRANSPORT_BUDGET");
        return nStartAll(requireOpen(), instances.clone());
    }
    public synchronized Result configure(long instance, String variable, String typedValueJson) {
        return nConfigure(requireOpen(), instance, utf8(variable), utf8(typedValueJson));
    }
    /** Cold editor snapshot; only checked instance-editable variables, before Play. */
    public synchronized String inspectInstance(long instance) {
        return new String(nInspectInstance(requireOpen(), instance), StandardCharsets.UTF_8);
    }
    public synchronized Result configureInstance(long instance, String variable, String typedValueJson) {
        return nConfigureInstance(requireOpen(), instance, utf8(variable), utf8(typedValueJson));
    }
    public synchronized Result resetInstance(long instance, String variable) {
        return nResetInstance(requireOpen(), instance, utf8(variable));
    }
    public synchronized Result tick(long instance, double seconds) {
        // Direct numeric transport, no graph parse/JSON input. Future native world owns its frame loop.
        return nTick(requireOpen(), instance, seconds);
    }
    public synchronized Result stop(long instance) { return nStop(requireOpen(), instance); }
    public synchronized boolean destroy(long instance) { return nDestroy(requireOpen(), instance); }
    public synchronized Result send(long instance, String event, String typedArgumentsJson) {
        return nDispatch(requireOpen(), instance, utf8(event), utf8(typedArgumentsJson), false);
    }
    public synchronized Result call(long instance, String function, String typedArgumentsJson) {
        return nDispatch(requireOpen(), instance, utf8(function), utf8(typedArgumentsJson), true);
    }
    public synchronized String readPublic(long instance, String variable) {
        return new String(nReadPublic(requireOpen(), instance, utf8(variable)), StandardCharsets.UTF_8);
    }
    public synchronized long subscribe(long source, String dispatcher, long receiver, String event) {
        return nSubscribe(requireOpen(), source, utf8(dispatcher), receiver, utf8(event));
    }
    public synchronized boolean unsubscribe(long token) { return nUnsubscribe(requireOpen(), token); }
    @Override public synchronized void close() {
        if (handle == 0) return;
        nClose(handle);
        handle = 0;
    }
    private long requireOpen() {
        if (handle == 0) throw new IllegalStateException("OWNER=CreatorNative REASON_CODE=SESSION_CLOSED"
            + " INPUT_STATE=CLOSED_HANDLE EXPECTED=LIVE_SESSION ACTUAL=CLOSED ACTION_TAKEN=NO_NATIVE_CALL");
        return handle;
    }
    private static byte[] utf8(String value) {
        if (value == null) throw new IllegalArgumentException("CREATOR_TRANSPORT_TEXT_NULL");
        if (value.length() > 1024 * 1024)
            throw new IllegalArgumentException("CREATOR_TRANSPORT_TEXT_BUDGET");
        try {
            ByteBuffer encoded = StandardCharsets.UTF_8.newEncoder()
                .onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT)
                .encode(CharBuffer.wrap(value));
            byte[] bytes = new byte[encoded.remaining()];
            encoded.get(bytes);
            return bytes;
        } catch (CharacterCodingException invalid) {
            throw new IllegalArgumentException("CREATOR_TRANSPORT_UTF16_INVALID", invalid);
        }
    }
    private static native int nAbiVersion();
    private static native long nOpen(byte[] documentUtf8);
    private static native void nClose(long handle);
    private static native long nCreate(long handle, byte[] graphIdUtf8);
    private static native Result nStart(long handle, long instance);
    private static native Result nStartAll(long handle, long[] instances);
    private static native Result nConfigure(long handle, long instance, byte[] variableUtf8, byte[] typedValueUtf8);
    private static native Result nConfigureInstance(long handle, long instance, byte[] variableUtf8, byte[] typedValueUtf8);
    private static native Result nResetInstance(long handle, long instance, byte[] variableUtf8);
    private static native byte[] nInspectInstance(long handle, long instance);
    private static native Result nTick(long handle, long instance, double seconds);
    private static native Result nStop(long handle, long instance);
    private static native boolean nDestroy(long handle, long instance);
    private static native Result nDispatch(long handle, long instance, byte[] nameUtf8,
        byte[] typedArgumentsUtf8, boolean call);
    private static native byte[] nReadPublic(long handle, long instance, byte[] variableUtf8);
    private static native long nSubscribe(long handle, long source, byte[] dispatcherUtf8,
        long receiver, byte[] eventUtf8);
    private static native boolean nUnsubscribe(long handle, long token);
}
