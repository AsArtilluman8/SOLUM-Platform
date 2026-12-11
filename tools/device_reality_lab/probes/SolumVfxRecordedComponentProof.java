package com.solum.engine.vfx;

import android.content.res.AssetManager;
import com.google.android.filament.Camera;
import com.google.android.filament.Engine;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.Scene;
import com.google.android.filament.TextureSampler;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.security.MessageDigest;
import org.json.JSONArray;
import org.json.JSONObject;

/** Bounded recorded consumer of the existing backend's SCS resources, not a
 * second runtime. Immutable source poses + shared source MID scalar history.
 * No simulation, source particle rewriting or decorative plane fallback. */
final class SolumVfxRecordedComponentProof implements AutoCloseable {
    private final Engine engine;
    private final Scene scene;
    private SolumFilamentVfxComponentTree tree;
    private final Material[] programs;
    private final MaterialInstance[] materials;
    private final int[] entities,materialIndices;
    private final float[] screenFade;
    private final String[][] scalarUniforms;
    private final boolean[] firstMaterialMember;
    private final float[] lastLifetime;
    private final float[][] lastScalars;
    private final JSONArray[] states;
    private final int steps;
    private final float[] transform=new float[16];
    private int current=-1;

    static SolumVfxRecordedComponentProof open(Engine engine,Scene scene,AssetManager assets,
            SolumFilamentVfxBackend backend,Camera camera,SolumVfxImportedLayerProof provider,int count,int width) throws Exception {
        JSONObject document=SolumVfxImportedLayerProof.componentManifest(assets);
        if(document==null || "0".equals(System.getenv("SOLUM_VFX_RECORDED_COMPONENTS")))return null;
        return new SolumVfxRecordedComponentProof(engine,scene,assets,backend,camera,provider,count,width,document);
    }

