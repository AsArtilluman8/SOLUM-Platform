package com.solum.probe;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;

/** Runs a vendor-Vulkan capability probe from Android app_process without an APK rebuild. */
public final class SolumVulkanMaliProbe {
    private static native String queryVulkanJson();

    private static void write(String path, String value) throws Exception {
        File target = new File(path);
        File parent = target.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
            throw new IllegalStateException("output_parent_create_failed:" + parent);
        }
        File temporary = new File(path + ".tmp");
        try (FileOutputStream stream = new FileOutputStream(temporary)) {
            stream.write(value.getBytes(StandardCharsets.UTF_8));
            stream.getFD().sync();
        }
        if (!temporary.renameTo(target)) {
            throw new IllegalStateException("atomic_output_rename_failed:" + target);
        }
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 2) {
            throw new IllegalArgumentException("usage: <absolute-so> <output-json>");
        }
        System.load(args[0]);
        String result = queryVulkanJson();
        write(args[1], result);
        System.out.println("SOLUM_VULKAN_MALI_PROBE=COMPLETE");
        System.out.println("OUTPUT=" + args[1]);
    }
}
