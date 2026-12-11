"""Host proof of bounded atomic file transport, not recipe codec/runtime proof."""
import pathlib
import subprocess
import tempfile
import unittest


class DocumentFileTest(unittest.TestCase):
    def test_transport(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        source = root / 'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxDocumentFile.java'
        harness = r'''
package com.solum.engine.vfx;
import java.nio.file.*;
import java.io.IOException;
public class DocumentFileProof {
    interface Action { void run() throws Exception; }
    static void reject(Action action, String reason) throws Exception {
        try { action.run(); throw new AssertionError("accepted " + reason); }
        catch (IOException e) { if (!e.getMessage().contains(reason)) throw e; }
    }
    public static void main(String[] args) throws Exception {
        Path directory = Paths.get(args[0]);
        Path file = directory.resolve("document.json");
        String original = "{\"label\":\"Огонь 🔥\",\"value\":0.123456789}";
        SolumVfxDocumentFile.writeAtomic(file, original);
        if (!SolumVfxDocumentFile.read(file).equals(original)) throw new AssertionError("roundtrip");
        reject(() -> SolumVfxDocumentFile.writeAtomic(file, null), "MISSING");
        reject(() -> SolumVfxDocumentFile.writeAtomic(file, "\uD800"), "UTF8_INVALID");
        char[] oversized = new char[SolumVfxDocumentFile.MAX_BYTES + 1];
        java.util.Arrays.fill(oversized, 'x');
        reject(() -> SolumVfxDocumentFile.writeAtomic(file, new String(oversized)), "TOO_LARGE");
        if (!SolumVfxDocumentFile.read(file).equals(original)) throw new AssertionError("old file lost");
        Files.write(file, new byte[] {(byte)0xc3, 0x28});
        reject(() -> SolumVfxDocumentFile.read(file), "UTF8_INVALID");
        Files.write(file, new byte[SolumVfxDocumentFile.MAX_BYTES + 1]);
        reject(() -> SolumVfxDocumentFile.read(file), "TOO_LARGE");
        SolumVfxDocumentFile.writeAtomic(file, "replacement");
        if (!SolumVfxDocumentFile.read(file).equals("replacement")) throw new AssertionError("replace");
        Path occupied = Files.createDirectory(directory.resolve("occupied"));
        Files.write(occupied.resolve("keep"), new byte[] {1});
        try { SolumVfxDocumentFile.writeAtomic(occupied, "invalid"); throw new AssertionError("directory overwritten"); }
        catch (IOException expected) { }
        try (java.util.stream.Stream<Path> paths = Files.list(directory)) {
            if (paths.anyMatch(p -> p.getFileName().toString().endsWith(".tmp")))
                throw new AssertionError("temporary leak");
        }
        System.out.println("VFX_DOCUMENT_FILE_TRANSPORT=PASS");
    }
}
'''
        with tempfile.TemporaryDirectory(prefix='solum-vfx-document-') as temporary:
            workspace = pathlib.Path(temporary)
            java = workspace / 'DocumentFileProof.java'
            java.write_text(harness)
            subprocess.run(['javac', '-d', temporary, str(source), str(java)], check=True)
            subprocess.run(['java', '-cp', temporary,
                            'com.solum.engine.vfx.DocumentFileProof', temporary], check=True)


if __name__ == '__main__':
    unittest.main()
