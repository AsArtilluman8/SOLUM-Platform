package com.solum.engine.vfx;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.Base64;
import java.util.HashSet;
import com.solum.engine.vfx.SolumVfxDocumentCodec.Transfer;
import static com.solum.engine.vfx.SolumVfxResourceCatalog.*;

/** Cold immutable author-material binding, independent of Filament/Android.
 * Source functions are compiled offline by the existing material kernel.
 * This is not a shader interpreter and admits no external file path. */
public final class SolumVfxMaterialProgram {
    static final String SCHEMA="solum.vfx.authored-material-binding/v1";
    static final String PARTICLE_SCHEMA="solum.vfx.authored-material-binding/v2";
    static final String ATLAS_SCHEMA="solum.vfx.authored-material-binding/v3";
    static final String DYNAMIC_SCHEMA="solum.vfx.authored-material-binding/v4";
    static final String SURFACE_SCHEMA="solum.vfx.authored-material-binding/v5";
    static final String SAMPLER_SCHEMA="solum.vfx.authored-material-binding/v6";
    static final String ID_PREFIX="authored_fn.";
    final byte[] binary;
    final String programSha, sourceSha, blend;
    final boolean uv, time, particleClock, atlas, dynamic0, lit;
    final int atlasColumns,atlasRows;
    final String[] textureUniforms, textureIds, scalarUniforms;
    final ColorSpace[] textureColors;
    final boolean[] textureAtlas;
    final boolean[] textureNearest;
    final boolean[] textureMipmapped;
    final Wrap[] textureWraps; // null: legacy resource-owned wrap, not an override
    final float[] scalarValues;

    private SolumVfxMaterialProgram(String document) {
        boolean samplerVersion=document.startsWith(SAMPLER_SCHEMA+"\n");
        boolean surfaceVersion=document.startsWith(SURFACE_SCHEMA+"\n");
        boolean dynamicVersion=document.startsWith(DYNAMIC_SCHEMA+"\n");
        boolean atlasVersion=document.startsWith(ATLAS_SCHEMA+"\n");
        boolean clockVersion=document.startsWith(PARTICLE_SCHEMA+"\n");
        Transfer t=new Transfer(samplerVersion?SAMPLER_SCHEMA:surfaceVersion?SURFACE_SCHEMA:dynamicVersion?DYNAMIC_SCHEMA:atlasVersion?ATLAS_SCHEMA:clockVersion?PARTICLE_SCHEMA:SCHEMA,document);
        if(!"SOLUM_AUTHORED".equals(t.s("origin",null)))throw invalid("ORIGIN");
        sourceSha=hash(t.s("source.sha256",null));
        String colorContract=t.s("color.contract",null);
        boolean litContract="solum.lit-linear-emission-relative/v1".equals(colorContract)
            || "solum.lit-linear-emission-independent/v1".equals(colorContract);
        lit=surfaceVersion || samplerVersion&&litContract;
        if(lit?!litContract:!"solum.unlit-exposure-relative/v1".equals(colorContract))throw invalid("COLOR_CONTRACT");
        blend=t.s("blend",null);
        if(!"transparent".equals(blend) && !(lit?"opaque":"add").equals(blend))throw invalid("BLEND");
        if(!"SOLUM_PRESENTATION_SECONDS".equals(t.s("clock",null)))throw invalid("CLOCK");
        programSha=hash(t.s("program.sha256",null));
        String encoded=t.s("program.base64",null);
        if(encoded.length()>1400000)throw invalid("BINARY_BUDGET");
        try {binary=Base64.getDecoder().decode(encoded);}
        catch(IllegalArgumentException error) {throw invalid("BINARY_ENCODING");}
        if(binary.length<1 || binary.length>1024*1024
                || !SolumVfxProjectResources.sha256(binary).equals(programSha))throw invalid("BINARY_HASH");
        uv=t.b("uv",false);time=t.b("time",false);
        if((surfaceVersion||samplerVersion)&&!(lit?"lit":"unlit").equals(t.s("shading",null)))throw invalid("SHADING");
        dynamic0=lit||samplerVersion?t.b("dynamic0",false):dynamicVersion;
        atlas=lit || dynamic0 || samplerVersion?t.b("atlas",false):atlasVersion;
        int count=t.count("textures",0,8);
        textureUniforms=new String[count];textureIds=new String[count];textureColors=new ColorSpace[count];
        textureAtlas=new boolean[count];textureNearest=new boolean[count];textureMipmapped=new boolean[count];textureWraps=new Wrap[count];
        boolean hasAtlasTexture=false;
        HashSet<String> uniforms=new HashSet<>();
        for(int i=0;i<count;i++) {
            textureUniforms[i]=t.s("texture."+i+".uniform",null);
            if(!textureUniforms[i].equals("tex"+i) || !uniforms.add(textureUniforms[i]))throw invalid("TEXTURE_UNIFORM");
            textureIds[i]=t.s("texture."+i+".resource",null);
            if(!textureIds[i].matches("[A-Za-z0-9_.-]{1,256}"))throw invalid("TEXTURE_ID");
            textureColors[i]=t.e("texture."+i+".color",ColorSpace.class,null);
            if(samplerVersion) {
                String filter=t.s("texture."+i+".filter",null),wrap=t.s("texture."+i+".wrap",null);
                if(!"LINEAR".equals(filter)&&!"NEAREST".equals(filter)&&!"TRILINEAR".equals(filter))throw invalid("SAMPLER_FILTER");
                textureNearest[i]="NEAREST".equals(filter);
                textureMipmapped[i]="TRILINEAR".equals(filter);
                if(wrap==null)throw invalid("SAMPLER_WRAP");
                if(!"RESOURCE".equals(wrap)) {
                    try{textureWraps[i]=Wrap.valueOf(wrap);}catch(IllegalArgumentException error){throw invalid("SAMPLER_WRAP");}
                }
            }
            textureAtlas[i]=atlas && t.b("texture."+i+".atlas",false);
            if(textureAtlas[i]&&textureMipmapped[i])throw invalid("ATLAS_MIP_LAYOUT_UNSUPPORTED");
            hasAtlasTexture|=textureAtlas[i];
        }
        if(atlas && !hasAtlasTexture)throw invalid("ATLAS_TEXTURE_MISSING");
        count=t.count("parameters",0,16);
        scalarUniforms=new String[count];scalarValues=new float[count];
        for(int i=0;i<count;i++) {
            scalarUniforms[i]=t.s("parameter."+i+".uniform",null);
            if(!scalarUniforms[i].matches("ueScalar_[0-9a-f]{16}") || !uniforms.add(scalarUniforms[i]))
                throw invalid("SCALAR_UNIFORM");
            scalarValues[i]=t.f("parameter."+i+".value",0);
            if(Math.abs(scalarValues[i])>1e6f)throw invalid("SCALAR_RANGE");
        }
        String clock=lit || dynamic0 || atlasVersion || clockVersion || samplerVersion?t.s("particle.clock",null):"NONE";
        particleClock=!"NONE".equals(clock);
        if((atlasVersion || clockVersion || atlas) && !particleClock)throw invalid("PARTICLE_CLOCK_CONTRACT");
        if((lit || dynamic0 || samplerVersion) && !(dynamic0?"INDEXED_DYNAMIC0_CUSTOM2_V1":"NONE")
                .equals(t.s("particle.dynamic",null)))throw invalid("PARTICLE_DYNAMIC_CONTRACT");
        if(particleClock && !"NORMALIZED_AGE_SECONDS_CUSTOM0_ZW".equals(clock))
            throw invalid("PARTICLE_CLOCK_CONTRACT");
        atlasColumns=atlas?t.i("atlas.columns",0):1;
        atlasRows=atlas?t.i("atlas.rows",0):1;
        if(atlas && (atlasColumns<1 || atlasColumns>16 || atlasRows<1 || atlasRows>16
                || !"SOLUM_PARTICLE_SUBUV_CLAMP_LAST_PNG_ROWS_V1".equals(t.s("atlas.contract",null))))
            throw invalid("PARTICLE_ATLAS_CONTRACT");
        t.finish();
    }

