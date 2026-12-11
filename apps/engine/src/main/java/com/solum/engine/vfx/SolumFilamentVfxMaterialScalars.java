package com.solum.engine.vfx;

import com.google.android.filament.MaterialInstance;
import com.google.android.filament.Material;
import com.google.android.filament.Engine;
import com.google.android.filament.RenderableManager;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/** One current owner member's scalar bridge into an existing Filament MID.
 *
 * <p>The authoritative actor/resource owner supplies its actual created MID,
 * admitted source identity and continuation port. This object neither creates
 * a replacement material nor owns a renderer/actor registry. The resource owner
 * MUST close it before destroying/replacing that MID. A different actor needs
 * a different MID and bridge; recipe-wide shared instances are not actor MIDs.</p>
 *
 * <p>Construct and use on the material's Filament thread. Source defaults are
 * installed before this bridge is returned. Counters acknowledge successful
 * material API calls only, NOT GPU command construction or presented pixels.</p>
 */
public final class SolumFilamentVfxMaterialScalars
        implements SolumVfxRuntime.OwnerTimelineInstancePort, AutoCloseable {
    /** Targeted diagnostic after actual primitive assignment. Reads the native
     * RenderableManager slot, not the import/Conductor plan. A getter returns a
     * new Java wrapper, so compare native identities rather than object identity.
     * This proves renderer component state, NOT command admission/pixels. Keep
     * it out of timing runs: native getter/wrapper allocation is deliberate.
     */
    public static void verifyRenderableAssignment(RenderableManager manager,
            int renderable,int primitive,MaterialInstance expected) {
        if(manager==null || renderable==0 || primitive<0 || expected==null
                || expected.getNativeObject()==0 || primitive>=manager.getPrimitiveCount(renderable))
            throw new IllegalArgumentException("vfx_native_material_receipt_target_invalid");
        MaterialInstance actual=manager.getMaterialInstanceAt(renderable,primitive);
        if(actual==null || actual.getNativeObject()!=expected.getNativeObject())
            throw new IllegalStateException("vfx_native_material_receipt_assignment_mismatch");
    }

    /** One explicitly owned native MID, never a recipe-wide cached instance.
     * The caller supplies the admitted, fully initialized source-parent material
     * (including its texture bindings). Filament duplicates the native instance,
     * so this bridge does not reconstruct or silently omit parent parameters.
     * Before close, the component/resource owner must detach this instance from
     * its renderables. Parent material and textures stay owned by that owner.
     */
    public static final class OwnedInstance implements AutoCloseable {
        public final SolumFilamentVfxMaterialScalars scalars;
        private final Engine engine;
        private final Thread thread=Thread.currentThread();
        private MaterialInstance instance;
        private OwnedInstance(Engine engine,MaterialInstance instance,
                SolumFilamentVfxMaterialScalars scalars) {
            this.engine=engine;this.instance=instance;this.scalars=scalars;
        }
        public MaterialInstance material() {
            requireThread();
            if(instance==null)throw new IllegalStateException("vfx_owned_mid_released");
            scalars.requireCurrent();
            return instance;
        }
        private void requireThread() {
            if(Thread.currentThread()!=thread)
                throw new IllegalStateException("vfx_owned_mid_wrong_thread");
        }
        @Override public void close() {
            requireThread();
            if(instance==null)return;
            // Invalidate callbacks before native destruction. Retain the handle
            // on a native failure so the resource owner can retry cleanup.
            scalars.close();
            engine.destroyMaterialInstance(instance);
            instance=null;
        }
    }

    /** Preparation-only factory; does not assign a Blueprint member or start an
     * effect. Publish the returned resource only at the original source call /
     * assignment boundary. Current parent provenance is the caller's authority.
     */
    public static OwnedInstance createOwned(Engine engine,MaterialInstance currentParent,
            String ownerInstanceId,String memberGuid,String memberName,String materialParent,
            Scalar[] scalars,SolumVfxRuntime.OwnerTimelinePort owner) {
        if(engine==null || currentParent==null || ownerInstanceId==null || ownerInstanceId.isEmpty())
            throw new IllegalArgumentException("vfx_owned_mid_current_parent_missing");
        MaterialInstance instance=MaterialInstance.duplicate(currentParent,ownerInstanceId);
        if(instance==null)throw new IllegalStateException("vfx_owned_mid_native_creation_failed");
        try {
            SolumFilamentVfxMaterialScalars bridge=new SolumFilamentVfxMaterialScalars(
                ownerInstanceId,memberGuid,memberName,materialParent,instance,scalars,owner);
            return new OwnedInstance(engine,instance,bridge);
        } catch(RuntimeException failure) {
            try { engine.destroyMaterialInstance(instance); }
            catch(RuntimeException cleanup) { if(cleanup!=failure)failure.addSuppressed(cleanup); }
            throw failure;
        }
    }

    /** The existing resource owner resolves ONLY a current, initialized source
     * parent. No recipe alias, asset-name selection or implicit surface fallback. */
    public interface CurrentParentSource {
        MaterialInstance currentParent(String sourceMaterialIdentity);
    }

    /** Actual current component slot, supplied by its scene/resource owner.
     * Not a Blueprint object path, global material cache or decision receipt. */
    public interface CurrentDecalComponent {
        CurrentDecalSlot currentDecalSlot();
    }
    public static final class CurrentDecalSlot implements AutoCloseable {
        private final Engine engine;
        private final String ownerInstanceId;
        private final int entity,primitive;
        private int renderable;
        private final MaterialInstance original;
        private long expectedMaterial;
        private final Thread thread=Thread.currentThread();
        private boolean active=true;
        private int assignments;
        public CurrentDecalSlot(Engine engine,String ownerInstanceId,int entity,int primitive) {
            if(engine==null || ownerInstanceId==null || ownerInstanceId.isEmpty() || entity==0 || primitive<0)
                throw new IllegalArgumentException("vfx_decal_current_component_missing");
            this.engine=engine;this.ownerInstanceId=ownerInstanceId;this.entity=entity;this.primitive=primitive;
            RenderableManager manager=engine.getRenderableManager();renderable=manager.getInstance(entity);
            if(renderable==0 || primitive>=manager.getPrimitiveCount(renderable))
                throw new IllegalArgumentException("vfx_decal_current_native_slot_missing");
            original=manager.getMaterialInstanceAt(renderable,primitive);
            if(original==null || original.getNativeObject()==0)throw new IllegalArgumentException("vfx_decal_original_material_missing");
            expectedMaterial=original.getNativeObject();
        }
        private void requireCurrent() {
            if(Thread.currentThread()!=thread || !active)
                throw new IllegalStateException("vfx_decal_component_released_or_generation_changed");
            RenderableManager manager=engine.getRenderableManager();
            int current=manager.getInstance(entity);
            if(current==0 || primitive>=manager.getPrimitiveCount(current))
                throw new IllegalStateException("vfx_decal_component_released_or_generation_changed");
            MaterialInstance actual=manager.getMaterialInstanceAt(current,primitive);
            if(actual==null || actual.getNativeObject()==0 || actual.getNativeObject()!=expectedMaterial)
                throw new IllegalStateException("vfx_decal_component_material_changed_externally");
            renderable=current;
        }
        private void validateAssignment(OwnedInstance value) {
            requireCurrent();
            if(value==null || value.engine!=engine || !ownerInstanceId.equals(value.scalars.ownerInstanceId))
                throw new IllegalArgumentException("vfx_decal_foreign_engine_or_owner_mid");
            value.material();
        }
        private void assign(OwnedInstance value) {
            validateAssignment(value);
            MaterialInstance material=value.material();
            engine.getRenderableManager().setMaterialInstanceAt(renderable,primitive,material);
            expectedMaterial=material.getNativeObject();assignments++;
        }
        public int assignments() {requireCurrent();return assignments;}
        public void restore() {
            requireCurrent();
            if(original.getNativeObject()==0)
                throw new IllegalStateException("vfx_decal_original_material_released");
            engine.getRenderableManager().setMaterialInstanceAt(renderable,primitive,original);
            expectedMaterial=original.getNativeObject();
        }
        @Override public void close() {
            if(Thread.currentThread()!=thread)throw new IllegalStateException("vfx_decal_component_close_wrong_thread");
            active=false;
        }
    }
    public static final class NativeAssignmentCall {
        final String node,input,value,then;
        final String[] receivers;
        public NativeAssignmentCall(String node,String input,String receiver,String value,String then) {
            this(node,input,new String[]{receiver},value,then);
        }
        public NativeAssignmentCall(String node,String input,String[] receivers,String value,String then) {
            for(String identity:new String[]{node,input,value,then})if(identity==null || identity.isEmpty())
                throw new IllegalArgumentException("vfx_decal_assignment_source_pin_missing");
            if(receivers==null || receivers.length==0 || receivers.length>64)
                throw new IllegalArgumentException("vfx_decal_assignment_target_budget");
            this.receivers=receivers.clone();
            for(String receiver:this.receivers)if(receiver==null || receiver.isEmpty())
                throw new IllegalArgumentException("vfx_decal_assignment_target_missing");
            this.node=node;this.input=input;this.value=value;this.then=then;
        }
    }
    /** Source SetDecalMaterial consumes actual component and MID handles after
     * canonical data resolution; unknown sibling calls remain unadmitted. */
    public static final class NativeAssignmentActions implements SolumVfxRuntime.OwnerTypedNativePort {
        private final NativeAssignmentCall[] calls;
        private SolumVfxRuntime.BoundOwnerExecution owner;
        public NativeAssignmentActions(NativeAssignmentCall[] calls) {
            if(calls==null || calls.length>64)throw new IllegalArgumentException("vfx_decal_assignment_call_budget");
            this.calls=calls.clone();
            for(int i=0;i<calls.length;i++) {
                if(calls[i]==null)throw new IllegalArgumentException("vfx_decal_assignment_call_missing");
                for(int j=0;j<i;j++)if(calls[i].input.equals(calls[j].input))
                    throw new IllegalArgumentException("vfx_decal_assignment_duplicate_call");
            }
        }
        private NativeAssignmentCall call(String node,String operation,String input) {
            if(!"SetDecalMaterial".equals(operation))return null;
            for(NativeAssignmentCall call:calls)if(call.node.equals(node) && call.input.equals(input))return call;
            return null;
        }
        public boolean accepts(String n,String o,String i){return call(n,o,i)!=null;}
        public void bindOwner(SolumVfxRuntime.BoundOwnerExecution owner) {
            if(owner==null || this.owner!=null)throw new IllegalArgumentException("vfx_decal_assignment_owner_rebound");
            this.owner=owner;
        }
        public void execute(String n,String o,String i,SolumVfxRuntime.BoundOwnerData data,SolumVfxRuntime.BoundOwnerExecution owner) {
            NativeAssignmentCall call=call(n,o,i);
            if(call==null || owner==null || owner!=this.owner)throw new IllegalStateException("vfx_decal_assignment_stale_owner");
            Object value=data.read(call.value).reference();
            if(!(value instanceof OwnedInstance))
                throw new IllegalArgumentException("vfx_decal_assignment_actual_component_and_mid_required");
            // UE5.1 CallFunctionHandler emits one call for each self LinkedTo,
            // then ONE execution continuation. Multi-target self is not a value merge.
            for(String pin:call.receivers) {
                Object target=data.read(pin).reference();
                if(target instanceof CurrentDecalComponent)target=((CurrentDecalComponent)target).currentDecalSlot();
                if(!(target instanceof CurrentDecalSlot))throw new IllegalArgumentException("vfx_decal_assignment_actual_component_required");
                ((CurrentDecalSlot)target).validateAssignment((OwnedInstance)value);
            }
            for(String pin:call.receivers) {
                Object target=data.read(pin).reference();
                CurrentDecalSlot slot=target instanceof CurrentDecalComponent?
                    ((CurrentDecalComponent)target).currentDecalSlot():(CurrentDecalSlot)target;
                slot.assign((OwnedInstance)value);
            }
            owner.resume(call.then);
        }
        public void invalidated(){owner=null;}
    }

    public static final class NativeCreationCall {
        final String node,input,parent,returnPin,then,memberGuid,memberName;
        final Scalar[] scalars;
        public NativeCreationCall(String node,String input,String parent,String returnPin,String then,
                String memberGuid,String memberName,Scalar[] scalars) {
            if(node==null || node.isEmpty() || input==null || input.isEmpty() || parent==null
                    || !parent.startsWith("/") || !parent.contains(".") || returnPin==null || returnPin.isEmpty()
                    || then==null || then.isEmpty() || memberGuid==null || !memberGuid.matches("[0-9A-Fa-f]{32}")
                    || memberGuid.equals("00000000000000000000000000000000") || memberName==null || memberName.isEmpty()
                    || scalars==null || scalars.length<1 || scalars.length>64)
                throw new IllegalArgumentException("vfx_source_mid_creation_contract_invalid");
            this.node=node;this.input=input;this.parent=parent;this.returnPin=returnPin;this.then=then;
            this.memberGuid=memberGuid;this.memberName=memberName;this.scalars=scalars.clone();
            for(Scalar scalar:this.scalars)if(scalar==null)
                throw new IllegalArgumentException("vfx_source_mid_creation_scalar_missing");
        }
    }

    /** Current game-world source CreateMID boundary, composed with existing
     * owner routing/setters. Does not launch an actor or invent editor persistence.
     * Original OptionalName/CreationFlags must be certified by the adapter.
     * Invalidation closes callbacks, NOT attached native resources. The component
     * owner detaches consumers and calls closeAfterDetach before native teardown.
     */
    public static final class NativeCreationActions implements SolumVfxRuntime.OwnerExecutionPort {
        private final Engine engine;
        private final String instanceId;
        private final SolumVfxRuntime.OwnerInstanceData fields;
        private final NativeCreationCall[] calls;
        private final CurrentParentSource parents;
        private final SolumVfxRuntime.OwnerExecutionPort remaining;
        private final OwnedInstance[] created=new OwnedInstance[64];
        private final Thread thread=Thread.currentThread();
        private SolumVfxRuntime.BoundOwnerExecution owner;
        private int count;
        private boolean invalid;
        public NativeCreationActions(Engine engine,String instanceId,boolean currentGameWorld,
                SolumVfxRuntime.OwnerInstanceData fields,NativeCreationCall[] calls,
                CurrentParentSource parents,SolumVfxRuntime.OwnerExecutionPort remaining) {
            if(engine==null || instanceId==null || instanceId.isEmpty() || !currentGameWorld || fields==null
                    || calls==null || calls.length<1 || calls.length>64 || parents==null || remaining==null)
                throw new IllegalArgumentException("vfx_source_mid_current_game_world_or_resources_missing");
            this.engine=engine;this.instanceId=instanceId;this.fields=fields;this.calls=calls.clone();
            this.parents=parents;this.remaining=remaining;
            for(int i=0;i<calls.length;i++) {
                NativeCreationCall call=calls[i];
                if(call==null || !fields.accepts(call.returnPin,SolumVfxRuntime.OwnerDataKind.OBJECT)
                        || parents.currentParent(call.parent)==null)
                    throw new IllegalArgumentException("vfx_source_mid_parent_or_output_not_current");
                for(int j=0;j<i;j++)if(call.input.equals(calls[j].input) || call.returnPin.equals(calls[j].returnPin))
                    throw new IllegalArgumentException("vfx_source_mid_creation_duplicate_boundary");
            }
        }
        private NativeCreationCall call(String node,String operation,String input) {
            if(!"CreateDynamicMaterialInstance".equals(operation))return null;
            for(NativeCreationCall call:calls)if(call.node.equals(node) && call.input.equals(input))return call;
            return null;
        }
        public boolean accepts(String node,String operation,String input) {
            return call(node,operation,input)!=null || remaining.accepts(node,operation,input);
        }
        public void bindOwner(SolumVfxRuntime.BoundOwnerExecution owner) {
            if(Thread.currentThread()!=thread || owner==null || this.owner!=null || invalid)
                throw new IllegalArgumentException("vfx_source_mid_creation_owner_invalid");
            this.owner=owner;remaining.bindOwner(owner);
        }
        public void execute(String node,String operation,String input,SolumVfxRuntime.BoundOwnerExecution owner) {
            if(Thread.currentThread()!=thread || owner==null || owner!=this.owner || invalid)
                throw new IllegalStateException("vfx_source_mid_creation_stale_or_foreign_owner");
            NativeCreationCall call=call(node,operation,input);
            if(call==null) {
                if(!remaining.accepts(node,operation,input))throw new IllegalArgumentException("vfx_source_mid_unknown_call");
                remaining.execute(node,operation,input,owner);return;
            }
            if(count==created.length)throw new IllegalStateException("vfx_source_mid_instance_resource_budget");
            MaterialInstance parent=parents.currentParent(call.parent);
            if(parent==null)throw new IllegalStateException("vfx_source_mid_parent_no_longer_current");
            OwnedInstance value=createOwned(engine,parent,instanceId,call.memberGuid,call.memberName,call.parent,
                call.scalars,new SolumVfxRuntime.OwnerTimelinePort(){
                    public void writeFloat(String property,String pin,float value) {throw new IllegalStateException("vfx_mid_unbound_track");}
                    public void writeDirection(String property,boolean reverse) {throw new IllegalStateException("vfx_mid_unbound_direction");}
                    public void resume(String pin) {owner.resume(pin);}
                });
            try { fields.publishReference(call.returnPin,value); }
            catch(RuntimeException failure){try{value.close();}catch(RuntimeException cleanup){failure.addSuppressed(cleanup);}throw failure;}
            created[count++]=value;
            owner.resume(call.then);
        }
        public int createdCount() { return count; }
        public void invalidated() {
            invalid=true;owner=null;
            try {remaining.invalidated();}
            finally {for(int i=0;i<count;i++)created[i].scalars.close();}
        }
        public void closeAfterDetach() {
            if(Thread.currentThread()!=thread || !invalid)
                throw new IllegalStateException("vfx_source_mid_invalidate_before_detach_release");
            for(int i=0;i<count;i++)created[i].close();
        }
    }

    /** Original native setter's pin identities and authored receiver member.
     * This is source binding metadata, not an asset-name selection rule.
     */
    public static final class NativeScalarCall {
        final String node,input,receiverPin,parameterPin,valuePin,thenOutput,memberGuid,memberName;
        public NativeScalarCall(String node,String input,String receiverPin,String parameterPin,
                String valuePin,String thenOutput,String memberGuid,String memberName) {
            String[] required={node,input,receiverPin,parameterPin,valuePin,thenOutput,memberGuid,memberName};
            for(String value:required)if(value==null || value.isEmpty())
                throw new IllegalArgumentException("vfx_mid_native_scalar_call_unbound");
            if(!memberGuid.matches("[0-9A-Fa-f]{32}"))
                throw new IllegalArgumentException("vfx_mid_native_scalar_member_guid_invalid");
            this.node=node;this.input=input;this.receiverPin=receiverPin;this.parameterPin=parameterPin;
            this.valuePin=valuePin;this.thenOutput=thenOutput;this.memberGuid=memberGuid;this.memberName=memberName;
        }
    }
    /** Concrete typed native consumer for actual current Filament MIDs. The
     * receiver must be this owner's real bridge, not a recipe-wide material,
     * another actor's MID or a string material path. Other native operations
     * remain unadmitted; this cannot masquerade as a complete actor executor.
     */
    public static final class NativeScalarActions implements SolumVfxRuntime.OwnerTypedNativePort {
        private final String ownerInstanceId;
        private final NativeScalarCall[] calls;
        private SolumVfxRuntime.BoundOwnerExecution owner;
        public NativeScalarActions(String ownerInstanceId,NativeScalarCall[] calls) {
            if(ownerInstanceId==null || ownerInstanceId.isEmpty() || calls==null || calls.length>64)
                throw new IllegalArgumentException("vfx_mid_native_scalar_actions_unbound");
            this.ownerInstanceId=ownerInstanceId;this.calls=calls.clone();
            for(int i=0;i<calls.length;i++) {
                if(this.calls[i]==null)throw new IllegalArgumentException("vfx_mid_native_scalar_call_null");
                for(int j=0;j<i;j++)if(this.calls[i].input.equals(this.calls[j].input))
                    throw new IllegalArgumentException("vfx_mid_native_scalar_call_duplicate");
            }
        }
        private NativeScalarCall call(String node,String operation,String input) {
            if(!"SetScalarParameterValue".equals(operation))return null;
            for(NativeScalarCall call:calls)if(call.node.equals(node) && call.input.equals(input))return call;
            return null;
        }
        public boolean accepts(String node,String operation,String input) { return call(node,operation,input)!=null; }
        public void bindOwner(SolumVfxRuntime.BoundOwnerExecution owner) {
            if(owner==null || this.owner!=null)throw new IllegalArgumentException("vfx_mid_native_scalar_owner_rebound");
            this.owner=owner;
        }
        public void execute(String node,String operation,String input,SolumVfxRuntime.BoundOwnerData data,
                SolumVfxRuntime.BoundOwnerExecution owner) {
            NativeScalarCall call=call(node,operation,input);
            if(call==null || this.owner!=owner || owner==null)
                throw new IllegalArgumentException("vfx_mid_native_scalar_owner_or_call_mismatch");
            SolumVfxRuntime.OwnerDataCell receiver=data.read(call.receiverPin),
                parameter=data.read(call.parameterPin),value=data.read(call.valuePin);
            if(receiver.kind!=SolumVfxRuntime.OwnerDataKind.OBJECT
                    || parameter.kind!=SolumVfxRuntime.OwnerDataKind.NAME
                    || value.kind!=SolumVfxRuntime.OwnerDataKind.FLOAT)
                throw new IllegalArgumentException("vfx_mid_native_scalar_input_type_mismatch");
            Object object=receiver.reference();
            SolumFilamentVfxMaterialScalars current;
            if(object instanceof OwnedInstance) {
                OwnedInstance owned=(OwnedInstance)object;
                owned.material(); // Validate the actual live resource/thread before dispatch.
                current=owned.scalars;
            } else if(object instanceof SolumFilamentVfxMaterialScalars) {
                current=(SolumFilamentVfxMaterialScalars)object;
            } else {
                throw new IllegalStateException("vfx_mid_native_scalar_current_receiver_missing");
            }
            if(!ownerInstanceId.equals(current.ownerInstanceId))
                throw new IllegalArgumentException("vfx_mid_native_scalar_foreign_instance");
            current.setMaterialScalar(call.memberGuid,call.memberName,(String)parameter.reference(),(float)value.number(0));
            // Resume only after the actual native setter returned successfully.
            owner.resume(call.thenOutput);
        }
        public void invalidated() { owner=null; }
    }
    /** Admitted kernel metadata; names map exactly to material_kernel.py. */
    public static final class Scalar {
        public final String name, uniform;
        public final float defaultValue;

        public Scalar(String name, String uniform, float defaultValue) {
            if (name == null || name.isEmpty() || uniform == null
                    || !uniform.equals(uniformFor(name)) || !Float.isFinite(defaultValue))
                throw new IllegalArgumentException("vfx_mid_scalar_metadata_invalid");
            this.name = name;
            this.uniform = uniform;
            this.defaultValue = defaultValue;
        }

        private static String uniformFor(String name) {
            try {
                byte[] digest = MessageDigest.getInstance("SHA-256")
                    .digest(name.getBytes(StandardCharsets.UTF_8));
                char[] hex = "0123456789abcdef".toCharArray();
                StringBuilder result = new StringBuilder("ueScalar_");
                for (int i = 0; i < 8; i++)
                    result.append(hex[(digest[i] & 255) >>> 4]).append(hex[digest[i] & 15]);
                return result.toString();
            } catch (java.security.NoSuchAlgorithmException failure) {
                throw new IllegalStateException("vfx_mid_scalar_sha256_unavailable", failure);
            }
        }
    }

    public final String ownerInstanceId, memberGuid, memberName, materialParent;
    private final Thread materialThread;
    private final Scalar[] scalars;
    private final SolumVfxRuntime.OwnerTimelinePort owner;
    private MaterialInstance material;
    private long writes;

    public SolumFilamentVfxMaterialScalars(String ownerInstanceId, String memberGuid,
            String memberName, String materialParent, MaterialInstance currentMaterial,
            Scalar[] scalars, SolumVfxRuntime.OwnerTimelinePort owner) {
        if (ownerInstanceId == null || ownerInstanceId.isEmpty() || memberGuid == null
                || !memberGuid.matches("[0-9A-Fa-f]{32}") || memberName == null || memberName.isEmpty()
                || materialParent == null || !materialParent.startsWith("/")
                || !materialParent.contains(".") || currentMaterial == null || owner == null
                || scalars == null || scalars.length < 1 || scalars.length > 64)
            throw new IllegalArgumentException("vfx_current_mid_binding_unbound");
        this.ownerInstanceId = ownerInstanceId;
        this.memberGuid = memberGuid;
        this.memberName = memberName;
        this.materialParent = materialParent;
        this.scalars = scalars.clone();
        this.owner = owner;
        materialThread = Thread.currentThread();
        // Validate the entire set before any native parameter mutation.
        java.util.List<Material.Parameter> layout = currentMaterial.getMaterial().getParameters();
        for (int i = 0; i < this.scalars.length; i++) {
            Scalar scalar = this.scalars[i];
            boolean scalarUniform = false;
            if (scalar != null) for (Material.Parameter parameter : layout)
                if (scalar.uniform.equals(parameter.name))
                    scalarUniform = parameter.type == Material.Parameter.Type.FLOAT && parameter.count == 1;
            if (!scalarUniform)
                throw new IllegalArgumentException("vfx_current_mid_uniform_unavailable");
            for (int j = 0; j < i; j++)
                if (scalar.name.equals(this.scalars[j].name))
                    throw new IllegalArgumentException("vfx_current_mid_scalar_duplicate");
        }
        for (Scalar scalar : this.scalars)
            currentMaterial.setParameter(scalar.uniform, scalar.defaultValue);
        material = currentMaterial;
    }

    @Override public void setMaterialScalar(String guid, String member, String parameter, float value) {
        requireCurrent();
        if (!memberGuid.equalsIgnoreCase(guid) || !memberName.equals(member)
                || !Float.isFinite(value))
            throw new IllegalArgumentException("vfx_current_mid_receiver_or_value_mismatch");
        for (Scalar scalar : scalars) {
            if (scalar.name.equals(parameter)) {
                material.setParameter(scalar.uniform, value);
                writes++; // Native/API failure must not manufacture an execution receipt.
                return;
            }
        }
        throw new IllegalArgumentException("vfx_current_mid_scalar_not_bound");
    }

    @Override public void writeFloat(String property, String outputPin, float value) {
        requireCurrent();
        owner.writeFloat(property, outputPin, value);
    }

    @Override public void writeDirection(String property, boolean reverse) {
        requireCurrent();
        owner.writeDirection(property, reverse);
    }

    @Override public void resume(String outputPin) {
        requireCurrent();
        owner.resume(outputPin);
    }

    public long scalarWrites() { return writes; }

    private void requireCurrent() {
        if (Thread.currentThread() != materialThread)
            throw new IllegalStateException("vfx_current_mid_wrong_thread");
        if (material == null)
            throw new IllegalStateException("vfx_current_mid_released");
    }

    /** Invalidate before native destruction. Destruction stays with the resource owner. */
    @Override public void close() {
        if (Thread.currentThread() != materialThread)
            throw new IllegalStateException("vfx_current_mid_wrong_thread");
        material = null;
    }
}
