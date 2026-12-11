package com.solum.engine.runtime.slpk;

import android.content.Context;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.util.Locale;

/**
 * App-private atomic A/B package manifest store.
 *
 * <p>The inactive package and manifest are fully written, fsynced and validated before the
 * active pointer changes. The previous slot remains a rollback target.</p>
 */
public final class SolumSlpkV3ManifestStore {
    private static final String STORE_DIR = "slpk_v3";
    private static final String ACTIVE_POINTER = "active_manifest";

    public static final class Published {
        public final String slot;
        public final long generation;
        public final File packageFile;
        public final File manifestFile;
        public final String packageSha256;
        public final String buildId;
        public final String rootSha256;

        Published(
                String slot,
                long generation,
                File packageFile,
                File manifestFile,
                String packageSha256,
                String buildId,
                String rootSha256) {
            this.slot = slot;
            this.generation = generation;
            this.packageFile = packageFile;
            this.manifestFile = manifestFile;
            this.packageSha256 = packageSha256;
            this.buildId = buildId;
            this.rootSha256 = rootSha256;
        }
    }

    private SolumSlpkV3ManifestStore() {
    }

    public static Published publish(
            Context context, File candidate, long generation)
            throws IOException {
        File directory = directory(context);
        String active = readActiveSlot(directory, "B");
        String inactive = "A".equals(active) ? "B" : "A";
        File packageTarget = new File(directory, "package_" + inactive + ".slpk");
        File packageTemporary =
            new File(directory, "package_" + inactive + ".slpk.tmp");
        copyAndSync(candidate, packageTemporary);
        SolumSlpkV3.Package verified = SolumSlpkV3.openFile(packageTemporary);
        String packageSha256 = sha256(packageTemporary);
        atomicReplace(packageTemporary, packageTarget);

        JSONObject manifest = new JSONObject();
        try {
            manifest.put("schema", "solum.slpk.ab_manifest/v1");
            manifest.put("slot", inactive);
            manifest.put("generation", generation);
            manifest.put("package", packageTarget.getName());
            manifest.put("packageBytes", packageTarget.length());
            manifest.put("packageSha256", packageSha256);
            manifest.put("rootSha256", verified.rootSha256());
            manifest.put("buildId", verified.buildId());
            manifest.put("qualityContract", "STRICT_EXACT");
        } catch (Throwable error) {
            throw new IOException("ERR_MANIFEST_JSON_BUILD", error);
        }
        File manifestTarget =
            new File(directory, "manifest_" + inactive + ".json");
        File manifestTemporary =
            new File(directory, "manifest_" + inactive + ".json.tmp");
        writeAndSync(
            manifestTemporary,
            (manifest.toString() + "\n").getBytes(StandardCharsets.UTF_8));
        atomicReplace(manifestTemporary, manifestTarget);

        // Re-open both persisted artifacts before publishing the pointer.
        Published persisted = readSlot(directory, inactive);
        writeActivePointer(directory, inactive);
        return persisted;
    }

    public static Published active(Context context) throws IOException {
        File directory = directory(context);
        return readSlot(directory, readActiveSlot(directory, null));
    }

    public static Published rollback(Context context) throws IOException {
        File directory = directory(context);
        String active = readActiveSlot(directory, null);
        String rollback = "A".equals(active) ? "B" : "A";
        Published target = readSlot(directory, rollback);
        writeActivePointer(directory, rollback);
        return target;
    }

    private static Published readSlot(File directory, String slot)
            throws IOException {
        if (!"A".equals(slot) && !"B".equals(slot)) {
            throw new IOException("ERR_MANIFEST_SLOT: " + slot);
        }
        File manifestFile = new File(directory, "manifest_" + slot + ".json");
        if (!manifestFile.isFile()) {
            throw new IOException(
                "ERR_MANIFEST_MISSING: " + manifestFile.getAbsolutePath());
        }
        JSONObject manifest;
        try {
            manifest = new JSONObject(new String(
                readFile(manifestFile), StandardCharsets.UTF_8));
        } catch (Throwable error) {
            throw new IOException("ERR_MANIFEST_JSON", error);
        }
        if (!"solum.slpk.ab_manifest/v1".equals(
                manifest.optString("schema"))
                || !slot.equals(manifest.optString("slot"))
                || !"STRICT_EXACT".equals(
                    manifest.optString("qualityContract"))) {
            throw new IOException("ERR_MANIFEST_CONTRACT: " + slot);
        }
        String packageName = manifest.optString("package", "");
        if (!packageName.matches("package_[AB]\\.slpk")) {
            throw new IOException("ERR_MANIFEST_PACKAGE_NAME: " + packageName);
        }
        File packageFile = new File(directory, packageName);
        if (!packageFile.isFile()
                || packageFile.length() != manifest.optLong("packageBytes", -1L)) {
            throw new IOException("ERR_MANIFEST_PACKAGE_SIZE: " + packageName);
        }
        String packageSha256 = sha256(packageFile);
        if (!packageSha256.equals(manifest.optString("packageSha256"))) {
            throw new IOException("ERR_MANIFEST_PACKAGE_SHA256: " + packageName);
        }
        SolumSlpkV3.Package verified = SolumSlpkV3.openFile(packageFile);
        if (!verified.rootSha256().equals(
                    manifest.optString("rootSha256"))
                || !verified.buildId().equals(
                    manifest.optString("buildId"))) {
            throw new IOException("ERR_MANIFEST_PACKAGE_IDENTITY: " + packageName);
        }
        return new Published(
            slot,
            manifest.optLong("generation", -1L),
            packageFile,
            manifestFile,
            packageSha256,
            verified.buildId(),
            verified.rootSha256());
    }

