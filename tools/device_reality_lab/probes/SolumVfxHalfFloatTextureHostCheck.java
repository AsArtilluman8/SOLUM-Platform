package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.nio.file.Path;

/** Host-side ABI check for importer-produced RGBA16F files; no GPU claim. */
public final class SolumVfxHalfFloatTextureHostCheck {
    public static void main(String[] args) throws Exception {
        if (args.length != 3) throw new IllegalArgumentException("path_width_height_required");
        int width = Integer.parseInt(args[1]);
        int height = Integer.parseInt(args[2]);
        ByteBuffer decoded = SolumVfxHalfFloatTexture.decode(
            Files.readAllBytes(Path.of(args[0])), width, height);
        if (decoded.remaining() != width * height * 8) {
            throw new IllegalStateException("vfx_half_texture_decoded_size_mismatch");
        }
        System.out.println("HALF_TEXTURE_JAVA_ABI=PASS WIDTH=" + width + " HEIGHT=" + height);
    }
}
