#!/usr/bin/env python3
"""Exercise the production Java decoder, including an optional original donor atlas."""
import pathlib
import subprocess
import tempfile
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
HARNESS = r'''
package com.solum.engine.vfx;
import java.nio.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
public final class HalfTextureHarness {
  static byte[] payload() {
    byte[] header = "{'descr': '<f2', 'fortran_order': False, 'shape': (1, 1, 1, 4)}\n".getBytes(StandardCharsets.US_ASCII);
    ByteBuffer b = ByteBuffer.allocate(10 + header.length + 8).order(ByteOrder.LITTLE_ENDIAN);
    b.put(new byte[]{(byte)147,'N','U','M','P','Y',1,0}).putShort((short)header.length).put(header);
    b.putShort((short)0).putShort((short)0x3c00).putShort((short)0xbc00).putShort((short)0x3555);
    return b.array();
  }
  static void reject(byte[] p, int w, int h) {
    try { SolumVfxHalfFloatTexture.decode(p,w,h); }
    catch (IllegalArgumentException expected) { return; }
    throw new AssertionError("invalid input accepted");
  }
  public static void main(String[] args) throws Exception {
    byte[] p = payload();
    ByteBuffer b = SolumVfxHalfFloatTexture.decode(p,1,1);
    if (!b.isDirect() || b.remaining()!=8 || b.getShort()!=0 || b.getShort()!=0x3c00
        || b.getShort()!=(short)0xbc00 || b.getShort()!=0x3555) throw new AssertionError("bits changed");
    reject(null,1,1); reject(p,2,1); reject(p,1,0);
    reject(Arrays.copyOf(p,p.length-1),1,1); reject(Arrays.copyOf(p,p.length+1),1,1);
    byte[] bad=p.clone(); bad[6]=2; reject(bad,1,1);
    bad=p.clone(); bad[9]=127; reject(bad,1,1);
    bad=p.clone(); bad[12]='x'; reject(bad,1,1);
    for (int bits : new int[]{0x7c00,0xfc00,0x7e01}) {
      bad=p.clone(); bad[bad.length-2]=(byte)bits; bad[bad.length-1]=(byte)(bits>>8); reject(bad,1,1);
    }
    if (args.length>0) {
      p=Files.readAllBytes(Paths.get(args[0]));
      b=SolumVfxHalfFloatTexture.decode(p,256,256);
      int offset=10+(p[8]&255)+((p[9]&255)<<8);
      for (int i=offset;i<p.length;i+=2)
        if ((b.getShort()&65535)!=((p[i]&255)|((p[i+1]&255)<<8))) throw new AssertionError("donor bits changed");
      System.out.println("ORIGINAL_ATLAS_HALF_BITS=PASS");
    }
    System.out.println("HALF_TEXTURE_DECODER=PASS");
  }
}
'''

def main():
    with tempfile.TemporaryDirectory(prefix="solum-half-test-") as temporary:
        work = pathlib.Path(temporary)
        source = work / "HalfTextureHarness.java"
        source.write_text(HARNESS)
        subprocess.run(["javac", "-d", str(work), str(source), str(ROOT /
            "apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxHalfFloatTexture.java")], check=True)
        subprocess.run(["java", "-cp", str(work), "com.solum.engine.vfx.HalfTextureHarness", *sys.argv[1:]], check=True)

if __name__ == "__main__":
    main()
