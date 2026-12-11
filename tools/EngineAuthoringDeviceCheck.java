package com.solum.engine.editor;

import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.os.Handler;
import android.os.HandlerThread;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import com.solum.engine.runtime.assets.SolumAssetRegistryV1;

/** Real Android socket/Handler/AtomicFile mechanics; not installed Activity acceptance. */
public final class EngineAuthoringDeviceCheck {
    private static void check(boolean value, String reason) {
        if (!value) throw new AssertionError(reason);
        System.out.println("PASS " + reason);
    }
    private static void text(DataOutputStream out, String text) throws Exception {
        byte[] value = text.getBytes(StandardCharsets.UTF_8);
        out.writeInt(value.length); out.write(value);
    }
    private static byte[] request(String id, String op, long generation, String asset, String name)
            throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        DataOutputStream out = new DataOutputStream(bytes);
        out.writeInt(SolumAuthoringWireV1.MAGIC); out.writeByte(2);
        text(out, id); text(out, op); out.writeLong(generation);
        out.writeInt(asset == null ? 0 : 2);
        if (asset != null) {
            text(out, "assetId"); text(out, "ASSET_ID"); text(out, asset);
            text(out, "displayName"); text(out, "STRING"); text(out, name);
        }
        return bytes.toByteArray();
    }
    private static byte[] exchange(byte[] payload) throws Exception {
        try (LocalSocket socket = new LocalSocket()) {
            socket.connect(new LocalSocketAddress(SolumAuthoringLocalBridgeV1.SOCKET_NAME,
                LocalSocketAddress.Namespace.ABSTRACT));
            socket.setSoTimeout(5000);
            DataOutputStream out = new DataOutputStream(socket.getOutputStream());
            out.writeInt(payload.length); out.write(payload); out.flush();
            DataInputStream in = new DataInputStream(socket.getInputStream());
            int length = in.readInt();
            if (length < 5 || length > SolumAuthoringWireV1.MAX_FRAME)
                throw new AssertionError("invalid_response_length");
            byte[] response = new byte[length]; in.readFully(response);
            return response;
        }
    }
    private static void owner(Handler handler, Runnable runnable) throws Exception {
        FutureTask<Void> task = new FutureTask<>(runnable, null);
        if (!handler.post(task)) throw new AssertionError("owner_post_failed");
        task.get(5, TimeUnit.SECONDS);
    }
    public static void main(String[] args) throws Exception {
        File directory = new File(args[0]);
        File registryFile = new File(directory, "registry.properties");
        File payloadRoot = new File(directory, "payloads");
        SolumAssetRegistryV1 registry = SolumAssetRegistryV1.openAndroid(registryFile, payloadRoot);
        SolumAssetRegistryV1.Receipt imported = registry.importAsset(null,
            SolumAssetRegistryV1.AssetType.MODEL, "fixture://authoring-device", "Initial", ".glb",
            new ByteArrayInputStream(new byte[] {1, 2, 3}), Collections.emptyList(), null);
        if (!imported.accepted) throw new AssertionError(imported.reasonCode);
        String asset = imported.entry.assetId;
        HandlerThread thread = new HandlerThread("authoring-proof-owner"); thread.start();
        Handler handler = new Handler(thread.getLooper());
        SolumAuthoringOperationV1.Dispatcher dispatcher = new SolumAuthoringOperationV1.Dispatcher();
        owner(handler, () -> {
            SolumAuthoringAdaptersV1.registerAssets(dispatcher, registry);
            dispatcher.register(new SolumAuthoringOperationV1.Spec(
                new SolumAuthoringOperationV1.OperationKey("proof.owner/v1"), "asset.read", false,
                SolumAuthoringOperationV1.schema(),
                request -> SolumAuthoringOperationV1.Validation.accept(),
                request -> {
                    if (Thread.currentThread() != thread) throw new AssertionError("wrong_owner_thread");
                    return new SolumAuthoringOperationV1.DomainResult(true, false,
                        "OWNER_THREAD_CONFIRMED", 0, 0, null, null);
                }));
        });
        SolumAuthoringLocalBridgeV1 bridge = null;
        CountDownLatch release = new CountDownLatch(1);
        try {
            bridge = new SolumAuthoringLocalBridgeV1(handler, dispatcher, android.os.Process.myUid());
            check(exchange(new byte[] {0x53, 0x4c, 0x41, 0x31, 1})[4] == 1, "catalog_over_actual_android_socket");
            byte[] ownerReply = exchange(request("owner-proof", "proof.owner/v1", 0, null, null));
            check(new String(ownerReply, StandardCharsets.ISO_8859_1).contains("OWNER_THREAD_CONFIRMED"),
                "execution_on_actual_handler_owner_thread");
            long generation = registry.generation();
            byte[] rename = request("rename", "asset.rename/v1", generation, asset, "Android Rename");
            byte[] bad = java.util.Arrays.copyOf(rename, rename.length + 1);
            check(exchange(bad)[4] == 0 && registry.generation() == generation,
                "trailing_bytes_retains_registry");
            check(exchange(rename)[4] == 2 && registry.generation() == generation + 1
                && "Android Rename".equals(registry.find(asset).displayName), "actual_registry_renamed");
            exchange(rename);
            check(registry.generation() == generation + 1, "duplicate_across_connections_no_reexecution");
            SolumAssetRegistryV1 reopened = SolumAssetRegistryV1.openAndroid(registryFile, payloadRoot);
            check("Android Rename".equals(reopened.find(asset).displayName), "actual_atomicfile_reopen");
            CountDownLatch blocked = new CountDownLatch(1);
            handler.post(() -> {
                blocked.countDown();
                try { release.await(5, TimeUnit.SECONDS); }
                catch (InterruptedException interrupted) { Thread.currentThread().interrupt(); }
            });
            if (!blocked.await(2, TimeUnit.SECONDS)) throw new AssertionError("owner_block_not_started");
            byte[] timeout = exchange(request("timeout", "asset.rename/v1", registry.generation(), asset,
                "Must Not Apply"));
            check(timeout[4] == 0, "blocked_owner_returns_bounded_unknown_receipt");
            release.countDown(); owner(handler, () -> { });
            check("Android Rename".equals(registry.find(asset).displayName), "timed_out_queued_mutation_cancelled");
            bridge.close(); bridge = null;
            boolean refused = false;
            try { exchange(request("closed", "proof.owner/v1", 0, null, null)); }
            catch (IOException expected) { refused = true; }
            check(refused, "closed_bridge_refuses_connection");
            bridge = new SolumAuthoringLocalBridgeV1(handler, dispatcher, android.os.Process.myUid()+1);
            boolean rejected = false;
            try { exchange(request("untrusted", "proof.owner/v1", 0, null, null)); }
            catch (IOException expected) { rejected = true; }
            check(rejected, "kernel_peer_uid_rejected_before_dispatch");
        } finally {
            release.countDown(); if (bridge != null) bridge.close();
            thread.quitSafely(); thread.join(2000);
        }
    }
}
