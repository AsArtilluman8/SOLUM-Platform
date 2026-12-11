package com.solum.engine.vfx;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Arrays;
/** Cold public-provider check,not an Engine/GPU or visual proof. */
public final class SolumVfxNativeStageCompilerCheck {
    public static void main(String[] args)throws Exception {
        if(!SolumVfxNativeStageCompiler.available())throw new AssertionError(SolumVfxNativeStageCompiler.availabilityReason());
        String source=new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8);
        if(args.length==3&&"--emit".equals(args[2])) {
            byte[] packet=SolumVfxNativeStageCompiler.compile(source,3);
            SolumVfxStageProgramme.decode(packet).admit(SolumVfxNativeStageCompiler.compilerOrNull());
            Files.write(Paths.get(args[1]),packet);
            System.out.println("NATIVE_STAGE_SOURCE_PACKET_EMITTED_AND_ADMITTED");return;
        }
        byte[] expected=Files.readAllBytes(Paths.get(args[1]));
        byte[] compiled=SolumVfxNativeStageCompiler.compile(source,3);
        if(!Arrays.equals(expected,compiled))throw new AssertionError("NATIVE_CANONICAL_PACKET_NOT_BYTE_IDENTICAL");
        SolumVfxStageProgramme programme=SolumVfxStageProgramme.decode(compiled);
        programme.admit(SolumVfxNativeStageCompiler.compilerOrNull());
        boolean denied=false;
        try {SolumVfxNativeStageCompiler.compile(source.replace("SOLUM_Y_UP_METRES_SECONDS","GUESSED_SPACE"),3);}
        catch(IllegalArgumentException failure){denied=failure.getMessage().contains("UNITS");}
        if(!denied)throw new AssertionError("NATIVE_PROVIDER_BAD_UNITS_NOT_REJECTED");
        System.out.println("NATIVE_STAGE_PUBLIC_COMPILER_PACKET_ADMISSION_PASS");
    }
}
