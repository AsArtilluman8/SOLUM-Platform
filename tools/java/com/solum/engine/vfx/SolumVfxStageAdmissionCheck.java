package com.solum.engine.vfx;
import java.nio.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;

/** Cold cache attack controls. Actual compiler output supplied by guarded test. */
public final class SolumVfxStageAdmissionCheck {
    static void need(boolean value,String reason){if(!value)throw new AssertionError(reason);}
    static byte[] hashAgain(byte[] packet)throws Exception {
        MessageDigest digest=MessageDigest.getInstance("SHA-256");digest.update(packet,0,packet.length-32);
        System.arraycopy(digest.digest(),0,packet,packet.length-32,32);return packet;
    }
    public static void main(String[] args)throws Exception {
        byte[] raw=Files.readAllBytes(Paths.get(args[0])),fresh=Files.readAllBytes(Paths.get(args[1]));
        SolumVfxStageProgramme candidate=SolumVfxStageProgramme.decode(raw);
        SolumVfxStageProgramme.Compiler compiler=(source,capacity)->{
            need(source.equals(candidate.sourceJson())&&capacity==candidate.capacity,"compiler_input_changed");return fresh;
        };
        SolumVfxStageProgramme.Admitted admitted=candidate.admit(compiler);
        need(admitted.capacity()==candidate.capacity&&admitted.sourceSha256().equals(candidate.sourceSha256),"admission_identity");
        byte[] retained=admitted.programme.encode();fresh[0]='!';
        need(Arrays.equals(retained,admitted.programme.encode()),"compiler_borrowed_storage");fresh[0]='S';
        try{candidate.admit(null);throw new AssertionError("implicit_compiler");}
        catch(IllegalArgumentException expected){need(expected.getMessage().contains("TRUSTED_COMPILER_REQUIRED"),"wrong_no_compiler_reason");}
        try{candidate.admit((source,capacity)->{throw new java.io.IOException("private-path-not-a-reason");});throw new AssertionError("compiler_error_ignored");}
        catch(IllegalArgumentException expected){need(expected.getMessage().equals("STAGE_PROGRAMME_SOURCE_COMPILE_REJECTED"),"compiler_reason_leaked");}
        // Hash-correct forged typed layout: framing intentionally accepts this,
        // only fresh source compilation can establish its semantic mismatch.
        byte[] altered=raw.clone();ByteBuffer view=ByteBuffer.wrap(altered).order(ByteOrder.LITTLE_ENDIAN);
        int at=12+view.getInt(8)+32+8;int name=Short.toUnsignedInt(view.getShort(at));int kind=at+2+name;
        need(altered[kind]==0,"fixture_first_field_not_float");altered[kind]=1;
        SolumVfxStageProgramme forged=SolumVfxStageProgramme.decode(hashAgain(altered));
        try{forged.admit(compiler);throw new AssertionError("forged_layout_accepted");}
        catch(IllegalArgumentException expected){need(expected.getMessage().contains("SOURCE_CACHE_MISMATCH"),"wrong_cache_reason");}
        // Hash-correct shader cache forgery also cannot acquire a compiler grant.
        altered=raw.clone();altered[altered.length-33]^=1;
        forged=SolumVfxStageProgramme.decode(hashAgain(altered));
        try{forged.admit(compiler);throw new AssertionError("forged_shader_accepted");}
        catch(IllegalArgumentException expected){need(expected.getMessage().contains("SOURCE_CACHE_MISMATCH"),"wrong_shader_reason");}
        System.out.println("STAGE_TRUSTED_SOURCE_ADMISSION_PASS IMMUTABLE=PASS FORGED_LAYOUT=REJECT FORGED_SHADER=REJECT NO_COMPILER=REJECT GPU=NOT_RUN");
    }
}
