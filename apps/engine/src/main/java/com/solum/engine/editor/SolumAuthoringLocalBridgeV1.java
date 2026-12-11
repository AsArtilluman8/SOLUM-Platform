package com.solum.engine.editor;

import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.os.Handler;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;

/** Opt-in debug Android I/O adapter. No TCP, no private files exported, no semantic state. */
public final class SolumAuthoringLocalBridgeV1 implements AutoCloseable {
    public static final String SOCKET_NAME = "com.solum.engine.authoring.v1";
    private final LocalServerSocket server;
    private final Handler ownerHandler;
    private final SolumAuthoringOperationV1.Dispatcher dispatcher;
    private final int trustedUid;
    private final SolumAuthoringOperationV1.Authority authority;
    private volatile boolean closed;
    private volatile LocalSocket client;
    private volatile FutureTask<byte[]> pending;

    public SolumAuthoringLocalBridgeV1(Handler ownerHandler,
            SolumAuthoringOperationV1.Dispatcher dispatcher, int trustedUid) throws Exception {
        if (ownerHandler == null || dispatcher == null || trustedUid < 0)
            throw new IllegalArgumentException("bridge_owner_missing");
        this.ownerHandler = ownerHandler; this.dispatcher = dispatcher; this.trustedUid = trustedUid;
        authority = new SolumAuthoringOperationV1.Authority("local-termux", false,
            new LinkedHashSet<>(Arrays.asList("asset.read", "asset.edit",
                SolumAuthoringAdaptersV1.PERMISSION_DOCUMENT_READ,
                SolumAuthoringAdaptersV1.PERMISSION_DOCUMENT_WRITE)));
        server = new LocalServerSocket(SOCKET_NAME);
        Thread worker = new Thread(this::serve, "solum-authoring-local");
        worker.setDaemon(true); worker.start();
    }

    private void serve() {
        while (!closed) {
            try (LocalSocket socket = server.accept()) {
                client = socket;
                if (closed) break;
                // Authorization comes from the kernel, never from request JSON/permissions.
                if (socket.getPeerCredentials().getUid() != trustedUid) continue;
                socket.setSoTimeout(2000);
                DataInputStream in = new DataInputStream(socket.getInputStream());
                int length = in.readInt();
                if (length < 5 || length > SolumAuthoringWireV1.MAX_FRAME) continue;
                byte[] request = new byte[length]; in.readFully(request);
                FutureTask<byte[]> task = new FutureTask<>(() -> closed
                    ? SolumAuthoringWireV1.error("OWNER_CLOSED", "NO_MUTATION")
                    : SolumAuthoringWireV1.handle(request, dispatcher, authority));
                pending = task;
                byte[] response;
                if (closed || !ownerHandler.post(task)) {
                    task.cancel(false);
                    response = SolumAuthoringWireV1.error("OWNER_UNAVAILABLE", "NO_MUTATION");
                } else {
                    try { response = task.get(3, TimeUnit.SECONDS); }
                    catch (Exception timeout) {
                        ownerHandler.removeCallbacks(task); task.cancel(false);
                        response = SolumAuthoringWireV1.error("OWNER_REPLY_UNAVAILABLE",
                            "STATE_UNKNOWN_REINSPECT_NO_AUTOMATIC_RETRY");
                    }
                }
                pending = null;
                DataOutputStream out = new DataOutputStream(socket.getOutputStream());
                out.writeInt(response.length); out.write(response); out.flush();
            } catch (Exception transportError) {
                // No mutation retry. A dead client cannot consume a receipt; it must re-inspect.
                if (closed) break;
            } finally { client = null; }
        }
    }

    @Override public void close() {
        closed = true;
        FutureTask<byte[]> task = pending;
        if (task != null) { ownerHandler.removeCallbacks(task); task.cancel(false); }
        try { server.close(); } catch (Exception ignored) { }
        LocalSocket socket = client;
        if (socket != null) try { socket.close(); } catch (Exception ignored) { }
    }
}
