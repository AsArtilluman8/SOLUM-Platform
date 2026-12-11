package com.solum.engine.vfx;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;

/** Cold-path UTF-8 transport only. The document codec owns schema and semantic validation. */
final class SolumVfxDocumentFile {
    static final int MAX_BYTES = 4 * 1024 * 1024;

    private SolumVfxDocumentFile() {}

    static String read(Path path) throws IOException {
        // Read at most cap+1, including when the file grows after opening it.
        try (java.io.InputStream input = Files.newInputStream(path)) {
            java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            int count;
            while ((count = input.read(buffer, 0,
                    Math.min(buffer.length, MAX_BYTES + 1 - bytes.size()))) != -1) {
                bytes.write(buffer, 0, count);
                if (bytes.size() > MAX_BYTES) throw new IOException("VFX_DOCUMENT_TOO_LARGE");
            }
            try {
                return StandardCharsets.UTF_8.newDecoder()
                        .onMalformedInput(CodingErrorAction.REPORT)
                        .onUnmappableCharacter(CodingErrorAction.REPORT)
                        .decode(ByteBuffer.wrap(bytes.toByteArray())).toString();
            } catch (CharacterCodingException error) {
                throw new IOException("VFX_DOCUMENT_UTF8_INVALID", error);
            }
        }
    }

    static void writeAtomic(Path path, String document) throws IOException {
        if (document == null) throw new IOException("VFX_DOCUMENT_MISSING");
        // Every UTF-16 code unit needs at least one UTF-8 byte on valid input.
        // Reject huge caller strings before asking the encoder to allocate.
        if (document.length() > MAX_BYTES) throw new IOException("VFX_DOCUMENT_TOO_LARGE");
        final ByteBuffer encoded;
        try {
            encoded = StandardCharsets.UTF_8.newEncoder()
                    .onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT)
                    .encode(java.nio.CharBuffer.wrap(document));
        } catch (CharacterCodingException error) {
            throw new IOException("VFX_DOCUMENT_UTF8_INVALID", error);
        }
        if (encoded.remaining() > MAX_BYTES) throw new IOException("VFX_DOCUMENT_TOO_LARGE");
        Path destination = path.toAbsolutePath();
        Path temporary = Files.createTempFile(destination.getParent(), ".solum-vfx-", ".tmp");
        try {
            try (FileChannel output = FileChannel.open(temporary, StandardOpenOption.WRITE)) {
                while (encoded.hasRemaining()) output.write(encoded);
                output.force(true);
            }
            // Unsupported atomic rename is an explicit failure, never delete/overwrite fallback.
            Files.move(temporary, destination, StandardCopyOption.ATOMIC_MOVE,
                    StandardCopyOption.REPLACE_EXISTING);
        } finally {
            Files.deleteIfExists(temporary);
        }
    }
}
