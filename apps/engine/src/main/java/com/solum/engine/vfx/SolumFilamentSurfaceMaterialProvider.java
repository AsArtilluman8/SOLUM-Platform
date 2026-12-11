package com.solum.engine.vfx;

import com.google.android.filament.Engine;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.Texture;
import com.google.android.filament.TextureSampler;
import com.google.android.filament.gltfio.MaterialProvider;
import com.google.android.filament.gltfio.UbershaderProvider;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.Map;
import java.util.Set;

/** Native gltfio material-function integration, not copied geometry/particle simulation.
 * The existing ResourceLoader populates unchanged PBR textures/factors on the
 * returned material. Unsupported source features retain the standard provider.
 * All native handles are owned on the existing Engine/render thread. */
public final class SolumFilamentSurfaceMaterialProvider implements MaterialProvider {
    public interface FunctionBindings {
        /** Must bind every compiled modifier sampler before returning. */
        void initialize(MaterialInstance material);
    }
    private final Engine engine;
    private final UbershaderProvider source;
    private final Map<String,Material> variants;
    private final Set<String> targetLabels;
    private final FunctionBindings bindings;
    private final ArrayList<MaterialInstance> modified=new ArrayList<>();
    private final Texture dummy;
    private final TextureSampler sampler=new TextureSampler();
    private final float[] identity={1,0,0,0,1,0,0,0,1};
    private boolean destroyed;
    private String lastReason="NOT_REQUESTED";

