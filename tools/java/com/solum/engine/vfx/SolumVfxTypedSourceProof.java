package com.solum.engine.vfx;

import java.nio.file.Files;
import java.nio.file.Paths;
import java.nio.charset.StandardCharsets;
import com.solum.engine.vfx.SolumVfxSystem.*;
import com.solum.engine.vfx.SolumVfxSystem.Module;

/** Host semantic regression of a saved CLI-authored document, not GPU/visual evidence. */
public final class SolumVfxTypedSourceProof {
    private static void near(float actual,float expected,String reason) {
        if(!Float.isFinite(actual)||Math.abs(actual-expected)>0.00001f)
            throw new AssertionError(reason+" expected="+expected+" actual="+actual);
    }
    public static void main(String[] args)throws Exception {
        SolumVfxRecipe recipe=SolumVfxDocumentCodec.decode(new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8));
        Layer layer=null;
        for(Layer row:recipe.system.layers)if(row.id.equals("authored"))layer=row;
        if(layer==null)throw new AssertionError("LAYER_MISSING");
        Module motion=null;
        for(Module row:layer.modules)if(row.id.equals("motion"))motion=row;
        if(motion==null)throw new AssertionError("MOTION_MISSING");
        near(layer.material.dissolve.sample(.12f,0,0,100,42),0,"EXACT_NONUNIFORM_KEY");
        near(layer.material.dissolve.sample(.9f,0,0,100,42),.6f,"NONUNIFORM_LINEAR_SEGMENT");
        near(layer.material.emissive.sample(.1f,0,0,100,42),1,"CUBIC_TANGENTS");
        near(layer.material.uvScroll.sample(.5f,0,0,100,42),2.25f,"NORMALIZED_FORMULA_NOT_SECONDS");
        float random=motion.x.sample(.1f,0,0,1,42);
        near(motion.x.sample(.9f,0,0,100,42),random,"RANDOM_STABLE_PER_SEED");
        if(random< -2||random>2)throw new AssertionError("RANDOM_RANGE");
        float noise=layer.size.sample(.5f,0,0,.4f,42);
        float next=layer.size.sample(.5f,0,0,.40001f,42);
        if(noise<.2f||noise>.8f||Math.abs(next-noise)>.001f)throw new AssertionError("SMOOTH_TIME_NOISE");
        float[] rgba=new float[4];layer.material.color.sample(.5f,0,rgba);
        near(rgba[0],2.05f,"GRADIENT_HDR");near(rgba[1],.5f,"GRADIENT_GREEN");
        near(rgba[2],.55f,"GRADIENT_BLUE");near(rgba[3],.5f,"GRADIENT_ALPHA");
        System.out.println("TYPED_SOURCE_SAVED_SEMANTICS_PASS");
    }
}
