package com.solum.engine.vfx;

import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import java.util.ArrayList;
import org.json.JSONArray;
import org.json.JSONObject;

/** Data-only importer adapter into existing canonical VFX execution owners.
 *
 * <p>Owner flow: verified source packet -> ownerTimelineWithScalarActions ->
 * current actor-instance material/property/continuation bridge. Caller controls
 * Play/Stop and supplies the source component delta; this adapter does not launch
 * an actor at t=0. Particle flow remains separate: birthProgram/nativeCurveLookup
 * require their own selected stage/receiver/current inputs.</p>
 *
 * <p>Neither authoring UI nor this translator owns physics or gameplay mutations.
 * World reactions use SolumVfxWorldEffectSink and the authoritative world's guards.
 * Host execution of a port does not certify a renderer/material/world consumer.</p>
 */
public final class SolumVfxImportedSemanticAdapter {
    /** Cold source metadata bridge. Current console/scalability values must be
     * supplied by the renderer owner; serialized asset defaults do not prove them. */
    static SolumVfxSourceRibbonProfile sourceRibbonProfile(JSONObject profile,
            JSONObject controls,String owner) throws org.json.JSONException {
        if(profile==null || !"solum.source-ribbon-profile/v1".equals(profile.getString("schema"))
                || !"PLANE".equals(profile.getString("shape"))
                || !"SCREEN".equals(profile.getString("facing"))
                || profile.getInt("width_segments")!=1 || !profile.getBoolean("disable_backface_culling"))
            throw new IllegalArgumentException("imported_source_ribbon_profile_unsupported");
        if(controls==null || !"solum.source-ribbon-runtime-controls/v1".equals(controls.getString("schema")))
            throw new IllegalArgumentException("imported_source_ribbon_current_runtime_controls_required");
        SolumVfxSourceRibbonProfile.Tessellation mode=SolumVfxSourceRibbonProfile.Tessellation.valueOf(
            profile.getString("tessellation_mode").toUpperCase(java.util.Locale.ROOT));
        int maximum=controls.getInt("maximum_factor");
        float angle=(float)controls.getDouble("minimum_angle_radians");
        float screen=(float)controls.getDouble("screen_percentage");
        boolean constant=false;
        if(mode==SolumVfxSourceRibbonProfile.Tessellation.CUSTOM) {
            maximum=Math.min(maximum,profile.getInt("custom_factor"));
            angle=(float)profile.getDouble("custom_min_angle_radians");
            constant=profile.getBoolean("custom_constant");
            if(constant || !profile.getBoolean("custom_screen"))screen=0;
        }
        JSONObject uv=profile.getJSONObject("uv0");
        JSONArray scale=uv.getJSONArray("scale"),offset=uv.getJSONArray("offset");
        if(scale.length()!=2 || offset.length()!=2 || uv.getBoolean("override_u") || uv.getBoolean("override_v"))
            throw new IllegalArgumentException("imported_source_ribbon_uv_profile_unsupported");
        return new SolumVfxSourceRibbonProfile(owner,
            SolumVfxBirthProgram.Field.source(profile.getString("sort_key")),
            profile.getBoolean("full_ids"),profile.getBoolean("has_twist"),false,mode,
            (float)profile.getDouble("curve_tension"),(float)controls.getDouble("minimum_segment_cm"),
            maximum,angle,screen,constant,controls.getBoolean("tessellation_enabled"),
            uv.getInt("distribution"),(float)uv.getDouble("tiling_length_cm"),
            (float)scale.getDouble(0),(float)scale.getDouble(1),(float)offset.getDouble(0),(float)offset.getDouble(1),
            uv.getBoolean("leading_smooth"),uv.getBoolean("trailing_smooth"),
            (float)controls.getDouble("minimum_displacement_error_cm"));
    }
    /** Prepared control data only. Native component identity and current world
     * publishers are supplied by the existing component owner at binding time. */
    public static final class SourceControllerBundle {
        private final String[] order;
        private final SolumVfxBirthProgram[] system,initialSystem;
        private final SolumVfxBirthProgram[][] emitters,initialEmitters;
        private SourceControllerBundle(String[] order,SolumVfxBirthProgram[] system,
                SolumVfxBirthProgram[] initialSystem,SolumVfxBirthProgram[][] emitters,
                SolumVfxBirthProgram[][] initialEmitters) {
            this.order=order;this.system=system;this.initialSystem=initialSystem;
            this.emitters=emitters;this.initialEmitters=initialEmitters;
        }
        public int emitterCount(){return order.length;}
        public void validateCurrentBindings(SolumVfxRuntime.SourceEmitterStep.CurrentInputs systemInputs,
                SolumVfxRuntime.SourceEmitterStep.CurrentInputs[] emitterInputs) {
            if(emitterInputs==null || emitterInputs.length!=order.length)
                throw new IllegalArgumentException("imported_source_control_publishers_shape");
            new SolumVfxRuntime.SourceSystemStep(1,system,initialSystem,systemInputs);
            for(int i=0;i<order.length;i++)
                new SolumVfxRuntime.SourceEmitterStep(1,emitters[i],initialEmitters[i],emitterInputs[i]);
        }
        public void bindTo(SolumFilamentVfxComponentTree.SourceComponent component,
                SolumVfxRuntime.SourceEmitterStep.CurrentInputs systemInputs,
                SolumVfxRuntime.SourceEmitterStep.CurrentInputs[] emitterInputs) {
            if(component==null)throw new IllegalArgumentException("imported_source_control_component_missing");
            component.bindSourceControllerBundle(order,system,initialSystem,systemInputs,
                emitters,initialEmitters,emitterInputs);
        }
    }

    /** Parse once outside the frame loop, retaining original enabled handle
     * order and strict per-module source/version validation. No renderer admission. */
    public static SourceControllerBundle sourceControllerBundle(JSONObject packet,
            JSONObject source) throws Exception {
        if(!"solum.source-component-runtime-bundle/v1".equals(packet.getString("schema"))
                || !source.getJSONObject("source").getString("sha256").equals(
                    packet.getJSONObject("source").getString("sha256")))
            throw new IllegalArgumentException("imported_source_control_bundle_identity");
        JSONArray savedOrder=packet.getJSONArray("emitter_binding_order");
        if(savedOrder.length()<1 || savedOrder.length()>32)
            throw new IllegalArgumentException("imported_source_control_bundle_budget");
        String[] order=new String[savedOrder.length()];
        for(int i=0;i<order.length;i++) {
            order[i]=savedOrder.getString(i);
            for(int j=0;j<i;j++)if(order[j].equals(order[i]))
                throw new IllegalArgumentException("imported_source_control_bundle_duplicate");
        }
        JSONArray systems=source.getJSONArray("systems");
        if(systems.length()!=1)throw new IllegalArgumentException("imported_source_control_bundle_system_count");
        JSONArray handles=systems.getJSONObject(0).getJSONArray("emitters");
        int originalEnabled=0;
        for(int i=0;i<handles.length();i++) {
            JSONObject handle=handles.getJSONObject(i);
            if(!handle.getBoolean("enabled"))continue;
            originalEnabled++;
            String identity=handle.getJSONObject("emitter").getString("object");
            int matches=0;
            for(String emitter:order)if(identity.equals(emitter))matches++;
            if(matches!=1)throw new IllegalArgumentException("imported_source_control_bundle_saved_handle_missing");
        }
        if(originalEnabled!=order.length)
            throw new IllegalArgumentException("imported_source_control_bundle_saved_coverage");
        JSONArray calls=packet.getJSONObject("source_system_dispatch").getJSONArray("calls");
        int enabled=0;
        for(int i=0;i<calls.length();i++) {
            JSONObject call=calls.getJSONObject(i);
            if("EMITTER".equals(call.getString("kind")) && call.getBoolean("enabled")) {
                if(enabled>=order.length || !order[enabled++].equals(call.getString("emitter")))
                    throw new IllegalArgumentException("imported_source_control_bundle_order");
            }
        }
        if(enabled!=order.length)
            throw new IllegalArgumentException("imported_source_control_bundle_coverage");
        JSONObject graphs=packet.getJSONObject("controller_module_graphs"),
            system=packet.getJSONObject("system"),controllers=packet.getJSONObject("emitters");
        SolumVfxBirthProgram[][] emitters=new SolumVfxBirthProgram[order.length][],
            initialEmitters=new SolumVfxBirthProgram[order.length][];
        for(int i=0;i<order.length;i++) {
            JSONObject controller=controllers.getJSONObject(order[i]);
            emitters[i]=sourceControlPrograms(controller,"programs",source,graphs,order[i]);
            initialEmitters[i]=sourceControlPrograms(controller,"initial_programs",source,graphs,order[i]);
        }
        return new SourceControllerBundle(order,sourceControlPrograms(system,"programs",source,graphs,null),
            sourceControlPrograms(system,"initial_programs",source,graphs,null),emitters,initialEmitters);
    }
    private static SolumVfxBirthProgram[] sourceControlPrograms(JSONObject controller,String phase,
            JSONObject source,JSONObject graphs,String emitter) throws Exception {
        JSONArray programs=controller.getJSONArray(phase);
        if(programs.length()<1 || programs.length()>32)
            throw new IllegalArgumentException("imported_source_control_program_budget");
        SolumVfxBirthProgram[] parsed=new SolumVfxBirthProgram[programs.length()];
        for(int i=0;i<parsed.length;i++) {
            JSONObject p=programs.getJSONObject(i);
            JSONObject graph=graphs.getJSONObject(p.getString("source_module_identity")+"|"+p.getString("source_version"));
            parsed[i]=emitter==null ? sourceSystemStateResidual(p,source,graph)
                : sourceEmissionResidual(p,source,graph,emitter);
        }
        return parsed;
    }
    /** Immutable source compiler handoff, never State.has-derived validity.
     * Current packet only certifies particle-source indexed consumers. Host
     * bindings and sprite transport are deliberately separate contracts. */
    public static SolumVfxBirthProgram.RendererMaterialBindings sourceRendererMaterialBindings(
            JSONObject source,String sourceOwner) throws org.json.JSONException {
        if(!"solum.vfx-source-renderer-material/v1".equals(source.getString("schema"))
                || !"5.1.1".equals(source.getString("source_version"))
                || !"SOLUM_INDEXED39_BANKS0123_RANDOM_MASK_V1".equals(source.getString("stream_contract"))
                || !"PARTICLE_BINDINGS_EXCLUDE_HOST_STORE".equals(source.getString("host_policy"))
                || !"NATIVE_DEFAULT_VEC4_AND_CURRENT_COMPILED_HLSL_SCALAR".equals(source.getString("value_type_proof"))
                || !source.getString("source_capture_sha256").matches("[0-9a-f]{64}"))
            throw new IllegalArgumentException("source_renderer_material_provenance_or_stream_invalid");
        String renderer=source.getString("source_renderer"),emitter=source.getString("source_emitter");
        int separator=renderer.indexOf(':');
        String normalized=separator<0?renderer:renderer.substring(0,separator)+"."+renderer.substring(separator+1);
        if(!renderer.startsWith(emitter+".") || sourceOwner==null
                || !(sourceOwner.equals(renderer)||sourceOwner.equals(normalized)))
            throw new IllegalArgumentException("source_renderer_material_owner_mismatch");
        Object rawMask=source.get("compiled_mask");
        if(!(rawMask instanceof Integer || rawMask instanceof Long)
                || ((Number)rawMask).longValue()<0 || ((Number)rawMask).longValue()>15)
            throw new IllegalArgumentException("source_renderer_material_mask_invalid");
        int mask=((Number)rawMask).intValue();
        JSONArray banks=source.getJSONArray("bank_fields"),defaults=source.getJSONArray("source_vf_defaults"),
            programs=source.getJSONArray("source_programs");
        if(banks.length()!=4 || defaults.length()!=17 || programs.length()<1 || programs.length()>2)
            throw new IllegalArgumentException("source_renderer_material_input_shape_invalid");
        for(int i=0;i<programs.length();i++) {
            JSONObject program=programs.getJSONObject(i);
            if(!program.getBoolean("source_synchronized") || !"NCS_UpToDate".equals(program.getString("compile_status"))
                    || !program.getString("path").startsWith(emitter+".")
                    || !program.getString("version").matches("[A-Fa-f0-9]{32}")
                    || !program.getString("attributes_sha256").matches("[0-9a-f]{64}"))
                throw new IllegalArgumentException("source_renderer_material_current_program_unproven");
        }
        SolumVfxBirthProgram.Field[] mapped=new SolumVfxBirthProgram.Field[4];
        for(int bank=0;bank<4;bank++) {
            if((mask&(1<<bank))!=0) {
                if(banks.isNull(bank))throw new IllegalArgumentException("source_renderer_material_bound_field_missing");
                mapped[bank]=SolumVfxBirthProgram.Field.source(banks.getString(bank));
            } else if(!banks.isNull(bank))throw new IllegalArgumentException("source_renderer_material_unbound_field_present");
        }
        SolumVfxBirthProgram.Field random=source.isNull("random_field")?null:
            SolumVfxBirthProgram.Field.source(source.getString("random_field"));
        float[] values=new float[17];
        for(int i=0;i<values.length;i++)values[i]=(float)defaults.getDouble(i);
        return new SolumVfxBirthProgram.RendererMaterialBindings(mask,mapped,random,values);
    }
    private SolumVfxImportedSemanticAdapter() {}

    /** Construct the canonical recipe from an original source root and its
     * complete selected renderer set, not a demo seed. The supplied system is
     * lowered data; this boundary checks provenance/composition, NOT behavior
     * parity. Unknown renderer or multi-renderer simulation sharing rejects
     * the whole admission rather than silently losing an original layer. */
    public static SolumVfxRecipe sourceRecipe(JSONObject sourceDocument,
            JSONObject selectedRenderers, SolumVfxSystem loweredSystem) throws Exception {
        if (!"solum.niagara-translation-summary/v2".equals(sourceDocument.getString("schema"))
                || !("RAW_VERIFIED".equals(sourceDocument.optString("contract_status"))
                    || "VERIFIED".equals(sourceDocument.optString("contract_status")))
                || !"solum.vfx-active-renderer-plan/v1".equals(selectedRenderers.getString("schema"))
                || !"VERIFIED".equals(selectedRenderers.getString("active_handle_status")))
            throw new IllegalArgumentException("imported_source_recipe_root_or_selection_unverified");
        JSONArray systems=sourceDocument.getJSONArray("systems");
        if(systems.length()!=1 || loweredSystem==null)
            throw new IllegalArgumentException("imported_source_recipe_system_unbound");
        JSONObject source=sourceDocument.getJSONObject("source");
        String asset=systems.getJSONObject(0).getString("object");
        if(!asset.startsWith(source.getString("package")+"."))
            throw new IllegalArgumentException("imported_source_recipe_package_mismatch");
        JSONArray renderers=selectedRenderers.getJSONArray("renderers");
        if(renderers.length()==0 || renderers.length()!=selectedRenderers.getInt("active_renderer_count")
                || renderers.length()!=loweredSystem.layers.length)
            throw new IllegalArgumentException("imported_source_recipe_selected_layer_coverage_mismatch");
        java.util.HashSet<String> emitters=new java.util.HashSet<>();
        SolumVfxSystem.Layer[] sourceLayers=loweredSystem.layers.clone();
        boolean policyChanged=false;
        for(int i=0;i<renderers.length();i++) {
            JSONObject renderer=renderers.getJSONObject(i);
            String owner=renderer.getString("owner"),kind=renderer.getString("kind");
            SolumVfxSystem.Layer layer=loweredSystem.layers[i];
            if(!owner.startsWith(asset+".") || layer==null || !layer.enabled
                    || !layer.id.equals(owner.replaceAll("[^A-Za-z0-9_.-]","_"))
                    || !kind.equals(layer.renderer.name())
                    || !("SPRITE".equals(kind) || "MESH".equals(kind) || "RIBBON".equals(kind)))
                throw new IllegalArgumentException("imported_source_recipe_original_renderer_unbound:"+owner);
            String emitter=owner.substring(0,owner.lastIndexOf('.'));
            if(!emitters.add(emitter))
                throw new IllegalArgumentException("imported_source_recipe_shared_simulation_consumer_unverified:"+emitter);
            if("SPRITE".equals(kind)) {
                JSONObject grid=renderer.optJSONObject("sub_image_size");
                Object blend=renderer.opt("sub_image_blend");
                if(grid==null || !(blend instanceof Boolean))
                    throw new IllegalArgumentException("imported_source_recipe_sprite_atlas_policy_unbound:"+owner);
                SolumVfxSystem.MaterialDefinition material=layer.material.withSourceSpriteAtlas(
                    grid.getDouble("x"),grid.getDouble("y"),(Boolean)blend);
                sourceLayers[i]=layer.withMaterialDefinition(material);
                policyChanged|=sourceLayers[i]!=layer;
            }
        }
        SolumVfxSystem sourceSystem=policyChanged?loweredSystem.withLayers(sourceLayers):loweredSystem;
        return SolumVfxRecipe.fromSourceSystem(asset,source.getString("sha256"),
            source.getString("engine"),sourceSystem.revision,sourceSystem);
    }

