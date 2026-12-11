package com.solum.engine.vfx;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import com.solum.engine.vfx.SolumVfxSystem.*;
import com.solum.engine.vfx.SolumVfxSystem.Module;
import com.solum.engine.vfx.SolumVfxResourceCatalog.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;

/** Host adapter only. JSON transport is Python; semantic truth stays AuthoringApi.
 * One batch is one owner-thread session; no GPU/native renderer is initialized. */
public final class SolumVfxAuthoringCli {
    private final SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
    private final Path root;
    private AutoCloseable scope;
    private final ArrayList<Resource> resources=new ArrayList<>();
    private final Map<String,String> aliases=new HashMap<>();

    private SolumVfxAuthoringCli(Path root) {this.root=root;}

    public static void main(String[]args)throws Exception {
        SolumVfxAuthoringCli cli=new SolumVfxAuthoringCli(Paths.get(args[0]).toRealPath());
        boolean stream=args.length==2&&"--stream".equals(args[1]);
        if(args.length>1&&!stream)throw new IllegalArgumentException("COMMAND_TRANSPORT_MODE");
        StringBuilder out=new StringBuilder("{\"schema\":\"solum.vfx.command-results/v1\",\"results\":[");
        try(BufferedReader input=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8))) {
            String line;int count=0;
            while((line=input.readLine())!=null) {
                if(++count>(stream?1024:128)||line.length()>262144)throw new IllegalArgumentException("COMMAND_TRANSPORT_BUDGET");
                Map<String,String> values=new HashMap<>();
                for(String field:line.split("\t",-1)) {
                    String[] pair=field.split(":",2);
                    String key=new String(Base64.getDecoder().decode(pair[0]),StandardCharsets.UTF_8);
                    String value=new String(Base64.getDecoder().decode(pair[1]),StandardCharsets.UTF_8);
                    if(values.put(key,value)!=null)throw new IllegalArgumentException("COMMAND_TRANSPORT_DUPLICATE_KEY");
                }
                String row;
                try {row=cli.execute(values);}
                catch(Exception error){row=cli.rejected(values.get("op"),error.getMessage());}
                if(stream){
                    if(row.length()>8*1024*1024)row=cli.rejected(values.get("op"),"COMMAND_OUTPUT_BUDGET");
                    System.out.println("{\"schema\":\"solum.vfx.command-results/v1\",\"results\":["+row+"]}");System.out.flush();continue;
                }
                if(count>1)out.append(',');
                if(out.length()+row.length()>8*1024*1024) {
                    out.append(cli.rejected(values.get("op"),"COMMAND_OUTPUT_BUDGET"));break;
                }
                out.append(row);
            }
        } finally {if(cli.scope!=null)cli.scope.close();}
        if(!stream)System.out.println(out.append("]}"));
    }

    private String execute(Map<String,String> c)throws Exception {
        String op=required(c,"op");
        if(c.containsKey("expected_revision")&&Long.parseLong(c.get("expected_revision"))!=api.documentRevision())
            throw new IllegalArgumentException("DOCUMENT_REVISION_CONFLICT");
        String extra="";
        switch(op) {
            case "construction.inspect": {
                fields(c);StringBuilder stages=new StringBuilder(",\"stages\":[");boolean first=true;
                SolumVfxConstructionProgram program=api.recipe().constructionProgram;
                if(program!=null)for(int i=0;i<program.size();i++) {
                    SolumVfxStageProgramme stage=program.stageProgramme(i);if(stage==null)continue;
                    if(!first)stages.append(',');first=false;
                    stages.append("{\"layer_id\":").append(quote(program.layerId(i)))
                        .append(",\"capacity\":").append(stage.capacity).append(",\"source_json\":").append(quote(stage.sourceJson())).append('}');
                }
                extra=stages.append(']').toString();break;
            }
            case "native.providers": {
                fields(c);
                extra=",\"stage_compiler_available\":"+SolumVfxNativeStageCompiler.available()
                    +",\"stage_compiler_reason\":"+quote(SolumVfxNativeStageCompiler.availabilityReason());break;
            }
            case "construction.stages": {
                fields(c,"sources");
                if(scope==null||!c.containsKey("expected_revision"))throw new IllegalArgumentException("STAGE_BATCH_SCOPE_AND_REVISION_REQUIRED");
                if(api.recipe().sourceIdentity!=null||api.recipe().constructionProgram!=null&&api.recipe().constructionProgram.hasSource())
                    throw new IllegalArgumentException("STAGE_SOURCE_REBIND_REQUIRED");
                String[] paths=required(c,"sources").split(",",-1);Layer[] layers=api.recipe().system.layers;
                if(paths.length!=layers.length)throw new IllegalArgumentException("STAGE_BATCH_ALL_LAYERS_REQUIRED");
                Resource[] meshes=new Resource[layers.length];
                SolumVfxStageProgramme[] stages=new SolumVfxStageProgramme[layers.length];
                long bytes=0;
                for(int i=0;i<layers.length;i++) {
                    Map<String,String> input=Collections.singletonMap("source",paths[i]);Path file=path(input,"source",true);
                    long size=Files.size(file);bytes+=size;
                    if(size<1||size>65536||bytes>1024*1024)throw new IllegalArgumentException("STAGE_BATCH_SOURCE_BUDGET");
                    byte[] raw=Files.readAllBytes(file);if(raw.length!=size)throw new IllegalArgumentException("STAGE_BATCH_SOURCE_CHANGED");
                    meshes[i]=SolumVfxResourceCatalog.find(layers[i].meshResourceId);
                    if(meshes[i]==null||meshes[i].type!=Type.MESH||!meshes[i].executable)
                        throw new IllegalArgumentException("STAGE_CANONICAL_BASE_MESH_REQUIRED");
                    stages[i]=SolumVfxStageProgramme.decode(SolumVfxNativeStageCompiler.compile(
                        new String(raw,StandardCharsets.UTF_8),meshes[i].vertexCount));
                }
                ok(api.setConstructionProgram(SolumVfxConstructionProgram.fromStageMeshes(layers,stages,meshes),api.documentRevision()));
                extra=",\"staged_layers\":"+layers.length+",\"binding_update\":\"EXPLICIT_COLD_RECOOK\",\"gpu_status\":\"NOT_PREVIEWED\"";break;
            }
            case "construction.fresh": {
                fields(c,"folder","pack");
                if(!c.containsKey("expected_revision")||scope==null)throw new IllegalArgumentException("CONSTRUCTION_FRESH_SCOPE_AND_REVISION_REQUIRED");
                SolumVfxResourceManifest.Pack pack=SolumVfxResourceManifest.load(root,path(c,"pack",true));
                try {
                    SolumVfxRecipe prepared=SolumVfxConstructionCook.readFreshV1(root,required(c,"folder"),pack.resources());
                    ok(api.applyPreparedConstruction(prepared,api.documentRevision(),()->false));
                } catch(LinkageError missing) {throw new IllegalStateException("CONSTRUCTION_NATIVE_LIBRARY_UNAVAILABLE");}
                break;
            }
            case "create": {
                fields(c,"archetype","theme","speed","size","duration","sparks","attachment");
                SolumVfxRecipe recipe=api.recipe().withArchetype(SolumVfxRecipe.Archetype.valueOf(required(c,"archetype")));
                if(c.containsKey("theme"))recipe=recipe.withColorTheme(SolumVfxRecipe.ColorTheme.valueOf(c.get("theme")));
                if(c.containsKey("speed"))recipe=recipe.withSpeed(number(c,"speed"));
                if(c.containsKey("size"))recipe=recipe.withSize(number(c,"size"));
                if(c.containsKey("duration"))recipe=recipe.withDuration(number(c,"duration"));
                if(c.containsKey("sparks"))recipe=recipe.withSparkBudget(integer(c,"sparks"));
                if(c.containsKey("attachment"))recipe=recipe.withAttachment(SolumVfxRecipe.Attachment.valueOf(c.get("attachment")));
                ok(api.applyIfRevision(api.documentRevision(),recipe));break;
            }
            case "recipe.duration": {
                fields(c,"value");
                float duration=number(c,"value");
                if(duration<.7f||duration>4f)throw new IllegalArgumentException("RECIPE_DURATION_RANGE");
                SolumVfxRecipe previous=api.recipe();
                if(previous.sourceIdentity!=null)throw new IllegalArgumentException("SOURCE_IDENTITY_DURATION_EDIT_UNSUPPORTED");
                ok(api.applyIfRevision(api.documentRevision(),
                    previous.withDuration(duration).withSystem(previous.system)));
                break;
            }
            case "lighting.configure": {
                fields(c,"r","g","b","intensity");
                float r=number(c,"r"),g=number(c,"g"),b=number(c,"b"),power=number(c,"intensity");
                if(r<0||r>1||g<0||g>1||b<0||b>1||power<0||power>4000)
                    throw new IllegalArgumentException("LIGHTING_CONFIGURATION_RANGE");
                SolumVfxRecipe previous=api.recipe();
                if(previous.sourceIdentity!=null)throw new IllegalArgumentException("SOURCE_IDENTITY_LIGHTING_EDIT_UNSUPPORTED");
                // Recipe helpers normally regenerate archetype layers. Restore the exact
                // authored system before canonical admission: lighting must not erase it.
                ok(api.applyIfRevision(api.documentRevision(),previous.withPaletteColor(r,g,b)
                    .withLightIntensity(power).withSystem(previous.system)));break;
            }
            case "layer.add":fields(c,"id");ok(api.addLayer(SolumVfxSystem.authoringLayer(required(c,"id"))));break;
            case "layer.require":fields(c,"id");layer(required(c,"id"));break;
            case "layer.remove":fields(c,"id");ok(api.removeLayer(required(c,"id")));break;
            case "layers.keep":fields(c,"ids");ok(api.retainLayers(required(c,"ids").split(",",-1),api.documentRevision()));break;
            case "layer.duplicate":fields(c,"id","new_id");ok(api.duplicateLayer(required(c,"id"),required(c,"new_id")));break;
            case "layer.size":fields(c,"id","value");ok(api.setLayerSizeSource(required(c,"id"),SolumVfxParameterSource.constant(number(c,"value"))));break;
            case "layer.enabled":fields(c,"id","enabled");ok(api.setLayerEnabled(required(c,"id"),bool(c,"enabled")));break;
            case "layer.space":fields(c,"id","space");ok(api.setLayerSpace(required(c,"id"),Space.valueOf(required(c,"space"))));break;
            case "layer.renderer":fields(c,"id","renderer");ok(api.setLayerRenderer(required(c,"id"),RendererType.valueOf(required(c,"renderer"))));break;
            case "layer.spawn":fields(c,"id","shape");ok(api.setLayerSpawnShape(required(c,"id"),SpawnShape.valueOf(required(c,"shape"))));break;
            case "layer.emission":fields(c,"id","budget","lifetime","radius");ok(api.setLayerSpawnParameters(required(c,"id"),integer(c,"budget"),number(c,"lifetime"),number(c,"radius")));break;
            case "layer.resources":fields(c,"id","mesh","mask");ok(api.setLayerResources(required(c,"id"),resource(c,"mesh"),resource(c,"mask")));break;
            case "layer.mesh":fields(c,"id","mesh");Layer meshLayer=layer(required(c,"id"));
                ok(api.setLayerResources(meshLayer.id,resource(c,"mesh"),meshLayer.maskResourceId));break;
            case "layer.texture":fields(c,"id","texture","columns","rows");ok(api.setLayerTexture(required(c,"id"),resource(c,"texture"),integer(c,"columns"),integer(c,"rows")));break;
            case "layer.baked":fields(c,"id","texture","columns","rows","frames","duration","onset","repeat","fade_in","fade_out","size");
                ok(api.addLayer(SolumVfxBakedClip.layer(required(c,"id"),resource(c,"texture"),integer(c,"columns"),integer(c,"rows"),
                    integer(c,"frames"),number(c,"duration"),number(c,"onset"),bool(c,"repeat"),number(c,"fade_in"),number(c,"fade_out"),number(c,"size"))));break;
            case "module.add":case "module.set":fields(c,"id","module_id","type","x","y","z","value");
                Module editedModule=new Module(required(c,"module_id"),ModuleType.valueOf(required(c,"type")),true,
                    SolumVfxParameterSource.constant(number(c,"x")),SolumVfxParameterSource.constant(number(c,"y")),
                    SolumVfxParameterSource.constant(number(c,"z")),SolumVfxParameterSource.constant(number(c,"value")),null,null);
                ok(op.equals("module.add")?api.addModule(required(c,"id"),editedModule)
                    :api.setModule(required(c,"id"),required(c,"module_id"),editedModule));break;
            case "module.remove":fields(c,"id","module_id");ok(api.removeModule(required(c,"id"),required(c,"module_id")));break;
            case "module.enabled":fields(c,"id","module_id","enabled");
                ok(api.setModuleEnabled(required(c,"id"),required(c,"module_id"),bool(c,"enabled")));break;
            case "module.inspect": {
                fields(c,"id","module_id");Module selected=null;
                for(Module candidate:layer(required(c,"id")).modules)
                    if(candidate.id.equals(required(c,"module_id")))selected=candidate;
                if(selected==null)throw new IllegalArgumentException("MODULE_NOT_FOUND");
                extra=",\"layer_id\":"+quote(required(c,"id"))+",\"module\":"+moduleDetail(selected);break;
            }
            case "module.move": {
                fields(c,"id","module_id","delta");int delta=integer(c,"delta");
                if(delta!=-1&&delta!=1)throw new IllegalArgumentException("MODULE_MOVE_REQUIRES_ADJACENT_STEP");
                ok(api.moveModule(required(c,"id"),required(c,"module_id"),delta));break;
            }
            case "module.source": {
                SolumVfxParameterSource source=parameterSource(c,"id","module_id","slot");
                Layer layer=layer(required(c,"id"));Module previous=null;
                for(Module candidate:layer.modules)if(candidate.id.equals(required(c,"module_id")))previous=candidate;
                if(previous==null)throw new IllegalArgumentException("MODULE_NOT_FOUND");
                String slot=required(c,"slot");
                if(!Arrays.asList("x","y","z","value").contains(slot))throw new IllegalArgumentException("MODULE_SOURCE_SLOT_UNKNOWN");
                Module next=new Module(previous.id,previous.stage,previous.type,previous.enabled,
                    slot.equals("x")?source:previous.x,slot.equals("y")?source:previous.y,
                    slot.equals("z")?source:previous.z,slot.equals("value")?source:previous.value,
                    previous.collisionMode,previous.collisionResponse);
                ok(api.setModule(layer.id,previous.id,next));break;
            }
            case "layer.size_source": {
                SolumVfxParameterSource source=parameterSource(c,"id");
                ok(api.setLayerSizeSource(required(c,"id"),source));break;
            }
            case "event.bind":fields(c,"id","event_id","trigger","action","target","threshold");
                ok(api.configureEvent(required(c,"id"),new EventBinding(required(c,"event_id"),
                    EventTrigger.valueOf(required(c,"trigger")),EventActionType.valueOf(required(c,"action")),
                    required(c,"target"),SolumVfxParameterSource.constant(number(c,"threshold")),SolumVfxWorldEffectRequest.Type.NONE)));break;
            case "material.color": {
                fields(c,"id","r","g","b","a");Layer layer=layer(required(c,"id"));
                ok(api.setLayerMaterial(layer.id,layer.material.withColorSource(SolumVfxColorSource.constant(
                    number(c,"r"),number(c,"g"),number(c,"b"),number(c,"a")))));break;
            }
            case "material.program": {
                fields(c,"id","resource");Layer layer=layer(required(c,"id"));
                String identity=resource(c,"resource");Resource descriptor=SolumVfxResourceCatalog.find(identity);
                if(descriptor==null || descriptor.materialPath!=MaterialPath.AUTHORED_FUNCTION)
                    throw new IllegalArgumentException("AUTHORED_PROGRAM_RESOURCE_REQUIRED");
                SolumVfxMaterialProgram program=SolumVfxMaterialProgram.decode(SolumVfxProjectResources.readVerified(descriptor));
                ok(api.setLayerMaterial(layer.id,layer.material.withAuthoredProgram(identity,
                    "opaque".equals(program.blend)?BlendMode.OPAQUE:"add".equals(program.blend)?BlendMode.ADDITIVE:BlendMode.ALPHA,
                    program.atlasColumns,program.atlasRows,program.atlas,
                    program.lit?LightingMode.SCENE_LIT:LightingMode.UNLIT)));break;
            }
            case "material.scalar": {
                fields(c,"id","field","value");Layer layer=layer(required(c,"id"));
                ok(api.setLayerMaterial(layer.id,layer.material.withSource(required(c,"field"),SolumVfxParameterSource.constant(number(c,"value")))));break;
            }
            case "material.source": {
                SolumVfxParameterSource source=parameterSource(c,"id","field");
                Layer layer=layer(required(c,"id"));
                ok(api.setLayerMaterial(layer.id,layer.material.withSource(required(c,"field"),source)));break;
            }
            case "material.gradient": {
                fields(c,"id","start","end");Layer layer=layer(required(c,"id"));
                double[] start=points(c,"start"),end=points(c,"end");
                if(start.length!=4||end.length!=4)throw new IllegalArgumentException("COLOR_RGBA_LENGTH");
                for(double[] rgba:new double[][]{start,end})for(int i=0;i<4;i++)
                    if(!Double.isFinite(rgba[i])||rgba[i]<0||rgba[i]>(i==3?1:64))
                        throw new IllegalArgumentException("COLOR_RGBA_RANGE");
                ok(api.setLayerMaterial(layer.id,layer.material.withColorSource(SolumVfxColorSource.gradient(
                    (float)start[0],(float)start[1],(float)start[2],(float)start[3],
                    (float)end[0],(float)end[1],(float)end[2],(float)end[3]))));break;
            }
            case "material.channel": {
                fields(c,"id","channel","resource","strength");Layer layer=layer(required(c,"id"));
                String channel=required(c,"channel"),id=resource(c,"resource");float strength=number(c,"strength");
                if(!Arrays.asList("OPACITY","EMISSIVE","ALPHA_REMAP","NORMAL","FLOW").contains(channel))
                    throw new IllegalArgumentException("MATERIAL_CHANNEL_UNSUPPORTED");
                MaterialFeatureSet f=layer.material.features;
                MaterialFeatureSet next=MaterialFeatureSet.of(
                    channel.equals("OPACITY")?id:f.opacityId,channel.equals("EMISSIVE")?id:f.emissiveId,
                    channel.equals("ALPHA_REMAP")?id:f.alphaRemapId,channel.equals("NORMAL")?id:f.normalId,
                    channel.equals("FLOW")?id:f.flowId,channel.equals("OPACITY")?strength:f.opacityStrength,
                    channel.equals("EMISSIVE")?strength:f.emissiveStrength,channel.equals("ALPHA_REMAP")?strength:f.alphaRemapStrength,
                    channel.equals("NORMAL")?strength:f.normalStrength,channel.equals("FLOW")?strength:f.flowStrength,
                    f.flowSpeedU,f.flowSpeedV).withEmissionMode(f.emissionMode);
                ok(api.setLayerMaterial(layer.id,layer.material.withMaterialFeatures(next)));break;
            }
            case "material.surface": {
                fields(c,"id","texture","columns","rows","blend","lighting","lighting_emission");
                Layer layer=layer(required(c,"id"));
                ok(api.setLayerMaterial(layer.id,layer.material.withSurfaceBinding(resource(c,"texture"),
                    integer(c,"columns"),integer(c,"rows"),BlendMode.valueOf(required(c,"blend")),
                    LightingMode.valueOf(required(c,"lighting")),number(c,"lighting_emission"))));break;
            }
            case "material.erosion": {
                fields(c,"id","mask","scale_u","scale_v","scroll_u","scroll_v","invert");
                Layer layer=layer(required(c,"id"));
                float su=number(c,"scale_u"),sv=number(c,"scale_v"),du=number(c,"scroll_u"),dv=number(c,"scroll_v");
                if(su<.01f||su>64||sv<.01f||sv>64||Math.abs(du)>8||Math.abs(dv)>8)
                    throw new IllegalArgumentException("MATERIAL_EROSION_SAMPLING_RANGE");
                MaterialDefinition m=layer.material;
                ok(api.setLayerMaterial(layer.id,m.withContract(m.atlasPlayback,resource(c,"mask"),
                    su,sv,du,dv,bool(c,"invert"))));break;
            }
            case "material.emission_mode": {
                fields(c,"id","mode");Layer layer=layer(required(c,"id"));
                ok(api.setLayerMaterial(layer.id,layer.material.withMaterialFeatures(
                    layer.material.features.withEmissionMode(EmissionRampMode.valueOf(required(c,"mode"))))));break;
            }
            case "material.flow_velocity": {
                fields(c,"id","u","v");Layer layer=layer(required(c,"id"));MaterialFeatureSet f=layer.material.features;
                MaterialFeatureSet next=MaterialFeatureSet.of(f.opacityId,f.emissiveId,f.alphaRemapId,f.normalId,f.flowId,
                    f.opacityStrength,f.emissiveStrength,f.alphaRemapStrength,f.normalStrength,f.flowStrength,
                    number(c,"u"),number(c,"v")).withEmissionMode(f.emissionMode);
                ok(api.setLayerMaterial(layer.id,layer.material.withMaterialFeatures(next)));break;
            }
            case "gesture": {
                fields(c,"id","target","curve_id","x","y","min","max","smoothing","max_deviation");
                ok(api.setLayerGesture(required(c,"id"),SolumVfxAuthoringApi.CurveTarget.valueOf(required(c,"target")),required(c,"curve_id"),
                    points(c,"x"),points(c,"y"),SolumVfxGestureCurve.Mapping.normalized(number(c,"min"),number(c,"max")),
                    number(c,"smoothing"),number(c,"max_deviation"),api.documentRevision()));break;
            }
            case "resource.texture": {
                fields(c,"path","alias","data","wrap");if(scope!=null||resources.size()>=32)throw new IllegalArgumentException("RESOURCES_PREPARE_BEFORE_PACK_OPEN_MAX32");
                String alias=required(c,"alias");if(aliases.containsKey(alias))throw new IllegalArgumentException("RESOURCE_ALIAS_DUPLICATE");
                boolean data=bool(c,"data");Path file=path(c,"path",true);
                Resource texture=SolumVfxProjectResources.texture(root,root.relativize(file).toString(),alias,
                    data?MaterialPath.NONE:MaterialPath.EMISSIVE_ADDITIVE,data?ColorSpace.LINEAR_DATA:ColorSpace.SRGB_COLOR,
                    data?AlphaSemantic.DATA_MASK:AlphaSemantic.STRAIGHT_OPACITY,
                    c.containsKey("wrap")?Wrap.valueOf(required(c,"wrap")):Wrap.CLAMP);
                resources.add(texture);resources.add(SolumVfxProjectResources.maskView(texture));aliases.put(alias,texture.id);
                extra=",\"resource_id\":"+quote(texture.id);break;
            }
            case "resource.mesh": {
                fields(c,"path","alias","max_vertices","max_indices","basis");
                if(scope!=null||resources.size()>=32)throw new IllegalArgumentException("RESOURCES_PREPARE_BEFORE_PACK_OPEN_MAX32");
                String alias=required(c,"alias");if(aliases.containsKey(alias))throw new IllegalArgumentException("RESOURCE_ALIAS_DUPLICATE");
                Path file=path(c,"path",true);
                Resource mesh=SolumVfxProjectResources.mesh(root,root.relativize(file).toString(),alias,
                    integer(c,"max_vertices"),integer(c,"max_indices"),MeshCoordinateBasis.valueOf(required(c,"basis")));
                resources.add(mesh);aliases.put(alias,mesh.id);extra=",\"resource_id\":"+quote(mesh.id);break;
            }
            case "resource.material": {
                fields(c,"path","alias");
                if(scope!=null||resources.size()>=32)throw new IllegalArgumentException("RESOURCES_PREPARE_BEFORE_PACK_OPEN_MAX32");
                String alias=required(c,"alias");if(aliases.containsKey(alias))throw new IllegalArgumentException("RESOURCE_ALIAS_DUPLICATE");
                Path file=path(c,"path",true);
                Resource material=SolumVfxMaterialProgram.prepare(root,root.relativize(file).toString(),alias);
                resources.add(material);aliases.put(alias,material.id);extra=",\"resource_id\":"+quote(material.id);break;
            }
            case "resources.save":fields(c,"path","provenance");SolumVfxResourceManifest.save(root,path(c,"path",false),
                resources.toArray(new Resource[0]),required(c,"provenance"));break;
            case "pack.open":fields(c,"path");if(scope!=null)throw new IllegalArgumentException("ONE_RESOURCE_SCOPE_PER_BATCH");
                SolumVfxResourceManifest.Pack loadedPack=SolumVfxResourceManifest.load(root,path(c,"path",true));
                scope=loadedPack.activate();resources.clear();Collections.addAll(resources,loadedPack.resources());break;
            case "pack.inventory": {
                fields(c,"path");
                SolumVfxResourceManifest.Pack pack=SolumVfxResourceManifest.load(root,path(c,"path",true));
                StringBuilder inventory=new StringBuilder(",\"resources\":[");boolean first=true;
                for(Resource r:pack.resources()) {
                    // Native manifest owner has already verified metadata,
                    // payload hashes, types and material dependency closure.
                    if(!first)inventory.append(',');first=false;
                    inventory.append("{\"id\":").append(quote(r.id)).append(",\"type\":").append(quote(r.type.name()))
                        .append(",\"path\":").append(quote(r.packagedPath.substring("project:".length())))
                        .append(",\"sha256\":").append(quote(r.sha256)).append(",\"bytes\":").append(r.byteLength).append('}');
                }
                extra=inventory.append(']').toString();break;
            }
            case "save":fields(c,"path");ok(api.saveToFile(path(c,"path",false),api.documentRevision()));break;
            case "load":fields(c,"path");ok(api.loadFromFile(path(c,"path",true),api.documentRevision()));break;
            case "undo":fields(c);ok(api.undo());break;
            case "redo":fields(c);ok(api.redo());break;
            case "export":fields(c);extra=",\"document\":"+quote(api.exportDocument());break;
            case "inspect":fields(c);extra=inspection();break;
            case "dependencies":fields(c);extra=dependencies();break;
            case "capabilities":fields(c);extra=",\"capability_id\":"+quote(SolumVfxRecipeCompiler.CAPABILITY_ID)
                +",\"material_emission_modes\":[\"SCALAR\",\"DENSITY_RGB\"]"
                +",\"material_flow_velocity\":{\"units\":\"uv_per_second\",\"min\":-8,\"max\":8}"
                +",\"parameter_source_commands\":[\"module.source\",\"material.source\",\"layer.size_source\"]"
                +",\"module_stack_commands\":[\"module.add\",\"module.set\",\"module.remove\",\"module.enabled\",\"module.move\",\"module.source\",\"module.inspect\"]"
                +",\"parameter_source_kinds\":[\"CONSTANT\",\"RANDOM_RANGE\",\"CURVE_OVER_LIFETIME\",\"NOISE\",\"SIMPLE_FORMULA\"]"
                +",\"color_gradient\":true"
                +",\"construction_fresh\":{\"command\":\"construction.fresh\",\"requires\":[\"verified_pack\",\"expected_revision\",\"native_library\"],\"scope\":\"COMPLETE_COLD_COEFFICIENT_IMPORT_NOT_VISUAL_APPROVAL\"}"
                +",\"shared_point_light\":{\"command\":\"lighting.configure\",\"color_space\":\"linear_rgb_0_1\",\"base_intensity_range\":[0,4000],\"layer_envelope\":\"material.emissive_times_opacity\",\"selection\":\"strongest_layer_single_existing_light\"}"
                +",\"material_erosion\":{\"scale_min\":0.01,\"scale_max\":64,\"scroll_abs_max\":8}"
                +",\"material_surface_binding\":\"ATOMIC_TEXTURE_BLEND_LIGHTING_PRESERVE_OTHER_FIELDS\""
                +",\"scope\":\"NATIVE_AUTHORING_NOT_FULL_NIAGARA\",\"not_implemented_hooks\":[\"VOLUME\",\"DISTORTION\",\"MESH_VOLUME_SDF\",\"SOFT_PARTICLE\"],\"runtime_visual_status\":\"NOT_RUN\"";break;
            case "validate":fields(c);SolumVfxRecipeCompiler.Result validation=new SolumVfxRecipeCompiler().compile(api.recipe());
                if(!validation.accepted())throw new IllegalArgumentException(validation.reason);
                extra=",\"runtime_visual_status\":\"NOT_RUN\"";break;
            default:throw new IllegalArgumentException("COMMAND_OPERATION_UNSUPPORTED");
        }
        return "{\"status\":\"PASS\",\"op\":"+quote(op)+",\"document_revision\":"+api.documentRevision()+extra+"}";
    }

    private String inspection() {
        StringBuilder out=new StringBuilder(",\"undo_depth\":"+api.undoDepth()+",\"redo_depth\":"+api.redoDepth()+",\"layers\":[");
        Layer[] layers=api.recipe().system.layers;
        for(int i=0;i<layers.length;i++) {
            Layer layer=layers[i];if(i>0)out.append(',');
            out.append("{\"id\":").append(quote(layer.id)).append(",\"renderer\":").append(quote(layer.renderer.name()))
                .append(",\"enabled\":").append(layer.enabled).append(",\"modules\":").append(layer.modules.length)
                .append(",\"module_stack\":").append(moduleStack(layer))
                .append(",\"texture\":").append(quote(layer.material.textureId))
                .append(",\"material\":{\"features\":").append(layer.material.features.toCanonicalJson())
                .append(",\"erosionMask\":").append(quote(layer.material.erosionMaskId))
                .append(",\"dissolve_kind\":").append(quote(layer.material.dissolve.kind.name()))
                .append(",\"dissolve_constant\":").append(layer.material.dissolve.a).append('}')
                .append(",\"material_binding_state\":").append(materialBindingState(layer)).append('}');
        }
        return out.append("] ,\"document_sha256\":").append(quote(SolumVfxProjectResources.sha256(api.exportDocument().getBytes(StandardCharsets.UTF_8)))).toString();
    }

    /** Ordered canonical metadata for an editor; values still belong to the document. */
    private static String moduleStack(Layer layer) {
        StringBuilder out=new StringBuilder("[");
        for(int i=0;i<layer.modules.length;i++) {
            Module m=layer.modules[i];if(i>0)out.append(',');
            out.append("{\"id\":").append(quote(m.id)).append(",\"stage\":").append(quote(m.stage.name()))
                .append(",\"type\":").append(quote(m.type.name())).append(",\"enabled\":").append(m.enabled)
                .append(",\"source_kinds\":{\"x\":").append(quote(m.x.kind.name()))
                .append(",\"y\":").append(quote(m.y.kind.name())).append(",\"z\":").append(quote(m.z.kind.name()))
                .append(",\"value\":").append(quote(m.value.kind.name())).append("}}");
        }
        return out.append(']').toString();
    }

    private static String moduleDetail(Module m) {
        return "{\"id\":"+quote(m.id)+",\"stage\":"+quote(m.stage.name())
            +",\"type\":"+quote(m.type.name())+",\"enabled\":"+m.enabled
            +",\"collision\":"+quote(m.collisionMode.name())+",\"response\":"+quote(m.collisionResponse.name())
            +",\"sources\":{\"x\":"+sourceDetail(m.x)+",\"y\":"+sourceDetail(m.y)
            +",\"z\":"+sourceDetail(m.z)+",\"value\":"+sourceDetail(m.value)+"}}";
    }

    /** Exact cold descriptors for selected modules only, never per-frame world telemetry. */
    private static String sourceDetail(SolumVfxParameterSource s) {
        String fields="\"kind\":"+quote(s.kind.name());String command=null,reason="SOURCE_COMMAND_UNSUPPORTED";
        switch(s.kind) {
            case CONSTANT:command=fields+",\"value\":"+Float.toString(s.a);break;
            case RANDOM_RANGE:command=fields+",\"min\":"+Float.toString(s.a)+",\"max\":"+Float.toString(s.b);break;
            case NOISE:command=fields+",\"min\":"+Float.toString(s.a)+",\"max\":"+Float.toString(s.b)
                +",\"frequency\":"+Float.toString(s.c);break;
            case SIMPLE_FORMULA:
                if(s.c<0){reason="SOURCE_COMMAND_LAYOUT_UNSUPPORTED";break;}
                command=fields+",\"formula\":"+quote(s.formula.name())
                +",\"scale\":"+Float.toString(s.a)+",\"bias\":"+Float.toString(s.b)
                +",\"frequency\":"+Float.toString(s.c);break;
            case CURVE_OVER_LIFETIME: {
                SolumCurveAssetV1 curve=s.documentCurve();reason="CURVE_COMMAND_LAYOUT_UNSUPPORTED";
                if(curve==null||curve.keys.size()<2||curve.keys.size()>256)break;
                SolumCurveAssetV1.Interpolation interpolation=curve.keys.get(0).interpolation;
                boolean representable=curve.keys.get(0).time==0&&curve.keys.get(curve.keys.size()-1).time==1;
                StringBuilder times=new StringBuilder("["),values=new StringBuilder("["),arrive=new StringBuilder("["),leave=new StringBuilder("[");
                for(int i=0;i<curve.keys.size();i++) {
                    SolumCurveAssetV1.Key k=curve.keys.get(i);
                    representable &= k.interpolation==interpolation&&k.time>=0&&k.time<=1;
                    representable &= Float.isFinite((float)k.value)&&Float.isFinite((float)k.arriveTangent)&&Float.isFinite((float)k.leaveTangent);
                    if(interpolation!=SolumCurveAssetV1.Interpolation.CUBIC)
                        representable &= k.arriveTangent==0&&k.leaveTangent==0;
                    if(i>0){times.append(',');values.append(',');arrive.append(',');leave.append(',');}
                    times.append(Double.toString(k.time));values.append(Double.toString(k.value));
                    arrive.append(Double.toString(k.arriveTangent));leave.append(Double.toString(k.leaveTangent));
                }
                if(representable) {
                    command=fields+",\"times\":"+times.append(']')+",\"values\":"+values.append(']')
                        +",\"interpolation\":"+quote(interpolation.name());
                    if(interpolation==SolumCurveAssetV1.Interpolation.CUBIC)
                        command+=",\"arrive\":"+arrive.append(']')+",\"leave\":"+leave.append(']');
                }
                break;
            }
            default:break;
        }
        String result="{"+fields+",\"formula\":"+quote(s.formula.name())+",\"input\":"+quote(s.inputId)+",\"editable\":"+(command!=null)
            +",\"float_values\":["+Float.toString(s.a)+","+Float.toString(s.b)+","+Float.toString(s.c)+","+Float.toString(s.d)+"]";
        if(s.documentCurve()!=null)result+=",\"curve_asset\":"+quote(s.documentCurve().serialize());
        if(s.kind==SolumVfxParameterSource.Kind.NATIVE_CURVE_LOOKUP)result+=",\"native_lookup\":"+s.toCanonicalJson();
        if(command!=null)result+=",\"command\":{"+command+"}";
        else result+=",\"reason\":"+quote(reason);
        return result+"}";
    }

    /** Cold configuration facts, not a promise of visibility or GPU execution. */
    private static String materialBindingState(Layer layer) {
        MaterialDefinition material=layer.material;
        MaterialFeatureSet f=material.features;
        String flow="none".equals(f.flowId)?"FLOW_DISABLED":f.flowStrength<=0
            ?"FLOW_WEIGHT_ZERO":f.flowSpeedU==0&&f.flowSpeedV==0?"FLOW_STATIC_DISTORTION":"FLOW_TIME_DEPENDENT";
        String erosion="none".equals(material.erosionMaskId)?"EROSION_DISABLED"
            :material.dissolve.kind!=SolumVfxParameterSource.Kind.CONSTANT?"EROSION_DYNAMIC_THRESHOLD"
            :material.dissolve.a<=0?"EROSION_BYPASSED_THRESHOLD_ZERO"
            :material.dissolve.a>=1?"EROSION_FULLY_DISSOLVED":"EROSION_NONZERO_THRESHOLD";
        String colorOwner="MATERIAL_COLOR_SOURCE";
        for(Module module:layer.modules)if(module.enabled&&module.type==ModuleType.COLOR_OVER_LIFETIME) {
            colorOwner="COLOR_MODULE_OVERRIDES_MATERIAL";break;
        }
        return "{\"scope\":\"CONFIGURATION_NOT_GPU_PROOF\",\"flow\":"+quote(flow)
            +",\"erosion\":"+quote(erosion)+",\"color_owner\":"+quote(colorOwner)+"}";
    }

    private Layer layer(String id) {
        for(Layer layer:api.recipe().system.layers)if(layer.id.equals(id))return layer;
        throw new IllegalArgumentException("LAYER_NOT_FOUND");
    }
    private String dependencies() throws Exception {
        LinkedHashSet<String> ids=new LinkedHashSet<>();
        for(Layer layer:api.recipe().system.layers) {
            MaterialDefinition m=layer.material;MaterialFeatureSet f=m.features;
            Collections.addAll(ids,layer.meshResourceId,layer.maskResourceId,m.textureId,m.dissolveMaskId,m.erosionMaskId,
                f.opacityId,f.emissiveId,f.alphaRemapId,f.normalId,f.flowId);
            Resource program=SolumVfxResourceCatalog.authoredMaterial(m);
            if(program!=null) {
                ids.add(program.id);
                Collections.addAll(ids,SolumVfxMaterialProgram.decode(SolumVfxProjectResources.readVerified(program)).textureIds);
            }
        }
        StringBuilder out=new StringBuilder(",\"resources\":[");boolean first=true;
        for(String id:ids) {
            if(id==null||id.equals("none"))continue;
            Resource r=SolumVfxResourceCatalog.find(id);
            if(r==null)throw new IllegalArgumentException("DEPENDENCY_RESOURCE_NOT_FOUND_"+id);
            if(!first)out.append(',');first=false;
            out.append("{\"id\":").append(quote(r.id)).append(",\"type\":").append(quote(r.type.name()))
                .append(",\"packaged_path\":").append(quote(r.packagedPath)).append(",\"bytes\":").append(r.byteLength)
                .append(",\"sha256\":").append(quote(r.sha256)).append(",\"storage\":")
                .append(quote(r.projectFile!=null?"PROJECT_FILE":r.packagedPath.startsWith("procedural:")?"PROCEDURAL":"PACKAGED"))
                .append('}');
        }
        return out.append(']').toString();
    }
    private void ok(boolean result) {if(!result)throw new IllegalArgumentException(api.status());}
    private String rejected(String op,String reason) {
        return "{\"status\":\"REJECTED\",\"op\":"+quote(op)+",\"document_revision\":"+api.documentRevision()
            +",\"OWNER\":\"VFX_AUTHORING_CLI\",\"REASON_CODE\":"+quote(reason)
            +",\"INPUT_STATE\":\"SINGLE_COMMAND\",\"EXPECTED\":\"CANONICAL_ATOMIC_COMMAND\",\"ACTUAL\":\"NOT_APPLIED\",\"ACTION_TAKEN\":\"KEEP_PRIOR_DOCUMENT_CONTINUE_INDEPENDENT_COMMANDS\"}";
    }
    private Path path(Map<String,String> c,String key,boolean exists)throws IOException {
        Path relative=Paths.get(required(c,key));if(relative.isAbsolute())throw new IllegalArgumentException("PROJECT_RELATIVE_PATH_REQUIRED");
        Path result=root.resolve(relative).normalize();
        if(!result.startsWith(root))throw new IllegalArgumentException("PROJECT_PATH_ESCAPE");
        Path ancestor=result;while(!Files.exists(ancestor,LinkOption.NOFOLLOW_LINKS))ancestor=ancestor.getParent();
        if(!ancestor.toRealPath().startsWith(root))throw new IllegalArgumentException("PROJECT_SYMLINK_ESCAPE");
        if(exists&&!Files.isRegularFile(result))throw new IllegalArgumentException("PROJECT_FILE_MISSING");
        return result;
    }
    private String resource(Map<String,String> c,String key) {
        String id=required(c,key);if(!id.startsWith("@"))return id;
        String actual=aliases.get(id.substring(1));if(actual==null)throw new IllegalArgumentException("RESOURCE_ALIAS_UNKNOWN");return actual;
    }
    private static void fields(Map<String,String> values,String...allowed) {
        HashSet<String> names=new HashSet<>(Arrays.asList(allowed));names.add("op");names.add("expected_revision");
        if(!names.containsAll(values.keySet()))throw new IllegalArgumentException("COMMAND_UNKNOWN_FIELD");
    }
    private static String required(Map<String,String> values,String key) {
        String value=values.get(key);if(value==null||value.isEmpty())throw new IllegalArgumentException("COMMAND_FIELD_MISSING_"+key);return value;
    }
    private static float number(Map<String,String> c,String key) {
        float value=Float.parseFloat(required(c,key));if(!Float.isFinite(value))throw new IllegalArgumentException("COMMAND_NUMBER_NONFINITE");return value;
    }
    /** Cold transport only: existing immutable sources own all sampling math and persistence. */
    private static SolumVfxParameterSource parameterSource(Map<String,String> c,String...targetFields) {
        String kind=required(c,"kind");ArrayList<String> allowed=new ArrayList<>(Arrays.asList(targetFields));
        allowed.add("kind");
        switch(kind) {
            case "CONSTANT":allowed.add("value");break;
            case "RANDOM_RANGE":allowed.addAll(Arrays.asList("min","max"));break;
            case "NOISE":allowed.addAll(Arrays.asList("min","max","frequency"));break;
            case "SIMPLE_FORMULA":allowed.addAll(Arrays.asList("formula","scale","bias","frequency"));break;
            case "CURVE_OVER_LIFETIME":allowed.addAll(Arrays.asList("times","values","interpolation","arrive","leave"));break;
            default:throw new IllegalArgumentException("PARAMETER_SOURCE_KIND_UNSUPPORTED");
        }
        fields(c,allowed.toArray(new String[0]));
        if(kind.equals("CONSTANT"))return SolumVfxParameterSource.constant(number(c,"value"));
        if(kind.equals("CURVE_OVER_LIFETIME"))return SolumVfxParameterSource.curve(authoredCurve(c));
        if(kind.equals("SIMPLE_FORMULA")) {
            float frequency=number(c,"frequency");
            if(frequency<0)throw new IllegalArgumentException("PARAMETER_SOURCE_FREQUENCY_NEGATIVE");
            return SolumVfxParameterSource.formula(SolumVfxParameterSource.Formula.valueOf(required(c,"formula")),
                number(c,"scale"),number(c,"bias"),frequency);
        }
        float minimum=number(c,"min"),maximum=number(c,"max");
        if(minimum>maximum)throw new IllegalArgumentException("PARAMETER_SOURCE_RANGE_REVERSED");
        if(kind.equals("RANDOM_RANGE"))return SolumVfxParameterSource.randomRange(minimum,maximum);
        float frequency=number(c,"frequency");
        if(frequency<0)throw new IllegalArgumentException("PARAMETER_SOURCE_FREQUENCY_NEGATIVE");
        return SolumVfxParameterSource.noise(minimum,maximum,frequency);
    }
    private static SolumCurveAssetV1 authoredCurve(Map<String,String> c) {
        double[] times=points(c,"times"),values=points(c,"values");
        if(times.length!=values.length||times[0]!=0||times[times.length-1]!=1)
            throw new IllegalArgumentException("PARAMETER_CURVE_NORMALIZED_DOMAIN_OR_LENGTH");
        SolumCurveAssetV1.Interpolation interpolation=SolumCurveAssetV1.Interpolation.valueOf(c.getOrDefault("interpolation","LINEAR"));
        boolean tangents=c.containsKey("arrive")||c.containsKey("leave");
        if(tangents&&(!c.containsKey("arrive")||!c.containsKey("leave"))
                ||interpolation==SolumCurveAssetV1.Interpolation.CUBIC&&!tangents)
            throw new IllegalArgumentException("PARAMETER_CURVE_TANGENTS_REQUIRED");
        if(tangents&&interpolation!=SolumCurveAssetV1.Interpolation.CUBIC)
            throw new IllegalArgumentException("PARAMETER_CURVE_TANGENTS_UNUSED");
        double[] arrive=tangents?points(c,"arrive"):new double[times.length];
        double[] leave=tangents?points(c,"leave"):new double[times.length];
        if(arrive.length!=times.length||leave.length!=times.length)
            throw new IllegalArgumentException("PARAMETER_CURVE_TANGENT_LENGTH");
        ArrayList<SolumCurveAssetV1.Key> keys=new ArrayList<>();
        for(int i=0;i<times.length;i++) {
            if(!Double.isFinite(times[i])||times[i]<0||times[i]>1||!Double.isFinite(values[i])
                    ||!Float.isFinite((float)values[i])||!Double.isFinite(arrive[i])||!Double.isFinite(leave[i])
                    ||!Float.isFinite((float)arrive[i])||!Float.isFinite((float)leave[i]))
                throw new IllegalArgumentException("PARAMETER_CURVE_KEY_NONFINITE_OR_RANGE");
            keys.add(new SolumCurveAssetV1.Key(times[i],values[i],arrive[i],leave[i],interpolation));
        }
        SolumCurveAssetV1 curve=new SolumCurveAssetV1("vfx.authored.parameter",1,keys);
        if(!SolumVfxGestureCurve.finiteNormalized(curve))
            throw new IllegalArgumentException("PARAMETER_CURVE_INTERIOR_OVERFLOW");
        return curve;
    }
    private static int integer(Map<String,String> c,String key) {return Integer.parseInt(required(c,key));}
    private static boolean bool(Map<String,String> c,String key) {
        String value=required(c,key);if(!value.equals("true")&&!value.equals("false"))throw new IllegalArgumentException("COMMAND_BOOLEAN_INVALID");return value.equals("true");
    }
    private static double[] points(Map<String,String> c,String key) {
        String[] values=required(c,key).split(",",-1);if(values.length<2||values.length>256)throw new IllegalArgumentException("COMMAND_POINTS_BUDGET");
        double[] out=new double[values.length];for(int i=0;i<out.length;i++)out[i]=Double.parseDouble(values[i]);return out;
    }
    private static String quote(String text) {
        if(text==null)return "null";
        StringBuilder out=new StringBuilder("\"");
        for(int i=0;i<text.length();i++) {
            char c=text.charAt(i);if(c=='"'||c=='\\')out.append('\\').append(c);
            else if(c<32)out.append(String.format(Locale.ROOT,"\\u%04x",(int)c));else out.append(c);
        }
        return out.append('"').toString();
    }
}
