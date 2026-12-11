package com.solum.engine.vfx;

import com.google.android.filament.Engine;
import com.google.android.filament.SolumVfxComputeProbe;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import org.json.JSONArray;
import org.json.JSONObject;

/** Diagnostic adapter of the EXISTING native source GPU resources to the
 * existing renderer's SourceParticleStep. No CPU simulation or new renderer.
 * Readback/finish are intentionally bounded proof-only, not production speed.
 * SpawnInfos come from current component controllers, never a sampled clock.
 */
final class SolumVfxSourceGpuDiagnostic implements SolumVfxRuntime.SourceParticleStep.GpuExecutor {
    interface OwnerInputs {void publish(int entity,long frame,SolumVfxBirthProgram.Context context);}
    private final Engine engine;
    private final Thread thread=Thread.currentThread();
    private final int capacity,stride;
    private final String emitter;
    private final byte[] spawn,update,compact,zero;
    private final SolumVfxBirthProgram.Field[] fields;
    private final int[] offsets;
    private final OwnerInputs owner;
    private final SolumVfxBirthProgram.Context context=new SolumVfxBirthProgram.Context();
    private final ByteBuffer invocation=ByteBuffer.allocate(480).order(ByteOrder.LITTLE_ENDIAN);
    private final float[] previousOwner=new float[3];
    private boolean previousReady,closed;
    private long handle,lastFrame=-1,total;
    private int live,boundEntity;
    long bodyDispatches,compactionDispatches;

