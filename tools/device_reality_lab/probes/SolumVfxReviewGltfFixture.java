package com.solum.engine.vfx;

import com.google.android.filament.*;
import com.google.android.filament.gltfio.*;
import java.io.File;
import java.nio.ByteBuffer;
import org.json.*;

/** Cold, bounded source scene fixture in the caller's existing Scene. */
final class SolumVfxReviewGltfFixture implements AutoCloseable {
    final Engine engine;final Scene scene;final UbershaderProvider provider;
    final AssetLoader loader;final ResourceLoader resources;final FilamentAsset asset;
    final boolean ownsProvider;
    final boolean retireColdSource;
    final SolumVfxReviewGltfFixture child;
    final boolean animated;
    final float visibleStart,visibleEnd;
    boolean shown=true;
    final float[] visibilityTimes;
    final boolean[] visibilityValues;
    SolumVfxReviewGltfFixture(Engine engine,Scene scene,File manifest) throws Exception {
        this(engine,scene,manifest,null,false);
    }
    private SolumVfxReviewGltfFixture(Engine engine,Scene scene,File manifest,
            UbershaderProvider sharedProvider,boolean parentRetiresSource) throws Exception {
        this.engine=engine;this.scene=scene;Gltfio.init();
        JSONObject d=new JSONObject(new String(SolumVfxSurfaceFunctionProof.verified(manifest,null),"UTF-8"));
        retireColdSource=parentRetiresSource||d.optBoolean("proof_retire_cold_source_buffers",false);
        if(!"solum.source-static-review-fixture/v1".equals(d.getString("schema")))
            throw new IllegalArgumentException("review_fixture_schema");
        for(String key:new String[]{"map","material"}) {
            if(!d.has(key))continue;
            JSONObject source=d.getJSONObject(key);
            SolumVfxSurfaceFunctionProof.verified(new File(source.getString("path")),source.getString("sha256"));
        }
        byte[] bytes=SolumVfxSurfaceFunctionProof.verified(new File(d.getString("glb")),d.getString("glb_sha256"));
        animated=d.optBoolean("animation",false);
        visibleStart=(float)d.optDouble("visible_start",0);visibleEnd=(float)d.optDouble("visible_end",60);
        if(!Float.isFinite(visibleStart)||!Float.isFinite(visibleEnd)||visibleStart<0||visibleEnd<visibleStart||visibleEnd>60)throw new IllegalArgumentException("review_fixture_visibility_interval");
        JSONArray visibility=d.optJSONArray("visibility_keys");
        visibilityTimes=visibility==null?null:new float[visibility.length()];
        visibilityValues=visibility==null?null:new boolean[visibility.length()];
        if(visibility!=null) {
            if(visibility.length()<1||visibility.length()>128)throw new IllegalArgumentException("review_fixture_visibility_keys_bound");
            for(int i=0;i<visibility.length();i++){JSONArray row=visibility.getJSONArray(i);visibilityTimes[i]=(float)row.getDouble(0);visibilityValues[i]=row.getBoolean(1);if(!Float.isFinite(visibilityTimes[i])||visibilityTimes[i]<0||(i>0&&visibilityTimes[i]<=visibilityTimes[i-1]))throw new IllegalArgumentException("review_fixture_visibility_key_order");}
        }
        // Cold movie-set admission may explicitly budget a verified source
        // car/facade. Default static limit stays8MiB; animated stays48MiB.
        int staticBudget=d.optInt("proof_glb_budget_mib",8);
        if(staticBudget<1||staticBudget>32)throw new IllegalArgumentException("review_fixture_static_budget_bound");
        int budget=animated?48:staticBudget;
        if(bytes.length>budget*1024*1024)throw new IllegalArgumentException("review_fixture_glb_budget");
        System.out.println("REVIEW_FIXTURE_COLD_BYTES="+bytes.length+" BUDGET_MIB="+budget);
        // Each asset still owns its loader/resources, but the whole cold set
        // uses one material TEMPLATE library. Instances remain asset-owned.
        ownsProvider=sharedProvider==null;
        provider=ownsProvider?new UbershaderProvider(engine):sharedProvider;
        loader=new AssetLoader(engine,provider,EntityManager.get());
        System.out.println("REVIEW_FIXTURE_MATERIAL_LIBRARY="+System.identityHashCode(provider)
            +" OWNS="+ownsProvider);
        resources=new ResourceLoader(engine,true);
        ByteBuffer data=ByteBuffer.allocateDirect(bytes.length);data.put(bytes).flip();
        asset=loader.createAsset(data);if(asset==null)throw new IllegalStateException("review_fixture_asset_create");
        resources.loadResources(asset);asset.releaseSourceData();
        if(retireColdSource) {
            // Cold film preparation only. A recursive fixture constructor kept
            // every verified byte[] and direct GLB buffer live on parent stacks
            // while descendants loaded. Neither is needed after synchronous
            // loadResources + releaseSourceData. Never run this in sample().
            int retiredBytes=bytes.length;
            engine.flushAndWait();bytes=null;data=null;
            Runtime runtime=Runtime.getRuntime();
            long before=runtime.totalMemory()-runtime.freeMemory();
            System.gc();System.runFinalization();
            long after=runtime.totalMemory()-runtime.freeMemory();
            System.out.println("REVIEW_COLD_SOURCE_RETIRED_BYTES="+retiredBytes
                +" JAVA_USED_BEFORE="+before+" JAVA_USED_AFTER="+after);
        }
        JSONArray transform=d.getJSONArray("transform");if(transform.length()!=16)throw new IllegalArgumentException("review_fixture_transform_layout");
        float[] matrix=new float[16];for(int i=0;i<16;i++) {
            matrix[i]=(float)transform.getDouble(i);if(!Float.isFinite(matrix[i]))throw new IllegalArgumentException("review_fixture_transform_nonfinite");
        }
        TransformManager tm=engine.getTransformManager();tm.setTransform(tm.getInstance(asset.getRoot()),matrix);
        // A skin needs its bind palette even when its asset has NO animation.
        // Previously only animated sample() initialized it, leaving static
        // skinned street props (e.g. the verified ULS car) uninitialized.
        // Cold preparation only; no extra per-frame work for static props.
        asset.getInstance().getAnimator().updateBoneMatrices();
        if(d.has("base_color_linear")) {
        JSONArray color=d.getJSONArray("base_color_linear");float roughness=(float)d.getDouble("roughness");
        for(MaterialInstance mi:asset.getInstance().getMaterialInstances()) {
            mi.setParameter("baseColorFactor",(float)color.getDouble(0),(float)color.getDouble(1),(float)color.getDouble(2),1f);
            mi.setParameter("metallicFactor",0f);mi.setParameter("roughnessFactor",roughness);
        }
        }
        if(animated && asset.getInstance().getAnimator().getAnimationCount()!=1)
            throw new IllegalArgumentException("review_fixture_single_animation_required");
        if(animated) {
            RenderableManager rm=engine.getRenderableManager();
            for(int entity:asset.getEntities()) {
                int instance=rm.getInstance(entity);
                // Conservative proof-only admission: root-motion skin can leave
                // the original bind-pose AABB. Production needs animated bounds.
                if(instance!=0)rm.setCulling(instance,false);
            }
            System.out.println("REVIEW_ANIMATED_BOUNDS=CONSERVATIVE_NO_CULL_PROOF_ONLY");
        }
        scene.addEntities(asset.getEntities());
        child=d.has("child_fixture")?new SolumVfxReviewGltfFixture(engine,scene,new File(d.getString("child_fixture")),provider,retireColdSource):null;
        System.out.println("SOURCE_REVIEW_GLTF_FIXTURE="+manifest+" GEOMETRY=SOURCE_MODELS_NOT_BUILT PBR=SOURCE_MAP_OVERRIDE_CONSTANTS");
    }
    void sample(float time) {
        boolean wanted=time>=visibleStart&&time<visibleEnd;
        if(visibilityTimes!=null){int i=0;while(i+1<visibilityTimes.length&&visibilityTimes[i+1]<=time)i++;wanted&=visibilityValues[i];}
        if(wanted!=shown){if(wanted)scene.addEntities(asset.getEntities());else scene.removeEntities(asset.getEntities());shown=wanted;}
        if(animated) {
            Animator a=asset.getInstance().getAnimator();a.applyAnimation(0,time);a.updateBoneMatrices();
        }
        if(child!=null)child.sample(time);
    }
    @Override public void close() {
        if(child!=null)child.close();
        scene.removeEntities(asset.getEntities());loader.destroyAsset(asset);
        loader.destroy();resources.destroy();
        if(ownsProvider){provider.destroyMaterials();provider.destroy();}
    }
}
