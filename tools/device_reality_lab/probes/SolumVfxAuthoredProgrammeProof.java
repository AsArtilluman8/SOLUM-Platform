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

/** Bounded actual-driver diagnostic,not product authoring or a CPU VM. */
public final class SolumVfxAuthoredProgrammeProof {
    private static byte[] read(Path root,String name,String expected) throws Exception {
        byte[] raw=Files.readAllBytes(root.resolve(name));
        byte[] hash=MessageDigest.getInstance("SHA-256").digest(raw);StringBuilder text=new StringBuilder();
        for(byte b:hash)text.append(String.format("%02x",b&255));
        if(!text.toString().equals(expected))throw new AssertionError("AUTHORED_FIXTURE_HASH:"+name);
        return raw;
    }
    private static void verify(JSONObject expected,JSONArray fields,byte[] actual,int count,int ulps) throws Exception {
        ByteBuffer bytes=ByteBuffer.wrap(actual).order(ByteOrder.LITTLE_ENDIAN);
        if(actual.length!=count*fields.length()*16)throw new AssertionError("AUTHORED_RESULT_SIZE");
        java.util.Iterator<String> keys=expected.keys();
        while(keys.hasNext()) {
            String name=keys.next();JSONObject field=null;
            for(int i=0;i<fields.length();i++)if(name.equals(fields.getJSONObject(i).getString("name")))field=fields.getJSONObject(i);
            if(field==null)throw new AssertionError("AUTHORED_EXPECTED_FIELD_MISSING:"+name);
            JSONArray values=expected.getJSONArray(name);
            for(int p=0;p<count;p++)for(int c=0;c<values.length();c++) {
                int offset=(p*fields.length()+field.getInt("offset_vec4"))*16+c*4;
                String kind=field.getString("kind");
                if("int".equals(kind)) {
                    if(bytes.getInt(offset)!=values.getInt(c))throw new AssertionError("AUTHORED_INT:"+name);
                } else {
                    float value=bytes.getFloat(offset),want="bool".equals(kind)?(values.getBoolean(c)?1:0):(float)values.getDouble(c);
                    float tolerance="bool".equals(kind)?0:Math.max(1e-6f,ulps*Math.ulp(want));
                    if(!Float.isFinite(value)||!Float.isFinite(want)||Math.abs(value-want)>tolerance)
                        throw new AssertionError("AUTHORED_VALUE:"+name+":"+value+":"+want+":tolerance="+tolerance);
                }
            }
        }
    }
    public static void main(String[] args) throws Exception {
        Path path=Paths.get(args[0]),root=path.getParent(),output=Paths.get(args[1]);
        JSONObject manifest=new JSONObject(new String(Files.readAllBytes(path),StandardCharsets.UTF_8));
        if(!"solum.vfx.authored-native-fixture/v1".equals(manifest.getString("schema")))throw new AssertionError("AUTHORED_FIXTURE_SCHEMA");
        int ulps=manifest.optInt("float_ulp_budget",0);
        if(ulps<0||ulps>4)throw new AssertionError("AUTHORED_FLOAT_ULP_BUDGET");
        JSONObject receipt=new JSONObject().put("OWNER","F01_TYPED_PROGRAMME_ACTUAL_DRIVER")
            .put("status","RUNNING").put("production_runtime",false).put("gpu_executed",false)
            .put("UE_parity",false).put("rendered_frames",0)
            .put("float_absolute_tolerance",1e-6).put("float_ulp_budget",ulps).put("integer_boolean_comparison","EXACT");
        JSONArray results=new JSONArray();receipt.put("cases",results);
        boolean productOwner=args.length==3&&"--resident-owner".equals(args[2]);
        receipt.put("product_cpp_owner",productOwner).put("product_app_connected",false);
        Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        Engine engine=null;
        try {
            Filament.init();engine=Engine.create(Engine.Backend.VULKAN);
            JSONArray cases=manifest.getJSONArray("cases");
            for(int n=0;n<cases.length();n++) {
                JSONObject c=cases.getJSONObject(n);JSONArray fields=c.getJSONArray("layout");
                JSONObject files=c.getJSONObject("files");String prefix=c.getString("id");
                byte[] initialize=read(root,prefix+"_initialize.spv",files.getString("initialize"));
                byte[] update=read(root,prefix+"_update.spv",files.getString("update"));
                byte[] seed=read(root,prefix+"_seed.bin",files.getString("seed"));
                int count=c.getInt("count");long owner=productOwner
                    ?SolumVfxComputeProbe.openProgramme(engine.getNativeObject(),initialize,update,seed,count,fields.length())
                    :SolumVfxComputeProbe.openAuthored(engine.getNativeObject(),initialize,update,count,fields.length());
                if(owner==0)throw new AssertionError("AUTHORED_OWNER_MISSING");
                try {
                    ByteBuffer invocation=ByteBuffer.allocate(288).order(ByteOrder.LITTLE_ENDIAN);
                    invocation.putInt(count).putInt(0).putInt(0).putInt(0);
                    invocation.putFloat(0).putFloat(0).putFloat(0).putFloat(.25f);
                    // Unused owner rows intentionally zero. Authored profile
                    // does not admit matrix reads or source interpolation.
                    byte[] result=productOwner?SolumVfxComputeProbe.snapshotProgramme(owner)
                        :SolumVfxComputeProbe.executeResident(owner,seed,seed,invocation.array(),0,count);
                    verify(c.getJSONObject("initialized"),fields,result,count,ulps);
                    if(c.optBoolean("fault",false)) {
                        boolean rejected=false,quarantined=false;
                        if(productOwner) {
                            if(SolumVfxComputeProbe.advanceProgramme(owner,1,count,.25f)!=0)throw new AssertionError("PROGRAMME_FAULT_SUBMISSION");
                            try {SolumVfxComputeProbe.snapshotProgramme(owner);}
                            catch(IllegalStateException e){rejected="PROGRAMME_NUMERIC_FAULT_QUARANTINED".equals(e.getMessage());}
                            quarantined=SolumVfxComputeProbe.advanceProgramme(owner,2,count,.25f)==2;
                        } else {
                            try {SolumVfxComputeProbe.executeResident(owner,seed,seed,invocation.array(),1,count);}
                            catch(IllegalStateException e){rejected="AUTHORED_GPU_NONFINITE_OUTPUT_QUARANTINED".equals(e.getMessage());}
                            try {SolumVfxComputeProbe.executeResident(owner,seed,seed,invocation.array(),1,count);}
                            catch(IllegalArgumentException e){quarantined="SOURCE_GPU_RESIDENT_BUFFER_CONTRACT".equals(e.getMessage());}
                        }
                        if(!rejected||!quarantined)throw new AssertionError("AUTHORED_FAULT_NOT_QUARANTINED");
                    } else {
                        JSONArray updates=c.getJSONArray("updates");
                        for(int step=0;step<updates.length();step++) {
                            invocation.putInt(4,step+1);
                            if(productOwner) {
                                if(SolumVfxComputeProbe.advanceProgramme(owner,step+1,count,.25f)!=0)throw new AssertionError("PROGRAMME_CONTROL_SUBMISSION");
                                result=SolumVfxComputeProbe.snapshotProgramme(owner);
                            } else result=SolumVfxComputeProbe.executeResident(owner,seed,seed,invocation.array(),1,count);
                            verify(updates.getJSONObject(step),fields,result,count,ulps);
                        }
                        if(productOwner) {
                            if(SolumVfxComputeProbe.advanceProgramme(owner,3,0,.25f)!=0)throw new AssertionError("PROGRAMME_ZERO_COUNT");
                            verify(updates.getJSONObject(1),fields,SolumVfxComputeProbe.snapshotProgramme(owner),count,ulps);
                            int accepted=0,stalls=0,attempts=0;
                            while(accepted<120&&++attempts<1000) {
                                int status=SolumVfxComputeProbe.advanceProgramme(owner,4+accepted,count,.25f);
                                if(status==0)accepted++;
                                else if(status==1){stalls++;engine.flushAndWait();} // native advance pumps completed callbacks
                                else throw new AssertionError("PROGRAMME_WARM_FAULT");
                            }
                            if(accepted!=120)throw new AssertionError("PROGRAMME_WARM_STALLED");
                            // After n>=32,counter=13*2^n-5 modulo2^32 is -5.
                            JSONObject warm=new JSONObject().put("User.counter",new JSONArray().put(-5))
                                .put("User.snapshot",new JSONArray().put(8))
                                .put("Particles.Position",new JSONArray().put(61).put(0).put(0));
                            verify(warm,fields,SolumVfxComputeProbe.snapshotProgramme(owner),count,ulps);
                            receipt.put("warm_steps",accepted).put("backpressure_returns",stalls)
                                .put("steady_particle_uploads",0).put("steady_particle_readbacks",0)
                                .put("steady_full_waits_in_owner",0);
                        } else {
                            boolean rejected=false;
                            try {SolumVfxComputeProbe.executeResident(owner,seed,seed,invocation.array(),0,count);}
                            catch(IllegalArgumentException e){rejected="AUTHORED_GPU_REINITIALIZE_REQUIRES_NEW_OWNER".equals(e.getMessage());}
                            if(!rejected)throw new AssertionError("AUTHORED_DOUBLE_INITIALIZE_ADMITTED");
                        }
                    }
                    results.put(new JSONObject().put("id",prefix).put("status","PASS").put("particles",count));
                } finally {if(productOwner)SolumVfxComputeProbe.closeProgramme(owner);else SolumVfxComputeProbe.close(owner);}
                Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
            }
            receipt.put("status","PASS").put("gpu_executed",true).put("backend","VULKAN");
        } catch(Throwable failure) {
            receipt.put("status","FAIL").put("REASON_CODE",failure.getClass().getSimpleName())
                .put("ACTUAL",String.valueOf(failure.getMessage())).put("ACTION_TAKEN","CLOSE_OWNER_PRESERVE_DIAGNOSTIC_NO_PRODUCT_PUBLICATION");
            throw failure;
        } finally {
            if(engine!=null)engine.destroy();
            Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        }
    }
}
