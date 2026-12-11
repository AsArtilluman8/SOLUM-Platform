package com.solum.engine.vfx;

import java.nio.file.Files;
import java.nio.file.Paths;

/** Host admission proof only. Not lighting, GPU execution or art acceptance. */
public final class SolumVfxNativeLitProfileProof {
    public static void main(String[] args) throws Exception {
        SolumVfxMaterialProgram p=SolumVfxMaterialProgram.decode(Files.readAllBytes(Paths.get(args[0])));
        if(args.length>3 && (p.textureMipmapped.length!=1||p.textureMipmapped[0]!=Boolean.parseBoolean(args[3])))
            throw new AssertionError("SAMPLER_MIP_FLAG_NOT_PRESERVED");
        int mask=Integer.parseInt(args[1]);
        try {
            p.requireNativeMeshProfile(mask);
            if(!args[2].equals("PASS"))throw new AssertionError("EXPECTED_REJECTION:"+args[2]);
        } catch(IllegalArgumentException e) {
            if(!e.getMessage().equals("VFX_AUTHORED_MATERIAL_"+args[2]))throw e;
        }
        System.out.println("PASS:HOST_PROFILE:"+args[2]);
    }
}