    private SolumVfxRecordedComponentProof(Engine engine,Scene scene,AssetManager assets,
            SolumFilamentVfxBackend backend,Camera camera,SolumVfxImportedLayerProof provider,int count,int width,JSONObject document) throws Exception {
        this.engine=engine;this.scene=scene;
        if(!"solum.recorded-source-components/v1".equals(document.getString("schema"))
                || !"bd14f12b6ec2153ef168a4ae958be8f68d3cd68b".equals(document.getString("source_revision"))
                || !"SOURCE_GAME_COMPONENT_FADE_NOT_COMMANDLET_VISUAL_CERTIFICATION".equals(document.getString("lifetime_policy")))
            throw new IllegalArgumentException("recorded_component_source_contract_missing");
        steps=document.getInt("step_count");
        if(steps!=count || steps<1 || steps>2048 || width<1)throw new IllegalArgumentException("recorded_component_clock_mismatch");
        JSONArray rows=document.getJSONArray("components");JSONObject definitions=document.getJSONObject("materials");
        if(rows.length()<1 || rows.length()>32 || definitions.length()<1 || definitions.length()>32)
            throw new IllegalArgumentException("recorded_component_capacity_invalid");
        entities=new int[rows.length()];materialIndices=new int[rows.length()];screenFade=new float[rows.length()];
        states=new JSONArray[rows.length()];programs=new Material[definitions.length()];materials=new MaterialInstance[programs.length];
        scalarUniforms=new String[programs.length][];
        firstMaterialMember=new boolean[rows.length()];lastLifetime=new float[programs.length];lastScalars=new float[programs.length][];
        java.util.Arrays.fill(lastLifetime,Float.NaN);
        java.util.HashMap<String,Integer> indices=new java.util.HashMap<>();
        try {
            java.util.Iterator<String> names=definitions.keys();int index=0;
            while(names.hasNext()) {
                String identity=names.next();JSONObject definition=definitions.getJSONObject(identity);
                byte[] binary=verified(assets,definition.getJSONObject("program"));
                programs[index]=new Material.Builder().payload(ByteBuffer.wrap(binary),binary.length).build(engine);
                materials[index]=programs[index].createInstance();
                materials[index].setParameter("decalLifetimeOpacity",0f);
                materials[index].setParameter("decalScreenFade",1f);
                // Explicit neutral diagnostic current scene, not author exposure.
                materials[index].setParameter("sceneColorPreExposure",1f);
                JSONArray textures=definition.getJSONArray("textures");
                for(int k=0;k<textures.length();k++) {
                    JSONObject entry=textures.getJSONObject(k);
                    TextureSampler sampler=new TextureSampler(TextureSampler.MinFilter.LINEAR,TextureSampler.MagFilter.LINEAR,
                        TextureSampler.WrapMode.CLAMP_TO_EDGE);
                    sampler.setWrapModeS("REPEAT".equals(entry.getString("wrap_u"))?TextureSampler.WrapMode.REPEAT:TextureSampler.WrapMode.CLAMP_TO_EDGE);
                    sampler.setWrapModeT("REPEAT".equals(entry.getString("wrap_v"))?TextureSampler.WrapMode.REPEAT:TextureSampler.WrapMode.CLAMP_TO_EDGE);
                    materials[index].setParameter(entry.getString("parameter"),provider.ensureComponentTexture(entry),sampler);
                }
                JSONArray parameters=definition.getJSONArray("scalar_parameters");scalarUniforms[index]=new String[parameters.length()];
                lastScalars[index]=new float[parameters.length()];java.util.Arrays.fill(lastScalars[index],Float.NaN);
                for(int k=0;k<parameters.length();k++)scalarUniforms[index][k]=parameters.getJSONObject(k).getString("uniform");
                indices.put(identity,index++);
            }
            JSONObject plan=document.getJSONObject("actor_plan");
            float[] identity={1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};
            tree=backend.createImportedComponentTree("recorded_source_components",plan,identity);
            float[] cameraPosition=camera.getPosition(null);double[] projection=camera.getProjectionMatrix(null);
            JSONArray sourceRows=plan.getJSONArray("components");
            for(int k=0;k<rows.length();k++) {
                JSONObject row=rows.getJSONObject(k);String guid=row.getString("guid"),name=row.getString("name");
                Integer material=indices.get(row.getString("source_material"));
                if(material==null)throw new IllegalArgumentException("recorded_component_material_unbound");
                materialIndices[k]=material;states[k]=row.getJSONArray("states");
                firstMaterialMember[k]=true;
                for(int earlier=0;earlier<k;earlier++)if(materialIndices[earlier]==material)firstMaterialMember[k]=false;
                if(states[k].length()!=steps)throw new IllegalArgumentException("recorded_component_state_count_mismatch");
                SolumFilamentVfxComponentTree.SourceComponent component=tree.member(guid,name,"/Script/Engine.DecalComponent");
                component.attachSourceDecalVolume(materials[material]);entities[k]=component.nativeEntity();
                tree.readWorldTransform(guid,name,transform);
                JSONObject volume=null;
                for(int n=0;n<sourceRows.length();n++)if(name.equals(sourceRows.getJSONObject(n).getString("member_name")))
                    volume=sourceRows.getJSONObject(n).getJSONObject("decal_volume");
                if(volume==null)throw new IllegalArgumentException("recorded_component_source_volume_missing");
                JSONArray extents=volume.getJSONArray("renderer_local_half_extent_m");float radius=0;
                for(int axis=0;axis<3;axis++) {
                    double length=Math.sqrt(transform[axis*4]*transform[axis*4]+transform[axis*4+1]*transform[axis*4+1]
                        +transform[axis*4+2]*transform[axis*4+2])*extents.getDouble(axis);
                    radius=Math.max(radius,(float)length);
                }
                double dx=cameraPosition[0]-transform[12],dy=cameraPosition[1]-transform[13],dz=cameraPosition[2]-transform[14];
                double distance=Math.sqrt(dx*dx+dy*dy+dz*dz);
                double coefficient=row.getDouble("fade_screen_size")*(2.0/projection[0])/width*600.0;
                screenFade[k]=coefficient==0?1f:(float)Math.max(0,Math.min(1,((radius/distance)-coefficient)/(coefficient*.5)));
            }
            // A source MID is shared. These per-component fade uniforms may be
            // shared ONLY when equal throughout this exact clock/view fixture.
            // Different fades require a per-primitive lowering, not last-write wins.
            for(int a=0;a<rows.length();a++)for(int b=0;b<a;b++)if(materialIndices[a]==materialIndices[b]) {
                if(screenFade[a]!=screenFade[b])throw new IllegalArgumentException("recorded_shared_mid_screen_fade_requires_per_primitive");
                for(int f=0;f<steps;f++) {
                    JSONObject x=states[a].getJSONObject(f),y=states[b].getJSONObject(f);
                    if(x.getDouble("lifetime_opacity")!=y.getDouble("lifetime_opacity")
                            || !x.getJSONArray("scalar_values").toString().equals(y.getJSONArray("scalar_values").toString()))
                        throw new IllegalArgumentException("recorded_shared_mid_fade_or_scalar_conflict");
                }
            }
            for(int k=0;k<rows.length();k++)if(firstMaterialMember[k])materials[materialIndices[k]].setParameter("decalScreenFade",screenFade[k]);
            setDiagnosticVisible(false);
        } catch(Exception | Error failure) {close();throw failure;}
    }

