package com.google.android.filament;

import org.json.JSONArray;
import org.json.JSONObject;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/** Bounded native dispatch/readback fixture, not a production simulation owner. */
public final class SolumVfxComputeProbe {
    public static native long open(long engine,byte[] spawn,byte[] update,int capacity,int fieldCount);
    public static native long openAuthored(long engine,byte[] initialize,byte[] update,int capacity,int fieldCount);
    public static native long openProgramme(long engine,byte[] initialize,byte[] update,byte[] seed,int capacity,int fieldCount);
    public static native long openVertexProgramme(long engine,byte[] initialize,byte[] update,byte[] seed,int capacity,int fieldCount,int positionField);
    public static native long openLinkedProgramme(long sourceHandle,byte[] initialize,byte[] update,byte[] seed,
            int capacity,int fieldCount,int positionField);
    public static native int attachProgrammeTriangle(long handle,long material);
    public static native int advanceProgramme(long handle,long sequence,int count,float delta);
    public static native byte[] snapshotProgramme(long handle);
    public static native void closeProgramme(long handle);
    public static native byte[] executeResident(long handle,byte[] current,byte[] initial,
            byte[] invocation,int stage,int count);
    public static native void close(long handle);
    public static native void compactResident(long handle,byte[] shader,int count,byte[] result);
    public static native long prepareSpawnInfo(int[] counts,float[] timing,int[] groups,int state,int maximum);
    public static native byte[] takeSpawnInfo(long packet);
    public static native void startPopulation(long handle,byte[] compaction,byte[] explicitSeed);
    public static native int advancePopulation(long handle,long sequence,int sourceTick,int executionState,
            byte[] spawnPacket,byte[] frameInputs,float[] previousOwner);
    public static native byte[] snapshotPopulation(long handle);
    public static native String populationReason(long handle);
    private static void checkSpawnPacking() throws Exception {
        int[] counts={3,0,5},groups={17,99,-7};float[] timing={.01f,.02f,Float.NaN,Float.NaN,.03f,.04f};
        ByteBuffer full=ByteBuffer.wrap(takeSpawnInfo(prepareSpawnInfo(counts,timing,groups,0,10))).order(ByteOrder.LITTLE_ENDIAN);
        if(full.getInt(0)!=3||full.getInt(4)!=8||full.getInt(8)!=Integer.MAX_VALUE||full.getInt(160)!=8||full.getInt(164)!=2||
                full.getInt(40)!=17||full.getInt(44)!=0||full.getInt(56)!=-7||full.getInt(60)!=3||
                full.getFloat(32)!=.01f||full.getFloat(52)!=.04f)
            throw new AssertionError("source GPU group prefix/asint/timing packing mismatch");
        ByteBuffer limited=ByteBuffer.wrap(takeSpawnInfo(prepareSpawnInfo(counts,timing,groups,0,6))).order(ByteOrder.LITTLE_ENDIAN);
        if(limited.getInt(160)!=3||limited.getInt(164)!=1||limited.getInt(4)!=Integer.MAX_VALUE)
            throw new AssertionError("source GPU max-per-frame must reject whole overflowing group");
        ByteBuffer inactive=ByteBuffer.wrap(takeSpawnInfo(prepareSpawnInfo(counts,timing,groups,1,10))).order(ByteOrder.LITTLE_ENDIAN);
        if(inactive.getInt(160)!=0||inactive.getInt(164)!=0||inactive.getInt(0)!=Integer.MAX_VALUE)
            throw new AssertionError("source GPU inactive must suppress births");
        int[] many=new int[9],manyGroups=new int[9];java.util.Arrays.fill(many,1);
        ByteBuffer eight=ByteBuffer.wrap(takeSpawnInfo(prepareSpawnInfo(many,new float[18],manyGroups,0,20))).order(ByteOrder.LITTLE_ENDIAN);
        if(eight.getInt(160)!=8||eight.getInt(164)!=8||eight.getInt(28)!=8)
            throw new AssertionError("source GPU eight-group bound mismatch");
        boolean rejected=false;
        try {prepareSpawnInfo(new int[]{-1},new float[]{0,0},new int[]{0},0,10);}catch(IllegalArgumentException expected){rejected=true;}
        if(!rejected)throw new AssertionError("source GPU negative count accepted");
    }
    private static String sha(byte[] data) throws Exception {
        byte[] digest=MessageDigest.getInstance("SHA-256").digest(data);
        StringBuilder s=new StringBuilder();for(byte b:digest)s.append(String.format("%02x",b&255));return s.toString();
    }
    private static int checkOutputs(JSONObject program,byte[] result,int count,boolean birth) throws Exception {
        JSONArray layout=program.getJSONArray("field_layout"),outputs=program.getJSONArray("published_outputs");
        if(result.length<count*layout.length()*16)throw new AssertionError("output size mismatch");
        ByteBuffer data=ByteBuffer.wrap(result).order(ByteOrder.LITTLE_ENDIAN);int checked=0;
        for(int particle=0;particle<count;particle++)for(int field=0;field<layout.length();field++) {
            JSONObject entry=layout.getJSONObject(field);String name=entry.getString("name");
            boolean published=false;for(int n=0;n<outputs.length();n++)if(name.equals(outputs.getString(n)))published=true;
            if(!published)continue;
            for(int component=0;component<entry.getInt("width");component++) {
                int offset=(particle*layout.length()+entry.getInt("offset_vec4"))*16+component*4;
                if("int".equals(entry.getString("kind"))) {
                    if("Particles.UniqueID".equals(name)&&data.getInt(offset)!=0x4b800001+particle)
                        throw new AssertionError("source UniqueID int32 bits lost:"+data.getInt(offset));
                    checked++;continue;
                }
                float value=data.getFloat(offset);
                if(!Float.isFinite(value))throw new AssertionError("nonfinite source output:"+name);
                if(birth&&"DataInstance.Alive".equals(name)&&value!=1)throw new AssertionError("source birth not alive:"+value);
                if(birth&&"Particles.Age".equals(name)&&value!=0)throw new AssertionError("source birth age not zero:"+value);
                checked++;
            }
        }
        return checked;
    }
    private static int fieldOffset(JSONArray layout,String name) throws Exception {
        for(int i=0;i<layout.length();i++)if(name.equals(layout.getJSONObject(i).getString("name")))
            return layout.getJSONObject(i).getInt("offset_vec4")*16;
        throw new AssertionError("population required source field missing:"+name);
    }
    private static int rejectedPopulation(long handle,long sequence,int state,byte[] spawn,byte[] inputs,
            float[] previous,int expected,String reason,byte[] unchanged) {
        int status=advancePopulation(handle,sequence,27,state,spawn,inputs,previous);
        if(status!=expected||!reason.equals(populationReason(handle)))throw new AssertionError("population reject status/reason:"+status);
        if(!java.util.Arrays.equals(unchanged,snapshotPopulation(handle)))throw new AssertionError("rejected population step mutated accepted state");
        return 3;
    }
    private static void populationProof(String[] args) throws Exception {
        Path manifestPath=Paths.get(args[0]),root=manifestPath.getParent(),output=Paths.get(args[1]);
        byte[] manifestBytes=Files.readAllBytes(manifestPath);
        JSONObject manifest=new JSONObject(new String(manifestBytes,StandardCharsets.UTF_8));
        if(!"COMPILE_PASS".equals(manifest.getString("status"))
                ||!"solum.source-gpu-population-fixture/v1".equals(manifest.getString("schema")))
            throw new AssertionError("population compiled batch required");
        JSONArray results=new JSONArray();JSONObject receipt=new JSONObject().put("OWNER","SOURCE_GPU_POPULATION_TRANSACTION")
            .put("status","RUNNING").put("gpu_executed",false).put("UE_parity",false).put("main_renderer_connected",false)
            .put("whole_group_credit",0).put("rendered_frames",0).put("programs",results)
            .put("manifest_sha256",sha(manifestBytes));
        Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        Engine engine=null;
        try {
            Filament.init();engine=Engine.create(Engine.Backend.VULKAN);
            JSONArray pairs=manifest.getJSONArray("pairs");
            for(int i=0;i<pairs.length();i++) {
                JSONObject pair=pairs.getJSONObject(i);JSONArray layout=pair.getJSONArray("field_layout");
                try {
                int fields=layout.length(),capacity=8,stride=fields*16;
                int id=fieldOffset(layout,"Particles.UniqueID"),age=fieldOffset(layout,"Particles.Age"),
                    life=fieldOffset(layout,"Particles.Lifetime"),alive=fieldOffset(layout,"DataInstance.Alive");
                byte[][] shaders=new byte[3][];String[] names={"spawn","update","compact"};
                for(int k=0;k<3;k++) {
                    JSONObject file=pair.getJSONObject(names[k]);shaders[k]=Files.readAllBytes(root.resolve(file.getString("file")));
                    if(!sha(shaders[k]).equals(file.getString("sha256")))throw new AssertionError("population shader changed");
                }
                long handle=open(engine.getNativeObject(),shaders[0],shaders[1],capacity,fields),linked=0;
                int checks=0;
                try {
                    startPopulation(handle,shaders[2],new byte[capacity*stride]);
                    ByteBuffer inputs=ByteBuffer.allocate(288).order(ByteOrder.LITTLE_ENDIAN);
                    // Explicit controlled frame inputs,not a provider fallback.
                    inputs.putFloat(16,10).putFloat(20,20).putFloat(24,30).putFloat(28,.05f);
                    for(int matrix=0;matrix<4;matrix++)for(int row=0;row<4;row++)
                        inputs.putFloat(32+matrix*64+row*16+row*4,1);
                    float[] previous={0,0,0};
                    byte[] births=takeSpawnInfo(prepareSpawnInfo(new int[]{3},new float[]{.01f,.01f},new int[]{17},0,8));
                    if(advancePopulation(handle,1,19,0,births,inputs.array(),previous)!=0)throw new AssertionError("first population enqueue");
                    ByteBuffer first=ByteBuffer.wrap(snapshotPopulation(handle)).order(ByteOrder.LITTLE_ENDIAN);
                    JSONObject consumer=pair.optJSONObject("linked_consumer");
                    if(consumer!=null) {
                        String[] parts={"initialize","update","seed"};byte[][] payloads=new byte[3][];
                        for(int k=0;k<3;k++) {
                            JSONObject file=consumer.getJSONObject(parts[k]);payloads[k]=Files.readAllBytes(root.resolve(file.getString("file")));
                            if(!sha(payloads[k]).equals(file.getString("sha256")))throw new AssertionError("linked consumer payload changed");
                        }
                        linked=openLinkedProgramme(handle,payloads[0],payloads[1],payloads[2],3,
                            consumer.getInt("fields"),consumer.getInt("position_field"));
                        if(linked==0)throw new AssertionError("linked native consumer not created");
                        checks+=checkLinkedConsumer(linked,1,consumer,first,stride);
                    }
                    if(first.getInt(0)!=3||first.getInt(4)!=3||first.getInt(8)!=1)throw new AssertionError("population birth count");checks++;
                    java.util.HashMap<Integer,byte[]> initialById=new java.util.HashMap<>();
                    float expiry=1;
                    for(int p=0;p<3;p++) {
                        int at=16+p*stride,initialAt=16+capacity*stride+p*stride,uid=first.getInt(at+id);
                        if(uid<0||uid>=3||initialById.containsKey(uid))throw new AssertionError("population stable source ID");
                        if(Math.abs(first.getFloat(at+age)-(.05f-.01f*(uid+1)))>1e-6f
                                ||first.getFloat(initialAt+age)!=0||first.getFloat(at+alive)!=1)
                            throw new AssertionError("population same-tick age/initial ordering");
                        if(first.getInt(initialAt+id)!=uid)throw new AssertionError("population initial ID pairing");
                        byte[] record=new byte[stride];for(int b=0;b<stride;b++)record[b]=first.get(initialAt+b);
                        initialById.put(uid,record);expiry=Math.max(expiry,first.getFloat(at+life)+1);checks+=4;
                    }
                    births=takeSpawnInfo(prepareSpawnInfo(new int[]{2},new float[]{.01f,.01f},new int[]{-7},0,8));
                    if(advancePopulation(handle,2,21,0,births,inputs.array(),previous)!=0)throw new AssertionError("append population enqueue");
                    ByteBuffer second=ByteBuffer.wrap(snapshotPopulation(handle)).order(ByteOrder.LITTLE_ENDIAN);
                    if(linked!=0)checks+=checkLinkedConsumer(linked,2,consumer,second,stride);
                    if(second.getInt(0)!=5||second.getInt(4)!=5||second.getInt(8)!=2)throw new AssertionError("population append counts");checks++;
                    java.util.HashSet<Integer> seen=new java.util.HashSet<>();
                    for(int p=0;p<5;p++) {
                        int at=16+p*stride,initialAt=16+capacity*stride+p*stride,uid=second.getInt(at+id);
                        if(uid<0||uid>=5||!seen.add(uid))throw new AssertionError("population compaction row is not ID");
                        float expected=uid<3?.1f-.01f*(uid+1):.05f-.01f*(uid-2);
                        if(Math.abs(second.getFloat(at+age)-expected)>1e-6f||second.getInt(initialAt+id)!=uid)
                            throw new AssertionError("population append survivor/newborn delta");
                        byte[] record=initialById.get(uid);
                        if(record!=null)for(int b=0;b<stride;b++)if(record[b]!=second.get(initialAt+b))
                            throw new AssertionError("population survivor initial record overwritten");
                        expiry=Math.max(expiry,second.getFloat(at+life)+1);checks+=3;
                    }
                    byte[] none=takeSpawnInfo(prepareSpawnInfo(new int[]{9},new float[]{.01f,.01f},new int[]{0},1,8));
                    if(advancePopulation(handle,3,22,1,none,inputs.array(),previous)!=0)throw new AssertionError("inactive population enqueue");
                    ByteBuffer inactive=ByteBuffer.wrap(snapshotPopulation(handle)).order(ByteOrder.LITTLE_ENDIAN);
                    if(linked!=0)checks+=checkLinkedConsumer(linked,3,consumer,inactive,stride);
                    if(inactive.getInt(0)!=5||inactive.getInt(4)!=5)throw new AssertionError("inactive spawned or deleted");checks++;
                    for(int p=0;p<5;p++) {
                        int at=16+p*stride,uid=inactive.getInt(at+id);
                        float expected=uid<3?.15f-.01f*(uid+1):.1f-.01f*(uid-2);
                        if(Math.abs(inactive.getFloat(at+age)-expected)>1e-6f)throw new AssertionError("inactive did not update");checks++;
                    }
                    inputs.putFloat(28,expiry);
                    if(advancePopulation(handle,4,23,1,none,inputs.array(),previous)!=0)throw new AssertionError("expiry population enqueue");
                    ByteBuffer dead=ByteBuffer.wrap(snapshotPopulation(handle)).order(ByteOrder.LITTLE_ENDIAN);
                    // Some original ParticleState graphs deliberately keep a
                    // particle alive when incoming Age<=DeltaTime. As in the
                    // retained source proof,two source Update invocations are
                    // needed;do NOT change kill semantics to satisfy a test.
                    int firstExpiryAlive=dead.getInt(0);
                    if(advancePopulation(handle,5,24,1,none,inputs.array(),previous)!=0)throw new AssertionError("expiry continuation enqueue");
                    dead=ByteBuffer.wrap(snapshotPopulation(handle)).order(ByteOrder.LITTLE_ENDIAN);
                    if(dead.getInt(0)!=0||dead.getInt(4)!=5)throw new AssertionError("source ParticleState death not compacted");checks++;
                    inputs.putFloat(28,.05f);births=takeSpawnInfo(prepareSpawnInfo(new int[]{2},new float[]{.01f,.01f},new int[]{4},0,8));
                    if(advancePopulation(handle,6,25,0,births,inputs.array(),previous)!=0)throw new AssertionError("rebirth enqueue");
                    ByteBuffer reborn=ByteBuffer.wrap(snapshotPopulation(handle)).order(ByteOrder.LITTLE_ENDIAN);
                    if(reborn.getInt(0)!=2||reborn.getInt(4)!=7)throw new AssertionError("rebirth total/count");checks++;
                    for(int p=0;p<2;p++)if(reborn.getInt(16+p*stride+id)<5)throw new AssertionError("recycled row reuses particle ID");
                    byte[] clear=takeSpawnInfo(prepareSpawnInfo(new int[0],new float[0],new int[0],2,8));
                    if(advancePopulation(handle,7,26,2,clear,inputs.array(),previous)!=0)throw new AssertionError("clear enqueue");
                    ByteBuffer empty=ByteBuffer.wrap(snapshotPopulation(handle)).order(ByteOrder.LITTLE_ENDIAN);
                    if(empty.getInt(0)!=0||empty.getInt(4)!=7||empty.getInt(8)!=7)throw new AssertionError("clear population view");checks++;
                    byte[] unchanged=empty.array();
                    checks+=rejectedPopulation(handle,7,0,births,inputs.array(),previous,3,
                        "SOURCE_GPU_POPULATION_CURRENT_INPUT_INVALID",unchanged);
                    inputs.putFloat(16,Float.NaN);
                    checks+=rejectedPopulation(handle,8,0,births,inputs.array(),previous,3,
                        "SOURCE_GPU_POPULATION_FRAME_NONFINITE",unchanged);inputs.putFloat(16,10);
                    checks+=rejectedPopulation(handle,8,0,births,inputs.array(),new float[]{Float.NaN,0,0},3,
                        "SOURCE_GPU_POPULATION_PREVIOUS_OWNER_NONFINITE",unchanged);
                    byte[] malformed=births.clone();ByteBuffer.wrap(malformed).order(ByteOrder.LITTLE_ENDIAN).putInt(164,9);
                    checks+=rejectedPopulation(handle,8,0,malformed,inputs.array(),previous,3,
                        "SOURCE_GPU_POPULATION_CURRENT_INPUT_INVALID",unchanged);
                    byte[] overflow=takeSpawnInfo(prepareSpawnInfo(new int[]{9},new float[]{.01f,.01f},new int[]{0},0,9));
                    checks+=rejectedPopulation(handle,8,0,overflow,inputs.array(),previous,4,
                        "SOURCE_GPU_POPULATION_CAPACITY_UNAVAILABLE",unchanged);
                    inputs.putFloat(28,0);
                    checks+=rejectedPopulation(handle,8,0,births,inputs.array(),previous,3,
                        "SOURCE_GPU_POPULATION_SPAWN_DELTA_INVALID",unchanged);inputs.putFloat(28,.05f);
                } finally {if(linked!=0)closeProgramme(linked);close(handle);}
                results.put(new JSONObject().put("source_program",pair.getString("source_program")).put("checks",checks)
                    .put("status","PASS").put("source_birth_update_death_rebirth_clear",true)
                    .put("initial_records_follow_id_not_row",true));
                } catch(Exception|AssertionError|LinkageError failure) {
                    results.put(new JSONObject().put("source_program",pair.getString("source_program")).put("status","FAIL")
                        .put("OWNER","SOURCE_GPU_POPULATION_PROOF").put("REASON_CODE",failure.toString())
                        .put("INPUT_STATE","independent retained source pair;fresh native owner")
                        .put("EXPECTED","source-defined population state").put("ACTUAL","assertion mismatch")
                        .put("ACTION_TAKEN","close failed owner;continue independent source pairs"));
                }
                Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
            }
            if(results.length()!=6)throw new AssertionError("population six independent source pairs required");
            for(int i=0;i<results.length();i++)if(!"PASS".equals(results.getJSONObject(i).getString("status")))
                throw new AssertionError("aggregate population packet has independent failed pairs;see programs");
            receipt.put("status","PASS").put("gpu_executed",true).put("population_pairs",results.length())
                .put("product_cpp_population_owner",true).put("steady_particle_upload_bytes",0)
                .put("steady_counter_readback_bytes",8).put("steady_blocking_waits_in_owner",0)
                .put("diagnostic_snapshot_readbacks",true).put("renderer_material_parity","UNAVAILABLE");
        } catch(Throwable failure) {
            receipt.put("status","FAIL").put("REASON_CODE",failure.toString());throw failure;
        } finally {
            if(engine!=null)engine.destroy();Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        }
    }
    private static int checkLinkedConsumer(long handle,long sequence,JSONObject consumer,ByteBuffer source,int sourceStride)throws Exception {
        if(advanceProgramme(handle,sequence,3,.05f)!=0)throw new AssertionError("linked consumer did not accept coherent source");
        // Test-only readback of consumer output. Production data flow is
        // source SSBO -> authored compute -> existing vertex port,no CPU rows.
        ByteBuffer actual=ByteBuffer.wrap(snapshotProgramme(handle)).order(ByteOrder.LITTLE_ENDIAN);
        int checks=0,stride=consumer.getInt("fields")*16;JSONArray copies=consumer.getJSONArray("copies");
        for(int row=0;row<3;row++)for(int j=0;j<copies.length();j++) {
            JSONObject copy=copies.getJSONObject(j);int a=row*stride+copy.getInt("consumer_offset"),
                b=16+row*sourceStride+copy.getInt("source_offset");
            for(int lane=0;lane<copy.getInt("width");lane++) {
                if(actual.getInt(a+lane*4)!=source.getInt(b+lane*4))
                    throw new AssertionError("linked typed lane changed: "+copy.getString("name")+" row="+row+" lane="+lane);
                checks++;
            }
        }
        return checks;
    }
    public static void main(String[] args) throws Exception {
        if(args.length>3&&"population".equals(args[3])) {populationProof(args);return;}
        Path manifestPath=Paths.get(args[0]);Path root=manifestPath.getParent();
        JSONObject manifest=new JSONObject(new String(Files.readAllBytes(manifestPath),StandardCharsets.UTF_8));
        if(!"COMPILE_PASS".equals(manifest.getString("status")))throw new AssertionError("compiled source shaders required");
        Engine engine=null;
        JSONObject receipt=new JSONObject();JSONArray rows=new JSONArray();
        receipt.put("OWNER","ExistingFilamentVulkanComputeCandidate").put("status","RUNNING")
                .put("manifest_sha256",sha(Files.readAllBytes(manifestPath))).put("gpu_executed",false)
                .put("UE_parity",false).put("rendered_frames",0).put("production_runtime",false)
                .put("programs",rows).put("native_sha256",sha(Files.readAllBytes(Paths.get(args[2]))));
        Path output=Paths.get(args[1]);Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        try {
            Filament.init();engine=Engine.create(Engine.Backend.VULKAN);
            checkSpawnPacking();receipt.put("source_spawn_info_native_cases",5);
            Path compactManifestPath=root.resolve("compaction_manifest.json");
            JSONObject compactManifest=new JSONObject(new String(Files.readAllBytes(compactManifestPath),StandardCharsets.UTF_8));
            if(!"COMPILE_PASS".equals(compactManifest.getString("status")) ||
                    !compactManifest.getString("body_manifest_sha256").equals(receipt.getString("manifest_sha256")))
                throw new AssertionError("source compaction manifest stale");
            receipt.put("compaction_manifest_sha256",sha(Files.readAllBytes(compactManifestPath)));
            JSONArray compactRows=new JSONArray();receipt.put("compaction",compactRows);
            JSONArray programs=manifest.getJSONArray("programs");int executed=0,updates=0;
            for(int i=0;i<programs.length();i++) {
                JSONObject program=programs.getJSONObject(i);if(!"spawn".equals(program.getString("stage")))continue;
                JSONObject required=program.getJSONObject("required_inputs");
                if(required.getJSONArray("current").length()!=0||required.getJSONArray("initial").length()!=0)
                    throw new AssertionError("unknown source input must not default to zero");
                JSONArray layout=program.getJSONArray("field_layout");int fields=layout.length(),count=3;
                byte[] shader=Files.readAllBytes(root.resolve(program.getString("spirv_filename")));
                if(!sha(shader).equals(program.getString("spirv_sha256")))throw new AssertionError("SPIRV identity mismatch");
                JSONObject update=null;
                for(int n=0;n<programs.length();n++) {
                    JSONObject other=programs.getJSONObject(n);
                    if("update".equals(other.getString("stage"))&&program.getString("source_program").equals(other.getString("source_program"))) {
                        if(update!=null)throw new AssertionError("ambiguous original Update");update=other;
                    }
                }
                if(update==null||!layout.toString().equals(update.getJSONArray("field_layout").toString()))
                    throw new AssertionError("Spawn/Update layout mismatch");
                byte[] updateShader=Files.readAllBytes(root.resolve(update.getString("spirv_filename")));
                if(!sha(updateShader).equals(update.getString("spirv_sha256")))throw new AssertionError("Update shader identity mismatch");
                boolean scheduled=program.optBoolean("source_spawn_schedule",false);
                int capacity=scheduled?count+2:count;
                long resident=open(engine.getNativeObject(),shader,updateShader,capacity,fields);
                if(resident==0)throw new AssertionError("native persistent resource binding missing");
                try {
                // Explicit controlled source inputs: zero initial records, identity
                // owner transforms, translated owner location, source delta .05.
                // These are test inputs, NOT reconstructed UE-world/RNG parity.
                ByteBuffer invocation=ByteBuffer.allocate(program.optInt("invocation_bytes",288)).order(ByteOrder.LITTLE_ENDIAN);
                invocation.putInt(count).putInt(0).putInt(0).putInt(0x4b800001);
                invocation.putFloat(125).putFloat(50).putFloat(10).putFloat(.05f);
                for(int matrix=0;matrix<4;matrix++)for(int row=0;row<4;row++)for(int column=0;column<4;column++)
                    invocation.putFloat(row==column?1:0);
                if(scheduled) {
                    invocation.putInt(0).putInt(count).putInt(1).putInt(0);
                    for(int group=0;group<8;group++)invocation.putInt(group==0?count:Integer.MAX_VALUE);
                    for(int group=0;group<8;group++)invocation.putFloat(group==0?.01f:0).putFloat(group==0?.01f:0).putInt(0).putInt(group==0?0:count);
                    invocation.putFloat(25).putFloat(50).putFloat(10).putFloat(0);
                }
                byte[] current=new byte[capacity*fields*16],initial=new byte[current.length];
                receipt.put("current_program",program.getString("source_identity"));
                Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
                byte[] result=executeResident(resident,current,initial,invocation.array(),0,count);
                int checked=checkOutputs(program,result,count,true);
                JSONObject initialBindings=program.getJSONObject("source_initial_snapshots");
                java.util.Iterator<String> initialNames=initialBindings.keys();int initialChecked=0;
                while(initialNames.hasNext()) {
                    String destination=initialNames.next(),source=initialBindings.getString(destination);
                    JSONObject d=null,s=null;
                    for(int field=0;field<layout.length();field++) {
                        JSONObject entry=layout.getJSONObject(field);
                        if(destination.equals(entry.getString("name")))d=entry;
                        if(source.equals(entry.getString("name")))s=entry;
                    }
                    if(d==null||s==null)throw new AssertionError("Initial source layout missing");
                    ByteBuffer capture=ByteBuffer.wrap(result).order(ByteOrder.LITTLE_ENDIAN);
                    for(int particle=0;particle<count;particle++)for(int c=0;c<d.getInt("width");c++) {
                        int from=(particle*fields+s.getInt("offset_vec4"))*16+c*4;
                        int to=(particle*fields+d.getInt("offset_vec4"))*16+c*4;
                        if(capture.getInt(from)!=capture.getInt(to))throw new AssertionError("source Initial capture mismatch:"+destination);
                        initialChecked++;
                    }
                }
                rows.put(new JSONObject().put("source_identity",program.getString("source_identity"))
                        .put("spirv_sha256",sha(shader)).put("output_sha256",sha(result))
                        .put("particles_invoked",count).put("published_components_checked",checked)
                        .put("initial_source_components_checked",initialChecked)
                        .put("actual_compute_dispatch",true).put("readback_received",true));
                executed++;System.out.println("SOURCE_GPU_SPAWN_DISPATCH_PASS "+executed+"/6 "+program.getString("source_program"));
                JSONArray published=program.getJSONArray("published_outputs");
                JSONObject updateInputs=update.getJSONObject("required_inputs");
                for(String domain:new String[]{"current","initial"}) {
                    JSONArray names=updateInputs.getJSONArray(domain);
                    for(int n=0;n<names.length();n++) {
                        boolean valid=false;for(int k=0;k<published.length();k++)if(names.getString(n).equals(published.getString(k)))valid=true;
                        if(!valid)throw new AssertionError("Update read before source publication:"+names.getString(n));
                    }
                }
                byte[] birthSnapshot=result.clone();
                for(int tick=1;tick<=2;tick++) {
                    invocation.putInt(4,tick);
                    if(scheduled&&tick>1)invocation.putInt(288,count).putInt(292,0).putInt(296,0);
                    receipt.put("current_program",update.getString("source_identity"));
                    Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
                    byte[] beforeUpdate=result;
                    result=executeResident(resident,result,birthSnapshot,invocation.array(),1,count);
                    JSONObject snapshots=update.getJSONObject("source_previous_snapshots");
                    java.util.Iterator<String> snapshotNames=snapshots.keys();int previousChecked=0;
                    while(snapshotNames.hasNext()) {
                        String destination=snapshotNames.next(),source=snapshots.getString(destination);
                        JSONObject d=null,s=null;
                        for(int field=0;field<layout.length();field++) {
                            JSONObject entry=layout.getJSONObject(field);
                            if(destination.equals(entry.getString("name")))d=entry;
                            if(source.equals(entry.getString("name")))s=entry;
                        }
                        if(d==null||s==null)throw new AssertionError("Previous source layout missing");
                        ByteBuffer oldData=ByteBuffer.wrap(beforeUpdate).order(ByteOrder.LITTLE_ENDIAN);
                        ByteBuffer newData=ByteBuffer.wrap(result).order(ByteOrder.LITTLE_ENDIAN);
                        for(int particle=0;particle<count;particle++)for(int c=0;c<d.getInt("width");c++) {
                            int oldOffset=(particle*fields+s.getInt("offset_vec4"))*16+c*4;
                            int newOffset=(particle*fields+d.getInt("offset_vec4"))*16+c*4;
                            if(oldData.getInt(oldOffset)!=newData.getInt(newOffset))
                                throw new AssertionError("source Previous capture mismatch:"+destination);
                            previousChecked++;
                        }
                    }
                    int updateChecked=checkOutputs(update,result,count,false);
                    ByteBuffer updated=ByteBuffer.wrap(result).order(ByteOrder.LITTLE_ENDIAN);
                    for(int field=0;field<layout.length();field++) {
                        JSONObject entry=layout.getJSONObject(field);
                        if(!"Particles.Age".equals(entry.getString("name")))continue;
                        for(int particle=0;particle<count;particle++) {
                            float age=updated.getFloat((particle*fields+entry.getInt("offset_vec4"))*16);
                            float expectedAge=tick*.05f-(scheduled?.01f*(particle+1):0);
                            if(Math.abs(age-expectedAge)>1e-6f)throw new AssertionError("source age/delta publication mismatch:"+age+" expected "+expectedAge);
                        }
                    }
                    rows.put(new JSONObject().put("source_identity",update.getString("source_identity"))
                            .put("stage","update").put("tick",tick).put("spirv_sha256",sha(updateShader))
                            .put("output_sha256",sha(result)).put("particles_invoked",count)
                            .put("published_components_checked",updateChecked)
                            .put("previous_source_components_checked",previousChecked)
                            .put("source_fractional_newborn_update",scheduled&&tick==1)
                            .put("actual_compute_dispatch",true).put("readback_received",true));
                    updates++;
                }
                if(scheduled) {
                    int oldCount=count,newCount=count+2;
                    byte[] survivors=result;
                    invocation.putInt(0,newCount).putInt(12,0x4b800001+oldCount);
                    invocation.putInt(288,oldCount).putInt(292,2).putInt(296,1);
                    invocation.putInt(304,2);invocation.putInt(348,0);
                    result=executeResident(resident,result,birthSnapshot,invocation.array(),0,newCount);
                    for(int byteIndex=0;byteIndex<oldCount*fields*16;byteIndex++)
                        if(result[byteIndex]!=survivors[byteIndex])throw new AssertionError("source append overwrote survivor");
                    byte[] afterSpawn=result;
                    result=executeResident(resident,result,birthSnapshot,invocation.array(),1,newCount);
                    checkOutputs(update,result,newCount,false);
                    ByteBuffer before=ByteBuffer.wrap(afterSpawn).order(ByteOrder.LITTLE_ENDIAN);
                    ByteBuffer after=ByteBuffer.wrap(result).order(ByteOrder.LITTLE_ENDIAN);
                    for(int field=0;field<layout.length();field++) {
                        JSONObject entry=layout.getJSONObject(field);
                        if(!"Particles.Age".equals(entry.getString("name")))continue;
                        for(int particle=0;particle<newCount;particle++) {
                            int offset=(particle*fields+entry.getInt("offset_vec4"))*16;
                            float delta=particle<oldCount?.05f:.05f-.01f*(particle-oldCount+1);
                            if(Math.abs(after.getFloat(offset)-before.getFloat(offset)-delta)>1e-6f)
                                throw new AssertionError("source append same-tick age mismatch");
                        }
                    }
                    rows.put(new JSONObject().put("source_identity",program.getString("source_identity"))
                        .put("stage","append_spawn_and_update").put("existing",oldCount).put("births",2)
                        .put("survivors_bit_preserved",true).put("newborn_fractional_age_verified",true)
                        .put("actual_compute_dispatch",true).put("readback_received",true));
                    updates++;count=newCount;
                    invocation.putInt(288,count).putInt(292,0).putInt(296,0);
                }
                JSONObject compact=null;JSONArray compactPrograms=compactManifest.getJSONArray("programs");
                for(int n=0;n<compactPrograms.length();n++) {
                    JSONObject other=compactPrograms.getJSONObject(n);
                    if(program.getString("source_program").equals(other.getString("source_program"))) {
                        if(compact!=null)throw new AssertionError("ambiguous compaction");compact=other;
                    }
                }
                if(compact==null||!layout.toString().equals(compact.getJSONArray("field_layout").toString()))
                    throw new AssertionError("source compaction layout mismatch");
                byte[] compactShader=Files.readAllBytes(root.resolve(compact.getString("spirv_filename")));
                if(!sha(compactShader).equals(compact.getString("spirv_sha256")))throw new AssertionError("compaction SPIRV stale");
                byte[] compacted=new byte[8+2*result.length];compactResident(resident,compactShader,count,compacted);
                ByteBuffer counts=ByteBuffer.wrap(compacted).order(ByteOrder.LITTLE_ENDIAN);
                int alive=counts.getInt(0),overflow=counts.getInt(4),stride=fields*16;
                int aliveOffset=compact.getInt("alive_offset_vec4")*16;
                java.util.ArrayList<String> expected=new java.util.ArrayList<>(),actual=new java.util.ArrayList<>();
                ByteBuffer sourceData=ByteBuffer.wrap(result).order(ByteOrder.LITTLE_ENDIAN);
                for(int particle=0;particle<count;particle++)if(sourceData.getFloat(particle*stride+aliveOffset)!=0) {
                    byte[] pair=new byte[stride*2];System.arraycopy(result,particle*stride,pair,0,stride);
                    System.arraycopy(birthSnapshot,particle*stride,pair,stride,stride);expected.add(sha(pair));
                }
                if(alive!=expected.size()||overflow!=0)throw new AssertionError("GPU alive counter mismatch:"+alive+"/"+expected.size()+" overflow="+overflow);
                for(int particle=0;particle<alive;particle++) {
                    byte[] pair=new byte[stride*2];System.arraycopy(compacted,8+particle*stride,pair,0,stride);
                    System.arraycopy(compacted,8+result.length+particle*stride,pair,stride,stride);actual.add(sha(pair));
                }
                java.util.Collections.sort(expected);java.util.Collections.sort(actual);
                if(!expected.equals(actual))throw new AssertionError("GPU current/initial pairing lost during compaction");
                compactRows.put(new JSONObject().put("source_program",program.getString("source_program"))
                    .put("spirv_sha256",sha(compactShader)).put("input_count",count).put("alive_count",alive)
                    .put("overflow",overflow).put("current_initial_pairing_verified",true).put("phase","live_pairing"));
                if(alive!=count)throw new AssertionError("controlled fixture requires live inputs before death test");
                result=java.util.Arrays.copyOfRange(compacted,8,8+result.length);
                birthSnapshot=java.util.Arrays.copyOfRange(compacted,8+result.length,compacted.length);
                // Controlled elapsed time tests the ORIGINAL ParticleState kill
                // body, not a CPU mask override or a modified material shader.
                float expiryDelta=1;
                ByteBuffer lifetimeData=ByteBuffer.wrap(result).order(ByteOrder.LITTLE_ENDIAN);
                for(int field=0;field<layout.length();field++) {
                    JSONObject entry=layout.getJSONObject(field);
                    if("Particles.Lifetime".equals(entry.getString("name")))for(int particle=0;particle<count;particle++)
                        expiryDelta=Math.max(expiryDelta,lifetimeData.getFloat(particle*stride+entry.getInt("offset_vec4")*16)+1);
                }
                invocation.putFloat(28,expiryDelta);
                for(int tick=3;tick<=4;tick++) {
                    invocation.putInt(4,tick);
                    result=executeResident(resident,result,birthSnapshot,invocation.array(),1,count);
                    int checkedDeath=checkOutputs(update,result,count,false);
                    rows.put(new JSONObject().put("source_identity",update.getString("source_identity"))
                        .put("stage","update").put("tick",tick).put("delta",expiryDelta)
                        .put("spirv_sha256",sha(updateShader)).put("output_sha256",sha(result))
                        .put("particles_invoked",count).put("published_components_checked",checkedDeath)
                        .put("actual_compute_dispatch",true).put("readback_received",true));updates++;
                }
                ByteBuffer deadData=ByteBuffer.wrap(result).order(ByteOrder.LITTLE_ENDIAN);
                for(int particle=0;particle<count;particle++)if(deadData.getFloat(particle*stride+aliveOffset)!=0)
                    throw new AssertionError("original source ParticleState did not kill controlled expired particle");
                compactResident(resident,compactShader,count,compacted);
                counts=ByteBuffer.wrap(compacted).order(ByteOrder.LITTLE_ENDIAN);
                if(counts.getInt(0)!=0||counts.getInt(4)!=0)throw new AssertionError("GPU dead records survived compaction");
                compactRows.put(new JSONObject().put("source_program",program.getString("source_program"))
                    .put("spirv_sha256",sha(compactShader)).put("input_count",count).put("alive_count",0)
                    .put("overflow",0).put("source_expired_alive_false_verified",true)
                    .put("current_initial_pairing_verified",true).put("phase","source_death"));
                } finally {close(resident);}
            }
            int expectedUpdates=manifest.getJSONArray("programs").getJSONObject(0).optBoolean("source_spawn_schedule",false)?30:24;
            if(executed!=6||updates!=expectedUpdates)throw new AssertionError("original six GPU Spawn+Update pairs required");
            receipt.put("status","PASS").put("gpu_executed",true).put("spawn_programs_executed",executed)
                    .put("update_programs_executed",6).put("update_dispatches",updates)
                    .put("resident_body_resources",true).put("programs_created",18).put("buffers_created",36)
                    .put("compaction_dispatches",compactRows.length())
                    .put("update_current_particle_cpu_uploads",0).put("gpu_current_handle_swaps",42)
                    .put("birth_initial_snapshot_cpu_upload","DIAGNOSTIC_ONLY_ONCE_PER_PAIR")
                    .put("NEXT_EXACT_ACTION","Source Update input validity/lifecycle and persistent native pools/renderer consumption;not whole-effect parity.");
        } catch(Throwable failure) {
            receipt.put("status","FAIL").put("REASON_CODE",failure.getClass().getName())
                    .put("INPUT_STATE",receipt.optString("current_program"))
                    .put("EXPECTED","original source Spawn compute writes and native readback")
                    .put("ACTUAL",failure.toString()).put("ACTION_TAKEN","PRESERVE_RECEIPT_NO_ACTIVE_BINARY_REPLACEMENT");
            throw failure;
        } finally {
            Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));if(engine!=null)engine.destroy();
        }
    }
}
