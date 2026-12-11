package com.solum.engine.vfx;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Handler;
import com.google.android.filament.*;
import com.google.android.filament.gltfio.*;
import java.io.File;
import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.*;
import org.json.*;

/** Uses the caller's EXISTING Vulkan Scene/Renderer, not a second render path. */
final class SolumVfxSurfaceFunctionProof {
    private static void step(File output,String action) throws Exception {
        String receipt="{\"OWNER\":\"SurfaceFunctionProof\",\"ACTION\":\""+action+"\",\"BACKEND\":\"Filament/Vulkan\"}";
        Files.write(new File(output,"surface_last_action.json").toPath(),receipt.getBytes("UTF-8"));
        System.out.println("SURFACE_ACTION="+action);
    }
    static byte[] verified(File path,String sha) throws Exception {
        if(path.length()>64*1024*1024)throw new IllegalArgumentException("surface_proof_input_budget");
        byte[] data=Files.readAllBytes(path.toPath());
        if(sha!=null) {
            byte[] digest=MessageDigest.getInstance("SHA-256").digest(data);StringBuilder value=new StringBuilder();
            for(byte b:digest)value.append(String.format(Locale.ROOT,"%02x",b&255));
            if(!sha.equals(value.toString()))throw new IllegalArgumentException("surface_proof_input_hash_mismatch");
        }
        return data;
    }
    static void run(Engine engine,Scene scene,Renderer renderer,View view,SwapChain swap,
            Handler readback,File output,Camera camera) throws Exception {
        step(output,"GLTFIO_INIT");Gltfio.init();
        File root=new File(System.getenv("SOLUM_VFX_SURFACE_PACKAGE"));
        JSONObject pack=new JSONObject(new String(verified(new File(root,"package.json"),null),"UTF-8"));
        JSONObject resources=new JSONObject(new String(verified(new File(System.getenv("SOLUM_VFX_SURFACE_RESOURCES")),null),"UTF-8"));
        Map<String,Material> variants=new LinkedHashMap<>();
        ArrayList<Texture> textures=new ArrayList<>();
        Map<String,Texture> textureByParameter=new LinkedHashMap<>();
        final TextureSampler sampler=new TextureSampler(TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,
            TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.REPEAT);
        JSONObject overlayProgram=pack.getJSONObject("overlay");
        JSONArray descriptors=overlayProgram.getJSONArray("bindings");
        for(int i=0;i<descriptors.length();i++) {
            JSONObject d=descriptors.getJSONObject(i);if(!"sampler2d".equals(d.getString("type")))continue;
            String object=d.getJSONObject("source").getString("object");JSONObject selected=null;
            JSONArray rows=resources.getJSONArray("textures");
            for(int j=0;j<rows.length();j++)if(object.equals(rows.getJSONObject(j).getString("object"))) {
                if(selected!=null)throw new IllegalArgumentException("surface_texture_ambiguous");selected=rows.getJSONObject(j);
            }
            if(selected==null || !"VERIFIED_EXPORTED".equals(selected.getString("state"))
                    || !("TSF_G8".equals(selected.getString("source_format")) || "TSF_BGRA8".equals(selected.getString("source_format"))))
                throw new IllegalArgumentException("surface_raw8_texture_proof_format_not_verified");
            JSONObject sampling=selected.getJSONObject("sampling");
            if(!"REPEAT".equals(sampling.getString("address_u")) || !"REPEAT".equals(sampling.getString("address_v")))
                throw new IllegalArgumentException("surface_texture_wrap_proof_profile_mismatch");
            byte[] png=verified(new File(selected.getString("output_path")),selected.getString("output_sha256"));
            BitmapFactory.Options options=new BitmapFactory.Options();options.inPremultiplied=false;
            Bitmap bitmap=BitmapFactory.decodeByteArray(png,0,png.length,options);
            if(bitmap==null || bitmap.getWidth()!=selected.getInt("width") || bitmap.getHeight()!=selected.getInt("height"))
                throw new IllegalArgumentException("surface_texture_bitmap_layout_mismatch");
            boolean srgb="SRGB_COLOR".equals(sampling.getString("color_space"));
            step(output,"TEXTURE_BUILD_"+d.getString("name"));
            Texture texture=new Texture.Builder().width(bitmap.getWidth()).height(bitmap.getHeight()).levels(0xff)
                .usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE | Texture.Usage.GEN_MIPMAPPABLE)
                .sampler(Texture.Sampler.SAMPLER_2D).format(srgb?Texture.InternalFormat.SRGB8_A8:Texture.InternalFormat.RGBA8).build(engine);
            ByteBuffer rgba=ByteBuffer.allocateDirect(bitmap.getWidth()*bitmap.getHeight()*4);
            for(int y=0;y<bitmap.getHeight();y++)for(int x=0;x<bitmap.getWidth();x++) {
                int c=bitmap.getPixel(x,y);rgba.put((byte)(c>>16)).put((byte)(c>>8)).put((byte)c).put((byte)(c>>24));
            }
            rgba.flip();bitmap.recycle();
            texture.setImage(engine,0,new Texture.PixelBufferDescriptor(rgba,Texture.Format.RGBA,Texture.Type.UBYTE));texture.generateMipmaps(engine);
            textures.add(texture);textureByParameter.put(d.getString("name"),texture);
        }
        byte[] overlayBytes=verified(new File(overlayProgram.getString("material")),overlayProgram.getString("material_sha256"));
        step(output,"OVERLAY_MATERIAL_BUILD");
        Material overlayMaterial=new Material.Builder().payload(ByteBuffer.wrap(overlayBytes),overlayBytes.length).build(engine);
        MaterialInstance overlay=overlayMaterial.createInstance("SurfaceAuraSeparatePass");
        step(output,"PROVIDER_CREATE");
        UbershaderProvider provider=new UbershaderProvider(engine);
        {
                MaterialInstance mi=overlay;
                for(Map.Entry<String,Texture> t:textureByParameter.entrySet())mi.setParameter(t.getKey(),t.getValue(),sampler);
                Material m=mi.getMaterial();
                if(m.hasParameter("vfxSurfaceColor"))mi.setParameter("vfxSurfaceColor",1f,1f,1f,1f);
                for(int bank=0;bank<4;bank++)if(m.hasParameter("vfxSurface_dynamic"+bank)) {
                    mi.setParameter("vfxSurface_dynamic"+bank,0f,0f,0f,0f);
                    mi.setParameter("vfxSurface_dynamic"+bank+"Bound",false); // source authored defaults
                }
                if(m.hasParameter("vfxSurface_gameTime"))mi.setParameter("vfxSurface_gameTime",0f);
                if(m.hasParameter("vfxSurface_realTime"))mi.setParameter("vfxSurface_realTime",0f);
                mi.setParameter("vfxSurfaceWeight",0f);
                mi.setPolygonOffset(-1f,-1f); // coplanar cover; no displaced source geometry
        }
        step(output,"ASSET_LOADER_CREATE");AssetLoader loader=new AssetLoader(engine,provider,EntityManager.get());
        ResourceLoader resourcesLoader=new ResourceLoader(engine,true);
        FilamentAsset asset=null;
        try {
            byte[] data=verified(new File(System.getenv("SOLUM_VFX_SURFACE_GLB")),null);
            ByteBuffer buffer=ByteBuffer.allocateDirect(data.length);buffer.put(data).flip();
            FilamentInstance[] instances=new FilamentInstance[2];
            step(output,"ASSET_CREATE");asset=loader.createInstancedAsset(buffer,instances);if(asset==null)throw new IllegalStateException("surface_source_asset_create_failed");
            step(output,"RESOURCE_LOAD");
            resourcesLoader.loadResources(asset);asset.releaseSourceData();
            if(instances[0].getSkinCount()!=1 || instances[1].getSkinCount()!=1)
                throw new IllegalStateException("surface_fixture_single_skin_required");
            RenderableManager rm=engine.getRenderableManager();TransformManager tm=engine.getTransformManager();
            int[] originals=instances[0].getEntities(),covers=instances[1].getEntities();
            if(originals.length!=covers.length)throw new IllegalStateException("surface_instance_node_mapping_mismatch");
            int coverCount=0;ArrayList<int[]> pairs=new ArrayList<>();
            for(int i=0;i<covers.length;i++) {
                int ri=rm.getInstance(covers[i]);if(ri==0)continue;
                if(rm.getInstance(originals[i])==0)throw new IllegalStateException("surface_instance_renderable_mapping_mismatch");
                instances[1].detachSkin(0,covers[i]);instances[0].attachSkin(0,covers[i]);
                for(int primitive=0;primitive<rm.getPrimitiveCount(ri);primitive++)rm.setMaterialInstanceAt(ri,primitive,overlay);
                int target=tm.getInstance(covers[i]),source=tm.getInstance(originals[i]);
                tm.setParent(target,source);tm.setTransform(target,new float[]{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1});
                pairs.add(new int[]{originals[i],covers[i]});coverCount++;
            }
            if(coverCount!=1)throw new IllegalStateException("surface_fixture_renderable_count_mismatch");
            scene.addEntities(originals);scene.addEntities(covers);
            float[] center=asset.getBoundingBox().getCenter(),half=asset.getBoundingBox().getHalfExtent();
            double distance=Math.max(2.5,Math.max(half[0],Math.max(half[1],half[2]))*3.8);
            camera.lookAt(center[0]+distance*.18,center[1]+distance*.12,center[2]-distance,
                          center[0],center[1],center[2],0,1,0);
            camera.setExposure(1f); // shared diagnostic visibility, not source view parity
            view.setDithering(View.Dithering.NONE);
            JSONObject receipt=new JSONObject();receipt.put("geometry","SOURCE_NATIVE_INSTANCED_SHARED_BUFFERS");
            receipt.put("source_materials_modified",0);receipt.put("overlay_renderables",coverCount);
            receipt.put("skin_owner","SOURCE_INSTANCE_ATTACH_SKIN");receipt.put("second_animation_clock",false);
            JSONArray samples=new JSONArray();
            for(int f=0;f<4;f++) {
                final float time=f==2?.8000000417232513f:.01666666753590107f;float weight=f==0 || f==3?0f:1f;
                SolumVfxFrameContext context=new SolumVfxFrameContext(f+1,0f,true,null,
                    0,0,0,0,0,-1,0,0,0,(key,fallback)->
                        SolumVfxFrameContext.SOURCE_GAME_TIME.equals(key) || SolumVfxFrameContext.SOURCE_REAL_TIME.equals(key)?time:fallback);
                instances[0].getAnimator().applyAnimation(0,time);instances[0].getAnimator().updateBoneMatrices();
                // Actual Aura Color samples at source steps0/47 in the saved
                // hash-verified capture. These are fixture inputs, not tuning.
                overlay.setParameter("vfxSurfaceWeight",weight);
                overlay.setParameter("vfxSurfaceColor",100f,3.9999899864196777f,0f,1f);
                overlay.setParameter("vfxSurface_gameTime",time);
                SolumVfxCoreV3VisualProof.renderAndCapture(engine,renderer,view,swap,readback,new File(output,"surface_function"),f);
                samples.put(new JSONObject().put("frame",f).put("time",time).put("weight",weight));
                Thread.sleep(150); // only4readbacks, no full sequence/browser/encoder
            }
            receipt.put("samples",samples);receipt.put("visual_verdict","USER_GATE_PENDING");
            Files.write(new File(output,"surface_function_receipt.json").toPath(),receipt.toString(2).getBytes("UTF-8"));
        } finally {
            if(asset!=null){scene.removeEntities(asset.getEntities());loader.destroyAsset(asset);}
            loader.destroy();resourcesLoader.destroy();provider.destroyMaterials();provider.destroy();
            engine.destroyMaterialInstance(overlay);engine.destroyMaterial(overlayMaterial);
            for(Texture texture:textures)engine.destroyTexture(texture);
        }
    }
}