    private static File directory(Context context) throws IOException {
        if (context == null) throw new IOException("ERR_CONTEXT_MISSING");
        File directory = new File(context.getFilesDir(), STORE_DIR);
        if (!directory.isDirectory() && !directory.mkdirs()) {
            throw new IOException(
                "ERR_STORE_DIRECTORY: " + directory.getAbsolutePath());
        }
        return directory;
    }

    private static String readActiveSlot(File directory, String fallback)
            throws IOException {
        File pointer = new File(directory, ACTIVE_POINTER);
        if (!pointer.isFile()) {
            if (fallback != null) return fallback;
            throw new IOException("ERR_ACTIVE_MANIFEST_MISSING");
        }
        String slot = new String(
            readFile(pointer), StandardCharsets.US_ASCII).trim();
        if (!"A".equals(slot) && !"B".equals(slot)) {
            throw new IOException("ERR_ACTIVE_MANIFEST_POINTER: " + slot);
        }
        return slot;
    }

    private static void writeActivePointer(File directory, String slot)
            throws IOException {
        File temporary = new File(directory, ACTIVE_POINTER + ".tmp");
        File target = new File(directory, ACTIVE_POINTER);
        writeAndSync(
            temporary, (slot + "\n").getBytes(StandardCharsets.US_ASCII));
        atomicReplace(temporary, target);
        String persisted = readActiveSlot(directory, null);
        if (!slot.equals(persisted)) {
            throw new IOException("ERR_ACTIVE_MANIFEST_VERIFY: " + persisted);
        }
    }

    private static void copyAndSync(File source, File destination)
            throws IOException {
        if (source == null || !source.isFile()) {
            throw new IOException("ERR_CANDIDATE_MISSING: " + source);
        }
        try (FileInputStream input = new FileInputStream(source);
             FileOutputStream output = new FileOutputStream(destination, false);
             FileChannel sourceChannel = input.getChannel();
             FileChannel targetChannel = output.getChannel()) {
            long transferred = 0L;
            long size = sourceChannel.size();
            while (transferred < size) {
                long count = sourceChannel.transferTo(
                    transferred, size - transferred, targetChannel);
                if (count <= 0L) {
                    ByteBuffer fallback = ByteBuffer.allocateDirect(
                        (int) Math.min(64 * 1024L, size - transferred));
                    sourceChannel.position(transferred);
                    int read = sourceChannel.read(fallback);
                    if (read <= 0) {
                        throw new IOException("ERR_PACKAGE_SHORT_COPY");
                    }
                    fallback.flip();
                    while (fallback.hasRemaining()) {
                        targetChannel.write(fallback);
                    }
                    count = read;
                }
                transferred += count;
            }
            output.getFD().sync();
        }
    }

    private static void writeAndSync(File file, byte[] data)
            throws IOException {
        try (FileOutputStream output = new FileOutputStream(file, false)) {
            output.write(data);
            output.flush();
            output.getFD().sync();
        }
    }

    private static void atomicReplace(File source, File target)
            throws IOException {
        try {
            Files.move(
                source.toPath(),
                target.toPath(),
                StandardCopyOption.ATOMIC_MOVE,
                StandardCopyOption.REPLACE_EXISTING);
        } catch (java.nio.file.AtomicMoveNotSupportedException unsupported) {
            throw new IOException(
                "ERR_ATOMIC_MOVE_UNSUPPORTED: " + target.getAbsolutePath(),
                unsupported);
        }
    }

    private static byte[] readFile(File file) throws IOException {
        long length = file.length();
        if (length < 0L || length > Integer.MAX_VALUE) {
            throw new IOException("ERR_FILE_SIZE: " + length);
        }
        byte[] result = new byte[(int) length];
        try (FileInputStream input = new FileInputStream(file)) {
            int offset = 0;
            while (offset < result.length) {
                int read = input.read(result, offset, result.length - offset);
                if (read < 0) break;
                offset += read;
            }
            if (offset != result.length) {
                throw new IOException("ERR_SHORT_READ: " + file.getName());
            }
        }
        return result;
    }

    private static String sha256(File file) throws IOException {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (FileInputStream input = new FileInputStream(file)) {
                byte[] buffer = new byte[64 * 1024];
                int read;
                while ((read = input.read(buffer)) != -1) {
                    digest.update(buffer, 0, read);
                }
            }
            StringBuilder result = new StringBuilder(64);
            for (byte value : digest.digest()) {
                result.append(String.format(
                    Locale.US, "%02x", value & 0xff));
            }
            return result.toString();
        } catch (java.security.GeneralSecurityException error) {
            throw new IOException("ERR_SHA256_UNAVAILABLE", error);
        }
    }
}
