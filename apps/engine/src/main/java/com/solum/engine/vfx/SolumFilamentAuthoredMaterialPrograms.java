package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.util.HashMap;
import com.google.android.filament.Engine;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.TextureSampler;
import com.google.android.filament.VertexBuffer;
import static com.solum.engine.vfx.SolumVfxResourceCatalog.*;

/** Per-presenter cold program owner. Presenter owns instances/textures and
 * releases instances first; this owner then releases only compiled programs.
 * No per-frame expression interpretation or parallel renderer. */
final class SolumFilamentAuthoredMaterialPrograms implements SolumFilamentHeroVfxPresenter.PreparedMaterialProvider {
    private final Engine engine;
    private final HashMap<String,Material> programs=new HashMap<>();
    SolumFilamentAuthoredMaterialPrograms(Engine engine) {this.engine=engine;}

    public MaterialInstance create(SolumVfxSystem.Layer layer,SolumFilamentHeroVfxPresenter owner) throws Exception {
        Resource resource=authoredMaterial(layer.material);
        if(resource==null)throw new IllegalArgumentException("vfx_authored_program_descriptor_missing");
        SolumVfxMaterialProgram binding=SolumVfxMaterialProgram.decode(SolumVfxProjectResources.readVerified(resource));
        if(!binding.supportsRenderer(layer.renderer))
            throw new IllegalArgumentException("vfx_authored_particle_renderer_unbound:"+layer.renderer);
        Resource[] textures=new Resource[binding.textureIds.length];
        for(int i=0;i<textures.length;i++)textures[i]=find(binding.textureIds[i]);
        binding.validateTextures(textures);
        if(!binding.matchesMaterial(layer.material))
            throw new IllegalArgumentException("vfx_authored_material_render_state_mismatch");
        Material program=programs.get(binding.programSha);
        if(program==null) {
            if(programs.size()>=64)throw new IllegalStateException("vfx_authored_material_program_capacity");
            program=new Material.Builder().payload(ByteBuffer.wrap(binding.binary),binding.binary.length).build(engine);
            // Adopt immediately, so any later rejection is released by presenter teardown.
            programs.put(binding.programSha,program);
        }
        HashMap<String,Material.Parameter.Type> expected=new HashMap<>();
        if(program.getShading()!=(binding.lit?Material.Shading.LIT:Material.Shading.UNLIT))
            throw new IllegalArgumentException("vfx_authored_shading_binary_mismatch");
        if(binding.lit && !program.getRequiredAttributes().contains(VertexBuffer.VertexAttribute.TANGENTS))
            throw new IllegalArgumentException("vfx_authored_lit_tangent_attribute_missing");
        if(program.getRequiredAttributes().contains(VertexBuffer.VertexAttribute.CUSTOM0)!=binding.particleClock)
            throw new IllegalArgumentException("vfx_authored_particle_clock_attribute_mismatch");
        if(program.getRequiredAttributes().contains(VertexBuffer.VertexAttribute.CUSTOM2)!=binding.dynamic0)
            throw new IllegalArgumentException("vfx_authored_particle_dynamic_attribute_mismatch");
        // Filamat MaterialBuilder::prepareToBuild injects this internal bool
        // for doubleSided materials. MaterialInstance initializes it; it is
        // not an unbound author parameter and must not be silently ignored.
        expected.put("_doubleSided",Material.Parameter.Type.BOOL);
        if(binding.uv)expected.put("uvFlipV",Material.Parameter.Type.FLOAT);
        if(binding.time)expected.put("gameTime",Material.Parameter.Type.FLOAT);
        if(binding.atlas)expected.put("subUvGrid",Material.Parameter.Type.FLOAT2);
        if(binding.dynamic0)expected.put("dynamic0Bound",Material.Parameter.Type.BOOL);
        for(String name:binding.textureUniforms)expected.put(name,Material.Parameter.Type.SAMPLER_2D);
        for(String name:binding.scalarUniforms)expected.put(name,Material.Parameter.Type.FLOAT);
        if(program.getParameterCount()!=expected.size())throw new IllegalArgumentException(
            "vfx_authored_material_parameter_count:expected="+expected.size()+":actual="+program.getParameterCount());
        for(Material.Parameter parameter:program.getParameters())
            if(parameter.count!=1 || expected.get(parameter.name)!=parameter.type)
                throw new IllegalArgumentException("vfx_authored_material_parameter_contract:"+parameter.name);
        MaterialInstance instance=program.createInstance();
        try {
            if(binding.uv)instance.setParameter("uvFlipV",0f); // Ordinary SOLUM UV, not imported mesh conversion.
            if(binding.time)instance.setParameter("gameTime",0f);
            if(binding.atlas)instance.setParameter("subUvGrid",(float)binding.atlasColumns,(float)binding.atlasRows);
            if(binding.dynamic0)instance.setParameter("dynamic0Bound",SolumVfxMaterialProgram.dynamicModule(layer)!=null);
            for(int i=0;i<textures.length;i++) {
                Resource texture=textures[i];
                TextureSampler sampler=new TextureSampler(binding.textureMipmapped[i]?TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR
                    :binding.textureNearest[i]?TextureSampler.MinFilter.NEAREST:TextureSampler.MinFilter.LINEAR,
                    binding.textureNearest[i]?TextureSampler.MagFilter.NEAREST:TextureSampler.MagFilter.LINEAR,texture.wrap==Wrap.REPEAT
                        ?TextureSampler.WrapMode.REPEAT:TextureSampler.WrapMode.CLAMP_TO_EDGE);
                instance.setParameter(binding.textureUniforms[i],owner.ensureTexture(texture),sampler);
            }
            for(int i=0;i<binding.scalarUniforms.length;i++)instance.setParameter(binding.scalarUniforms[i],binding.scalarValues[i]);
            return instance;
        } catch(Exception failure) {
            engine.destroyMaterialInstance(instance);throw failure;
        }
    }

    /** Cold edit on the Filament owner thread. No simulator or material re-creation. */
    void updateParameters(MaterialInstance instance,SolumVfxMaterialProgram previous,
            SolumVfxMaterialProgram next) {
        if(!previous.sameInstanceLayout(next) || programs.get(next.programSha)==null
                || programs.get(next.programSha).getNativeObject()!=instance.getMaterial().getNativeObject())
            throw new IllegalArgumentException("vfx_authored_parameter_layout_mismatch");
        for(int i=0;i<next.scalarUniforms.length;i++)
            instance.setParameter(next.scalarUniforms[i],next.scalarValues[i]);
    }

    void release() {
        for(Material program:programs.values())engine.destroyMaterial(program);
        programs.clear();
    }
}
