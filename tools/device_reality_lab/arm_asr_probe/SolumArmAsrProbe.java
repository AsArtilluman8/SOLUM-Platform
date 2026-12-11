package com.solum.asrprobe;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;

/** APK-independent entry point for the physical Mali Arm ASR feasibility probe. */
public final class SolumArmAsrProbe {
    private SolumArmAsrProbe() {}

    private static native String runArmAsrProbeJson();

    public static void main(String[] args) throws Exception {
        if (args.length != 2) {
            throw new IllegalArgumentException("usage: <absolute-so> <output-json>");
        }
        System.load(args[0]);
        String json = runArmAsrProbeJson();
        File output = new File(args[1]);
        File parent = output.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
            throw new IllegalStateException("cannot_create_output_parent:" + parent);
        }
        File temporary = new File(args[1] + ".tmp");
        try (FileOutputStream stream = new FileOutputStream(temporary, false)) {
            stream.write(json.getBytes(StandardCharsets.UTF_8));
            stream.write('\n');
            stream.getFD().sync();
        }
        if (!temporary.renameTo(output)) {
            throw new IllegalStateException("atomic_output_rename_failed:" + output);
        }
        System.out.println("SOLUM_ARM_ASR_PROBE=COMPLETE");
        System.out.println("OUTPUT=" + output.getAbsolutePath());
    }
}
