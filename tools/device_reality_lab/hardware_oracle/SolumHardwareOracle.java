package com.solum.oracle;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;

/** APK-independent entry point for the physical Termux Hardware Oracle. */
public final class SolumHardwareOracle {
    private SolumHardwareOracle() {}

    private static native String runOracleJson(
        String computeShaderPath, String rasterVertexPath, String rasterFragmentPath);

    public static void main(String[] args) throws Exception {
        if (args.length != 5) {
            throw new IllegalArgumentException(
                "usage: SolumHardwareOracle <native-so> <compute-spv> "
                    + "<raster-vert-spv> <raster-frag-spv> <output-json>");
        }
        System.load(args[0]);
        String json = runOracleJson(args[1], args[2], args[3]);
        File output = new File(args[4]);
        File parent = output.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
            throw new IllegalStateException("cannot_create_output_parent:" + parent);
        }
        try (FileOutputStream stream = new FileOutputStream(output, false)) {
            stream.write(json.getBytes(StandardCharsets.UTF_8));
            stream.write('\n');
        }
        System.out.println("SOLUM_HARDWARE_ORACLE=COMPLETE");
        System.out.println("OUTPUT=" + output.getAbsolutePath());
    }
}