    /** Variant materials are adopted and destroyed only AFTER the asset/instances.
     * Target labels are caller-selected material slots, never effect-name routing. */
    public SolumFilamentSurfaceMaterialProvider(Engine engine,Map<String,Material> variants,
            Set<String> targetLabels,FunctionBindings bindings) {
        if(engine==null || variants==null || variants.isEmpty() || targetLabels==null
                || targetLabels.isEmpty() || bindings==null)
            throw new IllegalArgumentException("surface_function_dependencies_missing");
        this.engine=engine;this.variants=variants;this.targetLabels=targetLabels;this.bindings=bindings;
        source=new UbershaderProvider(engine);
        dummy=new Texture.Builder().width(1).height(1).levels(1).sampler(Texture.Sampler.SAMPLER_2D)
            .format(Texture.InternalFormat.RGBA8).build(engine);
        ByteBuffer white=ByteBuffer.allocateDirect(4);white.putInt(-1).flip();
        dummy.setImage(engine,0,new Texture.PixelBufferDescriptor(white,Texture.Format.RGBA,Texture.Type.UBYTE));
    }
    private Material select(MaterialKey key,String label,int[] uvmap) {
        if(destroyed)throw new IllegalStateException("surface_provider_destroyed");
        if(!targetLabels.contains(label))return null;
        // Explicit feature-specialized package: preserve authored clearcoat,
        // normal, AO, metallic-roughness and masking. Never drop used channels.
        if(key.unlit || key.useSpecularGlossiness || key.alphaMode==2 || key.hasTransmission
                || key.hasSheen || key.hasIOR
                || key.hasEmissiveTexture || key.hasClearCoatNormalTexture) {
            lastReason="SOURCE_FEATURE_NOT_IN_COMPOSITE_VARIANT";return null;
        }
        key.constrainMaterial(uvmap);
        if(uvmap.length<1 || uvmap[0]!=1) {
            lastReason="SOURCE_UV0_NOT_MAPPED";return null;
        }
        Material result=variants.get((key.alphaMode==1?"masked":"opaque")
            +(key.doubleSided?"_two_sided":"_one_sided"));
        if(result==null) {lastReason="COMPOSITE_VARIANT_NOT_PREPARED";return null;}
        lastReason="COMPOSITE_SELECTED";return result;
    }
    private int uv(int[] map,int index,boolean present) {
        if(!present)return -1;
        if(index<0 || index>=map.length || map[index]<1 || map[index]>2)
            throw new IllegalArgumentException("surface_source_uv_mapping_invalid");
        return map[index]-1;
    }
    @Override public MaterialInstance createMaterialInstance(MaterialKey key,int[] uvmap,String label,String extras) {
        Material material=select(key,label,uvmap);
        if(material==null)return source.createMaterialInstance(key,uvmap,label,extras);
        MaterialInstance mi=material.createInstance(label);
        try {
            mi.setParameter("baseColorIndex",uv(uvmap,key.baseColorUV,key.hasBaseColorTexture));
            mi.setParameter("metallicRoughnessIndex",uv(uvmap,key.metallicRoughnessUV,key.hasMetallicRoughnessTexture));
            mi.setParameter("normalIndex",uv(uvmap,key.normalUV,key.hasNormalTexture));
            mi.setParameter("aoIndex",uv(uvmap,key.aoUV,key.hasOcclusionTexture));
            mi.setParameter("emissiveIndex",-1);mi.setParameter("clearCoatNormalIndex",-1);
            mi.setParameter("clearCoatIndex",uv(uvmap,key.clearCoatUV,key.hasClearCoatTexture));
            mi.setParameter("clearCoatRoughnessIndex",uv(uvmap,key.clearCoatRoughnessUV,key.hasClearCoatRoughnessTexture));
            for(String name:new String[]{"baseColor","metallicRoughness","normal","occlusion","emissive","clearCoat","clearCoatRoughness","clearCoatNormal"})
                mi.setParameter(name+"UvMatrix",MaterialInstance.FloatElement.MAT3,identity,0,1);
            for(String name:new String[]{"baseColorMap","metallicRoughnessMap","normalMap","occlusionMap","clearCoatMap","clearCoatRoughnessMap"})
                mi.setParameter(name,dummy,sampler);
            mi.setParameter("reflectance",.5f);mi.setParameter("normalScale",1f);
            mi.setParameter("aoStrength",1f);mi.setParameter("emissiveStrength",1f);
            mi.setParameter("clearCoatNormalScale",1f);
            mi.setParameter("vfxSurfaceWeight",0f); // inactive = unchanged PBR
            bindings.initialize(mi);
            modified.add(mi);return mi;
        } catch(RuntimeException error) {engine.destroyMaterialInstance(mi);throw error;}
    }
    @Override public Material getMaterial(MaterialKey key,int[] uvmap,String label) {
        Material result=select(key,label,uvmap);
        return result==null?source.getMaterial(key,uvmap,label):result;
    }
    /** Same caller/scene clock used by runtime and animation; no second timer.
     * No allocation, source sampling, shader compilation or geometry copies. */
    public void publishCurrent(SolumVfxFrameContext frame,float weight,float r,float g,float b,float a) {
        if(frame==null || frame.worldValues==null)
            throw new IllegalArgumentException("surface_current_scene_clock_missing");
        float game=frame.worldValues.resolve(SolumVfxFrameContext.SOURCE_GAME_TIME,Float.NaN);
        float real=frame.worldValues.resolve(SolumVfxFrameContext.SOURCE_REAL_TIME,Float.NaN);
        if(destroyed || !Float.isFinite(game) || !Float.isFinite(real) || !Float.isFinite(weight) || weight<0
                || !Float.isFinite(r) || !Float.isFinite(g) || !Float.isFinite(b) || !Float.isFinite(a))
            throw new IllegalArgumentException("surface_current_inputs_invalid");
        for(int i=0;i<modified.size();i++) {
            MaterialInstance mi=modified.get(i);Material m=mi.getMaterial();
            mi.setParameter("vfxSurfaceWeight",weight);
            if(m.hasParameter("vfxSurface_gameTime"))mi.setParameter("vfxSurface_gameTime",game);
            if(m.hasParameter("vfxSurface_realTime"))mi.setParameter("vfxSurface_realTime",real);
            if(m.hasParameter("vfxSurfaceColor"))mi.setParameter("vfxSurfaceColor",r,g,b,a);
        }
    }
    public int modifiedMaterialCount() {return modified.size();}
    public String lastSelectionReason() {return lastReason;}
    @Override public Material[] getMaterials() {
        Material[] fallback=source.getMaterials();Material[] result=new Material[fallback.length+variants.size()];
        System.arraycopy(fallback,0,result,0,fallback.length);int i=fallback.length;
        for(Material m:variants.values())result[i++]=m;return result;
    }
    @Override public boolean needsDummyData(int attribute) {return source.needsDummyData(attribute);}
    @Override public void destroyMaterials() {
        source.destroyMaterials();for(Material m:variants.values())engine.destroyMaterial(m);
        modified.clear();variants.clear();
    }
    @Override public void destroy() {
        if(destroyed)return;destroyed=true;source.destroy();engine.destroyTexture(dummy);
    }
}
