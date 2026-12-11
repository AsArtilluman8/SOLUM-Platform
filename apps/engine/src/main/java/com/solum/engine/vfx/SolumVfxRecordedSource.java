package com.solum.engine.vfx;

import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.HashMap;
import java.util.Map;

/** Finite recorded-source playback through existing source particle consumers.
 * Import bindings explicitly join cache names to verified source emitter IDs.
 * No particle VM, RNG, birth-history manufacture or row-index interpolation.
 * Material/renderer resources are still owned by the original SOLUM providers.
 */
public final class SolumVfxRecordedSource implements SolumVfxBirthProgram.ContextProvider {
    private static final int MAX_BYTES=32*1024*1024;
    private final Map<String,Track> tracks=new HashMap<>();
    private final Map<String,String> layerSources=new HashMap<>();
    private boolean layerBindingsConsumed;
    private Track timeline;
    private long selectedFrameId=-1;
    private int selectedFrameIndex=-1;
    private SolumVfxSpacePose[] componentPoses;
    private boolean[] componentActive,componentComplete;
    public final String componentInstance;
    public final String system,canonicalFrameDigest;
    private static final class Track {
        final double[] times;
        final SolumVfxRuntime.SourceParticleStep.RecordedFrame[] frames;
        Track(int count) {times=new double[count];frames=new SolumVfxRuntime.SourceParticleStep.RecordedFrame[count];}
    }
    /** Caller owns stream lifetime. Bound before use; no IO/allocation in sample(). */
    public SolumVfxRecordedSource(InputStream input,Map<String,String> cacheToSource) throws IOException {
        if(input==null || cacheToSource==null || cacheToSource.isEmpty())throw new IOException("vfx_recorded_bindings_missing");
        DataInputStream in=new DataInputStream(input);
        byte[] magic=new byte[8];in.readFully(magic);
        String version=new String(magic,java.nio.charset.StandardCharsets.US_ASCII);
        boolean owner="SVRP0002".equals(version);
        if(!owner && !"SVRP0001".equals(version))
            throw new IOException("vfx_recorded_version_unsupported");
        system=readString(in);canonicalFrameDigest=readString(in);
        if(!canonicalFrameDigest.matches("[0-9a-f]{64}"))throw new IOException("vfx_recorded_digest_invalid");
        int trackCount=bounded(in.readInt(),1,256);long bytes=0;int totalSamples=0;
        java.util.HashSet<String> cacheNames=new java.util.HashSet<>();
        for(int t=0;t<trackCount;t++) {
            String cache=readString(in),source=cacheToSource.get(cache);
            if(!cacheNames.add(cache))throw new IOException("vfx_recorded_cache_duplicate");
            if(source==null || !source.endsWith(".EmitterUpdateScript") || tracks.containsKey(source))
                throw new IOException("vfx_recorded_source_identity_unbound:"+cache);
            int count=bounded(in.readInt(),1,10000);
            if((totalSamples+=count)>65536)throw new IOException("vfx_recorded_total_samples_bound");
            Track track=new Track(count);
            long previousStep=-1;double previousTime=-1;
            for(int f=0;f<count;f++) {
                double time=in.readDouble();long step=in.readLong();int rows=bounded(in.readInt(),0,4096);
                if(!Double.isFinite(time) || time<=previousTime || step<=previousStep)
                    throw new IOException("vfx_recorded_time_nonmonotonic");
                // Complete/inactive source samples have zero rows and no dataset.
                int n=bounded(in.readInt(),rows==0?0:1,256);SolumVfxBirthProgram.Field[] fields=new SolumVfxBirthProgram.Field[n];
                int[] offsets=new int[n];
                for(int i=0;i<n;i++) {fields[i]=SolumVfxBirthProgram.Field.source(readString(in));offsets[i]=i;}
                int size=in.readInt();if(size!=(long)rows*n*16 || (bytes+=size)>MAX_BYTES)
                    throw new IOException("vfx_recorded_memory_or_shape_bound");
                byte[] data=new byte[size];in.readFully(data);
                track.times[f]=time;
                track.frames[f]=new SolumVfxRuntime.SourceParticleStep.RecordedFrame(source,step,fields,offsets,n*16,
                    ByteBuffer.wrap(data).asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN),rows);
                previousStep=step;previousTime=time;
            }
            if(timeline==null)timeline=track;
            else {
                if(timeline.times.length!=track.times.length)throw new IOException("vfx_recorded_track_timeline_count_mismatch");
                for(int i=0;i<track.times.length;i++)if(timeline.times[i]!=track.times[i])
                    throw new IOException("vfx_recorded_track_timeline_mismatch");
            }
            tracks.put(source,track);
        }
        if(owner) {
            componentInstance=readString(in);
            if(!componentInstance.matches("component_[0-9]{4}"))throw new IOException("vfx_recorded_component_identity_invalid");
            int count=bounded(in.readInt(),1,10000);
            if(count!=timeline.times.length)throw new IOException("vfx_recorded_component_clock_mismatch");
            componentPoses=new SolumVfxSpacePose[count];componentActive=new boolean[count];componentComplete=new boolean[count];
            for(int i=0;i<count;i++) {
                boolean exists=in.readBoolean();componentActive[i]=in.readBoolean();componentComplete[i]=in.readBoolean();
                if(!exists) {
                    if(componentActive[i] || !componentComplete[i])throw new IOException("vfx_recorded_missing_component_state_invalid");
                    componentPoses[i]=SolumVfxSpacePose.unavailable(componentInstance,i);
                } else {
                    try { componentPoses[i]=SolumVfxSpacePose.fromUeTrs(componentInstance,i,
                        in.readDouble(),in.readDouble(),in.readDouble(),
                        in.readDouble(),in.readDouble(),in.readDouble(),
                        in.readDouble(),in.readDouble(),in.readDouble(),in.readDouble()); }
                    catch(IllegalArgumentException invalid){throw new IOException("vfx_recorded_component_pose_invalid",invalid);}
                }
            }
        } else componentInstance=null;
        if(cacheNames.size()!=cacheToSource.size() || !cacheNames.containsAll(cacheToSource.keySet()) || in.read()!=-1)
            throw new IOException("vfx_recorded_binding_coverage_or_trailing_bytes");
    }
    private static int bounded(int value,int min,int max) throws IOException {
        if(value<min || value>max)throw new IOException("vfx_recorded_integer_bound");return value;
    }
    private static String readString(DataInputStream in) throws IOException {
        byte[] raw=new byte[bounded(in.readInt(),1,8192)];in.readFully(raw);
        return new String(raw,java.nio.charset.StandardCharsets.UTF_8);
    }
    public boolean supportsRecordedSourcePlayback() {return true;}
    public int recordedFrameCount(){return timeline.times.length;}
    public double recordedTimeAt(int index){return timeline.times[index];}
    /** Cold finite-recording allocation scan; never truncates a frame or
     * treats independent emitter peaks as simultaneous geometry. */
    public int recordedLayerCountAt(String layerId,int index) {
        if(index<0 || index>=recordedFrameCount())throw new IllegalArgumentException("vfx_recorded_capacity_frame_invalid");
        return tracks.get(recordedEmitterForLayer(layerId)).frames[index].count;
    }
    public boolean hasRecordedComponentPose(){return componentPoses!=null;}
    public SolumVfxSpacePose recordedComponentPose(long frameId) {
        recordedPlaybackAge(frameId); // same freshness gate as particle frame
        if(componentPoses==null)throw new IllegalStateException("vfx_recorded_component_pose_unavailable");
        return componentPoses[selectedFrameIndex];
    }
    public boolean recordedComponentActive(long frameId){recordedComponentPose(frameId);return componentActive[selectedFrameIndex];}
    public boolean recordedComponentComplete(long frameId){recordedComponentPose(frameId);return componentComplete[selectedFrameIndex];}
    public void selectRecordedFrame(long frameId,int index) {
        if(frameId<0 || index<0 || index>=recordedFrameCount())
            throw new IllegalArgumentException("vfx_recorded_frame_selection_invalid");
        selectedFrameId=frameId;selectedFrameIndex=index;
    }
    public float recordedPlaybackAge(long frameId) {
        if(frameId!=selectedFrameId || selectedFrameIndex<0)
            throw new IllegalStateException("vfx_recorded_frame_selection_missing_or_stale");
        return (float)timeline.times[selectedFrameIndex];
    }
    private SolumVfxRuntime.SourceParticleStep.RecordedFrame selectedFrame(
            String source,long frameId,float ageSeconds) {
        if(ageSeconds!=recordedPlaybackAge(frameId))
            throw new IllegalStateException("vfx_recorded_frame_age_mismatch");
        Track track=tracks.get(source);
        if(track==null)throw new IllegalStateException("vfx_recorded_source_identity_unbound");
        return track.frames[selectedFrameIndex];
    }
    public String recordedSourceAsset() {return system;}
    public String recordedSourceDigest() {return canonicalFrameDigest;}
    /** Import-time join only, before resources are registered. No guessed cache/display-name match. */
    public void bindLayer(String layerId,String sourceEmitter) {
        if(layerBindingsConsumed || layerId==null || layerSources.containsKey(layerId) || !tracks.containsKey(sourceEmitter))
            throw new IllegalArgumentException("vfx_recorded_layer_identity_invalid");
        layerSources.put(layerId,sourceEmitter);
    }
    public String recordedEmitterForLayer(String layerId) {
        String source=layerSources.get(layerId);
        if(source==null)throw new IllegalStateException("vfx_recorded_layer_not_bound:"+layerId);
        layerBindingsConsumed=true;return source;
    }
    public SolumVfxRuntime.SourceParticleStep.RecordedFrame recordedLayerFrame(
            String layerId,long frameId,float ageSeconds) {
        return selectedFrame(recordedEmitterForLayer(layerId),frameId,ageSeconds);
    }
    public SolumVfxRuntime.SourceParticleStep.RecordedFrame sample(String source,double age) {
        Track track=tracks.get(source);
        if(track==null || !Double.isFinite(age) || age<track.times[0] || age>track.times[track.times.length-1])
            throw new IllegalStateException("vfx_recorded_requested_time_unavailable");
        int low=0,high=track.times.length-1;
        while(low<high) {int mid=(low+high+1)>>>1;if(track.times[mid]<=age)low=mid;else high=mid-1;}
        return track.frames[low];
    }
    public SolumVfxRuntime.SourceParticleStep.RecordedFrame recordedSourceFrame(
            SolumVfxBirthProgram birth,long frameId,int layer,float ageSeconds) {
        if(birth==null || birth.sourceIdentity==null || !birth.sourceIdentity.endsWith(".SpawnScript"))
            throw new IllegalStateException("vfx_recorded_birth_identity_unavailable");
        String emitter=birth.sourceIdentity.substring(0,birth.sourceIdentity.length()-".SpawnScript".length())+".EmitterUpdateScript";
        return selectedFrame(emitter,frameId,ageSeconds);
    }
    public void prepare(SolumVfxBirthProgram program,long frame,int layer,int slot,float generation,float birthAge,
            float x,float y,float z,SolumVfxBirthProgram.Context out) {
        throw new IllegalStateException("vfx_recorded_live_particle_execution_forbidden");
    }
}
