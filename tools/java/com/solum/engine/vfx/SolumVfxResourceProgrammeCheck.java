package com.solum.engine.vfx;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
/** Actual compiler-JNI/cache controls; no particle evaluator or GPU claim. */
public final class SolumVfxResourceProgrammeCheck {
    public static void main(String[] args)throws Exception {
        Path folder=Path.of(args[0]);int checks=0;
        for(String name:new String[]{"all","pop","call"}) {
            String source=Files.readString(folder.resolve(name+".json"));
            byte[] a=SolumVfxNativeStageCompiler.compile(source,3),b=SolumVfxNativeStageCompiler.compile(source,3);
            if(!Arrays.equals(a,b)||a[7]!='5')throw new AssertionError("RESOURCE_PACKET_NONDETERMINISTIC_OR_ABI");
            SolumVfxStageProgramme programme=SolumVfxStageProgramme.decode(a);
            if(!programme.hasResources()||programme.hasFrameInputs())throw new AssertionError("RESOURCE_TABLE_MISSING");
            programme.admit(SolumVfxNativeStageCompiler.compilerOrNull());
            byte[] table=programme.resourceDeclarations();table[0]=0;
            if(programme.resourceDeclarations()[0]!='S')throw new AssertionError("RESOURCE_TABLE_MUTABLE_ALIAS");
            Files.write(folder.resolve(name+".bin"),a);checks++;
        }
        // Old source remains on its exact ABI03 framing and shader bytes.
        Path golden=Path.of(args[1]);String old=Files.readString(golden.resolve("source.json"));
        byte[] rebuilt=SolumVfxNativeStageCompiler.compile(old,3),expected=Files.readAllBytes(golden.resolve("programme.bin"));
        if(!Arrays.equals(rebuilt,expected))throw new AssertionError("RESOURCE_EXTENSION_CHANGED_ABI03_GOLDEN");
        checks++;
        System.out.println("RESOURCE_COMPILER_JNI_CACHE_PASS checks="+checks+" GPU_NOT_RUN");
    }
}