    int select(int index,double time) throws Exception {
        if(index<0 || index>=steps)throw new IllegalArgumentException("recorded_component_frame_out_of_range");
        current=index;int visible=0;
        for(int k=0;k<states.length;k++) {
            JSONObject state=states[k].getJSONObject(index);
            if(Math.abs(state.getDouble("time")-time)>1e-6)throw new IllegalArgumentException("recorded_component_source_time_mismatch");
            int m=materialIndices[k];MaterialInstance material=materials[m];
            if(firstMaterialMember[k]) {
                float opacity=(float)state.getDouble("lifetime_opacity");
                if(lastLifetime[m]!=opacity){material.setParameter("decalLifetimeOpacity",opacity);lastLifetime[m]=opacity;}
                JSONArray values=state.getJSONArray("scalar_values");String[] uniforms=scalarUniforms[m];
                if(state.getBoolean("exists")) {
                    if(values.length()!=uniforms.length)throw new IllegalArgumentException("recorded_component_scalar_count_mismatch");
                    for(int n=0;n<uniforms.length;n++) {
                        float value=(float)values.getDouble(n);
                        if(lastScalars[m][n]!=value){material.setParameter(uniforms[n],value);lastScalars[m][n]=value;}
                    }
                }
            }
            if(state.getBoolean("visible")){scene.addEntity(entities[k]);visible++;}else scene.removeEntity(entities[k]);
        }
        return visible;
    }
    void setDiagnosticVisible(boolean enabled) throws Exception {
        for(int k=0;k<entities.length;k++)if(entities[k]!=0) {
            boolean visible=enabled && current>=0 && states[k].getJSONObject(current).getBoolean("visible");
            if(visible)scene.addEntity(entities[k]);else scene.removeEntity(entities[k]);
        }
    }
    void setDiagnosticMemberOnly(int selected) throws Exception {
        if(selected<0 || selected>=entities.length)throw new IllegalArgumentException("recorded_component_isolation_out_of_range");
        for(int k=0;k<entities.length;k++) {
            boolean visible=k==selected && current>=0 && states[k].getJSONObject(current).getBoolean("visible");
            if(visible)scene.addEntity(entities[k]);else scene.removeEntity(entities[k]);
        }
    }
    int componentCount(){return entities.length;}
    JSONObject receipt() throws Exception {
        JSONArray actual=new JSONArray();RenderableManager renderables=engine.getRenderableManager();
        for(int entity:entities)actual.put(new JSONObject().put("entity",entity)
            .put("native_renderable_present",entity!=0 && renderables.getInstance(entity)!=0));
        return new JSONObject().put("source_decal_components",entities.length).put("shared_source_materials",materials.length)
            .put("selected_source_frame",current).put("native_components",actual)
            .put("lifetime_policy","SOURCE_GAME_COMPONENT_FADE_NOT_COMMANDLET_VISUAL_CERTIFICATION");
    }
    private static byte[] verified(AssetManager assets,JSONObject resource) throws Exception {
        String path=resource.getString("asset_path");
        if(!path.startsWith("env/p63/vfx/imported_layer/") || path.contains(".."))throw new IllegalArgumentException("recorded_component_asset_escape");
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        try(InputStream in=assets.open(path)) {
            byte[] buffer=new byte[8192];int n;
            while((n=in.read(buffer))!=-1){if(bytes.size()+n>8*1024*1024)throw new IllegalArgumentException("recorded_component_program_budget");bytes.write(buffer,0,n);}
        }
        byte[] result=bytes.toByteArray();StringBuilder hash=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(result))hash.append(String.format("%02x",b&255));
        if(result.length!=resource.getInt("byte_length") || !hash.toString().equals(resource.getString("sha256")))
            throw new IllegalArgumentException("recorded_component_program_hash_mismatch");
        return result;
    }
    @Override public void close() {
        if(tree!=null){tree.close();tree=null;}
        for(int k=materials.length-1;k>=0;k--)if(materials[k]!=null){engine.destroyMaterialInstance(materials[k]);materials[k]=null;}
        for(int k=programs.length-1;k>=0;k--)if(programs[k]!=null){engine.destroyMaterial(programs[k]);programs[k]=null;}
    }
}