    static SolumVfxMaterialProgram decode(byte[] bytes) {
        if(bytes.length>2*1024*1024)throw invalid("BINDING_BUDGET");
        String document=new String(bytes,StandardCharsets.UTF_8);
        if(!java.util.Arrays.equals(document.getBytes(StandardCharsets.UTF_8),bytes))throw invalid("UTF8");
        return new SolumVfxMaterialProgram(document);
    }

    boolean matchesMaterial(SolumVfxSystem.MaterialDefinition material) {
        return material.lightingMode==(lit?SolumVfxSystem.LightingMode.SCENE_LIT:SolumVfxSystem.LightingMode.UNLIT)
            && material.depthBehavior==("opaque".equals(blend)?SolumVfxSystem.DepthBehavior.TEST_AND_WRITE:SolumVfxSystem.DepthBehavior.TEST_NO_WRITE)
            && material.flipbookColumns==atlasColumns && material.flipbookRows==atlasRows
            && material.atlasPlayback==(atlas?SolumVfxSystem.AtlasPlayback.ANIMATED:SolumVfxSystem.AtlasPlayback.STATIC)
            && material.uvScroll.kind==SolumVfxParameterSource.Kind.CONSTANT && material.uvScroll.a==0f
            && material.blendMode==("opaque".equals(blend)?SolumVfxSystem.BlendMode.OPAQUE:
                "add".equals(blend)?SolumVfxSystem.BlendMode.ADDITIVE:SolumVfxSystem.BlendMode.ALPHA);
    }

    boolean supportsRenderer(SolumVfxSystem.RendererType renderer) {
        return (!(particleClock || dynamic0) || renderer==SolumVfxSystem.RendererType.SPRITE
                || renderer==SolumVfxSystem.RendererType.FLIPBOOK || renderer==SolumVfxSystem.RendererType.MESH)
            && (!atlas || renderer==SolumVfxSystem.RendererType.SPRITE || renderer==SolumVfxSystem.RendererType.FLIPBOOK);
    }