    /** Original current-game-world MID factory bindings. Unknown dynamic parent,
     * optional name, flags or world context is not silently replaced by a default.
     * This compiles metadata only; resource ownership stays with the native port. */
    public static SolumFilamentVfxMaterialScalars.NativeCreationCall[] ownerMaterialCreationCalls(
            JSONObject binding,JSONObject scalarPacket) throws Exception {
        if(!"solum.owner-material-scalar-bindings/v1".equals(scalarPacket.getString("schema")))
            throw new IllegalArgumentException("imported_mid_scalar_packet_schema");
        JSONArray members=scalarPacket.getJSONArray("bindings"),nodes=binding.getJSONArray("data_contracts");
        if(members.length()>64 || nodes.length()>512)
            throw new IllegalArgumentException("imported_mid_factory_packet_budget");
        ArrayList<SolumFilamentVfxMaterialScalars.NativeCreationCall> calls=new ArrayList<>();
        for(int i=0;i<members.length();i++) {
            JSONObject member=members.getJSONObject(i);
            if(!binding.getString("owner").equals(member.getString("owner")))continue;
            if(!binding.getString("source_program_sha256").equals(member.getString("source_program_sha256")))
                throw new IllegalArgumentException("imported_mid_factory_source_revision_mismatch");
            JSONObject factory=null,setter=null;
            for(int n=0;n<nodes.length();n++) {
                JSONObject node=nodes.getJSONObject(n);
                if(member.getString("material_creation_node").equals(node.getString("node"))) {
                    if(factory!=null)throw new IllegalArgumentException("imported_mid_factory_duplicate_node");
                    factory=node;
                }
                if(member.getString("material_assignment_node").equals(node.getString("node")))setter=node;
            }
            if(factory==null || setter==null || !"CreateDynamicMaterialInstance".equals(factory.getString("operation"))
                    || !setter.getString("node_class").endsWith("K2Node_VariableSet"))
                throw new IllegalArgumentException("imported_mid_factory_original_nodes_missing");
            JSONObject declaration=setter.getJSONObject("member_binding").getJSONObject("declaration");
            if(!"CURRENT_AUTHORED_MEMBER".equals(setter.getJSONObject("member_binding").getString("kind"))
                    || !member.getString("member_guid").equalsIgnoreCase(declaration.getString("VarGuid"))
                    || !member.getString("member_name").equals(declaration.getString("VarName").replace("\"","")))
                throw new IllegalArgumentException("imported_mid_factory_original_member_mismatch");
            String output=null;int seen=0;JSONArray pins=factory.getJSONArray("pins");
            java.util.HashSet<String> names=new java.util.HashSet<>();
            for(int p=0;p<pins.length();p++) {
                JSONObject pin=pins.getJSONObject(p);String name=pin.getString("name");
                if(!names.add(name))throw new IllegalArgumentException("imported_mid_factory_pin_duplicate");
                if("ReturnValue".equals(name)) {
                    if(!"OUTPUT".equals(pin.getString("direction")) || OwnerDataCompiler.kind(pin)!=SolumVfxRuntime.OwnerDataKind.OBJECT)
                        throw new IllegalArgumentException("imported_mid_factory_return_type");
                    output=pin.getString("identity");continue;
                }
                if(!"INPUT".equals(pin.getString("direction")) || pin.getJSONArray("linked_owner_pin_guids").length()!=0)
                    throw new IllegalArgumentException("imported_mid_factory_dynamic_input_unimplemented");
                if("Parent".equals(name)) {
                    if(!member.getString("material_parent").equals(pin.getString("default_object_path")))
                        throw new IllegalArgumentException("imported_mid_factory_parent_mismatch");
                } else if("self".equals(name)) {
                    if(!"/Script/Engine.Default__KismetMaterialLibrary".equals(pin.getString("default_object_path")))
                        throw new IllegalArgumentException("imported_mid_factory_library_mismatch");
                } else if("WorldContextObject".equals(name)) {
                    if(!"None".equals(pin.getString("default_object_path")) || !pin.getString("default_value").isEmpty())
                        throw new IllegalArgumentException("imported_mid_factory_external_world_unimplemented");
                } else if("OptionalName".equals(name) || "CreationFlags".equals(name)) {
                    if(!"None".equals(pin.getString("default_value")) || !"None".equals(pin.getString("default_object_path")))
                        throw new IllegalArgumentException("imported_mid_factory_optional_input_unimplemented");
                } else throw new IllegalArgumentException("imported_mid_factory_unknown_input");
                seen++;
            }
            if(output==null || seen!=5)throw new IllegalArgumentException("imported_mid_factory_pin_contract_incomplete");
            boolean linked=false;JSONArray setterPins=setter.getJSONArray("pins");
            for(int p=0;p<setterPins.length();p++) {
                JSONObject pin=setterPins.getJSONObject(p);
                if(!member.getString("member_name").equals(pin.getString("name")))continue;
                JSONArray links=pin.getJSONArray("linked_owner_pin_guids");
                linked="INPUT".equals(pin.getString("direction")) && links.length()==1 && output.equals(links.getString(0));
            }
            if(!linked)throw new IllegalArgumentException("imported_mid_factory_original_assignment_not_linked");
            String input=null,then=null,assignmentInput=null;JSONArray inputs=binding.getJSONArray("inputs"),routes=binding.getJSONArray("routes");
            for(int p=0;p<inputs.length();p++) {
                JSONObject pin=inputs.getJSONObject(p);
                if(setter.getString("node").equals(pin.getString("node"))) {
                    if(assignmentInput!=null || !"K2Node_VariableSet".equals(pin.getString("operation")))
                        throw new IllegalArgumentException("imported_mid_factory_assignment_exec_ambiguous");
                    assignmentInput=pin.getString("input");
                }
                if(!factory.getString("node").equals(pin.getString("node")))continue;
                if(input!=null || !"CreateDynamicMaterialInstance".equals(pin.getString("operation")))
                    throw new IllegalArgumentException("imported_mid_factory_exec_ambiguous");
                input=pin.getString("input");
            }
            for(int p=0;p<routes.length();p++) {
                String route=routes.getJSONObject(p).getString("output");
                if(!route.startsWith(factory.getString("node")+":"))continue;
                if(then!=null)throw new IllegalArgumentException("imported_mid_factory_continuation_ambiguous");
                JSONArray targets=routes.getJSONObject(p).getJSONArray("targets");
                if(assignmentInput==null || targets.length()!=1 || !assignmentInput.equals(targets.getString(0)))
                    throw new IllegalArgumentException("imported_mid_factory_original_assignment_exec_not_linked");
                then=route;
            }
            JSONObject scalar=member.getJSONObject("scalar");
            calls.add(new SolumFilamentVfxMaterialScalars.NativeCreationCall(factory.getString("node"),input,
                member.getString("material_parent"),output,then,member.getString("member_guid"),member.getString("member_name"),
                new SolumFilamentVfxMaterialScalars.Scalar[]{new SolumFilamentVfxMaterialScalars.Scalar(
                    scalar.getString("name"),scalar.getString("uniform"),(float)scalar.getDouble("default"))}));
        }
        return calls.toArray(new SolumFilamentVfxMaterialScalars.NativeCreationCall[0]);
    }