    SolumVfxSourceGpuDiagnostic(Engine engine,Path root,JSONObject birth,JSONObject step,
            JSONObject compaction,int capacity,OwnerInputs owner) throws Exception {
        if(engine==null || owner==null || capacity<1 || capacity>4096
                || !birth.getBoolean("source_spawn_schedule") || !step.getBoolean("source_spawn_schedule")
                || birth.getInt("invocation_bytes")!=480 || step.getInt("invocation_bytes")!=480
                || !birth.getString("source_program").equals(step.getString("source_program"))
                || !birth.getString("source_program").equals(compaction.getString("source_program"))
                || !birth.getString("source_sha256").equals(step.getString("source_sha256")))
            throw new IllegalArgumentException("source_gpu_diagnostic_source_bundle_invalid");
        this.engine=engine;this.capacity=capacity;this.owner=owner;
        emitter=birth.getString("source_program")+".EmitterUpdateScript";
        JSONArray layout=birth.getJSONArray("field_layout");
        if(!layout.toString().equals(step.getJSONArray("field_layout").toString())
                || !layout.toString().equals(compaction.getJSONArray("field_layout").toString()))
            throw new IllegalArgumentException("source_gpu_diagnostic_dataset_mismatch");
        fields=new SolumVfxBirthProgram.Field[layout.length()];offsets=new int[fields.length];stride=fields.length*16;
        for(int i=0;i<fields.length;i++) {
            JSONObject f=layout.getJSONObject(i);fields[i]=SolumVfxBirthProgram.Field.source(f.getString("name"));
            offsets[i]=f.getInt("offset_vec4");
            if(fields[i].width!=f.getInt("width") || !fields[i].kind.name().equalsIgnoreCase(f.getString("kind"))
                    || offsets[i]!=i)throw new IllegalArgumentException("source_gpu_diagnostic_field_type_mismatch");
        }
        spawn=shader(root,birth);update=shader(root,step);compact=shader(root,compaction);
        zero=new byte[capacity*stride];open();
    }
    private static byte[] shader(Path root,JSONObject row) throws Exception {
        Path path=root.resolve(row.getString("spirv_filename")).normalize();
        if(!path.getParent().equals(root.normalize()))throw new IllegalArgumentException("source_gpu_shader_path_escape");
        byte[] bytes=Files.readAllBytes(path);StringBuilder hash=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(bytes))hash.append(String.format("%02x",b&255));
        if(!hash.toString().equals(row.getString("spirv_sha256")))throw new IllegalArgumentException("source_gpu_shader_identity_mismatch");
        return bytes;
    }
    private void open() {
        handle=SolumVfxComputeProbe.open(engine.getNativeObject(),spawn,update,capacity,fields.length);
        if(handle==0)throw new IllegalStateException("source_gpu_native_resources_unavailable");
    }
    private void current() {
        if(closed || Thread.currentThread()!=thread || handle==0)
            throw new IllegalStateException("source_gpu_diagnostic_owner_or_thread_invalid");
    }
    public SolumVfxRuntime.SourceParticleStep.GpuFrame step(int entity,long frame,float delta,
            SolumVfxRuntime.SourceEmitterStep emission,int requestedCapacity,int previousAlive,long previousTotal) {
        current();
        if(entity==0 || (boundEntity!=0 && boundEntity!=entity) || frame<=lastFrame || requestedCapacity!=capacity
                || previousAlive!=live || previousTotal!=total || !emitter.equals(emission.sourceIdentity()))
            throw new IllegalStateException("source_gpu_diagnostic_input_owner_or_count_mismatch");
        int execution=emission.executionState(entity,frame);
        context.available=false;context.ownerMatricesAvailable=false;context.currentComponentNativeEntity=entity;
        owner.publish(entity,frame,context);
        if(!context.available || context.currentComponentNativeEntity!=entity || !context.ownerMatricesAvailable)
            throw new IllegalStateException("source_gpu_diagnostic_current_owner_unavailable");
        int stages=emission.stageCount();int[] counts=new int[stages],groups=new int[stages];float[] timing=new float[stages*2];
        for(int i=0;i<stages;i++)if(emission.hasSpawnInfo(i)) {
            counts[i]=emission.readSpawnInfoInt(entity,frame,i,SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.COUNT);
            if(execution==0 && counts[i]>0) {
                timing[i*2]=emission.readSpawnInfo(entity,frame,i,SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.INTERVAL_DT);
                timing[i*2+1]=emission.readSpawnInfo(entity,frame,i,SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.INTERP_START_DT);
                groups[i]=emission.readSpawnInfoInt(entity,frame,i,SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.SPAWN_GROUP);
                float end=timing[i*2+1]+timing[i*2]*(counts[i]-1);
                if(delta<=0 || timing[i*2]<0 || timing[i*2+1]<0 || !Float.isFinite(end) || end>delta)
                    throw new IllegalStateException("source_gpu_diagnostic_fractional_timing_invalid");
            }
        }
        ByteBuffer packed=ByteBuffer.wrap(SolumVfxComputeProbe.takeSpawnInfo(
            SolumVfxComputeProbe.prepareSpawnInfo(counts,timing,groups,execution,capacity))).order(ByteOrder.LITTLE_ENDIAN);
        int births=packed.getInt(160),groupCount=packed.getInt(164);
        if(live+births>capacity)throw new IllegalStateException("source_gpu_diagnostic_capacity_insufficient");
        int invoked=execution>=2?0:live+births,dispatches=0;
        if(execution>=2 && live>0) {SolumVfxComputeProbe.close(handle);handle=0;open();live=0;}
        float x=(float)context.ownerX,y=(float)context.ownerY,z=(float)context.ownerZ;
        if(!previousReady) {previousOwner[0]=x;previousOwner[1]=y;previousOwner[2]=z;}
        invocation.clear();invocation.putInt(invoked).putInt(context.tickCounter).putInt(0).putInt((int)total);
        invocation.putFloat(x).putFloat(y).putFloat(z).putFloat(delta);
        for(int m=0;m<4;m++) {
            double[] matrix=m==0?context.ownerLocalToWorld:m==1?context.ownerWorldToLocal:
                m==2?context.ownerLocalToWorldNoScale:context.ownerWorldToLocalNoScale;
            for(double value:matrix)invocation.putFloat((float)value);
        }
        invocation.putInt(live).putInt(births).putInt(groupCount).putInt(0);
        for(int i=0;i<8;i++)invocation.putInt(packed.getInt(i*4));
        for(int i=0;i<32;i++)invocation.putInt(packed.getInt(32+i*4));
        invocation.putFloat(previousOwner[0]).putFloat(previousOwner[1]).putFloat(previousOwner[2]).putFloat(0);
        byte[] particles=zero;
        if(invoked>0) {
            if(births>0) {SolumVfxComputeProbe.executeResident(handle,zero,zero,invocation.array(),0,invoked);dispatches++;}
            SolumVfxComputeProbe.executeResident(handle,zero,zero,invocation.array(),1,invoked);dispatches++;
            byte[] compacted=new byte[8+2*zero.length];SolumVfxComputeProbe.compactResident(handle,compact,invoked,compacted);
            ByteBuffer result=ByteBuffer.wrap(compacted).order(ByteOrder.LITTLE_ENDIAN);
            live=result.getInt(0);
            if(live<0 || live>invoked || result.getInt(4)!=0)throw new IllegalStateException("source_gpu_diagnostic_compaction_count_invalid:"
                +emitter+":frame="+frame+":live="+live+":invoked="+invoked+":overflow="+result.getInt(4));
            particles=new byte[zero.length];System.arraycopy(compacted,8,particles,0,particles.length);compactionDispatches++;
        } else live=0;
        total=(total+births)&0xffffffffL;boundEntity=entity;lastFrame=frame;
        previousOwner[0]=x;previousOwner[1]=y;previousOwner[2]=z;previousReady=true;bodyDispatches+=dispatches;
        return new SolumVfxRuntime.SourceParticleStep.GpuFrame(entity,frame,emitter,fields,offsets,stride,
            ByteBuffer.wrap(particles).asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN),live,total,dispatches);
    }
    public void reset() {current();SolumVfxComputeProbe.close(handle);handle=0;open();live=0;total=0;lastFrame=-1;previousReady=false;}
    public void close() {if(closed)return;current();SolumVfxComputeProbe.close(handle);handle=0;closed=true;}
}
