package com.solum.engine.vfx;

import android.content.res.AssetManager;
import com.google.android.filament.Engine;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.Texture;
import com.google.android.filament.TextureSampler;
import com.google.android.filament.View;
import com.google.android.filament.Camera;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.security.MessageDigest;

/** Imported renderer bundle's mechanical gate through the existing presenter, not a VFX video. */
final class SolumVfxImportedLayerProof
        implements SolumFilamentHeroVfxPresenter.PreparedMaterialProvider {
    // Diagnostic-only physical isolation. The existing presenter still owns
    // each instance; these borrowed references are used before its teardown.
    // No shader/resource/particle data or production default is changed.
    private static final class DiagnosticWriteState {
        final String layer;
        final MaterialInstance instance;
        final boolean color, depth;
        DiagnosticWriteState(String layer, MaterialInstance instance) {
            this.layer=layer; this.instance=instance;
            color=instance.isColorWriteEnabled(); depth=instance.isDepthWriteEnabled();
        }
    }
    private final java.util.ArrayList<DiagnosticWriteState> diagnosticWrites =
        new java.util.ArrayList<>();

    int diagnosticLayerWrites(java.util.regex.Pattern selected) {
        if (!"1".equals(System.getenv("SOLUM_VFX_RECORDED_LAYER_AUDIT")))
            throw new IllegalStateException("layer_write_audit_not_authorized");
        int matches=0;
        for (DiagnosticWriteState write:diagnosticWrites) {
            boolean keep=selected==null || selected.matcher(write.layer).find();
            write.instance.setColorWrite(keep && write.color);
            write.instance.setDepthWrite(keep && write.depth);
            if(keep)matches++;
        }
        return matches; // Material writes, NOT executed draw/particle counts.
    }
    /** Bounded Android JSON/typed decoder check; no renderer, Engine or GPU.
     * Uses retained source packets, not a diagnostic effect recipe. */
    public static void main(String[] args) throws Exception {
        if(args.length!=2 || !"--source-material-contract".equals(args[0]))
            throw new IllegalArgumentException("source_material_contract_arguments_required");
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        try(InputStream input=new java.io.FileInputStream(args[1])) {
            byte[] chunk=new byte[8192];int size;
            while((size=input.read(chunk))!=-1) {
                if(bytes.size()+size>8*1024*1024)
                    throw new IllegalArgumentException("source_material_contract_input_budget_exceeded");
                bytes.write(chunk,0,size);
            }
        }
        JSONArray rows=new JSONObject(bytes.toString("UTF-8"))
            .getJSONObject("current_material_dataset_bundle").getJSONArray("rows");
        int decoded=0,negative=0;
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.getJSONObject(i);
            JSONObject source=row.optJSONObject("source_renderer_material");
            if(source==null)throw new IllegalArgumentException("source_material_contract_record_missing:"+i);
            String owner=source.getString("source_renderer");
            SolumVfxImportedSemanticAdapter.sourceRendererMaterialBindings(source,owner);
            decoded++;
            JSONObject wrong=new JSONObject(source.toString()).put("compiled_mask",16);
            try {SolumVfxImportedSemanticAdapter.sourceRendererMaterialBindings(wrong,owner);
                throw new AssertionError("invalid_mask_admitted");}
            catch(IllegalArgumentException expected){negative++;}
            try {SolumVfxImportedSemanticAdapter.sourceRendererMaterialBindings(source,owner+".wrong");
                throw new AssertionError("wrong_owner_admitted");}
            catch(IllegalArgumentException expected){negative++;}
        }
        if(decoded==0)throw new IllegalArgumentException("source_material_contract_no_records");
        System.out.println("SOURCE_MATERIAL_ANDROID_DECODE=PASS RECORDS="+decoded
            +" NEGATIVE_REJECTIONS="+negative+" GPU_EXECUTED=0 UE_PARITY=UNVERIFIED");
    }
    private final Engine engine;
    private final JSONObject[] manifests;
    private final JSONObject actorMotion;
    private final JSONObject recordedConfig;
    final SolumVfxRecordedSource recordedSource;
    private final Material[] programs;
    private final Material[] distortionPrograms;
    private final MaterialInstance[] distortionInstances;
    private Material resolveProgram;
    private MaterialInstance resolveInstance;
    private View currentView;
    private Camera currentCamera;
    private int currentWidth,currentHeight;
    private final double[] projectionScratch=new double[16];
    private final float[] viewScratch=new float[16],viewRotationScratch=new float[9];
    private final float[] sourceCameraPositionScratch=new float[3],sourceInstanceInverseScratch=new float[9];
    private final SolumVfxBirthProgram.RendererMaterialBindings[] sourceMaterialBindings;
    private final boolean sourceMaterialTransport;
    private final SolumVfxSpriteFacing.Profile[] sourceSpriteProfiles;
    private final SolumVfxSourceRibbonProfile[] sourceRibbonProfiles;
    private final SolumVfxSourceRendererOrder.Profile[] sourceRendererOrders;
    private final boolean[] sourceSubImagePresent,sourceSubImageBound,sourceSubImageBlend;
    private Material visibilityProbe;
    private SolumVfxResourceCatalog.ImportedScope resources;
    private final SolumVfxResourceCatalog.Resource[][] textures;
    // Borrowed only while the existing presenter/backend owns its resources.
    private SolumFilamentHeroVfxPresenter preparedResourceOwner;

    static SolumVfxResourceCatalog.Resource componentTexture(JSONObject entry) throws Exception {
        return new SolumVfxResourceCatalog.Resource(entry.getString("id"),
            SolumVfxResourceCatalog.Type.TEXTURE,entry.getString("asset_path"),true,1L,
            SolumVfxResourceCatalog.MaterialPath.NONE,
            SolumVfxResourceCatalog.ColorSpace.valueOf(entry.getString("color_space")),
            SolumVfxResourceCatalog.AlphaSemantic.DATA_MASK,
            SolumVfxResourceCatalog.Wrap.valueOf(entry.getString("wrap")),entry.getInt("width"),entry.getInt("height"),
            entry.getInt("byte_length"),entry.getString("sha256"),0,0,
            SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP,
            SolumVfxResourceCatalog.SampleChannels.IDENTITY,SolumVfxResourceCatalog.MipRequest.UNKNOWN);
    }
    Texture ensureComponentTexture(JSONObject entry) throws Exception {
        if(preparedResourceOwner==null)throw new IllegalStateException("recorded_component_resource_owner_not_prepared");
        return preparedResourceOwner.ensureTexture(componentTexture(entry));
    }
    static JSONObject componentManifest(AssetManager assets) throws Exception {
        return new JSONObject(new String(read(assets,selectedBindingPath()),"UTF-8")).optJSONObject("source_components");
    }

    private static String selectedBindingPath() {
        String name=System.getenv("SOLUM_VFX_RECORDED_BINDING");
        if(name==null || name.isEmpty())name="binding.json";
        if(!name.matches("[A-Za-z0-9_.-]+\\.json") || name.contains(".."))
            throw new IllegalArgumentException("recorded_binding_file_name_invalid");
        return "env/p63/vfx/imported_layer/"+name;
    }

    SolumVfxImportedLayerProof(Engine engine, AssetManager assets) throws Exception {
        this(engine,assets,selectedBindingPath(),null);
    }
    /** One catalog scope for an explicitly staged multi-instance owner. Each
     * provider still owns its packet/programs; the backend owns draw resources.
     * No changes to global catalog or normal exclusive-import semantics. */
    static SolumVfxImportedLayerProof[] openOwner(Engine engine,AssetManager assets) throws Exception {
        JSONObject root=new JSONObject(new String(read(assets,selectedBindingPath()),"UTF-8"));
        JSONArray instances=root.optJSONArray("owner_instances");
        boolean presentationSuite="solum.recorded-presentation-suite/v1".equals(root.optString("schema"));
        if(instances==null)return new SolumVfxImportedLayerProof[]{new SolumVfxImportedLayerProof(engine,assets)};
        if(instances.length()<1 || instances.length()>32)
            throw new IllegalArgumentException("recorded_owner_instance_budget_invalid");
        SolumVfxImportedLayerProof[] providers=new SolumVfxImportedLayerProof[instances.length()];
        java.util.ArrayList<SolumVfxResourceCatalog.Resource> collected=new java.util.ArrayList<>();
        try {
            JSONObject componentManifest=root.optJSONObject("source_components");
            if(componentManifest!=null) {
                JSONObject materials=componentManifest.getJSONObject("materials");
                java.util.Iterator<String> names=materials.keys();
                while(names.hasNext()) {
                    JSONArray entries=materials.getJSONObject(names.next()).getJSONArray("textures");
                    for(int k=0;k<entries.length();k++)collected.add(componentTexture(entries.getJSONObject(k)));
                }
            }
            java.util.HashSet<String> identities=new java.util.HashSet<>();
            for(int i=0;i<providers.length;i++) {
                JSONObject row=instances.getJSONObject(i);String identity=row.getString("instance_id");
                if(!identities.add(identity))throw new IllegalArgumentException("recorded_owner_instance_duplicate");
                String path=row.getString("binding_asset");
                if(!path.startsWith("env/p63/vfx/imported_layer/") || path.contains(".."))
                    throw new IllegalArgumentException("recorded_owner_binding_path_invalid");
                providers[i]=new SolumVfxImportedLayerProof(engine,assets,path,collected);
                if(providers[i].recordedSource==null || (!presentationSuite&&!identity.equals(providers[i].recordedSource.componentInstance)))
                    throw new IllegalArgumentException("recorded_owner_packet_instance_mismatch");
            }
            java.util.LinkedHashMap<String,SolumVfxResourceCatalog.Resource> unique=new java.util.LinkedHashMap<>();
            for(SolumVfxResourceCatalog.Resource r:collected) {
                SolumVfxResourceCatalog.Resource old=unique.put(r.id,r);
                if(old!=null && (!old.sha256.equals(r.sha256) || old.type!=r.type || old.byteLength!=r.byteLength
                        || !old.packagedPath.equals(r.packagedPath) || old.vertexCount!=r.vertexCount
                        || old.indexCount!=r.indexCount || old.colorSpace!=r.colorSpace || old.width!=r.width
                        || old.height!=r.height || old.wrap!=r.wrap || old.meshCoordinateBasis!=r.meshCoordinateBasis
                        || old.sampleChannels!=r.sampleChannels || old.mipRequest!=r.mipRequest))
                    throw new IllegalArgumentException("recorded_owner_shared_resource_contract_conflict");
            }
            providers[0].resources=SolumVfxResourceCatalog.installImported(
                unique.values().toArray(new SolumVfxResourceCatalog.Resource[0]));
            return providers;
        } catch(Exception failure) {
            for(int i=providers.length-1;i>=0;i--)if(providers[i]!=null)providers[i].release();
            throw failure;
        }
    }
    private SolumVfxImportedLayerProof(Engine engine,AssetManager assets,String bindingAsset,
            java.util.List<SolumVfxResourceCatalog.Resource> collected) throws Exception {
        this.engine = engine;
        JSONObject root = new JSONObject(new String(read(assets,
            bindingAsset), "UTF-8"));
        recordedConfig=root.optJSONObject("recorded_source");
        if(recordedConfig!=null) {
            JSONObject joins=recordedConfig.getJSONObject("cache_to_source");
            java.util.Map<String,String> map=new java.util.HashMap<>();
            java.util.Iterator<String> names=joins.keys();
            while(names.hasNext()){String name=names.next();map.put(name,joins.getString(name));}
            JSONObject packet=recordedConfig.getJSONObject("packet");
            byte[] data=read(assets,packet.getString("asset_path"));
            if(data.length!=packet.getInt("byte_length") || !hex(MessageDigest.getInstance("SHA-256").digest(data)).equals(packet.getString("sha256")))
                throw new IllegalArgumentException("recorded_packet_resource_hash_mismatch");
            recordedSource=new SolumVfxRecordedSource(new java.io.ByteArrayInputStream(data),map);
        } else recordedSource=null;
        if ("solum.vfx-imported-layer-execution-bundle/v1".equals(root.getString("schema"))) {
            if (!root.getBoolean("diagnostic_only") || root.getBoolean("ready_for_capture"))
                throw new IllegalArgumentException("imported_bundle_not_diagnostic");
            JSONArray layers = root.getJSONArray("layers");
            if (layers.length() < 1 || layers.length() > SolumVfxSystem.MAX_LAYERS)
                throw new IllegalArgumentException("imported_bundle_count_invalid");
            manifests = new JSONObject[layers.length()];
            for (int index = 0; index < layers.length(); index++)
                manifests[index] = layers.getJSONObject(index);
            actorMotion = root.optJSONObject("actor_motion");
        } else {
            manifests = new JSONObject[] {root};
            actorMotion = null;
        }
        // Reject the whole root before material setup, not a misleading
        // mixed-material error or silently replacing source particle lights.
        for(JSONObject manifest:manifests)
            if("LIGHT".equals(manifest.getString("consumer")))
                throw new IllegalArgumentException("source_light_photometric_executor_required:"+manifest.getString("source_owner"));
        if (actorMotion != null) {
            String direction = actorMotion.getString("direction");
            boolean explicitDirection = "EXPLICIT_CURRENT_SPAWN_INPUT_REQUIRED".equals(direction);
            boolean sourceDirection =
                "SOURCE_BLUEPRINT_DEFAULT_UE_POSITIVE_X_TO_SOLUM_NEGATIVE_Z".equals(direction);
            if (!"solum.vfx-imported-actor-motion/v1".equals(actorMotion.getString("schema"))
                    || !"BOUNDED_ADAPTATION".equals(actorMotion.getString("status"))
                    || (!explicitDirection && !sourceDirection)
                    || actorMotion.getDouble("gravity_scale") != 0.0
                    || !actorMotion.getBoolean("rotation_follows_velocity"))
                throw new IllegalArgumentException("imported_actor_motion_contract_invalid");
            if (sourceDirection) {
                JSONObject spawn = actorMotion.getJSONObject("source_spawn");
                if (!"solum.vfx-imported-skill-spawn/v1".equals(spawn.getString("schema"))
                        || !"BOUNDED_SERIALIZED_DEFAULT".equals(spawn.getString("status"))
                        || !"UE_POSITIVE_X_TO_SOLUM_NEGATIVE_Z".equals(
                            spawn.getString("direction"))
                        || !"SKILL_ACTOR_CURRENT_LOCATION".equals(
                            spawn.getString("spawn_location"))
                        || !spawn.getString("source_niagara_asset").equals(
                            actorMotion.getString("source_niagara_asset"))
                        || Math.abs(spawn.getDouble("speed_cm_s") * .01
                            - actorMotion.getDouble("speed_meters_per_second")) > .0001)
                    throw new IllegalArgumentException("imported_skill_spawn_contract_invalid");
            }
            JSONObject lifecycle = actorMotion.optJSONObject("source_lifecycle");
            if (lifecycle != null) {
                if (!sourceDirection
                        || !"solum.vfx-imported-actor-lifecycle/v1".equals(
                            lifecycle.getString("schema"))
                        || !"BOUNDED_SERIALIZED_DEFAULT".equals(
                            lifecycle.getString("status"))
                        || !lifecycle.getString("source_sha256").equals(
                            actorMotion.getString("source_sha256"))
                        || !"DEACTIVATE_NIAGARA_ALLOW_EXISTING_PARTICLES".equals(
                            lifecycle.getString("on_stop"))
                        || !"REMOVE_ACTOR_AND_PARTICLES".equals(
                            lifecycle.getString("on_destroy"))
                        || Math.abs(lifecycle.getDouble("emission_stop_seconds")
                            - actorMotion.getJSONObject("source_spawn")
                                .getDouble("lifetime_seconds")) > .0001)
                    throw new IllegalArgumentException("imported_actor_lifecycle_contract_invalid");
                float stop = (float)lifecycle.getDouble("emission_stop_seconds");
                float destroy = (float)lifecycle.getDouble("actor_destroy_seconds");
                if (!Float.isFinite(stop) || !Float.isFinite(destroy)
                        || stop <= 0.0f || destroy <= stop || destroy > 60.0f)
                    throw new IllegalArgumentException("imported_actor_lifecycle_timing_invalid");
            }
            String sourceAsset = actorMotion.getString("source_niagara_asset") + ".";
            for (JSONObject manifest : manifests)
                if (!manifest.getString("source_owner").startsWith(sourceAsset))
                    throw new IllegalArgumentException("imported_actor_niagara_identity_mismatch");
        }
        programs = new Material[manifests.length];
        distortionPrograms=new Material[manifests.length];
        distortionInstances=new MaterialInstance[manifests.length];
        sourceMaterialBindings=new SolumVfxBirthProgram.RendererMaterialBindings[manifests.length];
        int sourceRecords=0;
        for(int i=0;i<manifests.length;i++) {
            JSONObject record=manifests[i].optJSONObject("source_renderer_material");
            if(record==null)continue;
            if(!"MESH".equals(manifests[i].getString("consumer"))
                    && !"SPRITE".equals(manifests[i].getString("consumer"))
                    && !"RIBBON".equals(manifests[i].getString("consumer")))
                throw new IllegalArgumentException("source_material_ribbon_transport_required");
            sourceMaterialBindings[i]=SolumVfxImportedSemanticAdapter.sourceRendererMaterialBindings(
                record,manifests[i].getString("source_owner"));
            sourceRecords++;
        }
        if(sourceRecords!=0 && sourceRecords!=manifests.length)
            throw new IllegalArgumentException("source_material_mixed_abi_component_not_supported");
        sourceMaterialTransport=sourceRecords!=0;
        sourceSpriteProfiles=new SolumVfxSpriteFacing.Profile[manifests.length];
        sourceRibbonProfiles=new SolumVfxSourceRibbonProfile[manifests.length];
        for(int i=0;i<manifests.length;i++) {
            if(!"RIBBON".equals(manifests[i].getString("consumer")))continue;
            sourceRibbonProfiles[i]=SolumVfxImportedSemanticAdapter.sourceRibbonProfile(
                manifests[i].getJSONObject("source_ribbon_profile"),
                manifests[i].optJSONObject("source_ribbon_runtime_controls"),
                manifests[i].getString("source_owner"));
        }
        sourceRendererOrders=new SolumVfxSourceRendererOrder.Profile[manifests.length];
        for(int i=0;i<manifests.length;i++) {
            JSONObject order=manifests[i].optJSONObject("source_renderer_order");
            if(order==null) {
                if(recordedSource!=null)throw new IllegalArgumentException("source_renderer_order_contract_required");
                continue; // Earlier live paths retain their explicit unverified scope.
            }
            if(!"solum.source-renderer-order/v1".equals(order.getString("schema"))
                    || order.getInt("draw_rank")!=i
                    || (i>0 && manifests[i-1].getJSONObject("source_renderer_order").getInt("sort_order_hint")>order.getInt("sort_order_hint"))
                    || !"Particles.Position".equals(order.getString("position_field"))
                    || !"UNBOUND_NATIVE_TRUE".equals(order.getString("renderer_enable")))
                throw new IllegalArgumentException("source_renderer_order_contract_unlowered");
            sourceRendererOrders[i]=new SolumVfxSourceRendererOrder.Profile(
                SolumVfxSourceRendererOrder.Mode.valueOf(order.getString("mode")),
                order.getBoolean("only_translucent"),
                order.isNull("custom_field")?null:SolumVfxBirthProgram.Field.source(order.getString("custom_field")),
                order.isNull("visibility_field")?null:SolumVfxBirthProgram.Field.source(order.getString("visibility_field")),
                order.getInt("visibility_value"));
        }
        for(int i=0;i<manifests.length;i++) {
            JSONObject profile=manifests[i].optJSONObject("source_sprite_profile");
            if(profile==null)continue;
            if(!"solum.source-sprite-world-quad/v1".equals(profile.getString("schema"))
                    || !"SPRITE".equals(manifests[i].getString("consumer"))
                    || profile.optBoolean("local_space",false)!=manifests[i].getBoolean("source_local_space"))
                throw new IllegalArgumentException("source_sprite_profile_owner_invalid");
            JSONObject b=profile.getJSONObject("bindings");JSONArray grid=profile.getJSONArray("grid");
            JSONArray pivot=profile.optJSONArray("pivot_uv");
            if(pivot!=null && pivot.length()!=2)
                throw new IllegalArgumentException("source_sprite_pivot_dimension_invalid");
            // The stage must publish the independently resolved source setting;
            // 'Automatic' alone is not proof of its runtime global selection.
            boolean pixel=profile.getBoolean("pixel_coverage_enabled");
            sourceSpriteProfiles[i]=new SolumVfxSpriteFacing.Profile(
                SolumVfxSpriteFacing.Alignment.valueOf(profile.getString("alignment")),
                profile.getBoolean("custom_facing"),b.getJSONObject("SpriteFacingBinding").getBoolean("bound"),
                b.getJSONObject("SpriteAlignmentBinding").getBoolean("bound"),b.getJSONObject("VelocityBinding").getBoolean("bound"),
                b.getJSONObject("SpriteRotationBinding").getBoolean("bound"),b.getJSONObject("CameraOffsetBinding").getBoolean("bound"),
                b.getJSONObject("UVScaleBinding").getBoolean("bound"),b.getJSONObject("SubImageIndexBinding").getBoolean("bound"),
                grid.getInt(0),grid.getInt(1),profile.getBoolean("blend"),pixel,
                pivot==null?.5f:(float)pivot.getDouble(0),pivot==null?.5f:(float)pivot.getDouble(1));
        }
        textures = new SolumVfxResourceCatalog.Resource[manifests.length][];
        sourceSubImagePresent=new boolean[manifests.length];sourceSubImageBound=new boolean[manifests.length];
        sourceSubImageBlend=new boolean[manifests.length];
        for(int i=0;i<manifests.length;i++) {
            JSONObject sub=manifests[i].optJSONObject("source_subimage_contract");
            if(sub==null)continue;
            if(recordedSource==null || !"solum.source-renderer-subimage/v1".equals(sub.getString("schema"))
                    || sub.getDouble("default")!=0)
                throw new IllegalArgumentException("source_subimage_contract_invalid");
            sourceSubImagePresent[i]=true;sourceSubImageBound[i]=sub.getBoolean("bound");
            sourceSubImageBlend[i]=sub.getBoolean("blend");
        }
        java.util.ArrayList<SolumVfxResourceCatalog.Resource> all = new java.util.ArrayList<>();
        for (int layerIndex = 0; layerIndex < manifests.length; layerIndex++) {
            JSONObject manifest = manifests[layerIndex];
            if(recordedSource!=null) {
                JSONObject program=manifest.getJSONObject("program");
                all.add(new SolumVfxResourceCatalog.Resource("source.program."+program.getString("sha256"),
                    SolumVfxResourceCatalog.Type.MATERIAL,program.getString("asset_path"),true,1,
                    SolumVfxResourceCatalog.MaterialPath.PREPARED_SOURCE,SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA,
                    SolumVfxResourceCatalog.AlphaSemantic.NONE,SolumVfxResourceCatalog.Wrap.CLAMP,0,0,
                    program.getInt("byte_length"),program.getString("sha256"),0,0));
            }
            String consumer = manifest.getString("consumer");
            if (!"solum.vfx-imported-layer-execution-proof/v1".equals(manifest.getString("schema"))
                    || !manifest.getBoolean("diagnostic_only")
                    || manifest.getBoolean("ready_for_capture")
                    || !("MESH".equals(consumer) || "SPRITE".equals(consumer)
                        || "RIBBON".equals(consumer)))
                throw new IllegalArgumentException("imported_layer_proof_manifest_invalid");
            for (int previous = 0; previous < layerIndex; previous++)
                if (manifests[previous].getString("layer_id").equals(manifest.getString("layer_id"))
                        || manifests[previous].getString("source_owner")
                            .equals(manifest.getString("source_owner")))
                    throw new IllegalArgumentException("imported_layer_duplicate_identity");
            if ("MESH".equals(consumer)) {
                JSONObject mesh = manifest.getJSONObject("mesh");
                if (!"SOLUM_Y_UP".equals(mesh.getString("coordinate_basis"))
                        || !"UE_TO_GLTF_FLIP_V".equals(mesh.getString("uv_convention")))
                    throw new IllegalArgumentException("imported_layer_mesh_basis_unknown");
                all.add(new SolumVfxResourceCatalog.Resource(
                    mesh.getString("id"), SolumVfxResourceCatalog.Type.MESH,
                    mesh.getString("asset_path"), true, 1L,
                    SolumVfxResourceCatalog.MaterialPath.NONE,
                    SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA,
                    SolumVfxResourceCatalog.AlphaSemantic.NONE,
                    SolumVfxResourceCatalog.Wrap.CLAMP, 0, 0,
                    mesh.getInt("byte_length"), mesh.getString("sha256"),
                    mesh.getInt("vertex_count"), mesh.getInt("index_count"),
                    SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP));
            } else if (!manifest.isNull("mesh")) {
                throw new IllegalArgumentException("imported_nonmesh_mesh_not_empty");
            }
            JSONArray array = manifest.getJSONArray("textures");
            textures[layerIndex] = new SolumVfxResourceCatalog.Resource[array.length()];
            for (int index = 0; index < array.length(); index++) {
                JSONObject entry = array.getJSONObject(index);
                textures[layerIndex][index] = new SolumVfxResourceCatalog.Resource(
                    entry.optString("id", "imported.texture."
                        + entry.getString("sha256").substring(0, 16)),
                    SolumVfxResourceCatalog.Type.TEXTURE, entry.getString("asset_path"),
                    true, 1L, SolumVfxResourceCatalog.MaterialPath.NONE,
                    SolumVfxResourceCatalog.ColorSpace.valueOf(entry.getString("color_space")),
                    SolumVfxResourceCatalog.AlphaSemantic.DATA_MASK,
                    SolumVfxResourceCatalog.Wrap.valueOf(entry.getString("wrap")),
                    entry.getInt("width"), entry.getInt("height"),
                    entry.getInt("byte_length"), entry.getString("sha256"), 0, 0,
                    SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP,
                    SolumVfxResourceCatalog.SampleChannels.valueOf(entry.optString("sample_channels","IDENTITY")),
                    SolumVfxResourceCatalog.MipRequest.valueOf(entry.has("source_mip_request")
                        ? entry.getJSONObject("source_mip_request").getString("request") : "UNKNOWN"));
                all.add(textures[layerIndex][index]);
            }
        }
        java.util.LinkedHashMap<String,SolumVfxResourceCatalog.Resource> unique=new java.util.LinkedHashMap<>();
        for(SolumVfxResourceCatalog.Resource resource:all) {
            SolumVfxResourceCatalog.Resource old=unique.put(resource.id,resource);
            if(old!=null && (!old.sha256.equals(resource.sha256) || old.sampleChannels!=resource.sampleChannels
                    || old.mipRequest!=resource.mipRequest))
                throw new IllegalArgumentException("imported_resource_id_content_conflict");
        }
        SolumVfxResourceCatalog.ImportedScope scope =collected==null?
            SolumVfxResourceCatalog.installImported(unique.values().toArray(new SolumVfxResourceCatalog.Resource[0])):null;
        if(collected!=null)collected.addAll(unique.values());
        try {
            for (SolumVfxResourceCatalog.Resource resource : all)
                SolumVfxHeroResources.readVerified(assets, resource);
            for (int layerIndex = 0; layerIndex < manifests.length; layerIndex++) {
                JSONObject sourceProgram = manifests[layerIndex].getJSONObject("program");
                byte[] binary = read(assets, sourceProgram.getString("asset_path"));
                if (binary.length != sourceProgram.getInt("byte_length")
                        || !hex(MessageDigest.getInstance("SHA-256").digest(binary))
                            .equals(sourceProgram.getString("sha256")))
                    throw new IllegalArgumentException("imported_layer_program_hash_mismatch");
                programs[layerIndex] = new Material.Builder().payload(
                    ByteBuffer.wrap(binary), binary.length).build(engine);
                JSONObject auxiliary=manifests[layerIndex].optJSONObject("distortion_program");
                if(auxiliary!=null) {
                    byte[] aux=read(assets,auxiliary.getString("asset_path"));
                    if(aux.length!=auxiliary.getInt("byte_length") || !hex(MessageDigest.getInstance("SHA-256").digest(aux)).equals(auxiliary.getString("sha256")))
                        throw new IllegalArgumentException("imported_auxiliary_program_hash_mismatch");
                    distortionPrograms[layerIndex]=new Material.Builder().payload(ByteBuffer.wrap(aux),aux.length).build(engine);
                }
            }
            if(root.has("distortion_resolve")) {
                JSONObject descriptor=root.getJSONObject("distortion_resolve");
                byte[] binary=read(assets,descriptor.getString("asset_path"));
                if(!hex(MessageDigest.getInstance("SHA-256").digest(binary)).equals(descriptor.getString("sha256")))
                    throw new IllegalArgumentException("imported_resolve_hash_mismatch");
                resolveProgram=new Material.Builder().payload(ByteBuffer.wrap(binary),binary.length).build(engine);
                resolveInstance=resolveProgram.createInstance();
            }
            if ("1".equals(System.getenv("SOLUM_VFX_IMPORTED_VISIBILITY_PROBE"))) {
                byte[] binary = read(assets,
                    "env/p63/vfx/imported_layer/visibility_probe.filamat");
                visibilityProbe = new Material.Builder().payload(
                    ByteBuffer.wrap(binary), binary.length).build(engine);
                System.out.println("IMPORTED_VISIBILITY_PROBE=DIAGNOSTIC_ONLY"
                    + " CHANNELS=RED_TEXTURE_ALPHA,GREEN_DEPTH_GAP,BLUE_RASTER");
            }
            resources = scope;
        } catch (Exception failure) {
            for (Material program : programs) if (program != null) engine.destroyMaterial(program);
            if (visibilityProbe != null) engine.destroyMaterial(visibilityProbe);
            if(scope!=null)scope.close();
            throw failure;
        }
        for (JSONObject manifest : manifests)
            System.out.println("IMPORTED_LAYER_READY OWNER=" + manifest.getString("source_owner")
                + " CONSUMER=" + manifest.getString("consumer")
                + " MESH=" + (manifest.isNull("mesh") ? "NONE"
                    : manifest.getJSONObject("mesh").getString("source_object"))
                + " PROGRAM_SHA=" + manifest.getJSONObject("program").getString("sha256")
                + " SPACE=" + (recordedSource==null?SolumVfxImportedSemanticAdapter.emitterSpace(manifest):
                    manifest.getBoolean("source_local_space")?SolumVfxSystem.Space.ENTITY:SolumVfxSystem.Space.WORLD)
                + " QUALITY=DIAGNOSTIC_ONLY MOTION_VERIFIED=0");
    }

    @Override public boolean usesSourceIndexedMaterialStream(){return sourceMaterialTransport;}
    @Override public boolean usesSourceSubImageContract(SolumVfxSystem.Layer layer) {
        for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id))return sourceSubImagePresent[i];
        return false;
    }
    @Override public boolean sourceSubImageBound(SolumVfxSystem.Layer layer) {
        for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id)&&sourceSubImagePresent[i])return sourceSubImageBound[i];
        throw new IllegalStateException("source_subimage_bound_owner_missing");
    }
    @Override public boolean sourceSubImageBlend(SolumVfxSystem.Layer layer) {
        for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id)&&sourceSubImagePresent[i])return sourceSubImageBlend[i];
        throw new IllegalStateException("source_subimage_blend_owner_missing");
    }
    @Override public SolumVfxBirthProgram.RendererMaterialBindings sourceMaterialBindings(SolumVfxSystem.Layer layer) {
        for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id)) {
            if(sourceMaterialBindings[i]==null)
                throw new IllegalStateException("source_material_compiler_binding_missing");
            return sourceMaterialBindings[i];
        }
        throw new IllegalStateException("source_material_current_layer_unbound");
    }
    @Override public void publishSourceMaterialHostInputs(SolumVfxSystem.Layer layer,int component,long frame,
            SolumFilamentHeroVfxPresenter.SourceMaterialHostInputs current) {
        sourceMaterialBindings(layer); // validate ownership, never guess from particle fields
        // The cold decoder already verified every slot's UE particle binding:
        // CanBindToHostParameterMap == false. No mutable host parameter is read.
        current.publish(component,frame,0,null,false,0);
    }
    int layerCount() { return manifests.length; }
    @Override public boolean sourceMeshCameraPlane(SolumVfxSystem.Layer layer) {
        for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id))
            return "CameraPlane".equals(manifests[i].optString("source_facing_mode","Default"));
        throw new IllegalArgumentException("source_mesh_facing_layer_unbound");
    }
    @Override public boolean sourceMeshVelocity(SolumVfxSystem.Layer layer) {
        for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id))
            return "Velocity".equals(manifests[i].optString("source_facing_mode","Default"));
        throw new IllegalArgumentException("source_mesh_facing_layer_unbound");
    }
    @Override public boolean sourceMeshCameraPosition(SolumVfxSystem.Layer layer) {
        for(int i=0;i<manifests.length;i++)if(layer.id.equals(layerId(i)))
            return "CameraPosition".equals(manifests[i].optString("source_facing_mode","Default"));
        return false;
    }
    @Override public SolumVfxSpriteFacing.Profile sourceSpriteProfile(SolumVfxSystem.Layer layer) {
        for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id))return sourceSpriteProfiles[i];
        throw new IllegalArgumentException("source_sprite_profile_layer_unbound");
    }
    @Override public SolumVfxSourceRendererOrder.Profile sourceRendererOrder(SolumVfxSystem.Layer layer) {
        for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id))return sourceRendererOrders[i];
        throw new IllegalArgumentException("source_renderer_order_layer_unbound");
    }
    @Override public SolumVfxSourceRibbonProfile sourceRibbonProfile(SolumVfxSystem.Layer layer) {
        for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id))return sourceRibbonProfiles[i];
        throw new IllegalArgumentException("source_ribbon_profile_layer_unbound");
    }
    SolumVfxRecipe recordedRecipe() throws Exception {
        if(recordedSource==null)throw new IllegalStateException("recorded_provider_missing");
        JSONObject identity=recordedConfig.getJSONObject("source");
        if(!recordedSource.system.equals(identity.getString("asset_path")))
            throw new IllegalArgumentException("recorded_system_identity_mismatch");
        SolumVfxSystem.Layer[] layers=new SolumVfxSystem.Layer[manifests.length];
        for(int i=0;i<layers.length;i++) {
            JSONObject row=manifests[i];
            SolumVfxSystem.RendererType consumer=rendererType(i);
            if(consumer!=SolumVfxSystem.RendererType.MESH && consumer!=SolumVfxSystem.RendererType.SPRITE
                    && consumer!=SolumVfxSystem.RendererType.RIBBON)
                throw new IllegalArgumentException("recorded_renderer_consumer_unlowered");
            if(consumer==SolumVfxSystem.RendererType.RIBBON && sourceRibbonProfiles[i]==null)
                throw new IllegalArgumentException("recorded_ribbon_source_profile_required");
            if(consumer==SolumVfxSystem.RendererType.SPRITE && sourceSpriteProfiles[i]==null)
                throw new IllegalArgumentException("recorded_sprite_source_profile_required");
            int[] grid=consumer==SolumVfxSystem.RendererType.SPRITE?subUvGrid(i):new int[]{1,1};
            String blend=row.getJSONObject("source_material_contract").getString("blend");
            if(!"add".equals(blend) && !"transparent".equals(blend)
                    && !"masked".equals(blend) && !"opaque".equals(blend))
                throw new IllegalArgumentException("recorded_source_blend_profile_unlowered:"+blend);
            SolumVfxSystem.MaterialDefinition definition=new SolumVfxSystem.MaterialDefinition(
                "source.program."+row.getJSONObject("program").getString("sha256"),1,
                SolumVfxColorSource.constant(1,1,1,1),SolumVfxParameterSource.constant(1),SolumVfxParameterSource.constant(1),
                "add".equals(blend)?SolumVfxSystem.BlendMode.ADDITIVE:
                    "masked".equals(blend)?SolumVfxSystem.BlendMode.MASKED:
                    "opaque".equals(blend)?SolumVfxSystem.BlendMode.OPAQUE:SolumVfxSystem.BlendMode.ALPHA,
                "masked".equals(blend)||"opaque".equals(blend)
                    ?SolumVfxSystem.DepthBehavior.TEST_AND_WRITE:SolumVfxSystem.DepthBehavior.TEST_NO_WRITE,
                "none",grid[0],grid[1],SolumVfxParameterSource.constant(0),
                "none",false,false,false,false,false);
            layers[i]=new SolumVfxSystem.Layer(layerId(i),1,true,
                row.getBoolean("source_local_space")?SolumVfxSystem.Space.ENTITY:SolumVfxSystem.Space.WORLD,
                SolumVfxSystem.SpawnShape.POINT,consumer,SolumVfxSystem.SurfaceFilter.ANY,
                row.getInt("particle_peak"),SolumVfxParameterSource.constant(1),
                SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(1),definition,
                new SolumVfxSystem.Module[0],new SolumVfxSystem.EventBinding[0],meshResourceId(i),"none",
                SolumVfxSystem.CoverageMode.AUTO);
            recordedSource.bindLayer(layerId(i),row.getString("recorded_emitter"));
        }
        SolumVfxSystem system=new SolumVfxSystem(identity.getString("asset_path"),1,layers,"solum.vfx.recorded-source/v1");
        return SolumVfxRecipe.fromRecordedSourceSystem(recordedSource.system,identity.getString("source_sha256"),
            identity.getString("saved_engine"),1,system,recordedSource.canonicalFrameDigest,
            recordedSource.componentInstance);
    }
    float actorSpeedMetersPerSecond() throws Exception {
        if (actorMotion == null) return 0.0f;
        float speed = (float)actorMotion.getDouble("speed_meters_per_second");
        if (!Float.isFinite(speed) || speed <= 0.0f || speed > 100.0f)
            throw new IllegalArgumentException("imported_actor_speed_invalid");
        return speed;
    }
    boolean actorSourceForward() throws Exception {
        return actorMotion != null && "SOURCE_BLUEPRINT_DEFAULT_UE_POSITIVE_X_TO_SOLUM_NEGATIVE_Z"
            .equals(actorMotion.getString("direction"));
    }
    float actorEmissionStopSeconds() throws Exception {
        JSONObject lifecycle = actorMotion == null ? null
            : actorMotion.optJSONObject("source_lifecycle");
        return lifecycle == null ? Float.POSITIVE_INFINITY
            : (float)lifecycle.getDouble("emission_stop_seconds");
    }
    float actorDestroySeconds() throws Exception {
        JSONObject lifecycle = actorMotion == null ? null
            : actorMotion.optJSONObject("source_lifecycle");
        return lifecycle == null ? Float.POSITIVE_INFINITY
            : (float)lifecycle.getDouble("actor_destroy_seconds");
    }
    boolean needsSceneDepth() {
        for (JSONObject manifest : manifests)
            if (manifest.optBoolean("requires_scene_depth")) return true;
        return false;
    }
    String layerId(int index) { return manifests[index].optString("layer_id"); }
    SolumVfxSystem.RendererType rendererType(int index) throws Exception {
        return SolumVfxSystem.RendererType.valueOf(manifests[index].getString("consumer"));
    }
    String meshResourceId(int index) {
        JSONObject mesh = manifests[index].optJSONObject("mesh");
        return mesh == null ? "none" : mesh.optString("id");
    }
    int tubeFaces(int index) throws Exception {
        if (!"RIBBON".equals(manifests[index].getString("consumer"))) return 0;
        JSONObject tube = manifests[index].getJSONObject("ribbon_geometry");
        if (!"ENiagaraRibbonShapeMode::Tube".equals(tube.getString("source_shape"))
                || !"BIRTH_AGE".equals(tube.getString("linked_particle_order"))
                || !"UE51_UNSERIALIZED_CDO_DEFAULT_3".equals(
                    tube.getString("source_face_count"))
                || !"NOT_FULLY_LOWERED".equals(tube.getString("source_motion"))
                || !"DIAGNOSTIC_ONLY".equals(tube.getString("status")))
            throw new IllegalArgumentException("imported_ribbon_diagnostic_contract_invalid");
        int faces = tube.getInt("tube_faces");
        if (faces < 3 || faces > 8)
            throw new IllegalArgumentException("imported_ribbon_face_budget_invalid");
        return faces;
    }
    SolumVfxSystem.Module[] motionModules(int index) throws Exception {
        return SolumVfxImportedSemanticAdapter.modules(manifests[index]);
    }
    SolumVfxImportedSemanticAdapter.ParticleSetup particleSetup(int index) throws Exception {
        return SolumVfxImportedSemanticAdapter.particleSetup(manifests[index]);
    }
    SolumVfxBirthProgram birthProgram(int index) throws Exception {
        JSONObject program=manifests[index].optJSONObject("birth_program");
        if(program==null) return null;
        if(!"SOLUM_EXPLICIT_DIAGNOSTIC_NOT_UE_SCHEDULER".equals(
                manifests[index].getString("birth_dispatch_authority")))
            throw new IllegalArgumentException("birth_dispatch_authority_unverified");
        return SolumVfxImportedSemanticAdapter.birthProgram(program);
    }
    SolumVfxSystem.Space emitterSpace(int index) throws Exception {
        return SolumVfxImportedSemanticAdapter.emitterSpace(manifests[index]);
    }
    int[] subUvGrid(int index) throws Exception {
        JSONObject source=manifests[index].optJSONObject("source_subimage_contract");
        if(source!=null) {
            JSONArray grid=source.getJSONArray("grid");
            if(grid.length()!=2 || grid.getInt(0)<1 || grid.getInt(1)<1 || grid.getInt(0)>16 || grid.getInt(1)>16)
                throw new IllegalArgumentException("source_renderer_subuv_grid_invalid");
            return new int[]{grid.getInt(0),grid.getInt(1)};
        }
        if (!"SPRITE".equals(manifests[index].getString("consumer"))) return new int[] {1, 1};
        JSONArray grid = manifests[index].getJSONArray("sub_uv_grid");
        if (grid.length() != 2 || grid.getInt(0) < 1 || grid.getInt(1) < 1
                || grid.getInt(0) > 16 || grid.getInt(1) > 16)
            throw new IllegalArgumentException("imported_subuv_grid_invalid");
        return new int[] {grid.getInt(0), grid.getInt(1)};
    }
    boolean subUvAnimated(int index) throws Exception {
        if (!"SPRITE".equals(manifests[index].getString("consumer"))) return false;
        JSONObject contract = manifests[index].getJSONObject("motion_adapters")
            .getJSONObject("sub_uv_animation");
        String status = contract.getString("status");
        if ("BOUNDED_ADAPTATION".equals(status)) return true;
        if ("NOT_PRESENT".equals(status)) return false;
        throw new IllegalArgumentException("imported_subuv_animation_unsupported");
    }

    /** Conservative source-mesh diagnostic framing; never changes effect geometry or scale. */
    float[] reviewBounds() throws Exception {
        if(recordedSource!=null) {
            JSONArray bounds=recordedConfig.getJSONArray("bounds");float[] result=new float[6];
            if(bounds.length()!=6)throw new IllegalArgumentException("recorded_bounds_arity_invalid");
            for(int i=0;i<6;i++){result[i]=(float)bounds.getDouble(i);if(!Float.isFinite(result[i]))throw new IllegalArgumentException("recorded_bounds_invalid");}
            return result;
        }
        float[] result = {Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY,
            Float.POSITIVE_INFINITY, Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY,
            Float.NEGATIVE_INFINITY};
        for (JSONObject manifest : manifests) {
            JSONObject mesh = manifest.optJSONObject("mesh");
            if (mesh == null) {
                JSONObject setup = manifest.getJSONObject("motion_adapters")
                    .getJSONObject("particle_setup");
                if ("RIBBON".equals(manifest.getString("consumer"))) {
                    float half = (float)setup.getDouble("ribbon_width_meters") * 0.5f;
                    if (!Float.isFinite(half) || half <= 0 || half > 500)
                        throw new IllegalArgumentException("imported_ribbon_bounds_invalid");
                    for (int axis = 0; axis < 3; axis++) {
                        result[axis] = Math.min(result[axis], -half);
                        result[axis + 3] = Math.max(result[axis + 3], half);
                    }
                    continue;
                }
                JSONArray size = setup.optJSONArray("sprite_size_meters");
                float half;
                if (size != null) {
                    if (size.length() != 2)
                        throw new IllegalArgumentException("imported_sprite_bounds_arity");
                    half = (float)size.getDouble(1) * 0.5f;
                } else {
                    JSONObject rect = setup.getJSONObject("sprite_size_xy_meters");
                    JSONArray hi = rect.getJSONArray("max");
                    if (hi.length() != 2)
                        throw new IllegalArgumentException("imported_sprite_rect_bounds_arity");
                    half = (float)Math.max(hi.getDouble(0), hi.getDouble(1)) * 0.5f;
                }
                if (!Float.isFinite(half) || half <= 0 || half > 500)
                    throw new IllegalArgumentException("imported_sprite_bounds_invalid");
                for (int axis = 0; axis < 3; axis++) {
                    result[axis] = Math.min(result[axis], -half);
                    result[axis + 3] = Math.max(result[axis + 3], half);
                }
                continue;
            }
            JSONArray lo = mesh.getJSONArray("bounds_min");
            JSONArray hi = mesh.getJSONArray("bounds_max");
            JSONArray scale = manifest.getJSONObject("motion_adapters")
                .getJSONObject("particle_setup").getJSONArray("mesh_scale");
            if (lo.length() != 3 || hi.length() != 3 || scale.length() != 2)
                throw new IllegalArgumentException("imported_review_bounds_arity_invalid");
            float uniform = (float)scale.getDouble(1);
            if (!Float.isFinite(uniform) || uniform <= 0 || uniform > 1024)
                throw new IllegalArgumentException("imported_review_scale_invalid");
            JSONArray ueAxis = manifest.getJSONObject("motion_adapters")
                .getJSONObject("particle_setup").optJSONArray("mesh_axis_scale_ue");
            float[] localAxis = {1, 1, 1};
            if (ueAxis != null) {
                if (ueAxis.length() != 3)
                    throw new IllegalArgumentException("imported_review_axis_arity_invalid");
                localAxis[0] = (float)ueAxis.getDouble(1);
                localAxis[1] = (float)ueAxis.getDouble(2);
                localAxis[2] = (float)ueAxis.getDouble(0);
            }
            for (int axis = 0; axis < 3; axis++) {
                float minimum = (float)lo.getDouble(axis);
                float maximum = (float)hi.getDouble(axis);
                float extent = uniform * localAxis[axis];
                if (!Float.isFinite(minimum) || !Float.isFinite(maximum)
                        || !Float.isFinite(extent) || extent <= 0 || minimum > maximum)
                    throw new IllegalArgumentException("imported_review_bounds_invalid");
                result[axis] = Math.min(result[axis], minimum * extent);
                result[axis + 3] = Math.max(result[axis + 3], maximum * extent);
            }
        }
        return result;
    }

    @Override public MaterialInstance create(
            SolumVfxSystem.Layer layer, SolumFilamentHeroVfxPresenter owner) throws Exception {
        return createProgram(layer,owner,false);
    }
    @Override public boolean usesSourceDistortionPass(){return resolveInstance!=null;}
    @Override public boolean requiresSourceDistortion(SolumVfxSystem.Layer layer) {
        for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id))return distortionPrograms[i]!=null;
        throw new IllegalArgumentException("source_distortion_layer_unbound");
    }
    @Override public MaterialInstance createSourceDistortion(SolumVfxSystem.Layer layer,SolumFilamentHeroVfxPresenter owner) throws Exception {
        MaterialInstance instance=createProgram(layer,owner,true);
        for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id)){distortionInstances[i]=instance;break;}
        return instance;
    }
    void configureCurrentView(View view,Camera camera,int width,int height) {
        if(currentView!=null || width<1 || height<1)throw new IllegalArgumentException("source_view_binding_invalid");
        currentView=view;currentCamera=camera;currentWidth=width;currentHeight=height;
    }
    @Override public void publishSourceCurrentViewInputs(MaterialInstance material,SolumVfxFrameContext frame) {
        if(currentCamera==null)throw new IllegalStateException("source_current_camera_missing");
        currentCamera.getPosition(sourceCameraPositionScratch);
        material.setParameter("sourceCameraWorldOffsetCm",-100*sourceCameraPositionScratch[2],
            100*sourceCameraPositionScratch[0],100*sourceCameraPositionScratch[1]);
    }
    @Override public void publishSourceInstanceInputs(SolumVfxSystem.Layer layer,MaterialInstance material,
            float x,float y,float z,float ax,float ay,float az,float bx,float by,float bz,
            float cx,float cy,float cz,int particle) {
        int index=-1;for(int i=0;i<manifests.length;i++)if(layerId(i).equals(layer.id)){index=i;break;}
        if(index<0 || manifests[index].optInt("particle_peak",-1)!=1 || particle!=0)
            throw new IllegalStateException("source_instance_uniform_requires_singleton_actual_layer");
        // Inverse of current SOLUM geometry axes, then C^-1 * inverse * C.
        // C maps UE (X,Y,Z) to SOLUM (Y,Z,-X); units cancel for vectors.
        float det=ax*(by*cz-bz*cy)-bx*(ay*cz-az*cy)+cx*(ay*bz-az*by);
        if(!Float.isFinite(det) || det==0)throw new IllegalStateException("source_instance_singular_axes");
        float d=1f/det;
        float i00=(by*cz-bz*cy)*d,i01=(cx*bz-bx*cz)*d,i02=(bx*cy-cx*by)*d;
        float i10=(cy*az-ay*cz)*d,i11=(ax*cz-cx*az)*d,i12=(cx*ay-ax*cy)*d;
        float i20=(ay*bz-by*az)*d,i21=(bx*az-ax*bz)*d,i22=(ax*by-bx*ay)*d;
        sourceInstanceInverseScratch[0]=i22;sourceInstanceInverseScratch[1]=-i02;sourceInstanceInverseScratch[2]=-i12;
        sourceInstanceInverseScratch[3]=-i20;sourceInstanceInverseScratch[4]=i00;sourceInstanceInverseScratch[5]=i10;
        sourceInstanceInverseScratch[6]=-i21;sourceInstanceInverseScratch[7]=i01;sourceInstanceInverseScratch[8]=i11;
        for(float v:sourceInstanceInverseScratch)if(!Float.isFinite(v))throw new IllegalStateException("source_instance_inverse_nonfinite");
        material.setParameter("sourceWorldToInstance",MaterialInstance.FloatElement.MAT3,sourceInstanceInverseScratch,0,1);
        material.setParameter("sourceParticleWorldOffsetCm",-100*z,100*x,100*y);
    }
    void configureSourceCamera(Camera camera,int width,int height) throws Exception {
        JSONObject capturedView=recordedConfig.optJSONObject("camera_view");
        String description;
        if(capturedView!=null) {
            if(!"EXPLICIT_CAPTURE_FIXTURE_NOT_SOURCE_CAMERA".equals(capturedView.getString("authority")))
                throw new IllegalArgumentException("recorded_source_camera_authority_unknown");
            JSONArray location=capturedView.getJSONArray("location_cm"),rotation=capturedView.getJSONArray("rotation_degrees");
            if(location.length()!=3 || rotation.length()!=3)
                throw new IllegalArgumentException("recorded_source_camera_shape_invalid");
            description="location=("+location.getDouble(0)+","+location.getDouble(1)+","+location.getDouble(2)
                +"), rotation=("+rotation.getDouble(0)+","+rotation.getDouble(1)+","+rotation.getDouble(2)
                +"),FOV"+capturedView.getDouble("fov")+",UE_OWNER_CAPTURE";
        } else description=recordedConfig.getString("camera");
        java.util.regex.Matcher match=java.util.regex.Pattern.compile(".*location=\\(([-0-9.]+),([-0-9.]+),([-0-9.]+)\\), rotation=\\(([-0-9.]+),([-0-9.]+),([-0-9.]+)\\),FOV([-0-9.]+),.*").matcher(description);
        if(!match.matches())throw new IllegalArgumentException("recorded_source_camera_unparsed");
        double x=Double.parseDouble(match.group(1))*.01,y=Double.parseDouble(match.group(2))*.01,z=Double.parseDouble(match.group(3))*.01;
        String review=System.getenv("SOLUM_VFX_RECORDED_VIEW");
        if(review!=null && !"SOURCE".equals(review) && !"WIDE".equals(review))
            throw new IllegalArgumentException("recorded_review_camera_mode_unsupported");
        double distanceFactor="WIDE".equals(review)?4.0:1.0;
        // Separate user-requested presentation view. Never label the wider
        // camera as a matched UE source capture or modify particle state.
        x*=distanceFactor;y*=distanceFactor;z*=distanceFactor;
        double pitch=Math.toRadians(Double.parseDouble(match.group(4))),yaw=Math.toRadians(Double.parseDouble(match.group(5)));
        if(Double.parseDouble(match.group(6))!=0)throw new IllegalArgumentException("recorded_source_camera_roll_unlowered");
        double fx=Math.cos(pitch)*Math.cos(yaw),fy=Math.cos(pitch)*Math.sin(yaw),fz=Math.sin(pitch);
        double ux=-Math.sin(pitch)*Math.cos(yaw),uy=-Math.sin(pitch)*Math.sin(yaw),uz=Math.cos(pitch);
        camera.lookAt(y,z,-x,y+fy,z+fz,-x-fx,uy,uz,-ux);
        camera.setProjection(Double.parseDouble(match.group(7)),width/(double)height,.1,1000,Camera.Fov.HORIZONTAL);
        System.out.println("RECORDED_SOURCE_CAMERA="+description);
        System.out.println("RECORDED_REVIEW_CAMERA_MODE="+(distanceFactor==1?"SOURCE_MATCHED":"WIDE_PRESENTATION_NOT_MATCHED")
            +" DISTANCE_FACTOR="+distanceFactor+" SOLUM_POSITION_M="+y+","+z+","+(-x));
    }
    @Override public void publishSourceDistortionInputs(SolumVfxFrameContext frame) {
        if(currentView==null || resolveInstance==null)throw new IllegalStateException("source_distortion_current_view_missing");
        currentCamera.getProjectionMatrix(projectionScratch);currentCamera.getViewMatrix(viewScratch);
        for(int col=0;col<3;col++)for(int row=0;row<3;row++)viewRotationScratch[col*3+row]=viewScratch[col*4+row];
        for(MaterialInstance instance:distortionInstances)if(instance!=null) {
            instance.setParameter("sourceDistortionParams",(float)projectionScratch[0],currentWidth/(float)currentHeight,(float)currentWidth,(float)currentHeight);
            instance.setParameter("sourceViewportToBuffer",1f,1f);
            instance.setParameter("sourceClipWFromSolumWorld",-100*viewScratch[2],-100*viewScratch[6],-100*viewScratch[10],-100*viewScratch[14]);
            instance.setParameter("sourceViewFromSolumWorld",MaterialInstance.FloatElement.MAT3,viewRotationScratch,0,1);
        }
        currentView.setSolumSourceDistortion(resolveInstance,frame.frameId+1);
    }
    long[] distortionReceipt(){return currentView==null?new long[0]:currentView.getSolumSourceDistortionReceipt();}
    void detachReleasedReplayOwner() {
        if(preparedResourceOwner==null)return;
        try {
            preparedResourceOwner.componentNativeEntity();
            throw new IllegalStateException("recorded_replay_owner_still_live");
        } catch(IllegalStateException failure) {
            if(!"hero_presenter_released".equals(failure.getMessage()))throw failure;
        }
        preparedResourceOwner=null;
    }
    private MaterialInstance createProgram(SolumVfxSystem.Layer layer,SolumFilamentHeroVfxPresenter owner,boolean auxiliary) throws Exception {
        if(preparedResourceOwner!=null && preparedResourceOwner!=owner)
            throw new IllegalStateException("recorded_component_resource_owner_changed");
        preparedResourceOwner=owner;
        int layerIndex = -1;
        for (int index = 0; index < manifests.length; index++)
            if (layerId(index).equals(layer.id)) { layerIndex = index; break; }
        if (layerIndex < 0) return null;
        JSONObject manifest = manifests[layerIndex];
        Material program = auxiliary?distortionPrograms[layerIndex]:visibilityProbe == null ? programs[layerIndex] : visibilityProbe;
        if(program==null)throw new IllegalArgumentException("source_auxiliary_program_missing");
        if(sourceMaterialTransport && (visibilityProbe!=null || program.hasParameter("dynamic0Bound")))
            throw new IllegalStateException("source_material_stream_requires_original_per_particle_validity_program");
        MaterialInstance instance = program.createInstance();
        try {
            if("RIBBON".equals(manifest.getString("consumer")) && sourceRibbonProfiles[layerIndex]!=null)
                instance.setCullingMode(Material.CullingMode.NONE);
            if ("SPRITE".equals(manifest.getString("consumer"))
                    && "1".equals(System.getenv("SOLUM_VFX_REVIEW_CULL_NONE"))) {
                instance.setCullingMode(Material.CullingMode.NONE);
                System.out.println("IMPORTED_REVIEW_CULL_NONE=DIAGNOSTIC_ONLY"
                    + " SOURCE_MATERIAL_UNCHANGED=YES");
            }
            JSONArray entries = manifest.getJSONArray("textures");
            for (int index = 0; index < textures[layerIndex].length; index++) {
                JSONObject entry = entries.getJSONObject(index);
                Texture boundTexture = owner.ensureTexture(textures[layerIndex][index]);
                // Independent diagnostic control, not an inferred UE profile.
                // Source curves explicitly forbid mips, regardless of pixel format.
                boolean reviewMips = "1".equals(System.getenv("SOLUM_VFX_REVIEW_PNG_MIPS"))
                    && boundTexture.getLevels() > 1
                    && textures[layerIndex][index].mipRequest!=SolumVfxResourceCatalog.MipRequest.NONE;
                TextureSampler sampler = new TextureSampler(
                    reviewMips ? TextureSampler.MinFilter.LINEAR_MIPMAP_NEAREST
                        : TextureSampler.MinFilter.LINEAR, TextureSampler.MagFilter.LINEAR,
                    textures[layerIndex][index].wrap == SolumVfxResourceCatalog.Wrap.REPEAT
                        ? TextureSampler.WrapMode.REPEAT : TextureSampler.WrapMode.CLAMP_TO_EDGE);
                sampler.setWrapModeS(SolumVfxResourceCatalog.Wrap.valueOf(
                    entry.optString("wrap_u", entry.getString("wrap"))) == SolumVfxResourceCatalog.Wrap.REPEAT
                    ? TextureSampler.WrapMode.REPEAT : TextureSampler.WrapMode.CLAMP_TO_EDGE);
                sampler.setWrapModeT(SolumVfxResourceCatalog.Wrap.valueOf(
                    entry.optString("wrap_v", entry.getString("wrap"))) == SolumVfxResourceCatalog.Wrap.REPEAT
                    ? TextureSampler.WrapMode.REPEAT : TextureSampler.WrapMode.CLAMP_TO_EDGE);
                instance.setParameter(entry.getString("parameter"),
                    boundTexture, sampler);
                if (reviewMips) System.out.println("IMPORTED_SAMPLER_CONTROL LAYER="
                    + layerIndex + " RESOURCE=" + entry.getString("id")
                    + " LEVELS=" + boundTexture.getLevels()
                    + " MIN=LINEAR_MIPMAP_NEAREST SOURCE_PROFILE=NOT_CERTIFIED");
            }
            if (program.hasParameter("uvFlipV")) instance.setParameter("uvFlipV",
                sourceSpriteProfiles[layerIndex]!=null?0.0f:1.0f);
            if(program.hasParameter("sourceSubUvMesh")) {
                if(!sourceSubImagePresent[layerIndex])throw new IllegalArgumentException("source_subuv_shader_metadata_not_bound");
                instance.setParameter("sourceSubUvMesh","MESH".equals(manifest.getString("consumer")));
            } else if(manifest.optBoolean("requires_source_subuv_transport"))
                throw new IllegalArgumentException("source_subuv_original_program_transport_stale");
            JSONObject uniforms=manifest.optJSONObject("source_uniforms");
            if(uniforms!=null){java.util.Iterator<String> keys=uniforms.keys();while(keys.hasNext()){
                String key=keys.next();if(!program.hasParameter(key))throw new IllegalArgumentException("source_uniform_program_mismatch:"+key);
                instance.setParameter(key,(float)uniforms.getDouble(key));}}
            JSONObject currentInputs=manifest.optJSONObject("source_current_inputs");
            if(currentInputs!=null) {
                if(!"ue5.1.recorded-current-instance-material/v1".equals(currentInputs.getString("contract")))
                    throw new IllegalArgumentException("source_current_material_contract_unknown");
                if(program.hasParameter("sourceInstanceBoundsMinCm") || program.hasParameter("sourceInstanceBoundsMaxCm")) {
                    if(!"MESH".equals(manifest.getString("consumer")))throw new IllegalArgumentException("source_mesh_local_attribute_requires_mesh");
                    JSONArray min=currentInputs.getJSONArray("bounds_min_cm"),max=currentInputs.getJSONArray("bounds_max_cm");
                    if(program.hasParameter("sourceInstanceBoundsMinCm"))
                        instance.setParameter("sourceInstanceBoundsMinCm",(float)min.getDouble(0),(float)min.getDouble(1),(float)min.getDouble(2));
                    if(program.hasParameter("sourceInstanceBoundsMaxCm"))
                        instance.setParameter("sourceInstanceBoundsMaxCm",(float)max.getDouble(0),(float)max.getDouble(1),(float)max.getDouble(2));
                }
                if(program.hasParameter("sourceViewportSize")) {
                    if(currentWidth<1 || currentHeight<1)throw new IllegalArgumentException("source_viewport_not_configured");
                    instance.setParameter("sourceViewportSize",(float)currentWidth,(float)currentHeight);
                }
                if(program.hasParameter("sourceTemporalSampleIndex")) {
                    if(!"STATELESS_SEPARATE_SCENE_CAPTURE".equals(currentInputs.getString("temporal_authority"))
                            || currentInputs.getInt("temporal_sample_index")!=0)
                        throw new IllegalArgumentException("source_temporal_index_authority_missing");
                    instance.setParameter("sourceTemporalSampleIndex",0f);
                }
            } else if(program.hasParameter("sourceViewportSize") || program.hasParameter("sourceWorldToInstance")
                    || program.hasParameter("sourceInstanceBoundsMinCm") || program.hasParameter("sourceInstanceBoundsMaxCm"))
                throw new IllegalArgumentException("source_current_material_inputs_missing");
            if (program.hasParameter("subUvGrid")) {
                int[] grid = subUvGrid(layerIndex);
                instance.setParameter("subUvGrid", (float) grid[0], (float) grid[1]);
                System.out.println("IMPORTED_SUBUV_BOUND LAYER=" + layer.id
                    + " GRID=" + grid[0] + "x" + grid[1]
                    + " SOURCE_STATUS=" + ("SPRITE".equals(manifest.getString("consumer"))
                        ? manifest.getString("sub_uv_grid_status") : "NOT_APPLICABLE_MESH"));
            }
            if (program.hasParameter("dynamic0Bound")) {
                boolean sourceStream=layer.updateProgram!=null
                    && layer.updateProgram.has(SolumVfxBirthProgram.Field.DYNAMIC_MATERIAL);
                boolean hasStream = sourceStream;
                for (SolumVfxSystem.Module module : layer.modules)
                    if (module.enabled && module.type
                            == SolumVfxSystem.ModuleType.DYNAMIC_MATERIAL_0) hasStream = true;
                if (!hasStream) throw new IllegalArgumentException(
                    "imported_layer_dynamic0_stream_not_bound");
                instance.setParameter("dynamic0Bound", true);
            }
            if (program.hasParameter("gameTime")) instance.setParameter("gameTime", 0.0f);
            if (program.hasParameter("realTime")) instance.setParameter("realTime", 0.0f);
            System.out.println("IMPORTED_LAYER_MATERIAL_BOUND LAYER=" + layer.id
                + " SOURCE_OWNER=" + manifest.getString("source_owner")
                + " OLD_GRAPH_SELECTED=0 DYNAMIC0="
                + (recordedSource!=null ? "SOURCE_RECORDED_FOUR_BANK_STREAM"
                    : layer.updateProgram!=null && layer.updateProgram.has(SolumVfxBirthProgram.Field.DYNAMIC_MATERIAL)
                    ? "ORIGINAL_UPDATE_PARTICLE_STREAM_NOT_PARITY_CERTIFICATION"
                    : "DIAGNOSTIC_STREAM_NOT_DONOR_MOTION"));
            if ("1".equals(System.getenv("SOLUM_VFX_RECORDED_LAYER_AUDIT")))
                diagnosticWrites.add(new DiagnosticWriteState(layer.id,instance));
            return instance;
        } catch (Exception | Error failure) {
            System.err.println("OWNER=SolumVfxImportedLayerProof REASON_CODE=PREPARED_INSTANCE_BIND_FAILED INPUT_STATE="
                +layer.id+" EXPECTED=BOUND_OR_RELEASED ACTUAL="+failure+" ACTION_TAKEN=ROLLBACK_INSTANCE");
            failure.printStackTrace(System.err);System.err.flush();
            try { engine.destroyMaterialInstance(instance); }
            catch (Throwable cleanup) { failure.addSuppressed(cleanup); }
            throw failure;
        }
    }

    void release() {
        if(resolveInstance!=null)engine.destroyMaterialInstance(resolveInstance);
        if(resolveProgram!=null)engine.destroyMaterial(resolveProgram);
        for(Material program:distortionPrograms)if(program!=null)engine.destroyMaterial(program);
        for (Material program : programs) engine.destroyMaterial(program);
        if (visibilityProbe != null) engine.destroyMaterial(visibilityProbe);
        if(resources!=null){resources.close();resources=null;}
    }

    private static byte[] read(AssetManager assets, String path) throws Exception {
        try (InputStream input = assets.open(path);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] block = new byte[8192]; int count;
            while ((count = input.read(block)) > 0) output.write(block, 0, count);
            return output.toByteArray();
        }
    }

    private static String hex(byte[] bytes) {
        StringBuilder text = new StringBuilder(bytes.length * 2);
        for (byte value : bytes) text.append(String.format("%02x", value & 255));
        return text.toString();
    }
}