    /** Original authored fields and actual MID factory output pins, scoped to
     * one current instance. No initial values, actor launch or native resources
     * are fabricated. Component/native world reads require their separate owner.
     */
    public static SolumVfxRuntime.OwnerCurrentDataSource ownerScsMemberInputs(JSONObject binding,
            SolumFilamentVfxComponentTree tree) throws Exception {
        if(tree==null || !tree.sourceOwner().equals(binding.getString("owner"))
                || !binding.getString("source_program_sha256").matches("[0-9a-f]{64}"))
            throw new IllegalArgumentException("imported_scs_current_source_owner_mismatch");
        final java.util.HashMap<String,SolumFilamentVfxComponentTree.SourceComponent> inputs=new java.util.HashMap<>();
        final java.util.HashMap<String,Integer> actorLocations=new java.util.HashMap<>();
        final float[] actorScratch=new float[16];
        JSONArray rows=binding.getJSONArray("data_contracts");
        if(rows.length()>512)throw new IllegalArgumentException("imported_scs_node_budget");
        // Source authority Actor.h K2_GetActorLocation -> current RootComponent.
        // This port owns only explicit linked current-self calls. A foreign Actor
        // receiver requires its own world binding, never a name-based substitution.
        java.util.HashSet<String> selfOutputs=new java.util.HashSet<>();
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.getJSONObject(i);
            if(!row.getString("node").matches(".*\\.K2Node_Self_[0-9]+"))continue;
            JSONArray pins=row.getJSONArray("pins");
            for(int p=0;p<pins.length();p++) {
                JSONObject pin=pins.getJSONObject(p);
                if("OUTPUT".equals(pin.getString("direction")) && "self".equals(pin.getString("name"))
                        && OwnerDataCompiler.kind(pin)==SolumVfxRuntime.OwnerDataKind.OBJECT)
                    selfOutputs.add(pin.getString("identity"));
            }
        }
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.getJSONObject(i);
            if(!"K2_GetActorLocation".equals(row.optString("operation")))continue;
            JSONArray pins=row.getJSONArray("pins");boolean self=false;
            for(int p=0;p<pins.length();p++) {
                JSONObject pin=pins.getJSONObject(p);
                if(!"INPUT".equals(pin.getString("direction")) || !"self".equals(pin.getString("name")))continue;
                JSONArray links=pin.getJSONArray("linked_owner_pin_guids");
                self=links.length()==1 && selfOutputs.contains(links.getString(0));
            }
            if(!self)throw new IllegalArgumentException("imported_actor_location_current_receiver_unbound");
            for(int p=0;p<pins.length();p++) {
                JSONObject pin=pins.getJSONObject(p);
                if(!"OUTPUT".equals(pin.getString("direction")))continue;
                String name=pin.getString("name");
                int component="ReturnValue".equals(name)?-1:"ReturnValue_X".equals(name)?0:
                    "ReturnValue_Y".equals(name)?1:"ReturnValue_Z".equals(name)?2:-2;
                if(component== -2 || OwnerDataCompiler.kind(pin)!=(component<0?
                        SolumVfxRuntime.OwnerDataKind.VECTOR3:SolumVfxRuntime.OwnerDataKind.DOUBLE)
                        || actorLocations.put(pin.getString("identity"),component)!=null)
                    throw new IllegalArgumentException("imported_actor_location_output_invalid");
            }
        }
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.getJSONObject(i),member=row.optJSONObject("member_binding");
            if(member==null || !"CURRENT_SCS_COMPONENT".equals(member.optString("kind")))continue;
            JSONObject declaration=member.getJSONObject("declaration"),properties=declaration.getJSONObject("node_properties");
            String name=declaration.getString("variable"),guid=properties.getJSONObject("VariableGuid").getString("value_ue_text"),
                sourceClass=properties.getJSONObject("ComponentClass").getString("value_ue_text");
            if(!name.equals(properties.getJSONObject("InternalVariableName").getString("value_ue_text")))
                throw new IllegalArgumentException("imported_scs_original_member_name_mismatch");
            java.util.regex.Matcher type=java.util.regex.Pattern.compile("^/Script/CoreUObject\\.Class'(/Script/[A-Za-z0-9_]+\\.[A-Za-z0-9_]+)'$").matcher(sourceClass);
            if(!type.matches())throw new IllegalArgumentException("imported_scs_original_component_class_unverified");
            SolumFilamentVfxComponentTree.SourceComponent actual=tree.member(guid,name,type.group(1));
            JSONArray pins=row.getJSONArray("pins");
            for(int p=0;p<pins.length();p++) {
                JSONObject pin=pins.getJSONObject(p);
                if(!"OUTPUT".equals(pin.getString("direction")))continue;
                if(!name.equals(pin.getString("name")) || OwnerDataCompiler.kind(pin)!=SolumVfxRuntime.OwnerDataKind.OBJECT)
                    throw new IllegalArgumentException("imported_scs_original_member_output_mismatch");
                if(inputs.put(pin.getString("identity"),actual)!=null || inputs.size()>1024)
                    throw new IllegalArgumentException("imported_scs_output_duplicate_or_budget");
            }
        }
        return new SolumVfxRuntime.OwnerCurrentDataSource(){
            public boolean accepts(String pin,SolumVfxRuntime.OwnerDataKind kind) {
                Integer component=actorLocations.get(pin);
                if(component!=null)return kind==(component<0?SolumVfxRuntime.OwnerDataKind.VECTOR3:
                    SolumVfxRuntime.OwnerDataKind.DOUBLE);
                SolumFilamentVfxComponentTree.SourceComponent actual=inputs.get(pin);
                if(actual==null || kind!=SolumVfxRuntime.OwnerDataKind.OBJECT)return false;
                actual.nativeEntity();return true;
            }
            public void read(String pin,SolumVfxRuntime.OwnerDataCell target) {
                Integer component=actorLocations.get(pin);
                if(component!=null) {tree.readSourceActorLocation(target,component,actorScratch);return;}
                SolumFilamentVfxComponentTree.SourceComponent actual=inputs.get(pin);
                if(actual==null)throw new IllegalArgumentException("imported_scs_current_member_unbound");
                actual.nativeEntity();target.reference(actual);
            }
        };
    }

    public static SolumVfxRuntime.OwnerInstanceData ownerInstanceData(JSONObject binding) throws Exception {
        if(!binding.getString("source_program_sha256").matches("[0-9a-f]{64}"))
            throw new IllegalArgumentException("imported_owner_instance_source_identity_invalid");
        JSONArray rows=binding.getJSONArray("data_contracts");
        if(rows.length()>512)throw new IllegalArgumentException("imported_owner_instance_node_budget");
        java.util.LinkedHashMap<String,SolumVfxRuntime.OwnerDataKind> kinds=new java.util.LinkedHashMap<>();
        java.util.LinkedHashMap<String,ArrayList<String>> aliases=new java.util.LinkedHashMap<>();
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.getJSONObject(i),member=row.optJSONObject("member_binding");
            boolean authored=member!=null && "CURRENT_AUTHORED_MEMBER".equals(member.optString("kind"));
            boolean factory="CreateDynamicMaterialInstance".equals(row.optString("operation"));
            if(!authored && !factory)continue;
            String guid=null;
            if(authored) {
                guid=member.getJSONObject("declaration").getString("VarGuid");
                if(!guid.matches("[0-9A-Fa-f]{32}") || guid.equals("00000000000000000000000000000000"))
                    throw new IllegalArgumentException("imported_owner_instance_member_guid_invalid");
                guid=guid.toUpperCase(java.util.Locale.ROOT);
            }
            JSONArray pins=row.getJSONArray("pins");
            for(int p=0;p<pins.length();p++) {
                JSONObject pin=pins.getJSONObject(p);
                if(!"OUTPUT".equals(pin.getString("direction")))continue;
                if(factory && !"ReturnValue".equals(pin.getString("name")))
                    throw new IllegalArgumentException("imported_owner_instance_factory_output_unimplemented");
                String output=pin.getString("identity"),identity=authored?guid:output;
                SolumVfxRuntime.OwnerDataKind kind=OwnerDataCompiler.kind(pin);
                SolumVfxRuntime.OwnerDataKind previous=kinds.get(identity);
                if(previous!=null && previous!=kind)
                    throw new IllegalArgumentException("imported_owner_instance_member_type_mismatch");
                if(previous==null) {kinds.put(identity,kind);aliases.put(identity,new ArrayList<String>());}
                aliases.get(identity).add(output);
            }
        }
        ArrayList<SolumVfxRuntime.OwnerInstanceData.Declaration> declarations=new ArrayList<>();
        for(java.util.Map.Entry<String,SolumVfxRuntime.OwnerDataKind> entry:kinds.entrySet())
            declarations.add(new SolumVfxRuntime.OwnerInstanceData.Declaration(entry.getKey(),entry.getValue(),
                aliases.get(entry.getKey()).toArray(new String[0])));
        return new SolumVfxRuntime.OwnerInstanceData(declarations.toArray(new SolumVfxRuntime.OwnerInstanceData.Declaration[0]));
    }

    /** Bind exact authored self-member setters. Built-in/external properties
     * remain with their real native consumer, never renamed to authored fields.
     */
    public static SolumVfxRuntime.OwnerVariableSetActions ownerVariableSetActions(JSONObject binding,
            SolumVfxRuntime.OwnerInstanceData fields,SolumVfxRuntime.OwnerCurrentDataSource current,
            SolumVfxRuntime.OwnerExecutionPort remainingNative) throws Exception {
        JSONArray rows=binding.getJSONArray("data_contracts"),inputs=binding.getJSONArray("inputs"),
            routes=binding.getJSONArray("routes");
        ArrayList<SolumVfxRuntime.OwnerVariableSetBinding> setters=new ArrayList<>();
        ArrayList<String> demanded=new ArrayList<>();
        if(rows.length()>512 || inputs.length()>512 || routes.length()>512)
            throw new IllegalArgumentException("imported_owner_variable_set_budget");
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.getJSONObject(i),member=row.optJSONObject("member_binding");
            if(!row.getString("node_class").endsWith("K2Node_VariableSet") || member==null
                    || !"CURRENT_AUTHORED_MEMBER".equals(member.optString("kind")))continue;
            JSONObject declaration=member.getJSONObject("declaration");
            String guid=declaration.getString("VarGuid"),name=declaration.getString("VarName");
            if(!guid.matches("[0-9A-Fa-f]{32}") || guid.equals("00000000000000000000000000000000"))
                throw new IllegalArgumentException("imported_owner_variable_set_guid_invalid");
            if(name.startsWith("\"") && name.endsWith("\""))name=name.substring(1,name.length()-1);
            if(name.isEmpty())throw new IllegalArgumentException("imported_owner_variable_set_name_missing");
            String node=row.getString("node"),value=null,input=null,then=null;
            JSONArray pins=row.getJSONArray("pins");
            for(int p=0;p<pins.length();p++) {
                JSONObject pin=pins.getJSONObject(p);
                if(!"INPUT".equals(pin.getString("direction")))continue;
                if("self".equals(pin.getString("name")) && pin.getJSONArray("linked_owner_pin_guids").length()!=0)
                    throw new IllegalArgumentException("imported_owner_variable_set_external_target_unimplemented");
                if(name.equals(pin.getString("name"))) {
                    if(value!=null)throw new IllegalArgumentException("imported_owner_variable_set_value_ambiguous");
                    value=pin.getString("identity");
                }
            }
            for(int p=0;p<inputs.length();p++) {
                JSONObject pin=inputs.getJSONObject(p);
                if(node.equals(pin.getString("node"))) {
                    if(input!=null || !"K2Node_VariableSet".equals(pin.getString("operation")))
                        throw new IllegalArgumentException("imported_owner_variable_set_exec_input_invalid");
                    input=pin.getString("input");
                }
            }
            for(int p=0;p<routes.length();p++) {
                String output=routes.getJSONObject(p).getString("output");
                if(output.startsWith(node+":")) {
                    if(then!=null)throw new IllegalArgumentException("imported_owner_variable_set_continuation_ambiguous");
                    then=output;
                }
            }
            if(value==null || input==null || then==null)
                throw new IllegalArgumentException("imported_owner_variable_set_source_boundary_missing");
            setters.add(new SolumVfxRuntime.OwnerVariableSetBinding(node,input,guid.toUpperCase(java.util.Locale.ROOT),value,then));
            demanded.add(value);
        }
        SolumVfxRuntime.BoundOwnerData values=ownerData(binding,demanded.toArray(new String[0]),current);
        try {return new SolumVfxRuntime.OwnerVariableSetActions(setters.toArray(
            new SolumVfxRuntime.OwnerVariableSetBinding[0]),fields,values,remainingNative);}
        catch(RuntimeException failure) {values.close();throw failure;}
    }

    /** Original Activate/Deactivate typed call bindings into the canonical owner
     * dispatcher. Current receivers must expose a real component controller via
     * OwnerComponentLifecycleTarget. A source transform/resource handle alone
     * cannot satisfy this contract; no diagnostic recipe or immediate hide is
     * substituted. Other native operations still need their own admitted port.
     */
    public static SolumVfxRuntime.OwnerNativeDataActions ownerNativeLifecycleActions(JSONObject binding,
            SolumVfxRuntime.OwnerCurrentDataSource current) throws Exception {
        JSONArray nodes=binding.getJSONArray("data_contracts"),inputs=binding.getJSONArray("inputs"),routes=binding.getJSONArray("routes");
        if(nodes.length()>512 || inputs.length()>512 || routes.length()>512)
            throw new IllegalArgumentException("imported_lifecycle_packet_budget");
        ArrayList<SolumVfxRuntime.OwnerLifecycleCall> lifecycle=new ArrayList<>();
        ArrayList<SolumVfxRuntime.OwnerNativeDataCall> calls=new ArrayList<>();
        ArrayList<String> demanded=new ArrayList<>();
        for(int n=0;n<nodes.length();n++) {
            JSONObject node=nodes.getJSONObject(n);String operation=node.optString("operation");
            if(!"Activate".equals(operation) && !"Deactivate".equals(operation))continue;
            String receiver=null,reset=null,input=null,then=null;JSONArray pins=node.getJSONArray("pins");
            for(int p=0;p<pins.length();p++) {
                JSONObject pin=pins.getJSONObject(p);
                if(!"INPUT".equals(pin.getString("direction")))
                    throw new IllegalArgumentException("imported_lifecycle_unknown_output");
                if("self".equals(pin.getString("name")) && receiver==null
                        && OwnerDataCompiler.kind(pin)==SolumVfxRuntime.OwnerDataKind.OBJECT
                        && pin.getJSONArray("linked_owner_pin_guids").length()==1)receiver=pin.getString("identity");
                else if("Activate".equals(operation) && "bReset".equals(pin.getString("name")) && reset==null
                        && OwnerDataCompiler.kind(pin)==SolumVfxRuntime.OwnerDataKind.BOOL)reset=pin.getString("identity");
                else throw new IllegalArgumentException("imported_lifecycle_unknown_or_ambiguous_pin");
            }
            for(int p=0;p<inputs.length();p++) {
                JSONObject row=inputs.getJSONObject(p);
                if(!node.getString("node").equals(row.getString("node")))continue;
                if(input!=null || !operation.equals(row.getString("operation")))
                    throw new IllegalArgumentException("imported_lifecycle_exec_ambiguous");
                input=row.getString("input");
            }
            for(int p=0;p<routes.length();p++) {
                String output=routes.getJSONObject(p).getString("output");
                if(!output.startsWith(node.getString("node")+":"))continue;
                if(then!=null)throw new IllegalArgumentException("imported_lifecycle_continuation_ambiguous");
                then=output;
            }
            SolumVfxRuntime.OwnerLifecycleCall call=new SolumVfxRuntime.OwnerLifecycleCall(
                node.getString("node"),operation,input,receiver,reset,then);
            String[] args=reset==null?new String[]{receiver}:new String[]{receiver,reset};
            lifecycle.add(call);calls.add(new SolumVfxRuntime.OwnerNativeDataCall(node.getString("node"),operation,input,args));
            demanded.add(receiver);if(reset!=null)demanded.add(reset);
        }
        SolumVfxRuntime.BoundOwnerData values=ownerData(binding,demanded.toArray(new String[0]),current);
        try {return new SolumVfxRuntime.OwnerNativeDataActions(calls.toArray(new SolumVfxRuntime.OwnerNativeDataCall[0]),
            values,new SolumVfxRuntime.OwnerLifecycleActions(lifecycle.toArray(new SolumVfxRuntime.OwnerLifecycleCall[0])));}
        catch(RuntimeException failure){values.close();throw failure;}
    }

    /** Data reader for the concrete existing Filament MID native consumer.
     * No MID creation, owner event or resource fallback is performed here.
     */
    public static SolumVfxRuntime.OwnerNativeDataActions ownerNativeScalarActions(JSONObject binding,
            String currentOwnerInstanceId,SolumVfxRuntime.OwnerCurrentDataSource current) throws Exception {
        JSONArray rows=binding.getJSONArray("native_scalar_calls");
        if(rows.length()>64)throw new IllegalArgumentException("imported_owner_native_scalar_budget");
        SolumFilamentVfxMaterialScalars.NativeScalarCall[] scalars=
            new SolumFilamentVfxMaterialScalars.NativeScalarCall[rows.length()];
        SolumVfxRuntime.OwnerNativeDataCall[] calls=new SolumVfxRuntime.OwnerNativeDataCall[rows.length()];
        ArrayList<String> demanded=new ArrayList<>();
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.getJSONObject(i);String node=row.getString("node"),input=row.getString("exec_input");
            String receiver=row.getString("receiver_pin"),parameter=row.getString("parameter_pin"),value=row.getString("value_pin");
            scalars[i]=new SolumFilamentVfxMaterialScalars.NativeScalarCall(node,input,receiver,parameter,value,
                row.getString("then_output"),row.getString("member_guid"),row.getString("member_name"));
            calls[i]=new SolumVfxRuntime.OwnerNativeDataCall(node,"SetScalarParameterValue",input,
                new String[]{receiver,parameter,value});
            demanded.add(receiver);demanded.add(parameter);demanded.add(value);
        }
        SolumVfxRuntime.BoundOwnerData data=ownerData(binding,demanded.toArray(new String[0]),current);
        try {
            return new SolumVfxRuntime.OwnerNativeDataActions(calls,data,
                new SolumFilamentVfxMaterialScalars.NativeScalarActions(currentOwnerInstanceId,scalars));
        } catch(RuntimeException failure) { data.close();throw failure; }
    }

    /** Source component assignment uses original typed pins; the world supplies
     * live component objects. No string-to-component or implicit plane fallback. */
    public static SolumVfxRuntime.OwnerNativeDataActions ownerNativeDecalAssignments(JSONObject binding,
            SolumVfxRuntime.OwnerCurrentDataSource current) throws Exception {
        JSONArray nodes=binding.getJSONArray("data_contracts"),inputs=binding.getJSONArray("inputs"),routes=binding.getJSONArray("routes");
        if(nodes.length()>512 || inputs.length()>512 || routes.length()>512)
            throw new IllegalArgumentException("imported_decal_assignment_budget");
        ArrayList<SolumFilamentVfxMaterialScalars.NativeAssignmentCall> assignments=new ArrayList<>();
        ArrayList<SolumVfxRuntime.OwnerNativeDataCall> calls=new ArrayList<>();ArrayList<String> demanded=new ArrayList<>();
        for(int n=0;n<nodes.length();n++) {
            JSONObject node=nodes.getJSONObject(n);
            if(!"SetDecalMaterial".equals(node.optString("operation")))continue;
            String receiver=null,value=null,input=null,then=null;JSONArray pins=node.getJSONArray("pins");
            for(int p=0;p<pins.length();p++) {
                JSONObject pin=pins.getJSONObject(p);
                if(!"INPUT".equals(pin.getString("direction")) || OwnerDataCompiler.kind(pin)!=SolumVfxRuntime.OwnerDataKind.OBJECT)
                    throw new IllegalArgumentException("imported_decal_assignment_unknown_pin");
                if("self".equals(pin.getString("name")) && receiver==null)receiver=pin.getString("identity");
                else if("NewDecalMaterial".equals(pin.getString("name")) && value==null)value=pin.getString("identity");
                else throw new IllegalArgumentException("imported_decal_assignment_duplicate_or_unknown_pin");
            }
            for(int p=0;p<inputs.length();p++)if(node.getString("node").equals(inputs.getJSONObject(p).getString("node"))) {
                if(input!=null || !"SetDecalMaterial".equals(inputs.getJSONObject(p).getString("operation")))
                    throw new IllegalArgumentException("imported_decal_assignment_exec_ambiguous");
                input=inputs.getJSONObject(p).getString("input");
            }
            for(int p=0;p<routes.length();p++)if(routes.getJSONObject(p).getString("output").startsWith(node.getString("node")+":")) {
                if(then!=null)throw new IllegalArgumentException("imported_decal_assignment_continuation_ambiguous");
                then=routes.getJSONObject(p).getString("output");
            }
            ArrayList<String> targets=new ArrayList<>();
            for(int p=0;p<pins.length();p++)if(receiver!=null && receiver.equals(pins.getJSONObject(p).getString("identity"))) {
                JSONArray links=pins.getJSONObject(p).getJSONArray("linked_owner_pin_guids");
                if(links.length()>64)throw new IllegalArgumentException("imported_decal_assignment_multiple_target_budget");
                // Certified void, impure, non-latent SetDecalMaterial self context.
                // General ambiguous data inputs remain rejected by OwnerDataCompiler.
                if(links.length()==0)targets.add(receiver);
                else for(int t=0;t<links.length();t++)targets.add(links.getString(t));
            }
            assignments.add(new SolumFilamentVfxMaterialScalars.NativeAssignmentCall(node.getString("node"),input,
                targets.toArray(new String[0]),value,then));
            ArrayList<String> arguments=new ArrayList<>(targets);arguments.add(value);
            calls.add(new SolumVfxRuntime.OwnerNativeDataCall(node.getString("node"),"SetDecalMaterial",input,arguments.toArray(new String[0])));
            demanded.addAll(targets);demanded.add(value);
        }
        SolumVfxRuntime.BoundOwnerData data=ownerData(binding,demanded.toArray(new String[0]),current);
        try {return new SolumVfxRuntime.OwnerNativeDataActions(calls.toArray(new SolumVfxRuntime.OwnerNativeDataCall[0]),data,
            new SolumFilamentVfxMaterialScalars.NativeAssignmentActions(assignments.toArray(new SolumFilamentVfxMaterialScalars.NativeAssignmentCall[0])));}
        catch(RuntimeException failure){data.close();throw failure;}
    }

    /** Compile the demanded data closure, not just the operators a handler
     * happens to recognize. Unsupported typed producers reject admission;
     * original linked inputs never become saved sink defaults. The containing
     * packet must already have passed source/hash admission, like ownerTimeline.
     * Object/native outputs resolve through the actual current instance port.
     */
    public static SolumVfxRuntime.BoundOwnerData ownerData(JSONObject binding,String[] demandedPins,
            SolumVfxRuntime.OwnerCurrentDataSource current) throws Exception {
        if(!binding.getString("source_program_sha256").matches("[0-9a-f]{64}")
                || demandedPins==null || demandedPins.length>1024 || current==null)
            throw new IllegalArgumentException("imported_owner_data_binding_invalid");
        OwnerDataCompiler compiler=new OwnerDataCompiler(binding.getJSONArray("data_contracts"));
        for(String pin:demandedPins)compiler.compile(pin,0);
        return new SolumVfxRuntime.BoundOwnerData(compiler.code.toArray(
            new SolumVfxRuntime.OwnerDataInstruction[0]),current);
    }
    private static final class OwnerDataCompiler {
        final java.util.HashMap<String,JSONObject> pins=new java.util.HashMap<>();
        final java.util.HashMap<String,JSONObject> owners=new java.util.HashMap<>();
        final java.util.HashSet<String> compiled=new java.util.HashSet<>(),visiting=new java.util.HashSet<>();
        final ArrayList<SolumVfxRuntime.OwnerDataInstruction> code=new ArrayList<>();
        OwnerDataCompiler(JSONArray rows) throws Exception {
            if(rows.length()>512)throw new IllegalArgumentException("imported_owner_data_node_budget");
            for(int i=0;i<rows.length();i++) {
                JSONObject owner=rows.getJSONObject(i);JSONArray data=owner.getJSONArray("pins");
                for(int j=0;j<data.length();j++) {
                    JSONObject pin=data.getJSONObject(j);String id=pin.getString("identity");
                    if(pins.put(id,pin)!=null || pins.size()>1024)
                        throw new IllegalArgumentException("imported_owner_data_pin_duplicate_or_budget");
                    owners.put(id,owner);
                }
            }
        }
        void compile(String id,int depth) throws Exception {
            if(compiled.contains(id))return;
            if(depth>=64 || !visiting.add(id))
                throw new IllegalArgumentException("imported_owner_data_cycle_or_depth_budget");
            JSONObject pin=pins.get(id),owner=owners.get(id);
            if(pin==null)throw new IllegalArgumentException("imported_owner_data_dependency_missing:"+id);
            SolumVfxRuntime.OwnerDataKind kind=kind(pin);
            SolumVfxRuntime.OwnerDataOp op=SolumVfxRuntime.OwnerDataOp.CURRENT;
            ArrayList<String> args=new ArrayList<>();double[] literal=null;Object reference=null;
            String direction=pin.getString("direction");
            if("INPUT".equals(direction)) {
                JSONArray links=pin.getJSONArray("linked_owner_pin_guids");
                if(links.length()>1)throw new IllegalArgumentException("imported_owner_data_ambiguous_input:"+id);
                if(links.length()==1) {
                    String producer=links.getString(0);JSONObject output=pins.get(producer);
                    if(output==null || !"OUTPUT".equals(output.getString("direction")))
                        throw new IllegalArgumentException("imported_owner_data_link_not_output:"+id);
                    args.add(producer);op=SolumVfxRuntime.OwnerDataOp.LINK;
                } else if(!pin.getBoolean("default_ignored") && kind!=SolumVfxRuntime.OwnerDataKind.OBJECT) {
                    String value=pin.getString("default_value");
                    if(kind==SolumVfxRuntime.OwnerDataKind.NAME) {
                        reference=value;op=SolumVfxRuntime.OwnerDataOp.LITERAL;
                    } else if(!value.isEmpty()) {
                        op=SolumVfxRuntime.OwnerDataOp.LITERAL;
                        if(kind==SolumVfxRuntime.OwnerDataKind.BOOL) {
                            if(!value.equalsIgnoreCase("true") && !value.equalsIgnoreCase("false"))
                                throw new IllegalArgumentException("imported_owner_data_bool_literal_invalid");
                            literal=new double[]{Boolean.parseBoolean(value)?1:0};
                        } else if(kind==SolumVfxRuntime.OwnerDataKind.VECTOR3) {
                            String[] components=value.split(",",-1);
                            if(components.length!=3)throw new IllegalArgumentException("imported_owner_data_vector_literal_invalid");
                            literal=new double[]{Double.parseDouble(components[0].trim()),
                                Double.parseDouble(components[1].trim()),Double.parseDouble(components[2].trim())};
                        } else literal=new double[]{Double.parseDouble(value)};
                    }
                }
            } else if("OUTPUT".equals(direction)) {
                String operation=owner.optString("operation","");
                if(operation.equals("Add_DoubleDouble") || operation.equals("MakeVector")) {
                    if(!pin.getString("name").equals("ReturnValue"))
                        throw new IllegalArgumentException("imported_owner_data_intrinsic_output_unknown");
                    op=operation.equals("MakeVector")?SolumVfxRuntime.OwnerDataOp.MAKE_VECTOR:
                        SolumVfxRuntime.OwnerDataOp.ADD_DOUBLE;
                    for(String name:operation.equals("MakeVector")?new String[]{"X","Y","Z"}:new String[]{"A","B"})
                        args.add(input(owner,name));
                }
            } else throw new IllegalArgumentException("imported_owner_data_pin_direction_invalid");
            for(String dependency:args)compile(dependency,depth+1);
            code.add(new SolumVfxRuntime.OwnerDataInstruction(id,kind,op,args.toArray(new String[0]),literal,reference));
            visiting.remove(id);compiled.add(id);
        }
        String input(JSONObject owner,String name) throws Exception {
            JSONArray data=owner.getJSONArray("pins");String found=null;
            for(int i=0;i<data.length();i++) {
                JSONObject pin=data.getJSONObject(i);
                if(name.equals(pin.getString("name")) && "INPUT".equals(pin.getString("direction"))) {
                    if(found!=null)throw new IllegalArgumentException("imported_owner_data_intrinsic_input_duplicate");
                    found=pin.getString("identity");
                }
            }
            if(found==null)throw new IllegalArgumentException("imported_owner_data_intrinsic_input_missing:"+name);
            return found;
        }
        static SolumVfxRuntime.OwnerDataKind kind(JSONObject pin) throws Exception {
            JSONObject type=pin.getJSONObject("type");
            if(!"None".equals(type.getJSONObject("ContainerType").getString("value_ue_text")))
                throw new IllegalArgumentException("imported_owner_data_container_unimplemented");
            String category=type.getJSONObject("PinCategory").getString("value_ue_text"),
                sub=type.getJSONObject("PinSubCategory").getString("value_ue_text");
            if(category.equals("object"))return SolumVfxRuntime.OwnerDataKind.OBJECT;
            if(category.equals("name"))return SolumVfxRuntime.OwnerDataKind.NAME;
            if(category.equals("bool"))return SolumVfxRuntime.OwnerDataKind.BOOL;
            if(category.equals("real") && sub.equals("float"))return SolumVfxRuntime.OwnerDataKind.FLOAT;
            if(category.equals("real") && sub.equals("double"))return SolumVfxRuntime.OwnerDataKind.DOUBLE;
            if(category.equals("struct") && type.getJSONObject("PinSubCategoryObject").getString("value_ue_text")
                    .equals("/Script/CoreUObject.ScriptStruct'/Script/CoreUObject.Vector'"))
                return SolumVfxRuntime.OwnerDataKind.VECTOR3;
            throw new IllegalArgumentException("imported_owner_data_type_unimplemented:"+category+":"+sub);
        }
    }

    /** One shared import path. Native actor/resource handlers must be real and
     * fully admitted, or ownerExecution rejects the entire graph. No import-time
     * BeginPlay, actor pose, shader fallback or placeholder native handler.
     */
    public static SolumVfxRuntime.BoundOwnerProgram ownerProgram(JSONObject binding,
            JSONArray timelineBindings,SolumVfxRuntime.OwnerRealMemberSource currentProperties,
            SolumVfxRuntime.OwnerTimelineInstancePort currentMembers,
            SolumVfxRuntime.OwnerExecutionPort currentNativeActions) throws Exception {
        SolumVfxRuntime.OwnerFloatInputs floats=binding.getJSONArray("real_members").length()==0
            ?null:ownerFloatMemberInputs(binding,currentProperties);
        SolumVfxRuntime.OwnerDelayActions delays=ownerDelayActions(binding,floats,currentNativeActions);
        SolumVfxRuntime.OwnerTimelineActions timelines=ownerTimelineActions(binding,timelineBindings,currentMembers,delays);
        SolumVfxRuntime.BoundOwnerExecution execution=ownerExecution(binding,timelines);
        return new SolumVfxRuntime.BoundOwnerProgram(execution,timelines,delays);
    }


    /** Current authored GUID/name/type -> original Blueprint output -> native
     * float call input. The provider is the actual instance property authority,
     * not this importer, a retained Editor default or a sibling's property map.
     */
    public static SolumVfxRuntime.OwnerFloatMemberInputs ownerFloatMemberInputs(JSONObject binding,
            SolumVfxRuntime.OwnerRealMemberSource currentProperties) throws Exception {
        if(!binding.getString("source_program_sha256").matches("[0-9a-f]{64}"))
            throw new IllegalArgumentException("imported_owner_real_source_identity_invalid");
        JSONArray rows=binding.getJSONArray("real_members");
        if(rows.length()>64)throw new IllegalArgumentException("imported_owner_real_member_budget");
        SolumVfxRuntime.OwnerRealMemberBinding[] members=new SolumVfxRuntime.OwnerRealMemberBinding[rows.length()];
        for(int i=0;i<members.length;i++) {
            JSONObject row=rows.getJSONObject(i);
            String type=row.getString("source_type"),conversion=row.getString("conversion");
            boolean sourceDouble=type.equals("double");
            if((!sourceDouble && !type.equals("float"))
                    || !conversion.equals(sourceDouble?"DOUBLE_TO_FLOAT":"IDENTITY_FLOAT"))
                throw new IllegalArgumentException("imported_owner_real_member_conversion_mismatch");
            members[i]=new SolumVfxRuntime.OwnerRealMemberBinding(row.getString("output"),
                row.getString("member_guid"),row.getString("member_name"),sourceDouble);
        }
        return new SolumVfxRuntime.OwnerFloatMemberInputs(members,currentProperties);
    }

    /** Join saved source control pins and Timeline data to the canonical executor.
     * No BeginPlay or Play is synthesized. MID/property receivers remain current
     * instance-owned; callbacks go through the exact admitted exec graph.
     */
    public static SolumVfxRuntime.OwnerTimelineActions ownerTimelineActions(JSONObject binding,
            JSONArray timelineBindings,SolumVfxRuntime.OwnerTimelineInstancePort currentMembers,
            SolumVfxRuntime.OwnerExecutionPort currentNativeActions) throws Exception {
        final String source=binding.getString("source_program_sha256");
        final String owner=binding.getString("owner");
        if(!source.matches("[0-9a-f]{64}") || timelineBindings.length()>64)
            throw new IllegalArgumentException("imported_owner_timeline_action_binding_invalid");
        JSONArray raw=binding.getJSONArray("timeline_controls");
        if(raw.length()>64 || (raw.length()>0 && currentMembers==null))
            throw new IllegalArgumentException("imported_owner_timeline_control_budget_or_members_missing");
        SolumVfxRuntime.OwnerTimelineControlAction[] controls=new SolumVfxRuntime.OwnerTimelineControlAction[raw.length()];
        final String[] nodes=new String[raw.length()];
        final SolumVfxRuntime.OwnerTimelineFactory[] factories=new SolumVfxRuntime.OwnerTimelineFactory[raw.length()];
        for(int i=0;i<raw.length();i++) {
            JSONObject row=raw.getJSONObject(i);final String node=row.getString("node");
            controls[i]=new SolumVfxRuntime.OwnerTimelineControlAction(node,row.getString("exec_input"),
                SolumVfxRuntime.OwnerTimelineControl.valueOf(row.getString("control")));
            JSONObject matched=null;
            for(int j=0;j<timelineBindings.length();j++) {
                JSONObject candidate=timelineBindings.getJSONObject(j);
                if(owner.equals(candidate.getString("owner")) && node.equals(candidate.getString("node"))) {
                    if(matched!=null || !source.equals(candidate.getString("source_program_sha256")))
                        throw new IllegalArgumentException("imported_owner_timeline_program_join_mismatch");
                    matched=candidate;
                }
            }
            if(matched==null)throw new IllegalArgumentException("imported_owner_timeline_component_missing");
            final JSONObject admittedTimeline=new JSONObject(matched.toString());nodes[i]=node;
            // Snapshot admitted data before returning: later caller JSON mutation
            // cannot change this component. Decode at bind before owner publication;
            // creation needs the exec bridge, not an import-time launch.
            factories[i]=new SolumVfxRuntime.OwnerTimelineFactory() {
                public boolean supports(String n) { return node.equals(n); }
                public SolumVfxRuntime.BoundOwnerTimeline bind(String n,SolumVfxRuntime.BoundOwnerExecution current) {
                    try {
                        return ownerTimelineWithScalarActions(admittedTimeline,current.bindTimelineInstance(currentMembers));
                    } catch(Exception failure) {
                        throw new IllegalArgumentException("imported_owner_timeline_component_admission_failed",failure);
                    }
                }
            };
        }
        SolumVfxRuntime.OwnerTimelineFactory factory=new SolumVfxRuntime.OwnerTimelineFactory() {
            public boolean supports(String n) {
                for(String node:nodes)if(node.equals(n))return true;return false;
            }
            public SolumVfxRuntime.BoundOwnerTimeline bind(String n,SolumVfxRuntime.BoundOwnerExecution current) {
                for(int i=0;i<nodes.length;i++)if(nodes[i].equals(n))return factories[i].bind(n,current);
                throw new IllegalArgumentException("imported_owner_timeline_current_node_unknown");
            }
        };
        return new SolumVfxRuntime.OwnerTimelineActions(controls,factory,currentNativeActions);
    }

    /** Immutable source Delay bindings. This executes no event at import time.
     * Bind the returned port through ownerExecution; the actual world's latent
     * phase must then call step with its current frame/delta. Missing current
     * float producers or other native handlers cannot be replaced by defaults.
     */
    public static SolumVfxRuntime.OwnerDelayActions ownerDelayActions(JSONObject binding,
            SolumVfxRuntime.OwnerFloatInputs currentValues,
            SolumVfxRuntime.OwnerExecutionPort currentNativeActions) throws Exception {
        if(!binding.getString("source_program_sha256").matches("[0-9a-f]{64}"))
            throw new IllegalArgumentException("imported_owner_delay_source_identity_invalid");
        JSONArray rows=binding.getJSONArray("delay_actions");
        if(rows.length()>64)throw new IllegalArgumentException("imported_owner_delay_budget");
        SolumVfxRuntime.OwnerDelayAction[] actions=new SolumVfxRuntime.OwnerDelayAction[rows.length()];
        for(int i=0;i<actions.length;i++) {
            JSONObject row=rows.getJSONObject(i),duration=row.getJSONObject("duration");
            String node=row.getString("node"),guid=row.getString("source_node_guid"),
                input=row.getString("exec_input"),completed=row.getString("completed_output");
            String mode=duration.getString("mode");
            if(mode.equals("LITERAL")) {
                if(duration.has("output"))throw new IllegalArgumentException("imported_owner_delay_duration_mode_mismatch");
                actions[i]=SolumVfxRuntime.OwnerDelayAction.literal(node,guid,input,completed,
                    (float)duration.getDouble("value"));
            } else if(mode.equals("CURRENT_OUTPUT")) {
                if(duration.has("value"))throw new IllegalArgumentException("imported_owner_delay_duration_mode_mismatch");
                actions[i]=SolumVfxRuntime.OwnerDelayAction.currentOutput(node,guid,input,completed,
                    duration.getString("output"));
            } else throw new IllegalArgumentException("imported_owner_delay_duration_mode_unknown");
        }
        return new SolumVfxRuntime.OwnerDelayActions(actions,currentValues,currentNativeActions);
    }

    /** Source-hash-admitted routes into one current actor's native handlers.
     * Admission of every CURRENT_OWNER_HANDLER is mandatory before execution;
     * this data reader supplies no placeholder world/material/latent consumer.
     */
    public static SolumVfxRuntime.BoundOwnerExecution ownerExecution(JSONObject binding,
            SolumVfxRuntime.OwnerExecutionPort currentActions) throws Exception {
        if(!binding.getString("source_program_sha256").matches("[0-9a-f]{64}"))
            throw new IllegalArgumentException("imported_owner_exec_source_identity_invalid");
        JSONArray in=binding.getJSONArray("inputs"),out=binding.getJSONArray("routes");
        if(in.length()>512 || out.length()>512 || currentActions==null)
            throw new IllegalArgumentException("imported_owner_exec_budget_or_handler_missing");
        SolumVfxRuntime.OwnerExecutionInput[] inputs=new SolumVfxRuntime.OwnerExecutionInput[in.length()];
        SolumVfxRuntime.OwnerExecutionRoute[] routes=new SolumVfxRuntime.OwnerExecutionRoute[out.length()];
        for(int i=0;i<inputs.length;i++) {
            JSONObject row=in.getJSONObject(i);
            String mode=row.getString("mode");String[] outputs=null;
            if(mode.equals("SEQUENCE"))outputs=ownerExecStrings(row.getJSONArray("outputs"));
            else if(!mode.equals("CURRENT_OWNER_HANDLER") || row.getJSONArray("outputs").length()!=0)
                throw new IllegalArgumentException("imported_owner_exec_mode_invalid");
            inputs[i]=new SolumVfxRuntime.OwnerExecutionInput(row.getString("input"),
                row.getString("node"),row.getString("operation"),outputs);
        }
        for(int i=0;i<routes.length;i++) {
            JSONObject row=out.getJSONObject(i);
            routes[i]=new SolumVfxRuntime.OwnerExecutionRoute(row.getString("output"),
                ownerExecStrings(row.getJSONArray("targets")));
        }
        return new SolumVfxRuntime.BoundOwnerExecution(inputs,routes,currentActions);
    }
    private static String[] ownerExecStrings(JSONArray rows) throws Exception {
        if(rows.length()>64)throw new IllegalArgumentException("imported_owner_exec_pin_budget");
        String[] result=new String[rows.length()];
        for(int i=0;i<result.length;i++)result[i]=rows.getString(i);
        return result;
    }

    /** Bind saved immediate MID Update actions to the current owner-instance bridge.
     * The instance resolves material members by GUID/name and original continuation
     * pins. The import never creates a substitute material or camera-shake event.
     * Packet admission has the same prerequisite as ownerTimeline below.
     */
    public static SolumVfxRuntime.BoundOwnerTimeline ownerTimelineWithScalarActions(JSONObject binding,
            SolumVfxRuntime.OwnerTimelineInstancePort currentInstance) throws Exception {
        JSONArray rows=binding.getJSONArray("tracks"),raw=binding.getJSONArray("update_scalar_actions");
        if(rows.length()<1 || rows.length()>64 || raw.length()>64 || currentInstance==null)
            throw new IllegalArgumentException("imported_owner_scalar_binding_invalid");
        String[] outputs=new String[rows.length()];
        for(int i=0;i<outputs.length;i++)outputs[i]=rows.getJSONObject(i).getString("output");
        SolumVfxRuntime.OwnerTimelineScalarAction[] actions=new SolumVfxRuntime.OwnerTimelineScalarAction[raw.length()];
        for(int i=0;i<actions.length;i++) {
            JSONObject row=raw.getJSONObject(i);
            actions[i]=new SolumVfxRuntime.OwnerTimelineScalarAction(row.getString("member_guid"),
                row.getString("member_name"),row.getString("parameter"),row.getString("value_output"),
                row.getString("continuation_output"));
        }
        SolumVfxRuntime.OwnerTimelineScalarDispatcher dispatcher=new SolumVfxRuntime.OwnerTimelineScalarDispatcher(
            binding.getString("update_output"),outputs,actions,currentInstance);
        return ownerTimeline(binding,dispatcher);
    }

    /** Already hash-admitted owner binding -> canonical runtime, not gameplay launch.
     * The caller must validate the containing packet hash before this data reader;
     * a syntactically valid source_program_sha256 is not itself source admission.
     * The port belongs to the original owner instance and resolves the saved pin
     * edges/property receivers. A missing port is not replaced by synthetic t=0.
     */
    public static SolumVfxRuntime.BoundOwnerTimeline ownerTimeline(JSONObject binding,
            SolumVfxRuntime.OwnerTimelinePort currentPort) throws Exception {
        String source=binding.getString("source_program_sha256");
        if (!source.matches("[0-9a-f]{64}") || currentPort==null
                || !"TG_PrePhysics".equals(binding.getString("tick_group")))
            throw new IllegalArgumentException("imported_owner_timeline_current_binding_invalid");
        JSONArray rows=binding.getJSONArray("tracks");
        if (rows.length()<1 || rows.length()>64)
            throw new IllegalArgumentException("imported_owner_timeline_track_budget_invalid");
        SolumVfxRuntime.OwnerTimelineTrack[] tracks=new SolumVfxRuntime.OwnerTimelineTrack[rows.length()];
        for(int i=0;i<tracks.length;i++) {
            JSONObject row=rows.getJSONObject(i);
            JSONArray keys=row.getJSONArray("keys");
            if(keys.length()<1 || keys.length()>SolumCurveAssetV1.MAX_KEYS)
                throw new IllegalArgumentException("imported_owner_timeline_key_budget_invalid");
            ArrayList<SolumCurveAssetV1.Key> decoded=new ArrayList<>(keys.length());
            for(int j=0;j<keys.length();j++) {
                JSONObject key=keys.getJSONObject(j);
                float time=(float)key.getDouble("time"), value=(float)key.getDouble("value");
                if(!Float.isFinite(time) || !Float.isFinite(value))
                    throw new IllegalArgumentException("imported_owner_timeline_key_nonfinite");
                decoded.add(new SolumCurveAssetV1.Key(time,value,0,0,
                    SolumCurveAssetV1.Interpolation.LINEAR));
            }
            SolumCurveAssetV1 curve=new SolumCurveAssetV1("ue.owner/"+source+"/"+i,0,decoded);
            tracks[i]=new SolumVfxRuntime.OwnerTimelineTrack(row.getString("property_name"),
                row.getString("output"),curve);
        }
        return new SolumVfxRuntime.BoundOwnerTimeline((float)binding.getDouble("length"),
            binding.getBoolean("autoplay"),binding.getString("direction_property"),
            binding.getString("update_output"),binding.getString("finished_output"),tracks,currentPort);
    }

    /** Existing importer -> canonical immutable receiver, not a donor runtime.
     * The containing resource packet must be hash-validated by its owner. This
     * preserves the actual LUT/domain; it does not infer current CurveIndex,
     * receiver overrides or the ordering of native calls in a particle stage.
     */
    public static SolumCurveAssetV1.NativeLookup nativeCurveLookup(JSONObject resource)
            throws Exception {
        int channels=resource.getInt("channels"), intervals=resource.getInt("intervals");
        JSONArray raw=resource.getJSONArray("values");
        // UE5.1.1 Vector2DCurve::GetVMExternalFunction accepts two outputs;
        // the existing typed lowerer and canonical NativeLookup already support
        // all widths 1..4. Do not lose the vec2 receiver at the transport boundary.
        if (channels<1 || channels>4 || intervals<0 || intervals>4096
                || raw.length()!=channels*(intervals+1))
            throw new IllegalArgumentException("imported_native_curve_lookup_layout_invalid");
        float[] values=new float[raw.length()];
        for(int i=0;i<values.length;i++) {
            double value=raw.getDouble(i);
            if(!Double.isFinite(value) || !Float.isFinite((float)value))
                throw new IllegalArgumentException("imported_native_curve_lookup_value_invalid");
            values[i]=(float)value;
        }
        return new SolumCurveAssetV1.NativeLookup(values,channels,
            (float)resource.getDouble("minimum"),(float)resource.getDouble("inverse"),
            intervals,resource.getString("source_sha256"));
    }

    /** Opt-in residual execution. This never certifies the entire source emitter. */
    public static SolumVfxBirthProgram birthProgram(JSONObject p) throws Exception {
        if(!"solum.vfx-birth-program/v1".equals(p.getString("schema"))
                || !"SELECTED_INITIALIZE_BODY_ONLY".equals(p.getString("execution_scope"))
                || !"SOURCE_GRAPH_ORDER_NOT_UE_COMPILED_ORDER".equals(p.getString("random_order"))
                || p.optBoolean("update_program",false)
                || p.getBoolean("full_spawn_admitted")
                || !"/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"
                    .equals(p.getString("source_identity")))
            throw new IllegalArgumentException("imported_birth_source_contract_invalid");
        return parseBirthProgram(p);
    }

    /** Transport the entire verified original Spawn body into the same typed
     * executor. This is NOT renderer admission: original Update, scheduling,
     * bindings and current inputs remain independent mandatory gates. The
     * containing original source packet must be hash-validated by its owner.
     */
    public static SolumVfxBirthProgram sourceSpawnResidual(JSONObject p,
            JSONObject sourceDocument, String emitter) throws Exception {
        if(!"solum.vfx-birth-program/v1".equals(p.getString("schema"))
                || !"COMPLETE_SOURCE_SPAWN_GRAPH_HOST_ONLY".equals(p.getString("execution_scope"))
                || !"SOURCE_GRAPH_ORDER_NOT_UE_COMPILED_ORDER".equals(p.getString("random_order"))
                || p.getBoolean("full_spawn_admitted")
                || !"solum.niagara-translation-summary/v2".equals(sourceDocument.getString("schema"))
                || !("RAW_VERIFIED".equals(sourceDocument.optString("contract_status"))
                    || "VERIFIED".equals(sourceDocument.optString("contract_status"))))
            throw new IllegalArgumentException("imported_source_spawn_packet_unverified");
        JSONObject source=sourceDocument.getJSONObject("source");
        String identity=p.getString("source_identity");
        if(emitter==null || !emitter.startsWith(source.getString("package")+".")
                || !identity.equals(emitter+".SpawnScript")
                || !source.getString("sha256").equals(p.getString("source_sha256"))
                || !"5.1.1-23901901 ++UE5+Release-5.1".equals(source.getString("engine")))
            throw new IllegalArgumentException("imported_source_spawn_original_identity_mismatch");
        JSONArray scripts=sourceDocument.getJSONArray("scripts");
        int matches=0;
        for(int i=0;i<scripts.length();i++) {
            JSONObject script=scripts.getJSONObject(i);
            if(!identity.equals(script.optString("object")))continue;
            JSONObject graphSource=script.getJSONObject("source");
            String usage=script.getString("usage");
            if(!("RAW_VERIFIED".equals(script.getString("status"))
                    || "VERIFIED".equals(script.getString("status")))
                    || !"VERIFIED".equals(graphSource.getString("status"))
                    || graphSource.getInt("candidate_count")!=1
                    || !("ENiagaraScriptUsage::ParticleSpawnScript".equals(usage)
                        || "ENiagaraScriptUsage::ParticleSpawnScriptInterpolated".equals(usage)))
                throw new IllegalArgumentException("imported_source_spawn_stage_unverified");
            matches++;
        }
        if(matches!=1)throw new IllegalArgumentException("imported_source_spawn_stage_not_unique");
        return parseBirthProgram(p);
    }

    private static SolumVfxBirthProgram parseBirthProgram(JSONObject p) throws Exception {
        if(p.optBoolean("update_program",false))
            throw new IllegalArgumentException("imported_update_program_requires_source_update_boundary");
        return parseParticleProgram(p,false);
    }

    /** Original Update transport only; scheduler/DI/current dispatch and renderer
     * admission are not certified by this parser. */
    public static SolumVfxBirthProgram sourceUpdateResidual(JSONObject p,
            JSONObject sourceDocument,String emitter) throws Exception {
        if(!"solum.vfx-birth-program/v1".equals(p.getString("schema"))
                || !p.getBoolean("update_program") || p.getBoolean("full_spawn_admitted")
                || !"COMPLETE_SOURCE_UPDATE_GRAPH_HOST_ONLY".equals(p.getString("execution_scope"))
                || !"SOURCE_GRAPH_ORDER_NOT_UE_COMPILED_ORDER".equals(p.getString("random_order"))
                || !"solum.niagara-translation-summary/v2".equals(sourceDocument.getString("schema"))
                || !("RAW_VERIFIED".equals(sourceDocument.optString("contract_status"))
                    || "VERIFIED".equals(sourceDocument.optString("contract_status"))))
            throw new IllegalArgumentException("imported_source_update_packet_unverified");
        JSONObject source=sourceDocument.getJSONObject("source");
        String identity=p.getString("source_identity");
        if(emitter==null || !emitter.startsWith(source.getString("package")+".")
                || !identity.equals(emitter+".UpdateScript")
                || !source.getString("sha256").equals(p.getString("source_sha256"))
                || !"5.1.1-23901901 ++UE5+Release-5.1".equals(source.getString("engine")))
            throw new IllegalArgumentException("imported_source_update_original_identity_mismatch");
        JSONArray scripts=sourceDocument.getJSONArray("scripts");int matches=0;
        for(int i=0;i<scripts.length();i++) {
            JSONObject script=scripts.getJSONObject(i);
            if(!identity.equals(script.optString("object")))continue;
            JSONObject graphSource=script.getJSONObject("source");
            if(!("RAW_VERIFIED".equals(script.getString("status"))||"VERIFIED".equals(script.getString("status")))
                    || !"VERIFIED".equals(graphSource.getString("status"))||graphSource.getInt("candidate_count")!=1
                    || !"ENiagaraScriptUsage::ParticleUpdateScript".equals(script.getString("usage")))
                throw new IllegalArgumentException("imported_source_update_stage_unverified");
            matches++;
        }
        if(matches!=1)throw new IllegalArgumentException("imported_source_update_stage_not_unique");
        return parseParticleProgram(p,true);
    }

    /** Original single emission module transport; NOT full EmitterState,
     * controller, world input or renderer admission. */
    public static SolumVfxBirthProgram sourceEmissionResidual(JSONObject p,JSONObject sourceDocument,
            JSONObject moduleGraph,String emitter) throws Exception {
        return sourceStateResidual(p,sourceDocument,moduleGraph,emitter,false);
    }

    /** Original SystemState body only. The full System caller still owns
     * selected emitter handles, current inputs and invocation ordering. */
    public static SolumVfxBirthProgram sourceSystemStateResidual(JSONObject p,JSONObject sourceDocument,
            JSONObject moduleGraph) throws Exception {
        return sourceStateResidual(p,sourceDocument,moduleGraph,null,true);
    }

    private static SolumVfxBirthProgram sourceStateResidual(JSONObject p,JSONObject sourceDocument,
            JSONObject moduleGraph,String emitter,boolean system) throws Exception {
        boolean rate="SOURCE_SPAWN_RATE_ONLY_NOT_EMITTER_STATE".equals(p.optString("execution_scope"));
        boolean burst="SOURCE_SPAWN_BURST_ONLY_NOT_SCHEDULER".equals(p.optString("execution_scope"));
        boolean state="SOURCE_EMITTER_STATE_ONLY_NOT_FULL_CONTROLLER".equals(p.optString("execution_scope"));
        boolean systemState="SOURCE_SYSTEM_STATE_ONLY_NOT_SYSTEM_SCHEDULER".equals(p.optString("execution_scope"));
        if(!"solum.vfx-birth-program/v1".equals(p.getString("schema"))
                || !p.getBoolean("update_program") || p.getBoolean("full_spawn_admitted")
                || (system? !systemState:!(rate || burst || state))
                || !"ENiagaraSimTarget::CPUSim".equals(p.getString("sim_target"))
                || !"solum.niagara-translation-summary/v2".equals(sourceDocument.getString("schema"))
                || !("RAW_VERIFIED".equals(sourceDocument.optString("contract_status"))
                    || "VERIFIED".equals(sourceDocument.optString("contract_status"))))
            throw new IllegalArgumentException("imported_source_emission_packet_unverified");
        JSONObject source=sourceDocument.getJSONObject("source");String identity=p.getString("source_identity");
        String owner=emitter;
        if(system) {
            JSONArray roots=sourceDocument.getJSONArray("systems");
            if(roots.length()!=1)
                throw new IllegalArgumentException("imported_source_system_root_not_unique");
            owner=roots.getJSONObject(0).getString("object");
            if(!owner.startsWith(source.getString("package")+"."))
                throw new IllegalArgumentException("imported_source_system_root_wrong_package");
        }
        if(owner==null || (!system && !owner.startsWith(source.getString("package")+"."))
                || !identity.equals(owner+(system?".SystemUpdateScript":".EmitterUpdateScript"))
                || !source.getString("sha256").equals(p.getString("source_sha256"))
                || !"5.1.1-23901901 ++UE5+Release-5.1".equals(source.getString("engine"))
                || !"solum.niagara-versioned-graph-ir/v1".equals(moduleGraph.getString("schema"))
                || !p.getString("source_module_identity").equals(moduleGraph.getString("source_identity"))
                || !p.getString("source_module_sha256").equals(moduleGraph.getString("source_sha256"))
                || !p.getString("source_version").equals(moduleGraph.getString("selected_version")))
            throw new IllegalArgumentException("imported_source_emission_identity_or_revision_mismatch");
        String module=system?"/Niagara/Modules/System/SystemState.SystemState":
            rate?"/Niagara/Modules/Emitter/SpawnRate.SpawnRate":
            burst?"/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous":
            "/Niagara/Modules/Emitter/EmitterState.EmitterState";
        if(!module.equals(p.getString("source_module_identity")))
            throw new IllegalArgumentException("imported_source_emission_scope_module_mismatch");
        if(p.has("initial_history")) {
            if(!(state || systemState || rate) || !"SOURCE_MAP_GET_DEFAULTS".equals(p.getString("initial_history"))
                    || !p.getString("initialization_sha256").matches("[0-9a-f]{64}"))
                throw new IllegalArgumentException("imported_source_initial_history_unverified");
            requireEmptySourceInitializer(sourceDocument,owner,system);
            if(system) {
                JSONArray emitters=sourceDocument.getJSONArray("emitters");
                for(int e=0;e<emitters.length();e++)
                    requireEmptySourceInitializer(sourceDocument,emitters.getJSONObject(e).getString("object"),false);
            }
        }
        JSONArray scripts=sourceDocument.getJSONArray("scripts");int stages=0,calls=0;
        for(int i=0;i<scripts.length();i++) {
            JSONObject script=scripts.getJSONObject(i);if(!identity.equals(script.optString("object")))continue;
            if(!(system?"ENiagaraScriptUsage::SystemUpdateScript":"ENiagaraScriptUsage::EmitterUpdateScript").equals(script.getString("usage"))
                    || !("RAW_VERIFIED".equals(script.getString("status"))||"VERIFIED".equals(script.getString("status")))
                    || !"VERIFIED".equals(script.getJSONObject("source").getString("status"))
                    || script.getJSONObject("source").getInt("candidate_count")!=1)
                throw new IllegalArgumentException("imported_source_emission_stage_unverified");
            stages++;JSONArray functions=script.getJSONArray("function_calls");
            for(int f=0;f<functions.length();f++) {
                JSONObject call=functions.getJSONObject(f);
                if(!p.getString("source_call").equals(call.getString("node")))continue;
                if(!p.getString("source_module_identity").equals(call.getString("function_script"))
                        || (!call.isNull("selected_script_version")
                            && !p.getString("source_version").equals(call.getString("selected_script_version"))))
                    throw new IllegalArgumentException("imported_source_emission_call_mismatch");
                calls++;
            }
        }
        if(stages!=1 || calls!=1)throw new IllegalArgumentException("imported_source_emission_call_not_unique");
        JSONObject fields=p.getJSONObject("fields");
        String[] required=system?new String[]{"System.Age","System.LoopedAge","System.CurrentLoopDuration",
            "System.CurrentLoopDelay","System.LoopCount","System.ExecutionState","System.ExecutionStateSource",
            "System.NormalizedLoopAge","System.bCompleteOnInactive","Transient.FirstFrame"}
            :rate?new String[]{"Emitter.Module.SpawnOutputInfo.Count","Emitter.Module.SpawnOutputInfo.InterpStartDt",
            "Emitter.Module.SpawnOutputInfo.IntervalDt","Emitter.Module.SpawnOutputInfo.SpawnGroup","Emitter.Module.SpawnRemainder"}
            :burst?new String[]{"Emitter.Module.SpawnBurst.Count","Emitter.Module.SpawnBurst.InterpStartDt",
            "Emitter.Module.SpawnBurst.IntervalDt","Emitter.Module.SpawnBurst.SpawnGroup","Output.Module.HasSpawnedThisFrame"}
            :new String[]{"Emitter.Age","Emitter.CurrentLoopDuration","Emitter.DistanceTraveled","Emitter.ExecutionState",
            "Emitter.ExecutionStateSource","Emitter.LoopCount","Emitter.LoopedAge","Transient.FirstFrame",
            "Emitter.NormalizedLoopAge","Emitter.Scalability.DistanceFraction","Transient.ScalabilityEmitterExecutionState"};
        boolean sourceDelay=state && fields.has("Emitter.CurrentLoopDelay");
        if(sourceDelay) {
            JSONArray nodes=moduleGraph.getJSONArray("nodes");boolean declared=false;
            for(int n=0;n<nodes.length();n++) {
                JSONObject node=nodes.getJSONObject(n);
                if(!"NiagaraNodeParameterMapSet".equals(node.getString("kind")))continue;
                JSONArray pins=node.getJSONArray("pins");
                for(int i=0;i<pins.length();i++) {JSONObject pin=pins.getJSONObject(i);
                    if("Emitter.CurrentLoopDelay".equals(pin.getString("name"))
                            && "input".equals(pin.getString("direction"))
                            && "/Script/Niagara.NiagaraFloat".equals(pin.getJSONObject("type").optString("object")))declared=true;
                }
            }
            if(!declared)throw new IllegalArgumentException("imported_source_emitter_delay_not_declared");
        }
        if(fields.length()!=required.length+(sourceDelay?1:0))
            throw new IllegalArgumentException("imported_source_emission_output_incomplete");
        for(String field:required)if(!fields.has(field))
            throw new IllegalArgumentException("imported_source_emission_output_incomplete");
        return parseParticleProgram(p,true);
    }

    /** Independent source-summary gate, not trust in the compiled default tag. */
    private static void requireEmptySourceInitializer(JSONObject source,String owner,boolean system) throws Exception {
        String identity=owner+(system?".SystemSpawnScript":".EmitterSpawnScript");
        JSONArray scripts=source.getJSONArray("scripts");int found=0;
        for(int s=0;s<scripts.length();s++) {
            JSONObject script=scripts.getJSONObject(s);if(!identity.equals(script.optString("object")))continue;
            found++;
            JSONObject graph=script.getJSONObject("graph");
            if(!"USAGE_REACHABLE".equals(graph.getString("scope"))
                    || !"VERIFIED".equals(graph.getString("assignment_status"))
                    || script.getJSONArray("function_calls").length()!=0
                    || !"VERIFIED".equals(script.getJSONObject("source").getString("status")))
                throw new IllegalArgumentException("imported_source_initialization_not_passthrough");
            JSONArray nodes=script.getJSONObject("binding_graph").getJSONArray("nodes");
            if(nodes.length()!=graph.getInt("node_count") || nodes.length()<2)
                throw new IllegalArgumentException("imported_source_initialization_graph_incomplete");
            int inputs=0,outputs=0;
            for(int n=0;n<nodes.length();n++) {
                String kind=nodes.getJSONObject(n).getString("class");
                if("NiagaraNodeInput".equals(kind))inputs++;
                else if("NiagaraNodeOutput".equals(kind))outputs++;
                else if(!system || !"NiagaraNodeEmitter".equals(kind))
                    throw new IllegalArgumentException("imported_source_initialization_unknown_operation");
            }
            if(inputs!=1 || outputs!=1 || (!system && nodes.length()!=2))
                throw new IllegalArgumentException("imported_source_initialization_not_passthrough");
        }
        if(found!=1)throw new IllegalArgumentException("imported_source_initialization_not_unique");
    }

    private static SolumVfxBirthProgram parseParticleProgram(JSONObject p,boolean update) throws Exception {
        String target=p.getString("sim_target");
        if(!target.equals("ENiagaraSimTarget::GPUComputeSim") && !target.equals("ENiagaraSimTarget::CPUSim"))
            throw new IllegalArgumentException("imported_birth_backend_unverified");
        JSONArray code=p.getJSONArray("instructions");
        if(code.length()<1 || code.length()>512) throw new IllegalArgumentException("imported_birth_budget_invalid");
        SolumVfxBirthProgram.Instruction[] instructions=new SolumVfxBirthProgram.Instruction[code.length()];
        for(int i=0;i<instructions.length;i++) {
            JSONObject c=code.getJSONObject(i);
            String op=c.getString("op");
            if(op.startsWith("Numeric::")) {
                String name=op.substring(9);
                if(name.equals("Rand")) op="RAND";
                else if(name.equals("Rand Float")) op="RAND_FLOAT";
                else if(name.equals("Rand Integer")) op="RAND_INT";
                else if(name.equals("SeededRand")) op="SEEDED_RAND";
                else if(name.equals("SeededRand Float")) op="SEEDED_RAND_FLOAT";
                else if(name.equals("SeededRand Integer")) op="SEEDED_RAND_INT";
                else op=name.toUpperCase(java.util.Locale.ROOT);
            }
            JSONArray input=c.getJSONArray("args");
            if(input.length()>4) throw new IllegalArgumentException("imported_birth_arity_invalid");
            int[] args=new int[input.length()];
            for(int j=0;j<args.length;j++) args[j]=input.getInt(j);
            JSONArray constants=c.optJSONArray("values");
            if(constants!=null && constants.length()>4) throw new IllegalArgumentException("imported_birth_constant_invalid");
            double[] values=new double[constants==null?0:constants.length()];
            for(int j=0;j<values.length;j++) {
                Object v=constants.get(j);
                if(v instanceof Boolean) values[j]=(Boolean)v?1:0;
                else if(v instanceof Number) values[j]=((Number)v).doubleValue();
                else throw new IllegalArgumentException("imported_birth_constant_type_invalid");
            }
            instructions[i]=new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.valueOf(op),
                SolumVfxBirthProgram.Kind.valueOf(c.getString("kind").toUpperCase(java.util.Locale.ROOT)),
                c.getInt("width"),args,values,("CURRENT_PARTICLE_FIELD".equals(op)||"INITIAL_PARTICLE_FIELD".equals(op))
                    ?SolumVfxBirthProgram.Field.source(c.getString("source_field")).ordinal():c.optInt("component",0),
                "NATIVE_CURVE".equals(op)?c.getString("curve_receiver"):null,
                "NATIVE_CURVE".equals(op)?c.getString("curve_source_sha256"):null);
        }
        JSONObject mapped=p.getJSONObject("fields");
        SolumVfxBirthProgram.Field[] fields=new SolumVfxBirthProgram.Field[mapped.length()];
        int[] registers=new int[fields.length]; int count=0;
        java.util.Iterator<String> names=mapped.keys();
        while(names.hasNext()) {
            String name=names.next();fields[count]=SolumVfxBirthProgram.Field.source(name);
            registers[count++]=mapped.getInt(name);
        }
        return new SolumVfxBirthProgram(target.endsWith("::GPUComputeSim"),p.getBoolean("local_space"),
            p.getString("source_sha256"),p.isNull("source_version")?null:p.getString("source_version"),
            instructions,fields,registers,update,p.getString("source_identity"));
    }

    /** Source-derived, diagnostic-only setup. UE enum ordering is not certified. */
    public static final class ParticleSetup {
        public final SolumVfxParameterSource lifetime;
        public final SolumVfxParameterSource meshScale;
        public final SolumVfxColorSource color;
        public final float spawnRate;
        /** Diagnostic instant source burst; zero for existing rate emitters. */
        public final int burstCount;
        public final int budget;
        public final float[] axisScaleUE;
        public final float[] spriteSizeMeters;
        /** Min/max full width followed by min/max full height, in metres. */
        public final float[] spriteSizeRectMeters;
        public final float ribbonWidthMeters;

        private ParticleSetup(SolumVfxParameterSource lifetime,
                SolumVfxParameterSource meshScale, SolumVfxColorSource color,
                float spawnRate, int burstCount, int budget, float[] axisScaleUE,
                float[] spriteSizeMeters, float[] spriteSizeRectMeters,
                float ribbonWidthMeters) {
            this.lifetime = lifetime;
            this.meshScale = meshScale;
            this.color = color;
            this.spawnRate = spawnRate;
            this.burstCount = burstCount;
            this.budget = budget;
            this.axisScaleUE = axisScaleUE;
            this.spriteSizeMeters = spriteSizeMeters;
            this.spriteSizeRectMeters = spriteSizeRectMeters;
            this.ribbonWidthMeters = ribbonWidthMeters;
        }
    }

    private static ParticleSetup liveBirthSetup(JSONObject manifest, JSONObject setup) throws Exception {
        SolumVfxBirthProgram program = birthProgram(setup.getJSONObject("birth_program"));
        SolumVfxBirthProgram attached = birthProgram(manifest.getJSONObject("birth_program"));
        String consumer = manifest.getString("consumer");
        boolean sprite = "SPRITE".equals(consumer);
        boolean ribbon = "RIBBON".equals(consumer);
        if (!(sprite || ribbon || "MESH".equals(consumer))
                || !consumer.equals(setup.getString("consumer"))
                || !"SOURCE_SELECTED_LIVE_PROGRAM".equals(setup.getString("mode_certainty"))
                || !program.canonicalJson().equals(attached.canonicalJson())
                || setup.getBoolean("full_initialization"))
            throw new IllegalArgumentException("imported_birth_binding_mismatch");
        JSONArray life = setup.getJSONArray("lifetime_seconds");
        float low = finite(life.getDouble(0)), high = finite(life.getDouble(1));
        float rate = finite(setup.getDouble("spawn_rate_per_second"));
        int burst = setup.getInt("burst_count"), capacity = setup.getInt("budget");
        if (life.length()!=2 || !(0<low && low<=high && high<=30)
                || Math.abs(high-program.maximumLifetime)>0.00001f
                || !(rate>=0 && rate<=1000) || burst<0 || burst>128
                || capacity!=burst+(rate>0?(int)Math.ceil((double)rate*high)+1:0)
                || capacity<1 || capacity>128)
            throw new IllegalArgumentException("imported_birth_capacity_invalid");
        float[] rect = null;
        if (sprite) {
            if (!program.has(SolumVfxBirthProgram.Field.SPRITE_SIZE))
                throw new IllegalArgumentException("imported_birth_sprite_size_missing");
            JSONObject size = setup.getJSONObject("sprite_size_xy_meters");
            JSONArray lo=size.getJSONArray("min"), hi=size.getJSONArray("max");
            if(lo.length()!=2 || hi.length()!=2)
                throw new IllegalArgumentException("imported_birth_extent_arity");
            rect=new float[]{finite(lo.getDouble(0)),finite(hi.getDouble(0)),
                finite(lo.getDouble(1)),finite(hi.getDouble(1))};
            if(!(0<rect[0] && rect[0]<=rect[1] && rect[1]<=1000
                    && 0<rect[2] && rect[2]<=rect[3] && rect[3]<=1000))
                throw new IllegalArgumentException("imported_birth_extent_invalid");
        } else if (!program.has(ribbon?SolumVfxBirthProgram.Field.RIBBON_WIDTH
                :SolumVfxBirthProgram.Field.SCALE)) {
            throw new IllegalArgumentException("imported_birth_mesh_scale_missing");
        }
        float ribbonWidth=ribbon?finite(setup.getDouble("ribbon_width_meters")):0;
        if(ribbon && !(ribbonWidth>0 && ribbonWidth<=1000))
            throw new IllegalArgumentException("imported_birth_ribbon_width_invalid");
        // Capacity uses the envelope; rendering MUST consume attached live state.
        // No hash-based sampled birth values are retained as a fallback.
        return new ParticleSetup(SolumVfxParameterSource.constant(high),
            SolumVfxParameterSource.constant(1), SolumVfxColorSource.constant(1,1,1,1),
            rate,burst,capacity,null,null,rect,ribbonWidth);
    }

    public static ParticleSetup particleSetup(JSONObject manifest) throws Exception {
        JSONObject plan = manifest.getJSONObject("motion_adapters");
        JSONObject setup = plan.getJSONObject("particle_setup");
        if ("SOURCE_BIRTH_PROGRAM_DIAGNOSTIC".equals(setup.optString("status")))
            return liveBirthSetup(manifest, setup);
        String lifetimeMode = setup.getString("lifetime_mode_literal");
        String certainty = setup.getString("mode_certainty");
        boolean sprite = "SPRITE".equals(manifest.getString("consumer"));
        boolean ribbon = "RIBBON".equals(manifest.getString("consumer"));
        if (ribbon) {
            if (!"BOUNDED_ADAPTATION".equals(setup.getString("status"))
                    || !"NewEnumerator0".equals(lifetimeMode)
                    || !"NewEnumerator1".equals(setup.getString("ribbon_width_mode_literal"))
                    || !"DIRECT_FIELDS_ENUM_ORDER_UNVERIFIED".equals(certainty)
                    || !"NOT_EXECUTED".equals(setup.getString("tube_geometry_status"))
                    || !"NOT_LOWERED".equals(setup.getString("update_execution_status")))
                throw new IllegalArgumentException("imported_ribbon_setup_not_admitted");
            JSONArray life = setup.getJSONArray("lifetime_seconds");
            JSONArray tint = setup.getJSONArray("color_rgba");
            if (life.length() != 2 || tint.length() != 4)
                throw new IllegalArgumentException("imported_ribbon_setup_arity_invalid");
            float seconds = finite(life.getDouble(0));
            float maximum = finite(life.getDouble(1));
            float rate = finite(setup.getDouble("spawn_rate_per_second"));
            float width = finite(setup.getDouble("ribbon_width_meters"));
            int count = setup.getInt("budget");
            if (!(seconds > 0 && seconds == maximum && seconds <= 30
                    && rate > 0 && rate <= 1000 && width > 0 && width <= 1000
                    && count >= Math.ceil(rate * seconds) && count <= 128))
                throw new IllegalArgumentException("imported_ribbon_setup_range_invalid");
            float[] rgba = new float[4];
            for (int index = 0; index < rgba.length; index++) {
                rgba[index] = finite(tint.getDouble(index));
                if (rgba[index] < 0 || rgba[index] > 1024)
                    throw new IllegalArgumentException("imported_ribbon_color_range_invalid");
            }
            SolumVfxColorSource sourceColor =
                SolumVfxColorSource.constant(rgba[0], rgba[1], rgba[2], rgba[3]);
            JSONObject update = setup.optJSONObject("color_update");
            if (update != null) {
                String status = update.getString("status");
                if ("BOUNDED_COLOR_MODULE".equals(status)) {
                    if (!"/Niagara/Modules/Update/Color/Color.Color".equals(
                            update.getString("source_function"))
                            || !"PARTICLE_NORMALIZED_AGE".equals(
                                update.getString("time_domain")))
                        throw new IllegalArgumentException("imported_ribbon_color_source_invalid");
                    JSONArray curves = update.getJSONArray("channels");
                    if (curves.length() != 4)
                        throw new IllegalArgumentException("imported_ribbon_color_channel_count_invalid");
                    sourceColor = SolumVfxColorSource.channelCurves(
                        importedColorCurve(curves.getJSONArray(0), "red"),
                        importedColorCurve(curves.getJSONArray(1), "green"),
                        importedColorCurve(curves.getJSONArray(2), "blue"),
                        importedColorCurve(curves.getJSONArray(3), "alpha"),
                        importedColorCurve(update.getJSONArray("alpha_scale"), "alpha_scale"));
                } else if (!"NOT_PRESENT".equals(status) && !"NOT_LOWERED".equals(status)) {
                    throw new IllegalArgumentException("imported_ribbon_color_status_invalid");
                }
            }
            return new ParticleSetup(SolumVfxParameterSource.constant(seconds),
                SolumVfxParameterSource.constant(width), sourceColor,
                rate, 0, count, null, null, null, width);
        }
        if (sprite) {
            String sizeMode = setup.getString("sprite_size_mode_literal");
            boolean uniform = ("NewEnumerator1".equals(sizeMode)
                && "UNVERIFIED_UE51_ENUM_ORDER".equals(certainty))
                || ("NewEnumerator3".equals(sizeMode)
                    && ("VERIFIED_UE51_DIRECT_LIFETIME_UNIFORM_SIZE_ENUMS".equals(certainty)
                        || "VERIFIED_UE51_UNIFORM_SIZE_ENUM".equals(certainty)));
            boolean rectangular = "NewEnumerator2".equals(sizeMode)
                && "INFERRED_VECTOR2_SIZE_FROM_SOURCE_FIELDS".equals(certainty);
            if (!"BOUNDED_ADAPTATION".equals(setup.getString("status"))
                    || !("NewEnumerator1".equals(lifetimeMode)
                        || ("NewEnumerator0".equals(lifetimeMode)
                            && "NewEnumerator3".equals(sizeMode)
                            && "VERIFIED_UE51_DIRECT_LIFETIME_UNIFORM_SIZE_ENUMS"
                                .equals(certainty)))
                    || !(uniform || rectangular)
                    || !"NOT_LOWERED".equals(setup.getString("update_execution_status")))
                throw new IllegalArgumentException("imported_sprite_setup_not_admitted");
            JSONArray life = setup.getJSONArray("lifetime_seconds");
            JSONArray tint = setup.getJSONArray("color_rgba");
            if (life.length() != 2 || tint.length() != 4)
                throw new IllegalArgumentException("imported_sprite_setup_arity_invalid");
            float minLife = finite(life.getDouble(0));
            float maxLife = finite(life.getDouble(1));
            float[] size = null, rect = null;
            if (uniform) {
                JSONArray values = setup.getJSONArray("sprite_size_meters");
                if (values.length() != 2)
                    throw new IllegalArgumentException("imported_sprite_size_arity_invalid");
                size = new float[] {finite(values.getDouble(0)), finite(values.getDouble(1))};
            } else {
                JSONObject values = setup.getJSONObject("sprite_size_xy_meters");
                JSONArray lo = values.getJSONArray("min");
                JSONArray hi = values.getJSONArray("max");
                if (lo.length() != 2 || hi.length() != 2)
                    throw new IllegalArgumentException("imported_sprite_rect_arity_invalid");
                rect = new float[] {finite(lo.getDouble(0)), finite(hi.getDouble(0)),
                    finite(lo.getDouble(1)), finite(hi.getDouble(1))};
            }
            if (size != null && !(size[0] > 0 && size[0] <= size[1] && size[1] <= 1000))
                throw new IllegalArgumentException("imported_sprite_size_range_invalid");
            if (rect != null && !(rect[0] > 0 && rect[0] <= rect[1] && rect[1] <= 1000
                    && rect[2] > 0 && rect[2] <= rect[3] && rect[3] <= 1000))
                throw new IllegalArgumentException("imported_sprite_rect_range_invalid");
            float rate = finite(setup.getDouble("spawn_rate_per_second"));
            int count = setup.getInt("budget");
            JSONObject burst = setup.optJSONObject("burst");
            int burstCount = 0;
            if (burst != null) {
                String version = burst.optString("source_version", "");
                burstCount = burst.getInt("count");
                boolean instant = "INSTANT_BURST_DIAGNOSTIC".equals(
                    setup.optString("emission_kind", ""));
                if (!(instant || "COMBINED_RATE_BURST_DIAGNOSTIC".equals(
                        setup.optString("emission_kind", "")))
                        || !(instant ? "BOUNDED_INSTANT_BURST_DIAGNOSTIC"
                            : "BOUNDED_RATE_BURST_DIAGNOSTIC").equals(
                                burst.optString("execution_status", ""))
                        || !("2bf98148-4c8c7d22-b0e909bb-fe8aac7d".equals(version)
                            || "d8b33315-4794fc85-29c27191-50426501".equals(version))
                        || burstCount < 1 || burstCount > 128
                        || finite(burst.getDouble("time_seconds")) != 0.0f
                        || finite(burst.getDouble("probability")) != 1.0f)
                    throw new IllegalArgumentException("imported_sprite_burst_not_admitted");
            } else if (!"CONTINUOUS_RATE".equals(
                    setup.optString("emission_kind", "CONTINUOUS_RATE"))) {
                throw new IllegalArgumentException("imported_sprite_emission_kind_invalid");
            }
            boolean instant = "INSTANT_BURST_DIAGNOSTIC".equals(
                setup.optString("emission_kind", ""));
            if (!(minLife > 0 && minLife <= maxLife && maxLife <= 30
                    && (instant ? rate == 0.0f : rate > 0 && rate <= 1000)
                    && (instant ? count == burstCount
                        : count >= Math.ceil(rate * maxLife))
                    && (burstCount == 0 || instant
                        || count == burstCount + Math.ceil(rate * maxLife) + 1)
                    && count <= 128))
                throw new IllegalArgumentException("imported_sprite_setup_range_invalid");
            float[] rgba = new float[4];
            for (int index = 0; index < rgba.length; index++) {
                rgba[index] = finite(tint.getDouble(index));
                if (rgba[index] < 0 || rgba[index] > 1024)
                    throw new IllegalArgumentException("imported_sprite_color_range_invalid");
            }
            return new ParticleSetup(SolumVfxParameterSource.randomRange(minLife, maxLife),
                SolumVfxParameterSource.constant(1.0f),
                SolumVfxColorSource.constant(rgba[0], rgba[1], rgba[2], rgba[3]),
                rate, burstCount, count, null, size, rect, 0.0f);
        }
        String scaleMode = setup.getString("mesh_scale_mode_literal");
        boolean sourceConstant = "SOURCE_EVALUATED_CONSTANT_RESIDUAL".equals(certainty);
        if (sourceConstant) {
            JSONObject source = setup.getJSONObject("source_initialize");
            JSONObject context = source.getJSONObject("context");
            JSONArray residual = source.getJSONArray("unexecuted_outputs");
            if (!"SOURCE_EVALUATED_CONSTANT_RESIDUAL".equals(source.getString("status"))
                    || source.getBoolean("full_initialization")
                    || !"/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"
                        .equals(source.getString("source_identity"))
                    || !source.getString("source_sha256").matches("[a-f0-9]{64}")
                    || !context.getBoolean("local_space")
                    || residual.length() < 1 || residual.length() > 10
                    || !"Particles.MaterialRandom".equals(residual.getString(0))
                    || !"SOURCE_CONSTANT".equals(lifetimeMode)
                    || !"SOURCE_VECTOR3".equals(scaleMode))
                throw new IllegalArgumentException("imported_constant_initialize_source_invalid");
            boolean omittedColor = false;
            for (int index = 1; index < residual.length(); index++) {
                String field = residual.getString(index);
                if ("Particles.Color".equals(field) && !omittedColor) omittedColor = true;
                else if (!("Particles.Mass".equals(field) || "Particles.MeshIndex".equals(field)
                        || "Particles.SpriteRotation".equals(field) || "Particles.SpriteSize".equals(field)
                        || "Particles.UVScale".equals(field) || "Particles.RibbonFacing".equals(field)
                        || "Particles.RibbonTwist".equals(field) || "Particles.RibbonWidth".equals(field)))
                    throw new IllegalArgumentException("imported_constant_initialize_residual_invalid");
            }
            if (omittedColor != source.optBoolean("color_replaced_by_current_update", false))
                throw new IllegalArgumentException("imported_constant_color_overwrite_mismatch");
            if (omittedColor) {
                JSONArray operations = plan.getJSONArray("operations");
                int writes = 0;
                for (int index=0; index<operations.length(); index++) {
                    JSONObject operation = operations.getJSONObject(index);
                    if ("PARTICLE_COLOR_SOURCE".equals(operation.optString("operation", ""))
                            && "00b3524e6197251e4f3a748b1acff3fc9b345c0212a3ab1203865345d11361a7"
                                .equals(operation.optString("source_policy_sha256", ""))) writes++;
                }
                if (writes != 1) throw new IllegalArgumentException("imported_constant_color_overwrite_missing");
            }
            JSONObject fields = source.getJSONObject("fields");
            if (fields.getDouble("Particles.Lifetime") != setup.getJSONArray("lifetime_seconds").getDouble(0)
                    || setup.getJSONArray("lifetime_seconds").getDouble(0)
                        != setup.getJSONArray("lifetime_seconds").getDouble(1))
                throw new IllegalArgumentException("imported_constant_initialize_lifetime_mismatch");
            for (String[] pair : new String[][] {{"Particles.Color", "color_rgba"},
                    {"Particles.Scale", "mesh_axis_scale_ue"}}) {
                JSONArray from = fields.getJSONArray(pair[0]), to = setup.getJSONArray(pair[1]);
                if (from.length() != to.length())
                    throw new IllegalArgumentException("imported_constant_initialize_field_mismatch");
                for (int index=0; index<from.length(); index++)
                    if (from.getDouble(index) != to.getDouble(index))
                        throw new IllegalArgumentException("imported_constant_initialize_field_mismatch");
            }
        }
        if (!"BOUNDED_ADAPTATION".equals(setup.getString("status"))
                || !(sourceConstant || ("NewEnumerator1".equals(lifetimeMode)
                    && "NewEnumerator1".equals(scaleMode)
                    && "UNVERIFIED_UE_ENUM_ORDER".equals(certainty))
                    || ("NewEnumerator0".equals(lifetimeMode)
                    && ("NewEnumerator3".equals(scaleMode)
                        || "NewEnumerator4".equals(scaleMode))
                    && "INFERRED_SOURCE_FIELD_NOT_UE51_ENUM_ASSET".equals(certainty)))) {
            throw new IllegalArgumentException("imported_particle_setup_not_admitted");
        }
        JSONArray lifetime = setup.getJSONArray("lifetime_seconds");
        JSONArray meshScale = setup.getJSONArray("mesh_scale");
        JSONArray color = setup.getJSONArray("color_rgba");
        if (lifetime.length() != 2 || meshScale.length() != 2 || color.length() != 4) {
            throw new IllegalArgumentException("imported_particle_setup_arity_invalid");
        }
        float minLife = finite(lifetime.getDouble(0));
        float maxLife = finite(lifetime.getDouble(1));
        float minScale = finite(meshScale.getDouble(0));
        float maxScale = finite(meshScale.getDouble(1));
        float spawnRate = finite(setup.getDouble("spawn_rate_per_second"));
        String emissionKind = setup.optString("emission_kind", "CONTINUOUS_RATE");
        boolean combinedEmission = "COMBINED_RATE_BURST_DIAGNOSTIC".equals(emissionKind);
        int burstCount = 0;
        if ("INSTANT_BURST_DIAGNOSTIC".equals(emissionKind) || combinedEmission) {
            String burstVersion = setup.optString("burst_source_version", "");
            burstCount = setup.getInt("burst_count");
            if (finite(setup.getDouble("burst_time_seconds")) != 0.0f
                    || (combinedEmission ? spawnRate <= 0.0f : spawnRate != 0.0f)
                    || (combinedEmission && !("2bf98148-4c8c7d22-b0e909bb-fe8aac7d"
                            .equals(burstVersion) || "d8b33315-4794fc85-29c27191-50426501"
                            .equals(burstVersion)))
                    || burstCount < 1 || burstCount > 128
                    || (!combinedEmission && burstCount != setup.getInt("budget")))
                throw new IllegalArgumentException("imported_burst_schedule_invalid");
        } else if (!"CONTINUOUS_RATE".equals(emissionKind)) {
            throw new IllegalArgumentException("imported_emission_kind_invalid");
        }
        int budget = setup.getInt("budget");
        float[] axisScale = setup.isNull("mesh_axis_scale_ue") ? null
            : vector(setup.getJSONArray("mesh_axis_scale_ue"), 1024.0f);
        if ((sourceConstant || "NewEnumerator4".equals(scaleMode)) != (axisScale != null))
            throw new IllegalArgumentException("imported_particle_axis_mode_mismatch");
        if (axisScale != null)
            for (float component : axisScale) if (component <= 0)
                throw new IllegalArgumentException("imported_particle_axis_scale_invalid");
        if (!(minLife > 0 && minLife <= maxLife && maxLife <= 30
                && minScale > 0 && minScale <= maxScale && maxScale <= 1024
                && ((combinedEmission && spawnRate <= 1000
                        && budget == burstCount + Math.ceil(spawnRate * maxLife) + 1)
                    || (burstCount > 0 && !combinedEmission && budget == burstCount)
                    || (burstCount == 0 && spawnRate > 0 && spawnRate <= 1000
                        && budget >= Math.ceil(spawnRate * maxLife)))
                && budget <= 128)) {
            throw new IllegalArgumentException("imported_particle_setup_range_invalid");
        }
        float[] rgba = new float[4];
        for (int index = 0; index < rgba.length; index++) {
            rgba[index] = finite(color.getDouble(index));
            if (rgba[index] < 0 || rgba[index] > 128) {
                throw new IllegalArgumentException("imported_particle_color_range_invalid");
            }
        }
        return new ParticleSetup(SolumVfxParameterSource.randomRange(minLife, maxLife),
            SolumVfxParameterSource.randomRange(minScale, maxScale),
            SolumVfxColorSource.constant(rgba[0], rgba[1], rgba[2], rgba[3]),
            spawnRate, burstCount, budget, axisScale, null, null, 0.0f);
    }

    public static SolumVfxSystem.Space emitterSpace(JSONObject manifest) throws Exception {
        JSONObject plan = manifest.getJSONObject("motion_adapters");
        if (!plan.has("source_emitter_local_space")
                || plan.isNull("source_emitter_local_space")) {
            throw new IllegalArgumentException("imported_emitter_space_unverified");
        }
        Object local = plan.get("source_emitter_local_space");
        if (!(local instanceof Boolean)) {
            throw new IllegalArgumentException("imported_emitter_space_invalid");
        }
        return ((Boolean)local) ? SolumVfxSystem.Space.ENTITY : SolumVfxSystem.Space.WORLD;
    }

    private static float finite(double value) {
        if (!Double.isFinite(value) || value > Float.MAX_VALUE || value < -Float.MAX_VALUE) {
            throw new IllegalArgumentException("imported_particle_value_nonfinite");
        }
        return (float)value;
    }

    private static SolumCurveAssetV1 importedColorCurve(JSONArray rows, String channel)
            throws Exception {
        if (rows.length() < 1 || rows.length() > 32)
            throw new IllegalArgumentException("imported_ribbon_curve_key_count_invalid");
        SolumCurveAssetV1.Key[] keys = new SolumCurveAssetV1.Key[rows.length()];
        double previous = -1.0;
        for (int index = 0; index < rows.length(); index++) {
            JSONObject row = rows.getJSONObject(index);
            double time = row.getDouble("time");
            if (!Double.isFinite(time) || time < 0 || time > 1 || time <= previous)
                throw new IllegalArgumentException("imported_ribbon_curve_time_invalid");
            previous = time;
            keys[index] = new SolumCurveAssetV1.Key(time,
                row.getDouble("value"), row.getDouble("arrive_tangent"),
                row.getDouble("leave_tangent"),
                SolumCurveAssetV1.Interpolation.valueOf(row.getString("interpolation")));
        }
        return SolumCurveAssetV1.of("imported.ribbon." + channel, keys);
    }

    public static SolumVfxSystem.Module[] modules(JSONObject manifest) throws Exception {
        JSONObject plan = manifest.getJSONObject("motion_adapters");
        if (!"solum.vfx-semantic-adapters/v1".equals(plan.getString("schema"))
                || plan.getBoolean("ready_for_full_effect")
                || !"UPDATE_ONLY_NO_GPU_DOUBLE_EXECUTION".equals(
                    plan.getString("dispatch_policy"))) {
            throw new IllegalArgumentException("imported_semantic_plan_contract_invalid");
        }
        JSONArray operations = plan.getJSONArray("operations");
        ArrayList<SolumVfxSystem.Module> modules = new ArrayList<>();
        boolean dynamic = false, meshScale = false, particleAlpha = false,
            spriteScale = false, particleClock = false, particleColor = false;
        SolumVfxParameterSource[] dynamicChannels = {
            SolumVfxParameterSource.constant(0), SolumVfxParameterSource.constant(0),
            SolumVfxParameterSource.constant(0), SolumVfxParameterSource.constant(0)};
        int dynamicMask = 0;
        JSONObject setup = plan.optJSONObject("particle_setup");
        if (setup != null && "SOURCE_EVALUATED_CONSTANT_RESIDUAL".equals(
                setup.optString("mode_certainty", ""))) {
            particleSetup(manifest); // validate source fields before using its position
            JSONArray position = setup.getJSONObject("source_initialize")
                .getJSONObject("fields").getJSONArray("Particles.Position");
            float[] p = vector(position, 100000.0f);
            modules.add(SolumVfxSystem.Module.vector("imported_initial_position",
                SolumVfxSystem.ModuleType.POSITION_OFFSET,
                SolumVfxParameterSource.constant(p[1] * .01f),
                SolumVfxParameterSource.constant(p[2] * .01f),
                SolumVfxParameterSource.constant(-p[0] * .01f)));
        }
        for (int index = 0; index < operations.length(); index++) {
            JSONObject operation = operations.getJSONObject(index);
            if (!"BOUNDED_ADAPTATION".equals(operation.getString("status"))) {
                throw new IllegalArgumentException("imported_semantic_status_unverified");
            }
            switch (operation.getString("operation")) {
                case "PARTICLE_STATE_CLOCK": {
                    int policy = operation.getInt("policy_flags");
                    String version = operation.getString("selected_script_version");
                    int expected = (operation.getBoolean("kill_when_lifetime_elapsed") ? 1 : 0)
                        | (operation.getBoolean("loop_lifetime") ? 2 : 0)
                        | (operation.getBoolean("die_when_deactivated") ? 4 : 0)
                        | (operation.getBoolean("clamp_normalized_age_when_kill") ? 8 : 0);
                    if (particleClock || !SolumVfxParticleClock.validPolicy(policy)
                            || policy != expected
                            || !"SOURCE_DERIVED_CLOCK_SUBSET".equals(
                                operation.getString("execution_status"))
                            || !"bc94b337bbb1036ef3f058b691494bcfa88e738390d9999edf78ef3a215ab09d"
                                .equals(operation.getString("source_sha256"))
                            || !("ae768863-410258ab-bb1aca98-a10435b9".equals(version)
                                || "5257d106-49130170-9e7d6b92-13dee327".equals(version))
                            || ((policy & 8) != 0)
                                != "5257d106-49130170-9e7d6b92-13dee327".equals(version))
                        throw new IllegalArgumentException("imported_particle_clock_source_invalid");
                    modules.add(SolumVfxSystem.Module.scalar("imported_particle_clock",
                        SolumVfxSystem.ModuleType.PARTICLE_STATE_CLOCK,
                        SolumVfxParameterSource.constant(policy)));
                    particleClock = true;
                    break;
                }
                case "INITIAL_VELOCITY_UE_RANDOM_VECTOR": {
                    if (!"UNVERIFIED_UE_RANDOM_STREAM".equals(
                            operation.getString("random_stream_certainty"))) {
                        throw new IllegalArgumentException("imported_velocity_random_contract_invalid");
                    }
                    float[] min = vector(operation.getJSONArray("min_mps"), 1000.0f);
                    float[] max = vector(operation.getJSONArray("max_mps"), 1000.0f);
                    for (int axis = 0; axis < 3; axis++) {
                        if (min[axis] > max[axis]) {
                            throw new IllegalArgumentException("imported_velocity_bounds_invalid");
                        }
                    }
                    modules.add(SolumVfxSystem.Module.vector("imported_initial_velocity",
                        SolumVfxSystem.ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(min[0], max[0]),
                        SolumVfxParameterSource.randomRange(min[1], max[1]),
                        SolumVfxParameterSource.randomRange(min[2], max[2])));
                    break;
                }
                case "CONSTANT_ACCELERATION_UE": {
                    if (!"ANALYTIC_CONSTANT_FORCE_NOT_UE_SOLVER_PARITY".equals(
                            operation.getString("solver_certainty"))) {
                        throw new IllegalArgumentException("imported_acceleration_contract_invalid");
                    }
                    float[] acceleration = vector(operation.getJSONArray("mps2"), 1000.0f);
                    modules.add(SolumVfxSystem.Module.vector("imported_acceleration",
                        SolumVfxSystem.ModuleType.ACCELERATION,
                        SolumVfxParameterSource.constant(acceleration[0]),
                        SolumVfxParameterSource.constant(acceleration[1]),
                        SolumVfxParameterSource.constant(acceleration[2])));
                    break;
                }
                case "DYNAMIC_MATERIAL_0_PRESERVE": {
                    int channel = operation.getInt("channel");
                    if (channel < 0 || channel > 3 || (dynamicMask & (1 << channel)) != 0
                            || operation.getBoolean("write_enabled")
                            || !"12abe7252c86dde9bee532eb50a338156886d8db3003f08f33230de1c466779d"
                                .equals(operation.getString("source_policy_sha256")))
                        throw new IllegalArgumentException("imported_dynamic_preserve_policy_invalid");
                    // No curve sampling for a source-disabled channel. Its diagnostic
                    // prior remains unchanged; full birth-state certification is separate.
                    dynamicMask |= 1 << channel;
                    break;
                }
                case "PARTICLE_COLOR_SOURCE": {
                    requireAgeClock(operation);
                    JSONArray sources = operation.getJSONArray("sources");
                    if (particleColor || sources.length() != 4
                            || !"00b3524e6197251e4f3a748b1acff3fc9b345c0212a3ab1203865345d11361a7"
                                .equals(operation.getString("source_policy_sha256")))
                        throw new IllegalArgumentException("imported_color_source_invalid");
                    SolumVfxParameterSource[] rgba = new SolumVfxParameterSource[4];
                    for (int channel = 0; channel < 4; channel++) {
                        JSONObject channelSource = sources.getJSONObject(channel);
                        if ("CURVE".equals(channelSource.getString("kind")))
                            rgba[channel] = source(channelSource.getJSONObject("curve"));
                        else if ("CONSTANT".equals(channelSource.getString("kind")))
                            rgba[channel] = SolumVfxParameterSource.constant(
                                finite(channelSource.getDouble("value")));
                        else throw new IllegalArgumentException("imported_color_channel_kind_invalid");
                    }
                    modules.add(new SolumVfxSystem.Module("imported_color_source",
                        SolumVfxSystem.Stage.UPDATE, SolumVfxSystem.ModuleType.COLOR_OVER_LIFETIME,
                        true, rgba[0], rgba[1], rgba[2], rgba[3],
                        SolumVfxSystem.CollisionMode.NONE, SolumVfxSystem.CollisionResponse.KILL));
                    particleColor = true;
                    break;
                }
                case "DYNAMIC_MATERIAL_0_X":
                case "DYNAMIC_MATERIAL_0_Y":
                case "DYNAMIC_MATERIAL_0_Z":
                case "DYNAMIC_MATERIAL_0_W":
                    requireAgeClock(operation);
                    JSONArray curves = operation.getJSONArray("curves");
                    int channel = "XYZW".indexOf(operation.getString("operation")
                        .charAt(operation.getString("operation").length() - 1));
                    if (channel < 0 || (dynamicMask & (1 << channel)) != 0 || curves.length() != 1) {
                        throw new IllegalArgumentException("imported_dynamic0_curve_ambiguous");
                    }
                    // One existing four-component stream, not independent emitters or
                    // layer uniforms. Unbound channels remain diagnostic zero residuals;
                    // these do not certify the source module's complete write policy.
                    dynamicChannels[channel] = source(curves.getJSONObject(0));
                    dynamicMask |= 1 << channel;
                    dynamic = true;
                    break;
                case "MESH_SCALE_UE_XYZ":
                    requireAgeClock(operation);
                    curves = operation.getJSONArray("curves");
                    if (meshScale || curves.length() != 3) {
                        throw new IllegalArgumentException("imported_mesh_scale_curves_ambiguous");
                    }
                    modules.add(SolumVfxSystem.Module.vector("imported_mesh_axis_scale",
                        SolumVfxSystem.ModuleType.MESH_AXIS_SCALE_OVER_LIFETIME,
                        source(curves.getJSONObject(0)), source(curves.getJSONObject(1)),
                        source(curves.getJSONObject(2))));
                    meshScale = true;
                    break;
                case "PARTICLE_ALPHA_CURVE":
                    requireAgeClock(operation);
                    curves = operation.getJSONArray("curves");
                    if (particleAlpha || curves.length() != 1) {
                        throw new IllegalArgumentException("imported_particle_alpha_curve_ambiguous");
                    }
                    modules.add(SolumVfxSystem.Module.scalar("imported_particle_alpha_curve",
                        SolumVfxSystem.ModuleType.OPACITY_OVER_LIFETIME,
                        source(curves.getJSONObject(0))));
                    particleAlpha = true;
                    break;
                case "PARTICLE_UNIFORM_SPRITE_SCALE_CURVE":
                    if (!"PARTICLE_NORMALIZED_AGE_UNVERIFIED_UE_MODULE_BODY".equals(
                            operation.getString("time_input"))) {
                        throw new IllegalArgumentException("imported_sprite_scale_clock_unverified");
                    }
                    curves = operation.getJSONArray("curves");
                    if (spriteScale || curves.length() != 1) {
                        throw new IllegalArgumentException("imported_sprite_scale_curve_ambiguous");
                    }
                    modules.add(SolumVfxSystem.Module.scalar("imported_sprite_scale_curve",
                        SolumVfxSystem.ModuleType.SCALE_OVER_LIFETIME,
                        source(curves.getJSONObject(0))));
                    spriteScale = true;
                    break;
                default:
                    throw new IllegalArgumentException("imported_semantic_operation_unsupported_"
                        + operation.getString("operation"));
            }
        }
        if (dynamic) modules.add(SolumVfxSystem.Module.dynamicMaterial0("imported_dynamic0_curve",
            dynamicChannels[0], dynamicChannels[1], dynamicChannels[2], dynamicChannels[3]));
        return modules.toArray(new SolumVfxSystem.Module[0]);
    }

    private static void requireAgeClock(JSONObject operation) throws Exception {
        if (!"PARTICLE_NORMALIZED_AGE_UNVERIFIED_UE_FUNCTION_BODY".equals(
                operation.getString("time_input"))) {
            throw new IllegalArgumentException("imported_semantic_clock_unverified");
        }
    }

    private static float[] vector(JSONArray raw, float bound) throws Exception {
        if (raw.length() != 3) throw new IllegalArgumentException("imported_vector_arity_invalid");
        float[] result = new float[3];
        for (int axis = 0; axis < 3; axis++) {
            result[axis] = finite(raw.getDouble(axis));
            if (Math.abs(result[axis]) > bound)
                throw new IllegalArgumentException("imported_vector_unbounded");
        }
        return result;
    }

    private static SolumVfxParameterSource source(JSONObject curve) throws Exception {
        JSONArray raw = curve.getJSONArray("keys");
        if (raw.length() < 1 || raw.length() > SolumCurveAssetV1.MAX_KEYS) {
            throw new IllegalArgumentException("imported_curve_key_budget_invalid");
        }
        SolumCurveAssetV1.Key[] keys = new SolumCurveAssetV1.Key[raw.length()];
        for (int index = 0; index < raw.length(); index++) {
            JSONObject key = raw.getJSONObject(index);
            keys[index] = new SolumCurveAssetV1.Key(
                key.getDouble("time"), key.getDouble("value"),
                key.getDouble("arrive_tangent"), key.getDouble("leave_tangent"),
                SolumCurveAssetV1.Interpolation.valueOf(key.getString("interpolation")));
        }
        String post = curve.optString("post_infinity_extrap", "");
        String pre = curve.optString("pre_infinity_extrap", "");
        double lastTime = keys[keys.length - 1].time;
        boolean single = keys.length == 1;
        boolean domainValid = single ? lastTime >= 0.0 && lastTime <= 1.0
            : keys[0].time >= 0.0 && keys[0].time < lastTime && lastTime <= 1.0
                && (keys[0].time == 0.0 || "RCCE_None".equals(pre) || "RCCE_Constant".equals(pre))
                && (lastTime == 1.0 || "RCCE_None".equals(post) || "RCCE_Constant".equals(post));
        if (!domainValid) {
            throw new IllegalArgumentException("imported_curve_normalized_domain_invalid");
        }
        return SolumVfxParameterSource.curve(SolumCurveAssetV1.of(
            curve.getString("asset_id"), keys));
    }
}
