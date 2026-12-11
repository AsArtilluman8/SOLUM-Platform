package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/** Cold native graph compiler provider. C++ validates/lowers the graph and
 * shaderc generates SPIR-V. This class frames/hashes immutable transport bytes;
 * it never evaluates a particle,advances time or owns another undo stack. */
public final class SolumVfxNativeStageCompiler {
    private static final boolean AVAILABLE;
    private static final String UNAVAILABLE_REASON;
    static {
        boolean loaded=false;String reason="STAGE_NATIVE_COMPILER_LIBRARY_UNAVAILABLE";
        try {
            System.loadLibrary("solum-vfx-stage-compiler");
            loaded=nApi()==1;
            if(!loaded)reason="STAGE_NATIVE_COMPILER_API_UNSUPPORTED";
        } catch(LinkageError|SecurityException failure) {
            // No paths/environment/asset data or repeated log spam. Default
            // staged admission remains fail-closed when packaging is absent.
            reason="STAGE_NATIVE_COMPILER_LIBRARY_UNAVAILABLE";
        }
        AVAILABLE=loaded;UNAVAILABLE_REASON=loaded?"AVAILABLE":reason;
    }
    private SolumVfxNativeStageCompiler(){}
    public static boolean available(){return AVAILABLE;}
    public static String availabilityReason(){return UNAVAILABLE_REASON;}
    public static SolumVfxStageProgramme.Compiler compilerOrNull() {
        return AVAILABLE?SolumVfxNativeStageCompiler::compile:null;
    }
    public static byte[] compile(String source,int capacity) {
        if(!AVAILABLE)throw new IllegalStateException(UNAVAILABLE_REASON);
        if(source==null||source.length()>65536||capacity<1||capacity>4096)
            throw new IllegalArgumentException("STAGE_NATIVE_SOURCE_OR_CAPACITY");
        byte[] raw=source.getBytes(StandardCharsets.UTF_8);
        if(raw.length<1||raw.length>65536)throw new IllegalArgumentException("STAGE_NATIVE_SOURCE_BYTE_BUDGET");
        return nCompile(raw,capacity);
    }
    private static byte[] hash(byte[] bytes,int length) {
        try {MessageDigest digest=MessageDigest.getInstance("SHA-256");digest.update(bytes,0,length);return digest.digest();}
        catch(java.security.NoSuchAlgorithmException failure){throw new IllegalStateException("STAGE_NATIVE_SHA256_UNAVAILABLE",failure);}
    }
    private static void need(boolean ok){if(!ok)throw new IllegalArgumentException("STAGE_NATIVE_TRANSPORT_LAYOUT_INVALID");}
    /** JNI-only framing,not a second source/type compiler. ABI03 adds bounded
     * frame bindings;unchanged programmes retain byte-identical ABI01/02. */
    private static byte[] makePacket(byte[] source,int capacity,String[] names,byte[] meta,byte[] seed,
            byte[] ports,byte[] frames,byte[] initialize,byte[] update) {
        return makePacketWithResources(source,capacity,names,meta,seed,ports,frames,new byte[0],initialize,update);
    }
    /** ABI05 is opt-in: old programmes still take the exact ABI01..04 path. */
    private static byte[] makePacketWithResources(byte[] source,int capacity,String[] names,byte[] meta,byte[] seed,
            byte[] ports,byte[] frames,byte[] resources,byte[] initialize,byte[] update) {
        return makePacketWithParticleInput(source,capacity,names,meta,seed,ports,frames,resources,new byte[0],initialize,update);
    }
    /** ABI06 pins the read-only particle layout separately from render fields.
     * This is cold framing,not source-layout admission or simulation ownership. */
    private static byte[] makePacketWithParticleInput(byte[] source,int capacity,String[] names,byte[] meta,byte[] seed,
            byte[] ports,byte[] frames,byte[] resources,byte[] particles,byte[] initialize,byte[] update) {
        need(names!=null&&names.length>=1&&names.length<=256&&meta.length==names.length*2&&seed.length==names.length*16);
        need(initialize.length>=20&&initialize.length<=256*1024&&update.length>=20&&update.length<=256*1024);
        byte[][] utf8=new byte[names.length][];int layout=0;
        for(int i=0;i<names.length;i++) {
            utf8[i]=names[i].getBytes(StandardCharsets.UTF_8);need(utf8[i].length>=1&&utf8[i].length<=96);
            layout+=2+utf8[i].length+2;
        }
        boolean resource=resources.length>0,linked=particles.length>0,extended=resource||linked;
        need(!resource||resources.length>=9&&resources.length<=65536);need(!linked||particles.length>=20&&particles.length<=32768);
        int extension=extended?1+4+frames.length+4+resources.length+(linked?4+particles.length:0):frames.length==0?0:1+frames.length;
        int size=8+4+source.length+32+8+layout+seed.length+ports.length+extension+4+initialize.length+4+update.length+32;
        need(size<=SolumVfxStageProgramme.MAX_BYTES);
        ByteBuffer out=ByteBuffer.allocate(size).order(ByteOrder.LITTLE_ENDIAN);
        out.put((linked?"SVXSTG06":resource?"SVXSTG05":frames.length>0?((frames[0]&0x80)!=0?"SVXSTG04":"SVXSTG03"):ports.length==0?"SVXSTG01":"SVXSTG02").getBytes(StandardCharsets.US_ASCII));
        out.putInt(source.length).put(source).put(hash(source,source.length)).putInt(capacity).putInt(names.length);
        for(int i=0;i<names.length;i++)out.putShort((short)utf8[i].length).put(utf8[i]).put(meta[i*2]).put(meta[i*2+1]);
        out.put(seed);
        if(extended||frames.length>0)out.put((byte)(ports.length>0?1:0));
        out.put(ports);
        if(extended)out.putInt(frames.length);
        if(frames.length>0)out.put(frames);
        if(extended)out.putInt(resources.length).put(resources);
        if(linked)out.putInt(particles.length).put(particles);
        out.putInt(initialize.length).put(initialize).putInt(update.length).put(update);
        out.put(hash(out.array(),out.position()));need(out.position()==size);
        byte[] packet=out.array();SolumVfxStageProgramme.decode(packet);return packet;
    }
    private static native int nApi();
    private static native byte[] nCompile(byte[] source,int capacity);
}