    /** Exact immutable layout; only declared scalar instance values may differ. */
    boolean sameInstanceLayout(SolumVfxMaterialProgram next) {
        return next!=null && programSha.equals(next.programSha) && sourceSha.equals(next.sourceSha)
            && blend.equals(next.blend) && uv==next.uv && time==next.time && particleClock==next.particleClock
            && atlas==next.atlas && dynamic0==next.dynamic0 && lit==next.lit
            && atlasColumns==next.atlasColumns && atlasRows==next.atlasRows
            && java.util.Arrays.equals(textureUniforms,next.textureUniforms)
            && java.util.Arrays.equals(textureIds,next.textureIds)
            && java.util.Arrays.equals(textureColors,next.textureColors)
            && java.util.Arrays.equals(textureAtlas,next.textureAtlas)
            && java.util.Arrays.equals(textureNearest,next.textureNearest)
            && java.util.Arrays.equals(textureMipmapped,next.textureMipmapped)
            && java.util.Arrays.equals(textureWraps,next.textureWraps)
            && java.util.Arrays.equals(scalarUniforms,next.scalarUniforms);
    }

    void requireNativeMeshProfile() {
        requireNativeMeshProfile(0);
    }

    /** Cold admission for the existing typed GPU mesh consumer. Lit requires
     * its actual quaternion tangent port; scene light alone cannot provide it.
     * Particle-clock/atlas/dynamic streams keep their separate admission. */
    void requireNativeMeshProfile(int attributeMask) {
        if(particleClock || atlas || dynamic0)
            throw invalid("NATIVE_MESH_PROFILE_UNSUPPORTED");
        if(lit && (attributeMask & (1<<4))==0)
            throw invalid("NATIVE_MESH_LIT_TANGENTS_REQUIRED");
    }

    /** Same first-enabled module for shader default validity and actual producer. Cold only. */
    static SolumVfxSystem.Module dynamicModule(SolumVfxSystem.Layer layer) {
        for(SolumVfxSystem.Module module:layer.modules)
            if(module.enabled && module.type==SolumVfxSystem.ModuleType.DYNAMIC_MATERIAL_0)return module;
        return null;
    }

    static boolean needsIndexedQuad(SolumVfxSystem.Layer layer) {
        if(layer.renderer!=SolumVfxSystem.RendererType.SPRITE && layer.renderer!=SolumVfxSystem.RendererType.FLIPBOOK)
            return false;
        Resource resource=authoredMaterial(layer.material);
        if(resource==null)return false;
        try {return decode(SolumVfxProjectResources.readVerified(resource)).dynamic0;}
        catch(IOException failure){throw new IllegalArgumentException("vfx_authored_particle_descriptor_unavailable",failure);}
    }

    /** Verify all declared texture interpretations before any GPU construction. */
    void validateTextures(Resource[] resources) {
        for(int i=0;i<textureIds.length;i++) {
            Resource found=null;
            for(Resource r:resources)if(r!=null && textureIds[i].equals(r.id))found=r;
            if(found==null || !found.isTexturePayload() || found.type==Type.MASK || !found.executable
                    || found.colorSpace!=textureColors[i] || found.sampleChannels!=SampleChannels.IDENTITY)
                throw invalid("TEXTURE_MISSING_OR_INTERPRETATION:"+textureIds[i]);
            if(textureAtlas[i] && (found.width<atlasColumns || found.height<atlasRows))
                throw invalid("ATLAS_TEXTURE_TOO_SMALL:"+textureIds[i]);
            if(textureWraps[i]!=null && found.wrap!=textureWraps[i])throw invalid("SAMPLER_WRAP_RESOURCE_MISMATCH:"+textureIds[i]);
            if(textureMipmapped[i]&&found.mipRequest!=MipRequest.AVERAGE)
                throw invalid("SAMPLER_AVERAGE_MIPS_REQUIRED:"+textureIds[i]);
        }
    }

    static Resource prepare(Path root,String relative,String logical) throws IOException {
        Path file=SolumVfxProjectResources.resolve(root,relative);
        byte[] bytes=SolumVfxDocumentFile.read(file).getBytes(StandardCharsets.UTF_8);
        decode(bytes);
        if(logical==null || !logical.matches("[A-Za-z0-9_.-]{1,24}"))throw invalid("LOGICAL_ID");
        String sha=SolumVfxProjectResources.sha256(bytes);
        return new Resource(ID_PREFIX+logical+"."+sha,Type.MATERIAL,"project:"+relative,true,1,
            MaterialPath.AUTHORED_FUNCTION,ColorSpace.LINEAR_DATA,AlphaSemantic.NONE,Wrap.CLAMP,
            0,0,bytes.length,sha,0,0,MeshCoordinateBasis.SOLUM_Y_UP,SampleChannels.IDENTITY,MipRequest.NONE,file);
    }

    private static String hash(String value) {
        if(!value.matches("[0-9a-f]{64}"))throw invalid("HASH");return value;
    }
    private static IllegalArgumentException invalid(String reason) {
        return new IllegalArgumentException("VFX_AUTHORED_MATERIAL_"+reason);
    }
}
