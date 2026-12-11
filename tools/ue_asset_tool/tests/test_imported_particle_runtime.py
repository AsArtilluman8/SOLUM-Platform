"""Exact selected UE ParticleState graph -> canonical Java time consumer.

Host numerical and fail-closed evidence, not rendered/full-effect parity.
"""
import hashlib
import itertools
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from ueassettool.module_eval import evaluate_graph, resolve_compiler_static_switches
from ueassettool.module_graph import compile_module_source, attach_source_policy_graphs
from ueassettool.motion_plan import plan_motion
from ueassettool.semantic_adapter import _particle_state_contract


IDENTITY = "/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState"
VERSIONS = ("ae768863-410258ab-bb1aca98-a10435b9",
            "5257d106-49130170-9e7d6b92-13dee327")
DONORS = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
REPO = Path(__file__).resolve().parents[3]

HARNESS = r'''
import java.nio.file.*;
import com.solum.engine.vfx.SolumVfxParticleClock;
public class ParticleClockTest {
    public static void main(String[] args) throws Exception {
        for (String line : Files.readAllLines(Paths.get(args[0]))) {
            String[] v = line.split(",");
            float age = Float.parseFloat(v[0]), dt = Float.parseFloat(v[1]);
            float life = Float.parseFloat(v[2]);
            int policy = Integer.parseInt(v[3]);
            boolean deactivate = Boolean.parseBoolean(v[4]);
            boolean alive = Boolean.parseBoolean(v[5]);
            float engineDelta = Float.parseFloat(v[6]);
            boolean firstFrame = SolumVfxParticleClock.firstUpdate(age, engineDelta);
            float next = SolumVfxParticleClock.advanceAge(age,dt,life,policy,deactivate);
            System.out.println(next+","+SolumVfxParticleClock.normalizedAge(next,life,policy)
                +","+SolumVfxParticleClock.alive(next,life,policy,deactivate,alive,firstFrame));
        }
        if (!Float.isNaN(SolumVfxParticleClock.fromBirth(1f,1f,9)))
            throw new AssertionError("expired finite particle alive");
        if (SolumVfxParticleClock.fromBirth(2.25f,1f,2) != .25f)
            throw new AssertionError("loop clock failed");
        if (SolumVfxParticleClock.fromBirth(2.25f,1f,0) != 2.25f)
            throw new AssertionError("infinite clock was clamped");
        if (!Float.isNaN(SolumVfxParticleClock.fromBirth(2.25f,1f,6)))
            throw new AssertionError("unsupported deactivation silently guessed");
    }
}
'''

class SpawnRateRuntimeTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'JDK unavailable')
    def test_source_world_origin_is_current_atomic_and_has_no_zero_fallback(self):
        java=r'''
import com.solum.engine.vfx.*;
import java.util.Arrays;
public class SourceWorldOriginTest {
static SolumVfxFrameContext frame(SolumVfxParameterSource.Resolver resolver) {
return new SolumVfxFrameContext(7,.1f,true,null,0,0,0,0,0,-1,0,0,0,resolver); }
public static void main(String[] args) {
float[] output={99,99,99,99,99,99};int[] calls={0};float[] current={3,4,5,10,20,30};
String[] keys={"Engine.SourceWorldOrigin.Tile.X","Engine.SourceWorldOrigin.Tile.Y",
"Engine.SourceWorldOrigin.Tile.Z","Engine.SourceWorldOrigin.OffsetCm.X",
"Engine.SourceWorldOrigin.OffsetCm.Y","Engine.SourceWorldOrigin.OffsetCm.Z"};
SolumVfxParameterSource.Resolver resolver=(key,fallback)->{calls[0]++;
for(int i=0;i<6;i++)if(keys[i].equals(key))return current[i];return fallback;};
SolumVfxFrameContext first=frame(resolver);calls[0]=0;
first.readSourceWorldOrigin(output);
if(!Arrays.equals(output,current)||calls[0]!=6)throw new AssertionError("origin or bounded calls");
current[3]=40;frame(resolver).readSourceWorldOrigin(output);
if(output[3]!=40)throw new AssertionError("stale origin");
float[] before=output.clone();current[5]=Float.NaN;
try{frame(resolver).readSourceWorldOrigin(output);throw new AssertionError("missing accepted");}
catch(IllegalStateException expected){}
if(!Arrays.equals(output,before))throw new AssertionError("partial mutation");
current[5]=1048577;
try{frame(resolver).readSourceWorldOrigin(output);throw new AssertionError("offset range");}
catch(IllegalStateException expected){}
try{frame(null).readSourceWorldOrigin(output);throw new AssertionError("zero fallback");}
catch(IllegalStateException expected){}
System.out.println("CURRENT_SOURCE_WORLD_ORIGIN_BOUNDARY_PASS_NOT_SCENE_PUBLICATION");
}}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_source_origin_') as directory:
            root=Path(directory);fixture=root/'SourceWorldOriginTest.java';fixture.write_text(java)
            source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxFrameContext.java'
            result=subprocess.run(['javac','-cp',str(classes),'-d',str(root),str(source),str(fixture)],
                                  capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root)+':'+str(classes),'SourceWorldOriginTest'],
                                  capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('CURRENT_SOURCE_WORLD_ORIGIN_BOUNDARY_PASS_NOT_SCENE_PUBLICATION',result.stdout)

    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'JDK unavailable')
    def test_source_component_delta_does_not_alias_clipped_renderer_or_other_component(self):
        java=r'''
import com.solum.engine.vfx.*;
public class SourceDeltaTest {
public static void main(String[] args){
String a="Niagara.Component.owner.guid.17.DeltaTime",b="Niagara.Component.owner.guid.18.DeltaTime";
SolumVfxParameterSource.Resolver values=(key,fallback)->key.equals(a)?.35f:key.equals(b)?0:fallback;
SolumVfxFrameContext frame=new SolumVfxFrameContext(7,.35f,true,null,0,0,0,0,0,-1,0,0,0,values);
if(frame.deltaSeconds!=.1f || frame.sourceComponentDelta(a)!=.35f || frame.sourceComponentDelta(b)!=0)
throw new AssertionError("source delta clamped or wrong component joined");
try{frame.sourceComponentDelta(a+"unknown");throw new AssertionError("unknown component admitted");}
catch(IllegalStateException expected){}
try{new SolumVfxFrameContext(7,.1f,true).sourceComponentDelta(a);throw new AssertionError("renderer fallback used");}
catch(IllegalStateException expected){}
try{frame.sourceComponentDelta("Engine.DeltaTime");throw new AssertionError("global delta accepted");}
catch(IllegalArgumentException expected){}
SolumVfxFrameContext bad=new SolumVfxFrameContext(8,.1f,true,null,0,0,0,0,0,-1,0,0,0,(key,fallback)->-1);
try{bad.sourceComponentDelta(a);throw new AssertionError("negative source tick accepted");}
catch(IllegalStateException expected){}
System.out.println("SOURCE_COMPONENT_DELTA_BOUNDARY_PASS_NOT_WORLD_PUBLICATION");
}}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_component_delta_') as temporary:
            root=Path(temporary);fixture=root/'SourceDeltaTest.java';fixture.write_text(java)
            source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxFrameContext.java'
            result=subprocess.run(['javac','-cp',str(classes),'-d',str(root),str(source),str(fixture)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root)+':'+str(classes),'SourceDeltaTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('SOURCE_COMPONENT_DELTA_BOUNDARY_PASS_NOT_WORLD_PUBLICATION',result.stdout)

    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'JDK unavailable')
    def test_source_recipe_has_no_preset_and_requires_source_clocks(self):
        # A numerical contract fixture, NOT an original Niagara asset recipe.
        java=r'''
import com.solum.engine.vfx.*;
public class SourceRecipeTest {
static void denied(Runnable r){try{r.run();throw new AssertionError("unknown source admitted");}
catch(IllegalArgumentException expected){}}
public static void main(String[] args){
String asset="/Game/Test/PS_Finite.PS_Finite", hash=new String(new char[64]).replace('\0','a');
String sourceId=asset.replaceAll("[^A-Za-z0-9_.-]","_");
SolumVfxSystem.MaterialDefinition material=new SolumVfxSystem.MaterialDefinition("source-material",1,
SolumVfxColorSource.constant(1,1,1,1),SolumVfxParameterSource.constant(1),SolumVfxParameterSource.constant(1),
SolumVfxSystem.BlendMode.ADDITIVE,SolumVfxSystem.DepthBehavior.TEST_NO_WRITE,"hero_atlas",1,1,
SolumVfxParameterSource.constant(0),"none",false,false,false,false,false);
SolumVfxSystem.Module[] modules={SolumVfxSystem.Module.scalar("rate",SolumVfxSystem.ModuleType.SPAWN_RATE,SolumVfxParameterSource.constant(2)),
SolumVfxSystem.Module.scalar("clock",SolumVfxSystem.ModuleType.PARTICLE_STATE_CLOCK,SolumVfxParameterSource.constant(SolumVfxParticleClock.KILL))};
SolumVfxBirthProgram birth=new SolumVfxBirthProgram(false,false,hash,null,
new SolumVfxBirthProgram.Instruction[]{
new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,SolumVfxBirthProgram.Kind.FLOAT,1,new int[0],new double[]{.5},0),
new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,SolumVfxBirthProgram.Kind.FLOAT,4,new int[0],new double[]{1,1,1,1},0),
new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,SolumVfxBirthProgram.Kind.FLOAT,3,new int[0],new double[]{0,0,0},0),
new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,SolumVfxBirthProgram.Kind.FLOAT,2,new int[0],new double[]{20,20},0)},
new SolumVfxBirthProgram.Field[]{SolumVfxBirthProgram.Field.LIFETIME,SolumVfxBirthProgram.Field.COLOR,
SolumVfxBirthProgram.Field.POSITION,SolumVfxBirthProgram.Field.SPRITE_SIZE},new int[]{0,1,2,3});
SolumVfxSystem.Layer layer=new SolumVfxSystem.Layer(sourceId+".source_layer",1,true,SolumVfxSystem.Space.WORLD,
SolumVfxSystem.SpawnShape.POINT,SolumVfxSystem.RendererType.SPRITE,SolumVfxSystem.SurfaceFilter.ANY,2,
SolumVfxParameterSource.constant(.5f),SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(.1f),
material,modules,new SolumVfxSystem.EventBinding[0],"none","hero_atlas.alpha").withBirthProgram(birth);
SolumVfxSystem system=new SolumVfxSystem(sourceId,1,new SolumVfxSystem.Layer[]{layer},"source");
SolumVfxRecipe recipe=SolumVfxRecipe.fromSourceSystem(asset,hash,"5.1.1-23901901 ++UE5+Release-5.1",1,system);
if(recipe.system.layers[0]!=layer || recipe.system.layers==system.layers || recipe.light || recipe.speed!=0 || recipe.durationSeconds!=0
|| recipe.sparkBudget!=0 || recipe.sourceIdentity==null || !recipe.sourceIdentity.asset.equals(asset))
throw new AssertionError("preset data leaked into source recipe");
if(!recipe.toCanonicalJson().contains(asset))throw new AssertionError("source identity lost in receipt");
SolumVfxRecipeCompiler.Result compiled=new SolumVfxRecipeCompiler().compile(recipe);
if(!compiled.accepted())throw new AssertionError(compiled.reason);
if(recipe.withSystem(system).sourceIdentity!=null || recipe.withSize(1).sourceIdentity!=null)
throw new AssertionError("edited recipe retained source provenance");
denied(()->SolumVfxRecipe.fromSourceSystem(asset,hash,"5.0",1,system));
denied(()->SolumVfxRecipe.fromSourceSystem(asset,"bad","5.1.1-23901901 ++UE5+Release-5.1",1,system));
denied(()->SolumVfxRecipe.fromSourceSystem(asset,hash,"5.1.1-23901901 ++UE5+Release-5.1",0,system));
denied(()->SolumVfxRecipe.fromSourceSystem(asset,hash,"5.1.1-23901901 ++UE5+Release-5.1",1,SolumVfxRecipe.fireWhirlwind().system));
SolumVfxSystem.Layer clockless=new SolumVfxSystem.Layer(sourceId+".clockless",1,true,layer.space,layer.spawnShape,
layer.renderer,layer.surfaceFilter,layer.budget,layer.lifetime,layer.spawnRadius,layer.size,material,
new SolumVfxSystem.Module[]{modules[0]},layer.events,"none","hero_atlas.alpha").withBirthProgram(birth);
SolumVfxRecipe unknown=SolumVfxRecipe.fromSourceSystem(asset,hash,"5.1.1-23901901 ++UE5+Release-5.1",1,
new SolumVfxSystem(sourceId,1,new SolumVfxSystem.Layer[]{clockless},"source"));
compiled=new SolumVfxRecipeCompiler().compile(unknown);
if(compiled.accepted() || !compiled.reason.startsWith("FAIL_CLOSED_BIRTH_CONSUMER_REQUIRES_POINT_SOURCE_CLOCK_"))
throw new AssertionError("source clock replaced with demo duration: "+compiled.reason);
SolumVfxSystem.Layer noBirth=new SolumVfxSystem.Layer(sourceId+".noBirth",1,true,layer.space,layer.spawnShape,
layer.renderer,layer.surfaceFilter,layer.budget,layer.lifetime,layer.spawnRadius,layer.size,material,
modules,layer.events,"none","hero_atlas.alpha");
compiled=new SolumVfxRecipeCompiler().compile(SolumVfxRecipe.fromSourceSystem(asset,hash,
"5.1.1-23901901 ++UE5+Release-5.1",1,new SolumVfxSystem(sourceId,1,new SolumVfxSystem.Layer[]{noBirth},"source")));
if(compiled.accepted() || !compiled.reason.startsWith("FAIL_CLOSED_SOURCE_LAYER_INITIALIZE_REQUIRED_"))
throw new AssertionError("source birth replaced with preset initializer: "+compiled.reason);
if(!new SolumVfxRecipeCompiler().compile(SolumVfxRecipe.heroProjectile()).accepted())
throw new AssertionError("legacy recipe regressed");
System.out.println("SOURCE_RECIPE_CONTRACT_PASS_NOT_ASSET_PARITY");
}}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        source_root=REPO/'apps/engine/src/main/java'
        with tempfile.TemporaryDirectory(prefix='solum_source_recipe_') as temporary:
            root=Path(temporary);fixture=root/'SourceRecipeTest.java';fixture.write_text(java)
            result=subprocess.run(['javac','-sourcepath',str(source_root),'-Xprefer:source',
                '-cp',str(classes),'-d',str(root),str(fixture)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root)+':'+str(classes),'SourceRecipeTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('SOURCE_RECIPE_CONTRACT_PASS_NOT_ASSET_PARITY',result.stdout)

    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'JDK unavailable')
    def test_native_lifecycle_requires_current_receiver_and_keeps_reset_before_then(self):
        # A dropped reset, stale receiver, automatic then on failure, or an
        # immediate-hide substitution must break this boundary test. The target
        # is a recording native boundary, NOT an implemented Niagara controller.
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
public class SourceLifecycleTest {
    static String seen="";
    static final class Target implements OwnerComponentLifecycleTarget {
        final String id;boolean current=true;Target(String id){this.id=id;}
        public void requireCurrent(BoundOwnerExecution owner){
            if(!current)throw new IllegalStateException("current_controller_missing");}
        public void activate(boolean reset){seen+=id+":activate:"+reset+";";}
        public void deactivate(){seen+=id+":deactivate;";}
    }
    public static void main(String[] args) {
        Target first=new Target("first"),second=new Target("second");final Target[] selected={first};
        final boolean[] reset={true};
        OwnerCurrentDataSource source=new OwnerCurrentDataSource(){
            public boolean accepts(String p,OwnerDataKind k){return p.equals("target")&&k==OwnerDataKind.OBJECT
                ||p.equals("reset")&&k==OwnerDataKind.BOOL;}
            public void read(String p,OwnerDataCell cell){if(p.equals("target"))cell.reference(selected[0]);
                else cell.bool(reset[0]);}};
        BoundOwnerData data=new BoundOwnerData(new OwnerDataInstruction[]{
            new OwnerDataInstruction("target",OwnerDataKind.OBJECT,OwnerDataOp.CURRENT,new String[0],null,null),
            new OwnerDataInstruction("reset",OwnerDataKind.BOOL,OwnerDataOp.CURRENT,new String[0],null,null)},source);
        OwnerLifecycleActions nativePort=new OwnerLifecycleActions(new OwnerLifecycleCall[]{
            new OwnerLifecycleCall("activate","Activate","a.in","target","reset","a.then"),
            new OwnerLifecycleCall("deactivate","Deactivate","d.in","target",null,"d.then")});
        OwnerNativeDataActions calls=new OwnerNativeDataActions(new OwnerNativeDataCall[]{
            new OwnerNativeDataCall("activate","Activate","a.in",new String[]{"target","reset"}),
            new OwnerNativeDataCall("deactivate","Deactivate","d.in",new String[]{"target"})},data,nativePort);
        OwnerExecutionPort port=new OwnerExecutionPort(){
            public boolean accepts(String n,String o,String i){return i.equals("done.in")||calls.accepts(n,o,i);}
            public void bindOwner(BoundOwnerExecution e){calls.bindOwner(e);}
            public void invalidated(){calls.invalidated();}
            public void execute(String n,String o,String i,BoundOwnerExecution e){if(i.equals("done.in"))seen+="then;";
                else calls.execute(n,o,i,e);}};
        BoundOwnerExecution owner=new BoundOwnerExecution(new OwnerExecutionInput[]{
            new OwnerExecutionInput("a.in","activate","Activate",null),
            new OwnerExecutionInput("d.in","deactivate","Deactivate",null),
            new OwnerExecutionInput("done.in","done","done",null)},new OwnerExecutionRoute[]{
            new OwnerExecutionRoute("start",new String[]{"a.in"}),
            new OwnerExecutionRoute("stop",new String[]{"d.in"}),
            new OwnerExecutionRoute("a.then",new String[]{"done.in"}),
            new OwnerExecutionRoute("d.then",new String[]{"done.in"})},port);
        if(!seen.isEmpty())throw new AssertionError("construction activated source");
        owner.verifyCurrent();
        owner.resume("start");selected[0]=second;reset[0]=false;owner.resume("start");owner.resume("stop");
        if(!seen.equals("first:activate:true;then;second:activate:false;then;second:deactivate;then;"))
            throw new AssertionError("current/reset/continuation boundary wrong:"+seen);
        second.current=false;String before=seen;
        try{owner.resume("start");throw new AssertionError("stale controller admitted");}
        catch(IllegalStateException expected){if(!expected.getMessage().equals("current_controller_missing"))throw expected;}
        if(!seen.equals(before))throw new AssertionError("side effect or then after current failure");
        try{owner.verifyCurrent();throw new AssertionError("native lifetime guard accepted faulted owner");}
        catch(IllegalStateException expected){}
        try{owner.resume("stop");throw new AssertionError("fault-latched graph continued");}
        catch(IllegalStateException expected){}
        try{new OwnerLifecycleCall("n","Deactivate","in","target","reset","out");
            throw new AssertionError("Deactivate accepted invented Reset");}catch(IllegalArgumentException expected){}
        try{new OwnerLifecycleCall("n","DeactivateImmediate","in","target",null,"out");
            throw new AssertionError("immediate kill silently substituted");}catch(IllegalArgumentException expected){}
        System.out.println("SOURCE_LIFECYCLE_TYPED_BOUNDARY_PASS_NOT_CONTROLLER_DEVICE_PROOF");
    }
}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_source_lifecycle_') as tmp:
            root=Path(tmp);fixture=root/'SourceLifecycleTest.java';fixture.write_text(harness)
            compiled=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),
                '-cp',str(classes),'-d',str(root),str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumNiagaraRandom.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java'),str(fixture)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            result=subprocess.run(['java','-cp',str(root)+':'+str(classes),'SourceLifecycleTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('SOURCE_LIFECYCLE_TYPED_BOUNDARY_PASS_NOT_CONTROLLER_DEVICE_PROOF',result.stdout)

    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'JDK unavailable')
    def test_presenter_clock_method_deduplicates_selected_materials_and_rejects_before_write(self):
        # Compile the actual presenter method against a recording uniform sink.
        # This verifies dispatch logic, not native shader/pixel execution.
        presenter=(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java').read_text()
        method=presenter[presenter.index('    private void updateMaterialV3('):presenter.index('    private Texture uploadAtlas(')]
        harness=r'''
import com.solum.engine.vfx.*;
public class PresenterClockTest {
    int materialBindingCount=3;float materialTimeSeconds;long materialClockFrame=Long.MIN_VALUE;
    int[] compiledLayerBindings={0,1,1,-1};int[] materialTimeBindings={0,11,9};
    Sink[] sourceDistortionBindings=new Sink[3];
    int[] sourceDistortionTimeBindings=new int[3];
    float[] sourceMaterialWorldOrigin=new float[6];boolean sourceDistortionPairSlots;
    static class Provider {int viewCalls,distortionCalls;
        void publishSourceDistortionInputs(SolumVfxFrameContext frame){distortionCalls++;}
        void publishSourceCurrentViewInputs(Sink material,SolumVfxFrameContext frame){viewCalls++;}
    }
    Provider preparedMaterialProvider;
    static class Sink {int calls;float time,game,real;
        void setParameter(String id,float x,float y,float z){calls++;}
        void setParameter(String id,float v){calls++;if(id.equals("vfxTime"))time=v;
            if(id.equals("gameTime"))game=v;if(id.equals("realTime"))real=v;}}
    Sink[] materialBindings={new Sink(),new Sink(),new Sink()};
METHOD
    static SolumVfxFrameContext frame(long id,SolumVfxParameterSource.Resolver values) {
        return new SolumVfxFrameContext(id,2f,true,null,0,0,0,0,0,-1,0,0,0,values);
    }
    public static void main(String[] args) {
        PresenterClockTest p=new PresenterClockTest();final float[] current={5000.5f,9000.75f};
        SolumVfxParameterSource.Resolver world=(id,fallback)->id.equals(SolumVfxFrameContext.SOURCE_GAME_TIME)?current[0]:
            id.equals(SolumVfxFrameContext.SOURCE_REAL_TIME)?current[1]:fallback;
        p.updateMaterialV3(frame(7,world));
        if(p.materialBindings[1].calls!=2 || p.materialBindings[2].calls!=0)
            throw new AssertionError("duplicate MID/unused material written");
        if(p.materialBindings[1].game!=current[0] || p.materialBindings[1].real!=current[1])
            throw new AssertionError("source world clocks replaced with VFX age");
        p.updateMaterialV3(frame(7,world));
        if(Math.abs(p.materialTimeSeconds-.1f)>1e-6)throw new AssertionError("same frame charged twice");
        current[1]=9002.75f;p.updateMaterialV3(frame(8,world));
        if(p.materialBindings[1].game!=5000.5f || p.materialBindings[1].real!=9002.75f)
            throw new AssertionError("game pause/real clock lost");
        int before=p.materialBindings[0].calls+p.materialBindings[1].calls;
        try {p.updateMaterialV3(frame(9,null));throw new AssertionError("missing source world accepted");}
        catch(IllegalStateException expected){}
        if(p.materialBindings[0].calls+p.materialBindings[1].calls!=before || p.materialClockFrame!=8)
            throw new AssertionError("missing world clock partially mutated selected materials");
        p.compiledLayerBindings=new int[]{0,-1};p.updateMaterialV3(frame(9,null));
        if(Math.abs(p.materialTimeSeconds-.3f)>1e-6)
            throw new AssertionError("unused cached source material blocked procedural fallback");
        before=p.materialBindings[0].calls;
        try {p.updateMaterialV3(frame(8,null));throw new AssertionError("regressed world accepted");}
        catch(IllegalStateException expected){}
        if(p.materialBindings[0].calls!=before)throw new AssertionError("regression mutated material");
        p.materialTimeBindings[0]=32;float clockBefore=p.materialTimeSeconds;
        try {p.updateMaterialV3(frame(10,null));throw new AssertionError("missing view provider accepted");}
        catch(IllegalStateException expected){
            if(!expected.getMessage().equals("vfx_source_current_view_provider_missing"))throw expected;}
        if(p.materialBindings[0].calls!=before || p.materialClockFrame!=9
                || p.materialTimeSeconds!=clockBefore)
            throw new AssertionError("view provider failure mutated clocks/material");
        p.preparedMaterialProvider=new Provider();p.updateMaterialV3(frame(10,null));
        if(p.preparedMaterialProvider.viewCalls!=1 || p.materialBindings[0].calls!=before+1)
            throw new AssertionError("current view not published once per selected material");
        System.out.println("ACTUAL_PRESENTER_CLOCK_METHOD_HOST_PASS_NOT_GPU");
    }
}
'''.replace('\nMETHOD\n','\n'+method.replace('MaterialInstance material','Sink material')+'\n',1)
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_presenter_clock_') as temporary:
            root=Path(temporary);fixture=root/'PresenterClockTest.java';fixture.write_text(harness)
            context=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxFrameContext.java'
            compile=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),str(context),str(fixture)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(compile.returncode,0,compile.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'PresenterClockTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)

    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'JDK unavailable')
    def test_source_material_world_clocks_are_independent_unclipped_current_inputs(self):
        harness=r'''
import com.solum.engine.vfx.*;
public class SourceWorldClockTest {
    static void denied(Runnable r){try{r.run();throw new AssertionError("missing clock guessed");}
        catch(IllegalStateException expected){if(!expected.getMessage().startsWith("vfx_source_world_clock_unbound:"))throw expected;}}
    static SolumVfxFrameContext frame(SolumVfxParameterSource.Resolver values) {
        return new SolumVfxFrameContext(12,2f,true,null,0,0,0,0,0,-1,0,0,0,values);
    }
    public static void main(String[] args) {
        final float[] current={5000.5f,9000.75f};
        SolumVfxFrameContext f=frame((id,missing)->id.equals(SolumVfxFrameContext.SOURCE_GAME_TIME)?current[0]:
            id.equals(SolumVfxFrameContext.SOURCE_REAL_TIME)?current[1]:missing);
        if(f.sourceWorldTime(false)!=5000.5f || f.sourceWorldTime(true)!=9000.75f)
            throw new AssertionError("source clocks wrapped/clamped/unified");
        current[0]=5000.5f;current[1]=9002.75f;
        // Current world may pause its game clock while real time keeps moving.
        if(f.sourceWorldTime(false)!=5000.5f || f.sourceWorldTime(true)!=9002.75f)
            throw new AssertionError("current world authority replaced with local age");
        denied(()->frame(null).sourceWorldTime(false));
        denied(()->frame((id,missing)->missing).sourceWorldTime(true));
        for(float bad:new float[]{Float.NaN,Float.POSITIVE_INFINITY,-1}) {
            current[0]=bad;denied(()->f.sourceWorldTime(false));
        }
        System.out.println("SOURCE_WORLD_CLOCK_CURRENT_INPUTS_HOST_PASS_NOT_DEVICE_EXECUTION");
    }
}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_source_world_clock_') as temporary:
            root=Path(temporary);fixture=root/'SourceWorldClockTest.java';fixture.write_text(harness)
            source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxFrameContext.java'
            compile=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),str(source),str(fixture)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(compile.returncode,0,compile.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'SourceWorldClockTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)

    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'JDK unavailable')
    def test_owner_instance_data_rejects_unwritten_stale_and_foreign_instance_values(self):
        java=r'''import com.solum.engine.vfx.SolumVfxRuntime.*;
public class InstanceDataTest {
static void denied(Runnable r){try{r.run();throw new AssertionError("unsafe current member read");}catch(IllegalArgumentException|IllegalStateException expected){}}
public static void main(String[] args)throws Exception{
OwnerInstanceData.Declaration[] d={new OwnerInstanceData.Declaration("factory",OwnerDataKind.OBJECT,new String[]{"return"}),
new OwnerInstanceData.Declaration("member-guid",OwnerDataKind.OBJECT,new String[]{"getter"})};
OwnerInstanceData a=new OwnerInstanceData(d),b=new OwnerInstanceData(d);
BoundOwnerData da=new BoundOwnerData(new OwnerDataInstruction[]{new OwnerDataInstruction("return",OwnerDataKind.OBJECT,OwnerDataOp.CURRENT,new String[0],null,null),
new OwnerDataInstruction("getter",OwnerDataKind.OBJECT,OwnerDataOp.CURRENT,new String[0],null,null)},a);
BoundOwnerData db=new BoundOwnerData(new OwnerDataInstruction[]{new OwnerDataInstruction("getter",OwnerDataKind.OBJECT,OwnerDataOp.CURRENT,new String[0],null,null)},b);
denied(()->{da.beginInvocation();da.read("return");});Object resource=new Object();a.publishReference("factory",resource);
OwnerExecutionPort remaining=new OwnerExecutionPort(){public boolean accepts(String n,String o,String i){return false;}public void execute(String n,String o,String i,BoundOwnerExecution e){throw new AssertionError("unbound handler executed");}};
OwnerVariableSetActions setters=new OwnerVariableSetActions(new OwnerVariableSetBinding[]{new OwnerVariableSetBinding("set","set.in","member-guid","return","set.then")},a,da,remaining);
BoundOwnerExecution owner=new BoundOwnerExecution(new OwnerExecutionInput[]{new OwnerExecutionInput("set.in","set","K2Node_VariableSet",null)},new OwnerExecutionRoute[]{new OwnerExecutionRoute("begin",new String[]{"set.in"}),new OwnerExecutionRoute("set.then",new String[0])},setters);
owner.resume("begin");da.beginInvocation();if(da.read("getter").reference()!=resource)throw new AssertionError("member lost identity");
denied(()->{db.beginInvocation();db.read("getter");});denied(()->a.publishReference("unknown",resource));
Thread thread=new Thread(()->denied(()->a.publishReference("factory",resource)));thread.start();thread.join();
a.close();a.close();denied(()->{da.beginInvocation();da.read("getter");});denied(()->a.publishReference("factory",resource));
denied(()->new OwnerInstanceData(new OwnerInstanceData.Declaration[]{d[0],d[0]}));
denied(()->new OwnerInstanceData(new OwnerInstanceData.Declaration[]{d[0],new OwnerInstanceData.Declaration("other",OwnerDataKind.OBJECT,new String[]{"return"})}));
owner.close();denied(()->owner.resume("begin"));da.close();db.close();b.close();System.out.println("OWNER_INSTANCE_DATA_PASS");}}
'''
        with tempfile.TemporaryDirectory(prefix='solum_instance_data_') as directory:
            root=Path(directory);harness=root/'InstanceDataTest.java';harness.write_text(java)
            source_root=REPO/'apps/engine/src/main/java'
            result=subprocess.run(['javac','-sourcepath',str(source_root),'-d',str(root),
                str(source_root/'com/solum/engine/vfx/SolumVfxRuntime.java'),str(harness)],capture_output=True,text=True,timeout=45)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'InstanceDataTest'],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('OWNER_INSTANCE_DATA_PASS',result.stdout)

    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'JDK unavailable')
    def test_material_assignment_receipt_reads_native_slot_not_wrapper_identity(self):
        # A wrong expected MID or wrong primitive must not yield a receipt.
        # JNI is replaced here; production receiver/validation is real Java.
        with tempfile.TemporaryDirectory(prefix='solum_assignment_receipt_') as directory:
            root=Path(directory);package=root/'com/google/android/filament';package.mkdir(parents=True)
            (package/'RenderableManager.java').write_text('''package com.google.android.filament;
public class RenderableManager {public int reads;public int getInstance(int entity){return entity;}public void setMaterialInstanceAt(int i,int s,MaterialInstance m){}public int getPrimitiveCount(int instance){return instance==7?2:0;}
public MaterialInstance getMaterialInstanceAt(int instance,int slot){reads++;return new MaterialInstance(slot==0?42:99);}}
''')
            (package/'MaterialInstance.java').write_text('''package com.google.android.filament;
public class MaterialInstance {long handle;public MaterialInstance(long v){handle=v;}public long getNativeObject(){return handle;}
public static MaterialInstance duplicate(MaterialInstance p,String n){return new MaterialInstance(p.handle+1);}
public Material getMaterial(){return new Material();}public void setParameter(String n,float v){}}
''')
            (package/'Material.java').write_text('''package com.google.android.filament;import java.util.*;
public class Material {public static class Parameter {public String name;public Type type;public int count;public enum Type{FLOAT};}
public List<Parameter> getParameters(){return Collections.emptyList();}}
''')
            (package/'Engine.java').write_text('package com.google.android.filament;public class Engine {public RenderableManager getRenderableManager(){return new RenderableManager();}public void destroyMaterialInstance(MaterialInstance m){}}')
            harness=root/'AssignmentTest.java';harness.write_text('''import com.google.android.filament.*;import com.solum.engine.vfx.*;
public class AssignmentTest {static void denied(Runnable r){try{r.run();throw new AssertionError("false assignment receipt");}catch(IllegalStateException|IllegalArgumentException expected){}}
public static void main(String[] args){RenderableManager manager=new RenderableManager();MaterialInstance expected=new MaterialInstance(42);
SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(manager,7,0,expected);
if(manager.reads!=1)throw new AssertionError("receipt did not query downstream");
denied(()->SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(manager,7,1,expected));
denied(()->SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(manager,7,2,expected));
denied(()->SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(manager,0,0,expected));
denied(()->SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(manager,7,0,new MaterialInstance(0)));
if(manager.reads!=2)throw new AssertionError("invalid admission reached native query");System.out.println("NATIVE_SLOT_API_RECEIPT_NOT_GPU");}}
''')
            classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
            source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxMaterialScalars.java'
            sources=[source,REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java',REPO/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java']
            result=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),*map(str,sources),*map(str,package.glob('*.java')),str(harness)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root)+':'+str(classes),'AssignmentTest'],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('NATIVE_SLOT_API_RECEIPT_NOT_GPU',result.stdout)

    @unittest.skipUnless(shutil.which('javac') and shutil.which('java') and shutil.which('g++'), 'JDK/C++ unavailable')
    def test_perlin_channel_matches_pinned_cpp_noise_and_source_phase(self):
        cache=Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine')
        noise=(cache/'Source/Runtime/Core/Private/Math/UnrealMath.cpp').read_bytes()
        shaker=(cache/'Plugins/Cameras/GameplayCameras/Source/GameplayCameras/Private/PerlinNoiseCameraShakePattern.cpp').read_bytes()
        self.assertEqual(hashlib.sha256(noise).hexdigest(),'3b8226b701087f26ddbcd8ecb386cce6ccaa29bd72b02559689999d42fbf77bb')
        self.assertEqual(hashlib.sha256(shaker).hexdigest(),'029b42619078c7ec32509eafd559d6f577951d5b543317cd6689a9fae2906a01')
        text=noise.decode(); source=shaker.decode()
        table=text[text.index('static const int32 Permutation[512]'):text.index('// Gradient functions for 1D')]
        gradient=text[text.index('FORCEINLINE float Grad1'):text.index('// Note: If you change the Grad2')]
        smooth=text[text.index('FORCEINLINE float SmoothCurve'):text.index('float FMath::PerlinNoise1D')]
        kernel=text[text.index('float FMath::PerlinNoise1D'):text.index('float FMath::PerlinNoise2D')]
        update=source[source.index('float FPerlinNoiseShaker::Update'):source.index('UPerlinNoiseCameraShakePattern::UPerlinNoiseCameraShakePattern')]
        native='''#include <cmath>\n#include <iostream>\n#include <iomanip>\nusing int32=int;\n#define FORCEINLINE inline\nstruct FMath {static float FloorToFloat(float x){return std::floor(x);}static float PerlinNoise1D(float);};
float Lerp(float a,float b,float x){return a+x*(b-a);}
namespace FMathPerlinHelpers {\n'''+table+gradient+smooth+kernel+'''
struct FPerlinNoiseShaker {float Amplitude,Frequency;float Update(float,float,float,float&)const;};
'''+update+'''
int main(){std::cout<<std::setprecision(17);
for(float x:{-256.125f,-1.5f,-.001f,0.f,.125f,254.75f,255.f,256.125f,1024.25f})
std::cout<<"N,"<<x<<","<<FMath::PerlinNoise1D(x)<<"\\n";
for(float a:{-40.f,0.f,1.f,5.f})for(int offset:{0,127,254})for(float m:{0.f,1.f}){
FPerlinNoiseShaker s{a,.4f};float p=offset;float y=s.Update(.125f,m,1.f,p);float q=offset;float z=s.Update(.2f,m,1.f,q);
std::cout<<"S,"<<a<<","<<offset<<","<<m<<","<<p<<","<<y<<","<<q<<","<<z<<"\\n";}}
'''
        java='''import java.nio.file.*;import com.solum.engine.vfx.*;
public class PerlinSourceTest {
static void near(float a,float b){if(!Float.isFinite(a)||Math.abs(a-b)>2e-6f*Math.max(1,Math.abs(b)))throw new AssertionError(a+" != "+b);}
static void denied(Runnable r){try{r.run();throw new AssertionError("unsafe noise accepted");}catch(IllegalArgumentException|IllegalStateException expected){}}
public static void main(String[] args)throws Exception{int n=0,s=0;
for(String line:Files.readAllLines(Paths.get(args[0]))){String[] p=line.split(",");
if(p[0].equals("N")){near(SolumVfxSourceNoise1D.sample(Float.parseFloat(p[1])),Float.parseFloat(p[2]));n++;continue;}
SolumVfxPerlinOscillator c=new SolumVfxPerlinOscillator(Float.parseFloat(p[1]),.4f);float m=Float.parseFloat(p[3]);
denied(()->c.update(.1f,1,1));denied(()->c.start(true,0));denied(()->c.start(false,255));
c.start(false,Integer.parseInt(p[2]));near(c.update(.125f,m,1),Float.parseFloat(p[5]));near(c.phase(),Float.parseFloat(p[4]));
float old=c.phase();c.start(true,-1);near(c.phase(),old);
near(c.scrub(.2f,m,1),Float.parseFloat(p[7]));near(c.phase(),Float.parseFloat(p[6]));old=c.phase();
denied(()->c.scrub(Float.NaN,1,1));near(c.phase(),old);
Thread t=new Thread(()->denied(()->c.update(.1f,1,1)));t.start();t.join();c.close();c.close();denied(()->c.phase());s++;}
denied(()->SolumVfxSourceNoise1D.sample(Float.NaN));denied(()->SolumVfxSourceNoise1D.sample(2147483648f));
if(n!=9||s!=24)throw new AssertionError("coverage "+n+" "+s);System.out.println("PERLIN_SOURCE_PASS_NOT_VIEW_INTEGRATION");}}
'''
        with tempfile.TemporaryDirectory(prefix='solum_perlin_source_') as directory:
            root=Path(directory);cpp=root/'native.cpp';cpp.write_text(native)
            result=subprocess.run(['g++','-std=c++17','-ffp-contract=off',str(cpp),'-o',str(root/'native')],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run([str(root/'native')],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            fixture=root/'values.csv';fixture.write_text(result.stdout)
            harness=root/'PerlinSourceTest.java';harness.write_text(java)
            sources=[REPO/'apps/engine/src/main/java/com/solum/engine/vfx'/name for name in ('SolumVfxSourceNoise1D.java','SolumVfxPerlinOscillator.java')]
            result=subprocess.run(['javac','-d',str(root),*map(str,sources),str(harness)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root),'PerlinSourceTest',str(fixture)],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('PERLIN_SOURCE_PASS_NOT_VIEW_INTEGRATION',result.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java") and shutil.which("g++"), "JDK/C++ unavailable")
    def test_wave_channel_matches_pinned_native_source_and_keeps_restart_phase(self):
        authority=Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Plugins/Cameras/GameplayCameras/Source/GameplayCameras/Private/WaveOscillatorCameraShakePattern.cpp')
        raw=authority.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),'32260c7e71cb690ee522cff56de8aabfa3ed8842b25bcf0a86bb88e12059fe64')
        text=raw.decode()
        # Execute the original Initialize/Update bodies, not a second hand-written
        # oscillator. Only their external scalar/platform-math ABI is substituted.
        body=text[text.index('float FWaveOscillator::Initialize'):text.index('UWaveOscillatorCameraShakePattern::UWaveOscillatorCameraShakePattern')]
        native=r'''
#include <cmath>
#include <iostream>
#include <iomanip>
constexpr float PI=3.1415926535897932f;
enum class EInitialWaveOscillatorOffsetType {Random,Zero};
struct FMath {static float unit;static float FRand(){return unit;}static float Sin(float v){return std::sin(v);}};
float FMath::unit;
struct FWaveOscillator {float Amplitude,Frequency;EInitialWaveOscillatorOffsetType InitialOffsetType;
float Initialize(float&)const;float Update(float,float,float,float&)const;};
'''+body+r'''
int main(){std::cout<<std::setprecision(17);
for(float amp:{-40.f,0.f,1.f,5.f})for(int random:{0,1})for(float mul:{0.f,1.f}){
FMath::unit=.25f;FWaveOscillator c{amp,.4f,random?EInitialWaveOscillatorOffsetType::Random:EInitialWaveOscillatorOffsetType::Zero};
float initial;c.Initialize(initial);float phase=initial;float value=c.Update(.125f,mul,1.f,phase);
float scrub=initial;float scrubValue=c.Update(.2f,mul,1.f,scrub);
std::cout<<amp<<","<<random<<","<<mul<<","<<phase<<","<<value<<","<<scrub<<","<<scrubValue<<"\n";
}}
'''
        harness=r'''
import java.nio.file.*;
import com.solum.engine.vfx.SolumVfxWaveOscillator;
public class WaveSourceTest {
static void near(float a,float b){if(Math.abs(a-b)>0.000002f*Math.max(1,Math.abs(b)))throw new AssertionError(a+" != "+b);}
static void denied(Runnable r){try{r.run();throw new AssertionError("unsafe wave call accepted");}catch(IllegalArgumentException|IllegalStateException expected){}}
public static void main(String[] args)throws Exception{
int count=0;for(String line:Files.readAllLines(Paths.get(args[0]))){String[] p=line.split(",");
float amp=Float.parseFloat(p[0]),mul=Float.parseFloat(p[2]);boolean random=p[1].equals("1");
SolumVfxWaveOscillator wave=new SolumVfxWaveOscillator(amp,.4f,random?SolumVfxWaveOscillator.InitialOffset.RANDOM:SolumVfxWaveOscillator.InitialOffset.ZERO);
denied(()->wave.update(.1f,1,1));denied(()->wave.start(true,0));
wave.start(false,random?.25f:Float.NaN);
near(wave.update(.125f,mul,1),Float.parseFloat(p[4]));near(wave.phase(),Float.parseFloat(p[3]));
float before=wave.phase();wave.start(true,Float.NaN);if(before!=wave.phase())throw new AssertionError("restart reset phase");
near(wave.scrub(.2f,mul,1),Float.parseFloat(p[6]));near(wave.phase(),Float.parseFloat(p[5]));
before=wave.phase();denied(()->wave.scrub(Float.NaN,1,1));if(before!=wave.phase())throw new AssertionError("failed scrub changed phase");
Thread wrong=new Thread(()->denied(()->wave.update(.1f,1,1)));wrong.start();wrong.join();
wave.close();wave.close();denied(()->wave.update(.1f,1,1));count++;}
if(count!=16)throw new AssertionError("source fixture count "+count);
System.out.println("WAVE_SOURCE_16_PASS_NOT_CAMERA_VIEW_INTEGRATION");}}
'''
        with tempfile.TemporaryDirectory(prefix='solum_wave_source_') as directory:
            root=Path(directory);cpp=root/'native.cpp';cpp.write_text(native)
            compiled=subprocess.run(['g++','-std=c++17','-ffp-contract=off',str(cpp),'-o',str(root/'native')],capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            expected=subprocess.run([str(root/'native')],capture_output=True,text=True,timeout=10)
            self.assertEqual(expected.returncode,0,expected.stderr)
            fixtures=root/'values.csv';fixtures.write_text(expected.stdout)
            java=root/'WaveSourceTest.java';java.write_text(harness)
            source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxWaveOscillator.java'
            compiled=subprocess.run(['javac','-d',str(root),str(source),str(java)],capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            result=subprocess.run(['java','-cp',str(root),'WaveSourceTest',str(fixtures)],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('WAVE_SOURCE_16_PASS_NOT_CAMERA_VIEW_INTEGRATION',result.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_owner_native_data_actions_require_inputs_before_side_effect(self):
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
public class NativeDataCallTest implements OwnerCurrentDataSource,OwnerTypedNativePort {
    boolean valueAvailable=true;double current=.125;int actions,invalidated;Object output;
    public boolean accepts(String p,OwnerDataKind k){return p.equals("value")||p.equals("result");}
    public void read(String pin,OwnerDataCell cell){if(pin.equals("value")){if(valueAvailable)cell.scalar(current);}
        else {if(output==null)throw new IllegalStateException("impure output not published");cell.reference(output);}}
    public boolean accepts(String n,String o,String i){return o.equals("Create")||o.equals("Consume");}
    public void execute(String n,String o,String i,BoundOwnerData data,BoundOwnerExecution owner){actions++;
        if(o.equals("Create")){if(data.read("value").number(0)!=current)throw new AssertionError("stale current scalar");
            output=new Object();owner.resume("created.then");}
        else if(data.read("result").reference()!=output)throw new AssertionError("actual output identity lost");}
    public void invalidated(){invalidated++;output=null;}
    BoundOwnerExecution bind(){BoundOwnerData data=new BoundOwnerData(new OwnerDataInstruction[]{
        new OwnerDataInstruction("value",OwnerDataKind.DOUBLE,OwnerDataOp.CURRENT,new String[0],null,null),
        new OwnerDataInstruction("result",OwnerDataKind.OBJECT,OwnerDataOp.CURRENT,new String[0],null,null)},this);
        OwnerNativeDataActions port=new OwnerNativeDataActions(new OwnerNativeDataCall[]{
            new OwnerNativeDataCall("create","Create","create.in",new String[]{"value"}),
            new OwnerNativeDataCall("consume","Consume","consume.in",new String[]{"result"})},data,this);
        return new BoundOwnerExecution(new OwnerExecutionInput[]{
            new OwnerExecutionInput("create.in","create","Create",null),
            new OwnerExecutionInput("consume.in","consume","Consume",null)},new OwnerExecutionRoute[]{
            new OwnerExecutionRoute("start",new String[]{"create.in"}),
            new OwnerExecutionRoute("created.then",new String[]{"consume.in"})},port);}
    public static void main(String[] a){
        NativeDataCallTest ok=new NativeDataCallTest();BoundOwnerExecution owner=ok.bind();
        if(ok.actions!=0)throw new AssertionError("binding launched actor");
        owner.resume("start");if(ok.actions!=2)throw new AssertionError("native continuation lost/doubled");
        ok.current=.875;owner.resume("start");if(ok.actions!=4)throw new AssertionError("current invocation missing");
        owner.close();if(ok.invalidated!=1||ok.output!=null)throw new AssertionError("lifetime invalidation missing");
        NativeDataCallTest failed=new NativeDataCallTest();BoundOwnerExecution broken=failed.bind();failed.valueAvailable=false;
        try{broken.resume("start");throw new AssertionError("missing data executed action");}catch(IllegalStateException expected){}
        if(failed.actions!=0 || failed.invalidated!=1)throw new AssertionError("side effect preceded validation");
        try{broken.resume("start");throw new AssertionError("failed owner resumed");}catch(IllegalStateException expected){}
        NativeDataCallTest early=new NativeDataCallTest();BoundOwnerExecution wrongOrder=early.bind();
        try{wrongOrder.resume("created.then");throw new AssertionError("unpublished output accepted");}catch(IllegalStateException expected){}
        if(early.actions!=0)throw new AssertionError("consumer ran before output");
        System.out.println("NATIVE_CURRENT_DATA_ACTION_BOUNDARY_PASS_NOT_WORLD_EXECUTION");
    }
}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_native_owner_data_') as temporary:
            root=Path(temporary);fixture=root/'NativeDataCallTest.java';fixture.write_text(harness)
            compile=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'),str(fixture)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(compile.returncode,0,compile.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'NativeDataCallTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_owner_typed_data_resolves_current_values_without_cross_frame_cache(self):
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
public class OwnerDataTest implements OwnerCurrentDataSource {
    double current=400.123456789;boolean write=true;Object receiver=new Object();
    public boolean accepts(String pin,OwnerDataKind kind){return pin.equals("current")||pin.equals("receiver");}
    public void read(String pin,OwnerDataCell target){if(!write)return;
        if(pin.equals("current"))target.scalar(current);else target.reference(receiver);}
    static OwnerDataInstruction row(String id,OwnerDataKind k,OwnerDataOp op,String[] args,double...values){
        return new OwnerDataInstruction(id,k,op,args,values,null);}
    static void near(double a,double b){if(Math.abs(a-b)>1e-10)throw new AssertionError(a+" != "+b);}
    static void denied(Runnable r){try{r.run();throw new AssertionError("invalid data accepted");}
        catch(IllegalArgumentException|IllegalStateException expected){}}
    public static void main(String[] args)throws Exception {
        OwnerDataTest source=new OwnerDataTest();
        OwnerDataInstruction[] code={
            row("current",OwnerDataKind.DOUBLE,OwnerDataOp.CURRENT,new String[0]),
            row("offset",OwnerDataKind.DOUBLE,OwnerDataOp.LITERAL,new String[0],-125),
            row("add",OwnerDataKind.DOUBLE,OwnerDataOp.ADD_DOUBLE,new String[]{"current","offset"}),
            row("vector",OwnerDataKind.VECTOR3,OwnerDataOp.MAKE_VECTOR,new String[]{"current","offset","add"}),
            row("float",OwnerDataKind.FLOAT,OwnerDataOp.LINK,new String[]{"add"}),
            row("receiver",OwnerDataKind.OBJECT,OwnerDataOp.CURRENT,new String[0])};
        BoundOwnerData data=new BoundOwnerData(code,source);
        data.beginInvocation();near(data.read("add").number(0),source.current-125);
        near(data.read("vector").number(0),source.current);near(data.read("vector").number(2),source.current-125);
        if(data.read("receiver").reference()!=source.receiver)throw new AssertionError("object identity lost");
        source.current=900.0123456789;data.beginInvocation();near(data.read("add").number(0),source.current-125);
        near(data.read("float").number(0),(double)(float)(source.current-125));
        // Missing current write cannot retain the previous invocation's object/value.
        source.write=false;data.beginInvocation();denied(()->data.read("receiver"));denied(()->data.read("add"));
        source.write=true;source.receiver=null;data.beginInvocation();
        if(data.read("receiver").reference()!=null)throw new AssertionError("explicit native null rejected");
        source.current=Double.MAX_VALUE;denied(()->data.readFloat("float"));
        denied(()->new BoundOwnerData(new OwnerDataInstruction[]{row("cycle",OwnerDataKind.DOUBLE,
            OwnerDataOp.LINK,new String[]{"cycle"})},source));
        denied(()->new BoundOwnerData(new OwnerDataInstruction[]{row("missing",OwnerDataKind.DOUBLE,
            OwnerDataOp.CURRENT,new String[0])},source));
        final boolean[] wrongThread={false};Thread t=new Thread(()->{try{data.beginInvocation();}
            catch(IllegalStateException expected){wrongThread[0]=true;}});t.start();t.join();
        if(!wrongThread[0])throw new AssertionError("cross-thread data accepted");
        data.close();denied(()->data.read("add"));
        System.out.println("CURRENT_TYPED_OWNER_DATA_PASS_NOT_DEVICE_EXECUTION");
    }
}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_owner_data_') as temporary:
            root=Path(temporary);fixture=root/'OwnerDataTest.java';fixture.write_text(harness)
            compile=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'),str(fixture)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(compile.returncode,0,compile.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'OwnerDataTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_composed_owner_program_does_not_mix_instances_or_synthesize_launch(self):
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
public class ComposedOwnerTest implements OwnerExecutionPort,OwnerTimelineFactory {
    int calls;
    public boolean accepts(String n,String o,String i){return o.equals("Native");}
    public void execute(String n,String o,String i,BoundOwnerExecution e){calls++;}
    public boolean supports(String node){return false;}
    public BoundOwnerTimeline bind(String node,BoundOwnerExecution owner){throw new AssertionError("no source Timeline");}
    static void denied(Runnable r){try{r.run();throw new AssertionError("cross-instance owner accepted");}
        catch(IllegalArgumentException|IllegalStateException expected){}}
    static BoundOwnerExecution bind(OwnerTimelineActions timelines){return new BoundOwnerExecution(
        new OwnerExecutionInput[]{new OwnerExecutionInput("delay.in","delay","Delay",null),
            new OwnerExecutionInput("native.in","native","Native",null)},
        new OwnerExecutionRoute[]{new OwnerExecutionRoute("root",new String[]{"delay.in"}),
            new OwnerExecutionRoute("then",new String[]{"native.in"})},timelines);}
    public static void main(String[] args){
        ComposedOwnerTest nativePort=new ComposedOwnerTest();
        OwnerDelayActions delays=new OwnerDelayActions(new OwnerDelayAction[]{OwnerDelayAction.literal(
            "delay","12345678901234567890123456789012","delay.in","then",.5f)},null,nativePort);
        OwnerTimelineActions timelines=new OwnerTimelineActions(new OwnerTimelineControlAction[0],nativePort,delays);
        BoundOwnerExecution execution=bind(timelines);
        BoundOwnerProgram program=new BoundOwnerProgram(execution,timelines,delays);
        program.stepLatents(1,1);
        if(nativePort.calls!=0 || program.delaysScheduled()!=0)throw new AssertionError("import launched source event");
        program.resumeSourceOutput("root");program.stepLatents(2,.5f);
        if(nativePort.calls!=1 || program.delayContinuations()!=1)throw new AssertionError("composed native continuation lost");
        OwnerDelayActions foreign=new OwnerDelayActions(new OwnerDelayAction[0],null,nativePort);
        denied(()->new BoundOwnerProgram(execution,timelines,foreign));
        program.close();denied(()->program.resumeSourceOutput("root"));denied(()->program.stepLatents(3,1));
        System.out.println("COMPOSED_SOURCE_OWNER_INSTANCE_GUARDS_PASS_NOT_DEVICE_ACTIVATION");
    }
}
'''
        source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'
        self.assertTrue('class BoundOwnerProgram' in source.read_text(),'composed owner binding is missing')
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_owner_composed_') as temporary:
            root=Path(temporary);fixture=root/'ComposedOwnerTest.java';fixture.write_text(harness)
            result=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),str(source),str(fixture)],
                                  capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'ComposedOwnerTest'],
                               capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_current_owner_member_inputs_read_live_guid_typed_values_without_defaults(self):
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
public class CurrentMemberTest implements OwnerRealMemberSource {
    static final String GUID="0EAF6A04424294E55B4E5B9E13F2D0BE";
    double current=.123456789012345;boolean valid=true;
    public boolean hasReal(String guid,String name,boolean sourceDouble){
        return valid && guid.equals(GUID) && name.equals("Lifetime") && sourceDouble;}
    public double readReal(String guid,String name,boolean sourceDouble){return current;}
    static void denied(Runnable r){try{r.run();throw new AssertionError("unknown/stale member accepted");}
        catch(IllegalArgumentException|IllegalStateException expected){}}
    public static void main(String[] args){
        CurrentMemberTest source=new CurrentMemberTest();
        OwnerFloatMemberInputs values=new OwnerFloatMemberInputs(new OwnerRealMemberBinding[]{
            new OwnerRealMemberBinding("source.output",GUID,"Lifetime",true)},source);
        if(values.readFloat("source.output")!=(float)source.current)throw new AssertionError("native float conversion differs");
        source.current=5.5;
        if(values.readFloat("source.output")!=5.5f)throw new AssertionError("current member cached as editor default");
        source.current=Double.MAX_VALUE;denied(()->values.readFloat("source.output"));
        source.current=Double.NaN;denied(()->values.readFloat("source.output"));
        denied(()->values.readFloat("unknown.output"));source.valid=false;
        if(values.hasFloat("source.output"))throw new AssertionError("stale member still admitted");
        denied(()->values.readFloat("source.output"));
        denied(()->new OwnerFloatMemberInputs(new OwnerRealMemberBinding[]{
            new OwnerRealMemberBinding("other",GUID,"Lifetime",false)},source));
        System.out.println("LIVE_TYPED_OWNER_REAL_MEMBER_INPUTS_PASS_NOT_ACTOR_REGISTRATION");
    }
}
'''
        source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'
        self.assertTrue('class OwnerFloatMemberInputs' in source.read_text(),
                        'source current member reader is missing')
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_owner_members_') as temporary:
            root=Path(temporary);fixture=root/'CurrentMemberTest.java';fixture.write_text(harness)
            result=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),str(source),str(fixture)],
                                  capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'CurrentMemberTest'],
                               capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_all_fifteen_source_delays_resume_original_native_frontiers(self):
        from ueassettool.binding_plan import plan_owner_execution_routes
        source=json.loads((DONORS/'translated/three_pack_source_behavior_requirements.json').read_bytes())['stage2_warrior_owner_semantic_program_v1']
        bindings=plan_owner_execution_routes(source)['bindings'];rows=[];oracle=[]
        for binding in bindings:
            if not binding['delay_actions']:continue
            rows.append('B')
            for i in binding['inputs']:
                rows.append('\t'.join(['I',i['input'],i['node'],i['operation'],
                    'S' if i['mode']=='SEQUENCE' else 'N',','.join(i['outputs'])]))
            for r in binding['routes']:rows.append('\t'.join(['R',r['output'],','.join(r['targets'])]))
            original=source['programs'][binding['owner']]
            ops={o['node']:o for o in original['operations']}
            def frontier(output):
                pin=next(p for n in ops.values() for p in n['pins'] if p['identity']==output)
                result=[]
                for target in pin['linked_owner_pin_guids']:
                    n=ops[target.rsplit(':',1)[0]]
                    if n['node_class'].endswith('K2Node_ExecutionSequence'):
                        for p in n['pins']:
                            if p['direction']=='OUTPUT' and p['name'].startswith('then') and p['linked_owner_pin_guids']:
                                result.extend(frontier(p['identity']))
                    else:result.append(target)
                return result
            for d in binding['delay_actions']:
                duration=d['duration'];value=duration.get('value',1.25) # Explicit controlled current input.
                rows.append('\t'.join(['D',d['node'],d['source_node_guid'],d['exec_input'],
                    d['completed_output'],str(value),duration.get('output','')]))
                op=ops[d['node']]
                source_then=next(p['identity'] for p in op['pins'] if p['name']=='then')
                oracle.append(','.join(frontier(source_then)))
        harness=r'''
import java.nio.file.*;import java.util.*;import com.solum.engine.vfx.SolumVfxRuntime.*;
public class AllSourceDelays implements OwnerExecutionPort,OwnerFloatInputs {
    ArrayList<String> trace=new ArrayList<>();
    public boolean accepts(String n,String o,String i){return !o.equals("Delay");}
    public void execute(String n,String o,String i,BoundOwnerExecution e){trace.add(i);}
    public boolean hasFloat(String output){return true;}
    public float readFloat(String output){return 1.25f;} // Declared test current-member input, not donor default.
    static void run(ArrayList<OwnerExecutionInput> inputs,ArrayList<OwnerExecutionRoute> routes,
            ArrayList<String[]> delays,ArrayList<String> expected,int[] at) {
        for(String[] d:delays){
            AllSourceDelays current=new AllSourceDelays();ArrayList<OwnerDelayAction> actions=new ArrayList<>();
            for(String[] a:delays)actions.add(a[6].isEmpty()?OwnerDelayAction.literal(a[1],a[2],a[3],a[4],Float.parseFloat(a[5])):
                OwnerDelayAction.currentOutput(a[1],a[2],a[3],a[4],a[6]));
            OwnerDelayActions port=new OwnerDelayActions(actions.toArray(new OwnerDelayAction[0]),current,current);
            BoundOwnerExecution owner=new BoundOwnerExecution(inputs.toArray(new OwnerExecutionInput[0]),
                routes.toArray(new OwnerExecutionRoute[0]),port);
            // Native entry is isolated here; other current actions are frontier receipts only.
            port.execute(d[1],"Delay",d[3],owner);float half=Float.parseFloat(d[5])*.5f;
            port.step(1,half);if(!current.trace.isEmpty())throw new AssertionError("early Delay completion");
            port.step(2,half);
            String result=String.join(",",current.trace),want=expected.get(at[0]++);
            if(!result.equals(want)||port.completed()!=1)throw new AssertionError("source Delay continuation mismatch");
            owner.close();
        }
    }
    public static void main(String[] args)throws Exception {
        ArrayList<OwnerExecutionInput> inputs=new ArrayList<>();ArrayList<OwnerExecutionRoute> routes=new ArrayList<>();
        ArrayList<String[]> delays=new ArrayList<>();ArrayList<String> expected=new ArrayList<>(Files.readAllLines(Paths.get(args[1])));
        int[] at={0};
        for(String line:Files.readAllLines(Paths.get(args[0]))){String[] s=line.split("\\t",-1);
            if(s[0].equals("B")){if(!delays.isEmpty())run(inputs,routes,delays,expected,at);
                inputs.clear();routes.clear();delays.clear();}
            else if(s[0].equals("I"))inputs.add(new OwnerExecutionInput(s[1],s[2],s[3],s[4].equals("S")?
                (s[5].isEmpty()?new String[0]:s[5].split(",")):null));
            else if(s[0].equals("R"))routes.add(new OwnerExecutionRoute(s[1],s[2].isEmpty()?new String[0]:s[2].split(",")));
            else delays.add(s);
        }
        run(inputs,routes,delays,expected,at);
        if(at[0]!=15)throw new AssertionError("source Delay coverage changed");
        System.out.println("15_SOURCE_DELAY_CONTINUATIONS_PASS_NOT_NATIVE_FRONTIER_EXECUTION");
    }
}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_all_source_delay_') as temporary:
            root=Path(temporary);fixture=root/'AllSourceDelays.java';fixture.write_text(harness)
            data=root/'routes.tsv';data.write_text('\n'.join(rows)+'\n')
            expected=root/'frontiers.txt';expected.write_text('\n'.join(oracle)+'\n')
            compiled=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumNiagaraRandom.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java'),str(fixture)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'AllSourceDelays',str(data),str(expected)],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn('15_SOURCE_DELAY_CONTINUATIONS_PASS_NOT_NATIVE_FRONTIER_EXECUTION',run.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_failed_owner_binding_and_callback_invalidate_without_masking_root_cause(self):
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
public class OwnerAdmissionFailureTest implements OwnerExecutionPort {
    BoundOwnerExecution captured;boolean failBind;
    public boolean accepts(String n,String o,String i){return true;}
    public void bindOwner(BoundOwnerExecution owner){captured=owner;
        if(failBind)throw new IllegalStateException("bind_root_cause");}
    public void execute(String n,String o,String i,BoundOwnerExecution owner){
        throw new IllegalArgumentException("execution_root_cause");}
    public void invalidated(){throw new IllegalStateException("cleanup_failure");}
    static BoundOwnerExecution bind(OwnerAdmissionFailureTest p){return new BoundOwnerExecution(
        new OwnerExecutionInput[]{new OwnerExecutionInput("in","n","Native",null)},
        new OwnerExecutionRoute[]{new OwnerExecutionRoute("root",new String[]{"in"}),
            new OwnerExecutionRoute("unused",new String[0])},p);}
    static void released(BoundOwnerExecution owner){
        try{owner.resume("unused");throw new AssertionError("unadmitted/stale owner still active");}
        catch(IllegalStateException expected){}
    }
    public static void main(String[] args){
        OwnerAdmissionFailureTest admission=new OwnerAdmissionFailureTest();admission.failBind=true;
        try{bind(admission);throw new AssertionError("failed admission published owner");}
        catch(IllegalStateException failure){
            if(!failure.getMessage().equals("bind_root_cause") || failure.getSuppressed().length!=1)
                throw new AssertionError("cleanup masked admission cause");}
        released(admission.captured);
        OwnerAdmissionFailureTest runtime=new OwnerAdmissionFailureTest();BoundOwnerExecution owner=bind(runtime);
        try{owner.resume("root");throw new AssertionError("failed action accepted");}
        catch(IllegalArgumentException failure){
            if(!failure.getMessage().equals("execution_root_cause") || failure.getSuppressed().length!=1)
                throw new AssertionError("cleanup masked execution cause");}
        released(owner);
        System.out.println("CURRENT_OWNER_FAILURE_INVALIDATION_PASS");
    }
}
'''
        source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_owner_failure_') as temporary:
            root=Path(temporary);fixture=root/'OwnerAdmissionFailureTest.java';fixture.write_text(harness)
            result=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),str(source),str(fixture)],
                                  capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'OwnerAdmissionFailureTest'],
                               capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_owner_source_timeline_controls_drive_tracks_and_original_routes(self):
        # Catches missing control dispatch, replacing PlayFromStart by Play,
        # clamped component dt, duplicate frame ticks and stale owner callbacks.
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import java.util.*;
public class TimelineControlTest implements OwnerExecutionPort,OwnerTimelineFactory,OwnerTimelineInstancePort {
    int calls,writes;float value=-1;BoundOwnerTimeline timeline;
    public boolean accepts(String n,String o,String i){return o.equals("CurrentNative");}
    public void execute(String n,String o,String i,BoundOwnerExecution e){calls++;}
    public boolean supports(String node){return node.equals("timeline");}
    public BoundOwnerTimeline bind(String node,BoundOwnerExecution owner){
        SolumCurveAssetV1 curve=new SolumCurveAssetV1("fixture/source",0,Arrays.asList(
            new SolumCurveAssetV1.Key(0,0,0,0,SolumCurveAssetV1.Interpolation.LINEAR),
            new SolumCurveAssetV1.Key(.5f,1,0,0,SolumCurveAssetV1.Interpolation.LINEAR)));
        timeline=new BoundOwnerTimeline(.5f,false,"direction","update","finished",
            new OwnerTimelineTrack[]{new OwnerTimelineTrack("value","track",curve)},owner.bindTimelineInstance(this));
        return timeline;
    }
    public void writeFloat(String p,String o,float v){value=v;writes++;}
    public void writeDirection(String p,boolean reverse){}
    public void setMaterialScalar(String g,String m,String p,float v){}
    public void resume(String output){throw new AssertionError("old unrouted continuation executed");}
    static void denied(Runnable r){try{r.run();throw new AssertionError("unsafe call accepted");}
        catch(IllegalArgumentException|IllegalStateException expected){}}
    public static void main(String[] args){
        TimelineControlTest current=new TimelineControlTest();
        OwnerTimelineActions actions=new OwnerTimelineActions(new OwnerTimelineControlAction[]{
            new OwnerTimelineControlAction("timeline","play.in",OwnerTimelineControl.PLAY_FROM_START),
            new OwnerTimelineControlAction("timeline","stop.in",OwnerTimelineControl.STOP)},current,current);
        BoundOwnerExecution owner=new BoundOwnerExecution(new OwnerExecutionInput[]{
            new OwnerExecutionInput("play.in","timeline","K2Node_Timeline",null),
            new OwnerExecutionInput("stop.in","timeline","K2Node_Timeline",null),
            new OwnerExecutionInput("native.in","native","CurrentNative",null)},new OwnerExecutionRoute[]{
            new OwnerExecutionRoute("root",new String[]{"play.in"}),
            new OwnerExecutionRoute("stop",new String[]{"stop.in"}),
            new OwnerExecutionRoute("update",new String[]{"native.in"}),
            new OwnerExecutionRoute("finished",new String[]{"native.in"})},actions);
        if(current.writes!=0 || current.calls!=0)throw new AssertionError("synthetic t0 launch");
        owner.resume("root");
        if(current.value!=0 || current.calls!=1)throw new AssertionError("PlayFromStart initial Update lost");
        actions.step("timeline",10,.3f);actions.step("timeline",10,.3f);
        if(Math.abs(current.value-.6f)>1e-5f || current.writes!=2)
            throw new AssertionError("component delta clamped or ticked twice");
        owner.resume("stop");actions.step("timeline",11,.1f);
        if(current.writes!=2)throw new AssertionError("stopped Timeline ticked");
        owner.resume("root");actions.step("timeline",12,.6f);
        if(current.value!=1 || current.calls!=5)
            throw new AssertionError("source terminal Update/Finished sequence lost");
        actions.step("timeline",13,.1f);
        if(current.writes!=4)throw new AssertionError("finished Timeline remains playing");
        denied(()->actions.step("missing",13,.1f));denied(()->actions.step("timeline",9,.1f));
        owner.close();denied(()->actions.step("timeline",13,.1f));
        denied(()->current.timeline.control(OwnerTimelineControl.PLAY_FROM_START));
        System.out.println("SOURCE_TIMELINE_CONTROL_CURRENT_RUNTIME_PASS_NOT_ACTOR_GPU");
    }
}
'''
        source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'
        self.assertTrue('class OwnerTimelineActions' in source.read_text(),
                        'source Timeline native control executor is missing')
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_owner_timeline_control_') as temporary:
            root=Path(temporary);fixture=root/'TimelineControlTest.java';fixture.write_text(harness)
            result=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),str(source),str(fixture)],
                                  capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'TimelineControlTest'],
                               capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn('SOURCE_TIMELINE_CONTROL_CURRENT_RUNTIME_PASS_NOT_ACTOR_GPU',run.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_owner_delays_wait_for_world_updates_keep_source_keys_and_cancel_on_release(self):
        # Catches synchronous Delay, retriggering, global/aliased owner timers,
        # frame-delta clamping, lost original continuation and stale callbacks.
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
public class OwnerDelayTest implements OwnerExecutionPort, OwnerFloatInputs {
    static final String A="12345678901234567890123456789012", B="22345678901234567890123456789012";
    int completed,reads;float duration=.25f;
    public boolean accepts(String n,String op,String in){return op.equals("CurrentNative");}
    public void execute(String n,String op,String in,BoundOwnerExecution e){completed++;}
    public boolean hasFloat(String output){return output.equals("current.duration");}
    public float readFloat(String output){reads++;return duration;}
    static void denied(Runnable r){try{r.run();throw new AssertionError("unsafe action accepted");}
        catch(IllegalArgumentException|IllegalStateException expected){}}
    static BoundOwnerExecution bind(OwnerDelayActions delays){return new BoundOwnerExecution(
        new OwnerExecutionInput[]{new OwnerExecutionInput("delay.in","delay","Delay",null),
            new OwnerExecutionInput("other.in","other","Delay",null),
            new OwnerExecutionInput("done.in","done","CurrentNative",null)},
        new OwnerExecutionRoute[]{new OwnerExecutionRoute("root",new String[]{"delay.in"}),
            new OwnerExecutionRoute("second",new String[]{"other.in"}),
            new OwnerExecutionRoute("delay.then",new String[]{"done.in"}),
            new OwnerExecutionRoute("other.then",new String[]{"done.in"})},delays);}
    static OwnerDelayActions port(OwnerDelayTest nativePort){return new OwnerDelayActions(
        new OwnerDelayAction[]{OwnerDelayAction.literal("delay",A,"delay.in","delay.then",.5f),
            OwnerDelayAction.currentOutput("other",B,"other.in","other.then","current.duration")},
        nativePort,nativePort);}
    public static void main(String[] args)throws Exception{
        OwnerDelayTest n=new OwnerDelayTest();OwnerDelayActions p=port(n);BoundOwnerExecution e=bind(p);
        e.resume("root");e.resume("root");
        if(n.completed!=0 || p.scheduled()!=1)throw new AssertionError("Delay ran synchronously/retriggered");
        p.step(10,.3f); // Source world dt must NOT clamp to VFX render's 0.1.
        p.step(10,.3f); // Same world owner update once only.
        if(n.completed!=0)throw new AssertionError("duplicate world update advanced timer twice");
        p.step(11,.3f);
        if(n.completed!=1 || p.completed()!=1)throw new AssertionError("original then output lost");
        e.resume("second");n.duration=10;e.resume("second");
        p.step(12,.25f);
        if(n.completed!=2 || n.reads!=2)throw new AssertionError("pending Delay was retriggered/current input ignored");
        e.resume("second");p.step(13,.5f);
        if(n.completed!=2)throw new AssertionError("current duration not resolved at new call");
        OwnerDelayTest n2=new OwnerDelayTest();OwnerDelayActions p2=port(n2);BoundOwnerExecution e2=bind(p2);
        e2.resume("root");p2.step(10,.5f);
        if(n2.completed!=1 || n.completed!=2)throw new AssertionError("owner timers aliased");
        denied(()->p.step(9,.1f));denied(()->p.step(14,Float.NaN));
        denied(()->p.step(14,-1));
        denied(()->bind(p));
        e.close();denied(()->p.step(14,20));
        if(n.completed!=2)throw new AssertionError("released owner received continuation");
        denied(()->OwnerDelayAction.literal("n","00000000000000000000000000000000","i","o",1));
        denied(()->OwnerDelayAction.literal("n",A,"i","o",Float.POSITIVE_INFINITY));
        OwnerDelayTest bad=new OwnerDelayTest();bad.duration=Float.NaN;
        OwnerDelayActions bp=port(bad);BoundOwnerExecution be=bind(bp);
        denied(()->be.resume("second"));denied(()->be.resume("root"));
        OwnerDelayActions negative=new OwnerDelayActions(new OwnerDelayAction[]{
            OwnerDelayAction.literal("delay",A,"delay.in","delay.then",-1),
            OwnerDelayAction.literal("other",B,"other.in","other.then",0)},n2,n2);
        BoundOwnerExecution ne=bind(negative);ne.resume("root");
        if(negative.completed()!=0)throw new AssertionError("negative Duration completed inline");
        negative.step(20,0);
        if(negative.completed()!=1)throw new AssertionError("negative Duration did not complete at world update");
        System.out.println("SOURCE_DELAY_OWNER_RUNTIME_PASS_NOT_WORLD_RENDER_ACTIVATION");
    }
}
'''
        source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'
        self.assertTrue('class OwnerDelayActions' in source.read_text(),
                        'source Delay execution owner is missing')
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_owner_delay_') as temporary:
            root=Path(temporary);fixture=root/'OwnerDelayTest.java';fixture.write_text(harness)
            result=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),str(source),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumNiagaraRandom.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java'),str(fixture)],
                                  capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'OwnerDelayTest'],
                               capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn('SOURCE_DELAY_OWNER_RUNTIME_PASS_NOT_WORLD_RENDER_ACTIVATION',run.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_all_saved_owner_routes_execute_source_sequence_frontiers(self):
        # Expected frontier comes from ORIGINAL source exec edges, not our route compiler.
        from ueassettool.binding_plan import plan_owner_execution_routes
        ledger=json.loads((DONORS/'translated/three_pack_source_behavior_requirements.json').read_bytes())
        source=ledger['stage2_warrior_owner_semantic_program_v1']
        packet=plan_owner_execution_routes(source);rows=[];expected=[]
        for index,binding in enumerate(packet['bindings']):
            rows.append('B\t'+str(index))
            for i in binding['inputs']:
                rows.append('\t'.join(['I',i['input'],i['node'],i['operation'],
                    'S' if i['mode']=='SEQUENCE' else 'N',','.join(i['outputs'])]))
            for r in binding['routes']:rows.append('\t'.join(['R',r['output'],','.join(r['targets'])]))
            original=source['programs'][binding['owner']]
            ops={n['node']:n for n in original['operations']}
            original_routes={p['identity']:p['consumers']
                for n in original['execution_bindings']['nodes'] if n['path'] in ops
                for p in n['exec_outputs']}
            def frontier(output,depth=0):
                self.assertLess(depth,64)
                trace=[]
                for target in original_routes[output]:
                    node=ops[target.rsplit(':',1)[0]]
                    if node['node_class'].endswith('K2Node_ExecutionSequence'):
                        for pin in node['pins']:
                            if pin['direction']=='OUTPUT' and pin['name'].startswith('then') and pin['linked_owner_pin_guids']:
                                trace.extend(frontier(pin['identity'],depth+1))
                    else:trace.append(target)
                return trace
            for output in original_routes:
                expected.append(str(index)+'\t'+output+'\t'+','.join(frontier(output)))
        harness=r'''
import java.nio.file.*;
import java.util.*;
import com.solum.engine.vfx.SolumVfxRuntime.*;
public class SavedOwnerRoutes implements OwnerExecutionPort {
    StringBuilder seen=new StringBuilder();
    public boolean accepts(String n,String o,String i){return true;}
    public void execute(String n,String o,String i,BoundOwnerExecution b){
        if(seen.length()>0)seen.append(',');seen.append(i);}
    public static void main(String[] args)throws Exception {
        ArrayList<OwnerExecutionInput> inputs=new ArrayList<>();
        ArrayList<OwnerExecutionRoute> routes=new ArrayList<>();
        ArrayList<SavedOwnerRoutes> ports=new ArrayList<>();
        ArrayList<BoundOwnerExecution> owners=new ArrayList<>();
        for(String line:Files.readAllLines(Paths.get(args[0]))) {
            String[] s=line.split("\t",-1);
            if(s[0].equals("B")) {
                if(ports.size()>0)owners.add(new BoundOwnerExecution(inputs.toArray(new OwnerExecutionInput[0]),
                    routes.toArray(new OwnerExecutionRoute[0]),ports.get(ports.size()-1)));
                inputs.clear();routes.clear();ports.add(new SavedOwnerRoutes());
            } else if(s[0].equals("I"))inputs.add(new OwnerExecutionInput(s[1],s[2],s[3],
                s[4].equals("S")?(s[5].isEmpty()?new String[0]:s[5].split(",")):null));
            else routes.add(new OwnerExecutionRoute(s[1],s[2].isEmpty()?new String[0]:s[2].split(",")));
        }
        owners.add(new BoundOwnerExecution(inputs.toArray(new OwnerExecutionInput[0]),
            routes.toArray(new OwnerExecutionRoute[0]),ports.get(ports.size()-1)));
        for(String line:Files.readAllLines(Paths.get(args[1]))) {
            String[] s=line.split("\t",-1);int i=Integer.parseInt(s[0]);
            ports.get(i).seen.setLength(0);owners.get(i).resume(s[1]);
            if(!ports.get(i).seen.toString().equals(s[2]))throw new AssertionError("source frontier mismatch: "+s[1]);
        }
        if(owners.size()!=17)throw new AssertionError("source owner omitted");
        System.out.println("SAVED17_EXEC_FRONTIERS_PASS_NOT_NATIVE_ACTION_EXECUTION");
    }
}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_saved_routes_') as tmp:
            root=Path(tmp);fixture=root/'SavedOwnerRoutes.java';fixture.write_text(harness)
            data=root/'routes.tsv';data.write_text('\n'.join(rows))
            oracle=root/'source.tsv';oracle.write_text('\n'.join(expected))
            compile=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumNiagaraRandom.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java'),str(fixture)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(compile.returncode,0,compile.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'SavedOwnerRoutes',str(data),str(oracle)],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn('SAVED17_EXEC_FRONTIERS_PASS_NOT_NATIVE_ACTION_EXECUTION',run.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_owner_execution_keeps_latent_siblings_independent_and_rejects_unbound_handlers(self):
        # Incorrect automatic then/Delay completion, sorted branches, stale or
        # unknown continuations must fail the canonical dispatcher, not a mock VM.
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
public class OwnerRoutesTest implements OwnerExecutionPort {
    StringBuilder trace=new StringBuilder();
    boolean missing;
    public boolean accepts(String node,String operation,String input) { return !missing; }
    public void execute(String node,String operation,String input,BoundOwnerExecution owner) {
        trace.append(operation).append(";");
        if(operation.equals("Material"))owner.resume("material.then");
        // Delay accepts the action but does NOT complete synchronously.
    }
    static void denied(Runnable action) {
        try {action.run();throw new AssertionError("unsafe execution accepted");}
        catch(IllegalArgumentException|IllegalStateException expected) { }
    }
    public static void main(String[] args) {
        OwnerRoutesTest port=new OwnerRoutesTest();
        OwnerExecutionInput[] inputs={
            new OwnerExecutionInput("seq.in","seq","K2Node_ExecutionSequence",new String[]{"then_10","then_2"}),
            new OwnerExecutionInput("delay.in","delay","Delay",null),
            new OwnerExecutionInput("material.in","material","Material",null),
            new OwnerExecutionInput("next.in","next","Next",null),
            new OwnerExecutionInput("finished.in","finished","Finished",null)};
        OwnerExecutionRoute[] routes={
            new OwnerExecutionRoute("root",new String[]{"seq.in"}),
            new OwnerExecutionRoute("then_10",new String[]{"delay.in"}),
            new OwnerExecutionRoute("then_2",new String[]{"material.in"}),
            new OwnerExecutionRoute("material.then",new String[]{"next.in"}),
            new OwnerExecutionRoute("delay.completed",new String[]{"finished.in"}),
            new OwnerExecutionRoute("unconnected",new String[0])};
        BoundOwnerExecution bound=new BoundOwnerExecution(inputs,routes,port);
        bound.resume("root");
        if(!port.trace.toString().equals("Delay;Material;Next;"))
            throw new AssertionError("Sequence branch blocked/reordered or latent flattened: "+port.trace);
        bound.resume("delay.completed");
        if(!port.trace.toString().equals("Delay;Material;Next;Finished;"))
            throw new AssertionError("original latent continuation lost");
        OwnerTimelineInstancePort members=new OwnerTimelineInstancePort(){
            public void writeFloat(String p,String o,float v){ }
            public void writeDirection(String p,boolean r){ }
            public void setMaterialScalar(String g,String m,String p,float v){port.trace.append("Scalar;");}
            public void resume(String o){throw new AssertionError("unrouted original continuation");}};
        OwnerTimelineInstancePort routed=bound.bindTimelineInstance(members);
        OwnerTimelineScalarDispatcher scalar=new OwnerTimelineScalarDispatcher("update",
            new String[]{"track"},new OwnerTimelineScalarAction[]{new OwnerTimelineScalarAction(
                "00000000000000000000000000000001","MID","Gradient","track","material.then")},routed);
        scalar.writeFloat("property","track",.5f);scalar.resume("update");
        if(!port.trace.toString().endsWith("Scalar;Next;"))
            throw new AssertionError("Timeline MID update did not resume actual exec route exactly once");
        bound.resume("unconnected");
        denied(()->bound.resume("unknown"));
        port.missing=true;
        denied(()->new BoundOwnerExecution(inputs,routes,port));
        port.missing=false;
        denied(()->new BoundOwnerExecution(inputs,new OwnerExecutionRoute[]{
            new OwnerExecutionRoute("bad",new String[]{"unknown.in"})},port));
        denied(()->new OwnerExecutionInput("bad","node","CreateDynamicMaterialInstance",new String[0]));
        denied(()->new OwnerExecutionInput("bad","node","K2Node_ExecutionSequence",null));
        BoundOwnerExecution[] cycle={null};
        OwnerExecutionPort cyclic=new OwnerExecutionPort(){
            public boolean accepts(String n,String o,String i){return true;}
            public void execute(String n,String o,String i,BoundOwnerExecution b){b.resume("again");}};
        cycle[0]=new BoundOwnerExecution(new OwnerExecutionInput[]{
            new OwnerExecutionInput("a","n","Call",null)},new OwnerExecutionRoute[]{
            new OwnerExecutionRoute("again",new String[]{"a"})},cyclic);
        denied(()->cycle[0].resume("again")); // bounded recursion, never StackOverflow.
        bound.close();denied(()->bound.resume("root"));
        System.out.println("OWNER_EXEC_ROUTES_PASS_NOT_NATIVE_WORLD_RENDER");
    }
}
'''
        source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'
        self.assertTrue('class BoundOwnerExecution' in source.read_text(),
                      'canonical current-owner execution dispatcher is missing')
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_owner_routes_') as tmp:
            root=Path(tmp);fixture=root/'OwnerRoutesTest.java';fixture.write_text(harness)
            compiled=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),str(source),str(fixture)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'OwnerRoutesTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn('OWNER_EXEC_ROUTES_PASS_NOT_NATIVE_WORLD_RENDER',run.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_filament_scalar_receiver_initializes_and_writes_current_mid_without_stale_access(self):
        # Filament JNI cannot run on the host. Only its API boundary is replaced;
        # the receiver, canonical Timeline and dispatch below are production code.
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
import com.solum.engine.vfx.SolumFilamentVfxMaterialScalars;
import com.google.android.filament.MaterialInstance;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
public class CurrentMidTest implements OwnerTimelinePort {
    static final String GUID="9FDAF6EB4B01B0E10BE53AAF8D048E5F";
    int then;
    public void writeFloat(String property,String pin,float value) { }
    public void writeDirection(String property,boolean reverse) { }
    public void resume(String pin) { if(pin.equals("then"))then++; }
    static void denied(Runnable r) {
        try {r.run();throw new AssertionError("unsafe call accepted");}
        catch(IllegalArgumentException|IllegalStateException expected) { }
    }
    public static void main(String[] args) throws Exception {
        CurrentMidTest owner=new CurrentMidTest();
        MaterialInstance mid=new MaterialInstance();
        SolumFilamentVfxMaterialScalars.Scalar scalar=
            new SolumFilamentVfxMaterialScalars.Scalar("Gradient","UNIFORM",.25f);
        SolumFilamentVfxMaterialScalars receiver=new SolumFilamentVfxMaterialScalars(
            "current.actor",GUID,"DecalCrack","/Game/M.M",mid,
            new SolumFilamentVfxMaterialScalars.Scalar[]{scalar},owner);
        if(mid.writes!=1 || mid.value!=.25f || receiver.scalarWrites()!=0)
            throw new AssertionError("source default not initialized before publication");
        OwnerTimelineScalarDispatcher dispatcher=new OwnerTimelineScalarDispatcher("update",
            new String[]{"track"},new OwnerTimelineScalarAction[]{new OwnerTimelineScalarAction(
                GUID,"DecalCrack","Gradient","track","then")},receiver);
        BoundOwnerTimeline bound=new BoundOwnerTimeline(1,false,"dir","update","finished",
            new OwnerTimelineTrack[]{new OwnerTimelineTrack("value","track",SolumCurveAssetV1.of("curve",
                new SolumCurveAssetV1.Key(0,1,0,0,SolumCurveAssetV1.Interpolation.LINEAR),
                new SolumCurveAssetV1.Key(1,0,0,0,SolumCurveAssetV1.Interpolation.LINEAR)))},dispatcher);
        bound.control(OwnerTimelineControl.PLAY_FROM_START);bound.step(.25f);
        if(mid.value!=.75f || mid.writes!=3 || receiver.scalarWrites()!=2 || owner.then!=2)
            throw new AssertionError("current Timeline did not reach material API exactly once");
        denied(()->receiver.setMaterialScalar("00000000000000000000000000000000","DecalCrack","Gradient",0));
        denied(()->receiver.setMaterialScalar(GUID,"other.member","Gradient",0));
        denied(()->receiver.setMaterialScalar(GUID,"DecalCrack","missing",0));
        denied(()->receiver.setMaterialScalar(GUID,"DecalCrack","Gradient",Float.NaN));
        receiver.setMaterialScalar(GUID,"DecalCrack","Gradient",-2);
        if(mid.value!=-2)throw new AssertionError("source value silently clamped");
        mid.fail=true;
        denied(()->receiver.setMaterialScalar(GUID,"DecalCrack","Gradient",1));
        if(receiver.scalarWrites()!=3)throw new AssertionError("failed native setter counted as write");
        mid.fail=false;
        Thread wrong=new Thread(()->denied(()->receiver.setMaterialScalar(GUID,"DecalCrack","Gradient",1)));
        wrong.start();wrong.join();
        receiver.close();receiver.close();
        denied(()->receiver.setMaterialScalar(GUID,"DecalCrack","Gradient",1));
        denied(()->receiver.writeFloat("value","track",1));
        if(mid.writes!=4)throw new AssertionError("rejected/stale call reached material API");
        MaterialInstance wrongLayout=new MaterialInstance();wrongLayout.program.badType=true;
        denied(()->new SolumFilamentVfxMaterialScalars("actor",GUID,"DecalCrack","/Game/M.M",
            wrongLayout,new SolumFilamentVfxMaterialScalars.Scalar[]{scalar},owner));
        if(wrongLayout.writes!=0)throw new AssertionError("wrong uniform layout reached native setter");
        MaterialInstance nativeMid=new MaterialInstance();
        SolumFilamentVfxMaterialScalars bridge=new SolumFilamentVfxMaterialScalars("actor",GUID,"DecalCrack","/Game/M.M",
            nativeMid,new SolumFilamentVfxMaterialScalars.Scalar[]{scalar},owner);
        final Object[] currentReceiver={bridge};final double[] currentValue={.625};
        BoundOwnerData data=new BoundOwnerData(new OwnerDataInstruction[]{
            new OwnerDataInstruction("receiver",OwnerDataKind.OBJECT,OwnerDataOp.CURRENT,new String[0],null,null),
            new OwnerDataInstruction("name",OwnerDataKind.NAME,OwnerDataOp.LITERAL,new String[0],null,"Gradient"),
            new OwnerDataInstruction("value",OwnerDataKind.FLOAT,OwnerDataOp.CURRENT,new String[0],null,null)},
            new OwnerCurrentDataSource(){public boolean accepts(String pin,OwnerDataKind kind){return true;}
                public void read(String pin,OwnerDataCell cell){if(pin.equals("receiver"))cell.reference(currentReceiver[0]);
                    else cell.scalar(currentValue[0]);}});
        SolumFilamentVfxMaterialScalars.NativeScalarActions setter=new SolumFilamentVfxMaterialScalars.NativeScalarActions("actor",
            new SolumFilamentVfxMaterialScalars.NativeScalarCall[]{new SolumFilamentVfxMaterialScalars.NativeScalarCall(
                "set","set.in","receiver","name","value","set.then",GUID,"DecalCrack")});
        OwnerNativeDataActions nativeCalls=new OwnerNativeDataActions(new OwnerNativeDataCall[]{new OwnerNativeDataCall(
            "set","SetScalarParameterValue","set.in",new String[]{"receiver","name","value"})},data,setter);
        BoundOwnerExecution nativeOwner=new BoundOwnerExecution(new OwnerExecutionInput[]{new OwnerExecutionInput(
            "set.in","set","SetScalarParameterValue",null)},new OwnerExecutionRoute[]{
                new OwnerExecutionRoute("start",new String[]{"set.in"}),new OwnerExecutionRoute("set.then",new String[0])},nativeCalls);
        nativeOwner.resume("start");
        if(nativeMid.value!=.625f || nativeMid.writes!=2 || bridge.scalarWrites()!=1)
            throw new AssertionError("typed native scalar call did not reach actual setter boundary exactly once");
        MaterialInstance foreignMid=new MaterialInstance();
        currentReceiver[0]=new SolumFilamentVfxMaterialScalars("different_actor",GUID,"DecalCrack","/Game/M.M",
            foreignMid,new SolumFilamentVfxMaterialScalars.Scalar[]{scalar},owner);
        denied(()->nativeOwner.resume("start"));
        if(foreignMid.writes!=1)throw new AssertionError("foreign actor material was mutated");
        bridge.close();nativeOwner.close();
        com.google.android.filament.Engine engine=new com.google.android.filament.Engine();
        MaterialInstance parent=new MaterialInstance();parent.textureMarker=new Object();
        com.google.android.filament.Engine factoryEngine=new com.google.android.filament.Engine();
        OwnerInstanceData factoryFields=new OwnerInstanceData(new OwnerInstanceData.Declaration[]{
            new OwnerInstanceData.Declaration("source.return",OwnerDataKind.OBJECT,new String[]{"source.return"})});
        OwnerExecutionPort remaining=new OwnerExecutionPort(){
            public boolean accepts(String n,String o,String i){return false;}
            public void execute(String n,String o,String i,BoundOwnerExecution e){throw new AssertionError("unknown native");}};
        SolumFilamentVfxMaterialScalars.NativeCreationActions factory=
            new SolumFilamentVfxMaterialScalars.NativeCreationActions(factoryEngine,"factory.actor",true,factoryFields,
            new SolumFilamentVfxMaterialScalars.NativeCreationCall[]{new SolumFilamentVfxMaterialScalars.NativeCreationCall(
                "source.create","source.in","/Game/M.M","source.return","source.then",GUID,"DecalCrack",
                new SolumFilamentVfxMaterialScalars.Scalar[]{scalar})},path->parent,remaining);
        BoundOwnerExecution factoryOwner=new BoundOwnerExecution(new OwnerExecutionInput[]{
            new OwnerExecutionInput("source.in","source.create","CreateDynamicMaterialInstance",null)},
            new OwnerExecutionRoute[]{new OwnerExecutionRoute("start",new String[]{"source.in"}),
                new OwnerExecutionRoute("source.then",new String[0])},factory);
        factoryOwner.resume("start");
        BoundOwnerData factoryRead=new BoundOwnerData(new OwnerDataInstruction[]{new OwnerDataInstruction(
            "source.return",OwnerDataKind.OBJECT,OwnerDataOp.CURRENT,new String[0],null,null)},factoryFields);
        factoryRead.beginInvocation();SolumFilamentVfxMaterialScalars.OwnedInstance created=
            (SolumFilamentVfxMaterialScalars.OwnedInstance)factoryRead.read("source.return").reference();
        if(created.material()==parent || created.material().textureMarker!=parent.textureMarker)
            throw new AssertionError("source factory did not create a separate initialized native MID");
        if(factory.createdCount()!=1)throw new AssertionError("factory count mismatch");
        factoryOwner.close();denied(()->created.material());
        if(factoryEngine.destroyed!=0)throw new AssertionError("destroyed before component detach");
        factory.closeAfterDetach();factory.closeAfterDetach();
        if(factoryEngine.destroyed!=1)throw new AssertionError("factory release duplicate");
        factoryRead.close();factoryFields.close();
        SolumFilamentVfxMaterialScalars.OwnedInstance first=SolumFilamentVfxMaterialScalars.createOwned(
            engine,parent,"instance.a",GUID,"DecalCrack","/Game/M.M",
            new SolumFilamentVfxMaterialScalars.Scalar[]{scalar},owner);
        SolumFilamentVfxMaterialScalars.OwnedInstance second=SolumFilamentVfxMaterialScalars.createOwned(
            engine,parent,"instance.b",GUID,"DecalCrack","/Game/M.M",
            new SolumFilamentVfxMaterialScalars.Scalar[]{scalar},owner);
        if(first.material()==second.material() || first.material()==parent
                || first.material().textureMarker!=parent.textureMarker)
            throw new AssertionError("MID must be distinct and preserve parent resource bindings");
        SolumFilamentVfxMaterialScalars.CurrentDecalSlot slot=
            new SolumFilamentVfxMaterialScalars.CurrentDecalSlot(engine,"instance.a",7,0);
        Object[] componentValue={slot},assignedValue={first};
        BoundOwnerData assignmentData=new BoundOwnerData(new OwnerDataInstruction[]{
            new OwnerDataInstruction("component",OwnerDataKind.OBJECT,OwnerDataOp.CURRENT,new String[0],null,null),
            new OwnerDataInstruction("mid",OwnerDataKind.OBJECT,OwnerDataOp.CURRENT,new String[0],null,null)},
            new OwnerCurrentDataSource(){public boolean accepts(String p,OwnerDataKind k){return true;}
                public void read(String p,OwnerDataCell c){c.reference(p.equals("component")?componentValue[0]:assignedValue[0]);}});
        SolumFilamentVfxMaterialScalars.NativeAssignmentActions assign=new SolumFilamentVfxMaterialScalars.NativeAssignmentActions(
            new SolumFilamentVfxMaterialScalars.NativeAssignmentCall[]{new SolumFilamentVfxMaterialScalars.NativeAssignmentCall(
                "decal","decal.in",new String[]{"component","component"},"mid","decal.then")});
        BoundOwnerExecution assignmentOwner=new BoundOwnerExecution(new OwnerExecutionInput[]{
            new OwnerExecutionInput("decal.in","decal","SetDecalMaterial",null)},new OwnerExecutionRoute[]{
                new OwnerExecutionRoute("assign",new String[]{"decal.in"}),new OwnerExecutionRoute("decal.then",new String[0])},
            new OwnerNativeDataActions(new OwnerNativeDataCall[]{new OwnerNativeDataCall("decal","SetDecalMaterial","decal.in",
                new String[]{"component","mid"})},assignmentData,assign));
        MaterialInstance original=engine.manager.current;
        assignmentOwner.resume("assign");
        if(engine.manager.current!=first.material() || slot.assignments()!=2)throw new AssertionError("all source multi-target calls must execute");
        original.released=true;denied(()->slot.restore());original.released=false;
        assignedValue[0]=second;denied(()->assignmentOwner.resume("assign"));
        if(slot.assignments()!=2 || engine.manager.current!=first.material())throw new AssertionError("foreign owner changed native slot");
        assignedValue[0]=first;componentValue[0]=new Object();denied(()->assignmentOwner.resume("assign"));
        slot.restore();if(engine.manager.current!=original)throw new AssertionError("native slot restore failed");
        // A packed slot moves when an unrelated sibling is removed. Entity and
        // native material identity stay current; writes must follow the new slot.
        engine.manager.slot=11;
        slot.restore();
        if(engine.manager.lastWrite!=11)throw new AssertionError("write targeted old packed slot");
        engine.manager.current=new MaterialInstance();
        denied(()->slot.restore());
        engine.manager.current=original;
        engine.manager.slot=0;denied(()->slot.restore());engine.manager.slot=11;
        componentValue[0]=slot;slot.close();denied(()->assignmentOwner.resume("assign"));
        assignmentOwner.close();
        currentReceiver[0]=first;
        BoundOwnerData ownedData=new BoundOwnerData(new OwnerDataInstruction[]{
            new OwnerDataInstruction("receiver",OwnerDataKind.OBJECT,OwnerDataOp.CURRENT,new String[0],null,null),
            new OwnerDataInstruction("name",OwnerDataKind.NAME,OwnerDataOp.LITERAL,new String[0],null,"Gradient"),
            new OwnerDataInstruction("value",OwnerDataKind.FLOAT,OwnerDataOp.CURRENT,new String[0],null,null)},
            new OwnerCurrentDataSource(){public boolean accepts(String p,OwnerDataKind k){return true;}
                public void read(String p,OwnerDataCell cell){if(p.equals("receiver"))cell.reference(currentReceiver[0]);else cell.scalar(.625);}});
        SolumFilamentVfxMaterialScalars.NativeScalarActions ownedSetter=new SolumFilamentVfxMaterialScalars.NativeScalarActions("instance.a",
            new SolumFilamentVfxMaterialScalars.NativeScalarCall[]{new SolumFilamentVfxMaterialScalars.NativeScalarCall(
                "set","set.in","receiver","name","value","set.then",GUID,"DecalCrack")});
        BoundOwnerExecution ownedOwner=new BoundOwnerExecution(new OwnerExecutionInput[]{new OwnerExecutionInput(
            "set.in","set","SetScalarParameterValue",null)},new OwnerExecutionRoute[]{
                new OwnerExecutionRoute("start",new String[]{"set.in"}),new OwnerExecutionRoute("set.then",new String[0])},
            new OwnerNativeDataActions(new OwnerNativeDataCall[]{new OwnerNativeDataCall(
                "set","SetScalarParameterValue","set.in",new String[]{"receiver","name","value"})},ownedData,ownedSetter));
        ownedOwner.resume("start");if(first.material().value!=.625f)throw new AssertionError("owned MID could not execute native source scalar");
        currentReceiver[0]=second;denied(()->ownedOwner.resume("start"));ownedOwner.close();
        first.scalars.setMaterialScalar(GUID,"DecalCrack","Gradient",.9f);
        if(second.material().value!=.25f || parent.writes!=0)
            throw new AssertionError("native MID mutation leaked to parent or sibling");
        Thread wrongClose=new Thread(()->denied(()->first.close()));
        wrongClose.start();wrongClose.join();
        if(engine.destroyed!=0)throw new AssertionError("wrong thread destroyed native MID");
        first.close();first.close();
        if(engine.destroyed!=1)throw new AssertionError("native instance destroyed twice");
        denied(()->first.material());
        denied(()->first.scalars.setMaterialScalar(GUID,"DecalCrack","Gradient",1));
        engine.failDestroy=true;
        denied(()->second.close());
        denied(()->second.material());
        denied(()->second.scalars.setMaterialScalar(GUID,"DecalCrack","Gradient",1));
        engine.failDestroy=false;second.close();second.close();
        if(engine.destroyed!=2)throw new AssertionError("failed cleanup could not retry exactly once");
        int before=engine.destroyed;
        denied(()->SolumFilamentVfxMaterialScalars.createOwned(engine,parent,"invalid",GUID,"DecalCrack","/Game/M.M",
            new SolumFilamentVfxMaterialScalars.Scalar[0],owner));
        if(engine.destroyed!=before+1)throw new AssertionError("rejected MID leaked native instance");
        System.out.println("CURRENT_MID_API_BOUNDARY_PASS_NOT_GPU");
    }
}
'''
        import hashlib
        uniform='ueScalar_'+hashlib.sha256(b'Gradient').hexdigest()[:16]
        harness=harness.replace('"UNIFORM"',json.dumps(uniform))
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_current_mid_') as tmp:
            root=Path(tmp);fixture=root/'CurrentMidTest.java';fixture.write_text(harness)
            package=root/'com/google/android/filament';package.mkdir(parents=True)
            (package/'Material.java').write_text('package com.google.android.filament; public class Material { public boolean badType; public static class Parameter { public enum Type { FLOAT, FLOAT2 } public final String name="'+uniform+'"; public final int count=1; public Type type; Parameter(Type t){type=t;} } public java.util.List<Parameter> getParameters(){return java.util.Collections.singletonList(new Parameter(badType?Parameter.Type.FLOAT2:Parameter.Type.FLOAT));} public boolean hasParameter(String name) {return name.startsWith("ueScalar_");} }')
            (package/'MaterialInstance.java').write_text('package com.google.android.filament; public class MaterialInstance { private static long next; private final long id=++next; public int writes; public float value; public boolean fail,released; public Object textureMarker; public final Material program=new Material(); public long getNativeObject(){return released?0:id;} public static MaterialInstance duplicate(MaterialInstance parent,String name){MaterialInstance copy=new MaterialInstance();copy.value=parent.value;copy.textureMarker=parent.textureMarker;copy.program.badType=parent.program.badType;return copy;} public Material getMaterial(){return program;} public void setParameter(String name,float value){if(fail)throw new IllegalStateException("native failure");this.value=value;writes++;} }')
            (package/'RenderableManager.java').write_text('package com.google.android.filament; public class RenderableManager {public int slot=7,lastWrite;public MaterialInstance current=new MaterialInstance();public int getInstance(int entity){return entity==7?slot:0;}public void setMaterialInstanceAt(int i,int s,MaterialInstance m){if(i!=slot)throw new AssertionError("stale slot");lastWrite=i;current=m;}public int getPrimitiveCount(int i){return i==slot&&i!=0?1:0;}public MaterialInstance getMaterialInstanceAt(int i,int primitive){if(i!=slot)throw new AssertionError("stale read");return current;}}')
            (package/'Engine.java').write_text('package com.google.android.filament; public class Engine {public final RenderableManager manager=new RenderableManager();public RenderableManager getRenderableManager(){return manager;}public int destroyed; public boolean failDestroy; public void destroyMaterialInstance(MaterialInstance instance){if(failDestroy)throw new IllegalStateException("destroy failed");destroyed++;} }')
            source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxMaterialScalars.java'
            self.assertTrue(source.exists(),'current-MID Filament receiver is missing')
            owners=[source,REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java',
                REPO/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java']
            compile=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),
                *(str(p) for p in owners),str(package/'Material.java'),
                str(package/'MaterialInstance.java'),str(package/'Engine.java'),str(package/'RenderableManager.java'),str(fixture)],capture_output=True,text=True,timeout=60)
            self.assertEqual(compile.returncode,0,compile.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'CurrentMidTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertNotIn('Exception in thread',run.stderr)
            self.assertIn('CURRENT_MID_API_BOUNDARY_PASS_NOT_GPU',run.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_owner_scalar_dispatch_uses_current_track_and_preserves_then_and_finished(self):
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
public class ScalarTimelineTest implements OwnerTimelineInstancePort {
    StringBuilder trace=new StringBuilder();
    public void writeFloat(String property,String pin,float value) {trace.append("property;");}
    public void writeDirection(String property,boolean reverse) {trace.append("direction;");}
    public void setMaterialScalar(String guid,String member,String name,float value) {
        if(!guid.equals("9FDAF6EB4B01B0E10BE53AAF8D048E5F")||!member.equals("DecalCrack")||!name.equals("Gradient"))
            throw new AssertionError("wrong current member/parameter");
        trace.append("MID:").append(value).append(";");
    }
    public void resume(String pin) {trace.append(pin).append(";");}
    void expect(String value) {
        if(!trace.toString().equals(value))throw new AssertionError(trace+" != "+value);
        trace.setLength(0);
    }
    public static void main(String[] args) {
        ScalarTimelineTest instance=new ScalarTimelineTest();
        OwnerTimelineScalarAction[] actions={new OwnerTimelineScalarAction(
            "9FDAF6EB4B01B0E10BE53AAF8D048E5F","DecalCrack","Gradient","track","source.then")};
        OwnerTimelineScalarDispatcher dispatcher=new OwnerTimelineScalarDispatcher(
            "source.update",new String[]{"track"},actions,instance);
        try {dispatcher.resume("source.update");throw new AssertionError("missing track became default zero");}
        catch(IllegalStateException expected) { }
        instance.expect("");
        actions[0]=null;
        SolumCurveAssetV1 curve=SolumCurveAssetV1.of("saved.curve",
            new SolumCurveAssetV1.Key(0,1,0,0,SolumCurveAssetV1.Interpolation.LINEAR),
            new SolumCurveAssetV1.Key(.8f,0,0,0,SolumCurveAssetV1.Interpolation.LINEAR));
        BoundOwnerTimeline bound=new BoundOwnerTimeline(.8f,false,"direction","source.update","source.finished",
            new OwnerTimelineTrack[]{new OwnerTimelineTrack("property","track",curve)},dispatcher);
        bound.control(OwnerTimelineControl.PLAY_FROM_START);
        instance.expect("property;direction;MID:1.0;source.then;");
        bound.step(.4f);instance.expect("property;direction;MID:0.5;source.then;");
        bound.step(1);instance.expect("property;direction;MID:0.0;source.then;source.finished;");
        // The original Update edge must NOT also be dispatched: that repeats the setter.
        bound.step(1);instance.expect("");
        System.out.println("OWNER_SCALAR_DISPATCH_PASS_NOT_FILAMENT_RECEIVER");
    }
}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_scalar_timeline_') as tmp:
            root=Path(tmp);fixture=root/'ScalarTimelineTest.java';fixture.write_text(harness)
            owners=[REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java',
                REPO/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java']
            compile=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),
                *(str(p) for p in owners),str(fixture)],capture_output=True,text=True,timeout=60)
            self.assertEqual(compile.returncode,0,compile.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'ScalarTimelineTest'],
                check=True,capture_output=True,text=True,timeout=30)
            self.assertIn('OWNER_SCALAR_DISPATCH_PASS',run.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_all_six_saved_owner_tracks_execute_through_canonical_bound_runtime(self):
        from ueassettool.binding_plan import plan_owner_timeline_bindings
        source=json.loads((DONORS/'translated/three_pack_source_behavior_requirements.json').read_bytes())
        packet=plan_owner_timeline_bindings(source['stage2_warrior_owner_semantic_program_v1'])
        # Independent source-key expectations at component time .25s, not normalized age.
        expected={'BP_BarBar_Skill_GroundCrack':.5,'BP_BarBar_Skill_SlashCrack':1/6,
            'BP_BarBar_Skill_SlashHeavyProj':.75,'BP_BarBar_Skill_SlashHeavyProjX3':.75,
            'BP_BarBar_Skill_Ultimate':.6875,'BP_Barbar_Skill_RockSmash':.75}
        harness=r'''
import java.nio.file.*;
import com.solum.engine.vfx.SolumVfxRuntime.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
public class SavedTimelinesTest implements OwnerTimelineInstancePort {
    String property,output,direction,update,finished,guid,member,parameter,continuation;
    int writes,updates,finishes,scalarWrites; float value;
    public void writeFloat(String p,String o,float v) {
        if(!p.equals(property)||!o.equals(output))throw new AssertionError("track receiver changed");
        writes++;value=v;
    }
    public void writeDirection(String p,boolean reverse) {
        if(!p.equals(direction)||reverse)throw new AssertionError("direction receiver changed");
    }
    public void setMaterialScalar(String g,String m,String p,float v) {
        if(!g.equals(guid)||!m.equals(member)||!p.equals(parameter)||v!=value)
            throw new AssertionError("wrong source material receiver/current value");
        scalarWrites++;
    }
    public void resume(String pin) {
        if(pin.equals(continuation)) {
            if(writes!=updates+1||scalarWrites!=writes)throw new AssertionError("continuation before current scalar write");
            updates++;
        }
        else if(pin.equals(finished))finishes++;
        else throw new AssertionError("callback receiver changed");
    }
    public static void main(String[] args) throws Exception {
        int count=0;
        for(String line:Files.readAllLines(Paths.get(args[0]))) {
            String[] v=line.split("\t");SavedTimelinesTest port=new SavedTimelinesTest();
            port.property=v[1];port.output=v[2];port.direction=v[3];port.update=v[4];port.finished=v[5];
            port.guid=v[11];port.member=v[12];port.parameter=v[13];port.continuation=v[15];
            SolumCurveAssetV1 curve=SolumCurveAssetV1.of("saved.track",
                new SolumCurveAssetV1.Key(Float.parseFloat(v[6]),Float.parseFloat(v[7]),0,0,SolumCurveAssetV1.Interpolation.LINEAR),
                new SolumCurveAssetV1.Key(Float.parseFloat(v[8]),Float.parseFloat(v[9]),0,0,SolumCurveAssetV1.Interpolation.LINEAR));
            OwnerTimelineScalarDispatcher dispatcher=new OwnerTimelineScalarDispatcher(port.update,
                new String[]{port.output},new OwnerTimelineScalarAction[]{new OwnerTimelineScalarAction(
                    port.guid,port.member,port.parameter,v[14],port.continuation)},port);
            BoundOwnerTimeline bound=new BoundOwnerTimeline(Float.parseFloat(v[0]),false,port.direction,
                port.update,port.finished,new OwnerTimelineTrack[]{new OwnerTimelineTrack(port.property,port.output,curve)},dispatcher);
            bound.step(.25f);if(port.writes!=0)throw new AssertionError("inactive timeline executed");
            bound.control(OwnerTimelineControl.PLAY_FROM_START);bound.step(.25f);
            if(Math.abs(port.value-Float.parseFloat(v[10]))>1e-6f)throw new AssertionError("source time/curve mismatch");
            if(port.finishes!=0)throw new AssertionError("premature finish");
            bound.step(2);if(port.finishes!=1||port.value!=0)throw new AssertionError("terminal callback/value lost");
            int before=port.writes;bound.step(1);if(port.writes!=before)throw new AssertionError("stopped owner executed");
            count++;
        }
        if(count!=6)throw new AssertionError("saved owner omitted");
        System.out.println("SAVED_6_TIMELINES_CANONICAL_RUNTIME_PASS_NOT_WORLD_RENDER");
    }
}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_saved_timelines_') as tmp:
            root=Path(tmp);fixture=root/'SavedTimelinesTest.java';fixture.write_text(harness)
            rows=[]
            for binding in packet['bindings']:
                self.assertEqual(len(binding['tracks']),1)
                track=binding['tracks'][0];self.assertEqual(len(track['keys']),2)
                self.assertEqual(len(binding['update_scalar_actions']),1)
                action=binding['update_scalar_actions'][0]
                rows.append('\t'.join(map(str,[binding['length'],track['property_name'],track['output'],
                    binding['direction_property'],binding['update_output'],binding['finished_output'],
                    track['keys'][0]['time'],track['keys'][0]['value'],track['keys'][1]['time'],
                    track['keys'][1]['value'],expected[binding['owner'].rsplit('/',1)[-1]],
                    action['member_guid'],action['member_name'],action['parameter'],
                    action['value_output'],action['continuation_output']])))
            inputs=root/'saved.tsv';inputs.write_text('\n'.join(rows))
            owners=[REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java',
                REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java',
                REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumNiagaraRandom.java',
                REPO/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java']
            compile=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),
                *(str(p) for p in owners),str(fixture)],capture_output=True,text=True,timeout=60)
            self.assertEqual(compile.returncode,0,compile.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'SavedTimelinesTest',str(inputs)],
                check=True,capture_output=True,text=True,timeout=30)
            self.assertIn('SAVED_6_TIMELINES_CANONICAL_RUNTIME_PASS',run.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_bound_owner_timeline_writes_saved_curve_before_original_callbacks(self):
        # A wrong curve clock or dispatch-before-write must fail this observable trace.
        harness=r'''
import com.solum.engine.vfx.SolumVfxRuntime.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
public class BoundTimelineTest implements OwnerTimelinePort {
    StringBuilder trace=new StringBuilder();
    public void writeFloat(String property,String output,float value) {
        trace.append(property).append(":").append(output).append(":").append(value).append(";");
    }
    public void writeDirection(String property,boolean reverse) {
        trace.append(property).append(":").append(reverse).append(";");
    }
    public void resume(String output) {trace.append(output).append(";");}
    void expect(String value) {
        if(!trace.toString().equals(value))throw new AssertionError(trace+" != "+value);
        trace.setLength(0);
    }
    public static void main(String[] args) {
        BoundTimelineTest port=new BoundTimelineTest();
        SolumCurveAssetV1 curve=SolumCurveAssetV1.of("source.curve",
            new SolumCurveAssetV1.Key(0,1,0,0,SolumCurveAssetV1.Interpolation.LINEAR),
            new SolumCurveAssetV1.Key(.8,0,0,0,SolumCurveAssetV1.Interpolation.LINEAR));
        OwnerTimelineTrack[] tracks={new OwnerTimelineTrack("saved.property","saved.output",curve)};
        BoundOwnerTimeline bound=new BoundOwnerTimeline(.8f,false,"direction","update","finished",tracks,port);
        tracks[0]=null; // imported definition must not retain mutable input arrays
        bound.control(OwnerTimelineControl.PLAY_FROM_START);
        port.expect("saved.property:saved.output:1.0;direction:false;update;");
        bound.step(.4f); port.expect("saved.property:saved.output:0.5;direction:false;update;");
        bound.step(.4f); // exactly length is NOT Finished
        // Float source time .8 is not double .8: endpoint must still be zero.
        port.expect("saved.property:saved.output:0.0;direction:false;update;");
        bound.step(.01f);port.expect("saved.property:saved.output:0.0;direction:false;update;finished;");
        bound.step(1);port.expect("");
        try {bound.step(Float.NaN);throw new AssertionError("NaN accepted");}
        catch(IllegalArgumentException expected) { }
        port.expect("");
        System.out.println("BOUND_OWNER_TIMELINE_PASS_NOT_RENDERED_OWNER");
    }
}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        with tempfile.TemporaryDirectory(prefix='solum_bound_timeline_') as tmp:
            root=Path(tmp);fixture=root/'BoundTimelineTest.java';fixture.write_text(harness)
            owners=[REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java',
                REPO/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java']
            result=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),
                *(str(p) for p in owners),str(fixture)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'BoundTimelineTest'],
                check=True,capture_output=True,text=True,timeout=30)
            self.assertIn('BOUND_OWNER_TIMELINE_PASS',run.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_source_owner_timeline_executes_terminal_and_control_callback_order(self):
        # Tests the canonical owner primitive, NOT a fabricated donor timeline.
        harness = r'''
import com.solum.engine.vfx.SolumVfxRuntime.OwnerTimelineState;
import com.solum.engine.vfx.SolumVfxRuntime.OwnerTimelineControl;
import com.solum.engine.vfx.SolumVfxRuntime.OwnerTimelineSink;
public class OwnerTimelineTest implements OwnerTimelineSink {
    StringBuilder trace=new StringBuilder();
    OwnerTimelineState state;
    public void writeTracks(float p,boolean reverse) {
        trace.append("T:").append(p).append(":").append(reverse).append(";");
    }
    public void update() { trace.append("U:").append(state.playing()).append(";"); }
    public void finished() { trace.append("F;"); }
    void expect(String text) {
        if (!trace.toString().equals(text)) throw new AssertionError(trace+" != "+text);
        trace.setLength(0);
    }
    public static void main(String[] args) {
        OwnerTimelineTest test=new OwnerTimelineTest();
        test.state=new OwnerTimelineState(1,.2f,1,false,true);
        test.state.step(.8f,test);
        test.expect("T:1.0:false;U:true;"); // equality is not Finished
        test.state.step(.01f,test);
        test.expect("T:1.0:false;U:false;F;"); // stop then Update then Finished
        test.state.step(.1f,test); test.expect(""); // no repeated terminal callbacks
        test.state.control(OwnerTimelineControl.REVERSE_FROM_END,test);
        test.expect("T:1.0:false;U:false;"); // reposition BEFORE changing direction/play
        test.state.step(1,test); test.expect("T:0.0:true;U:true;");
        test.state.step(.01f,test); test.expect("T:0.0:true;U:false;F;");
        test.state.control(OwnerTimelineControl.PLAY_FROM_START,test);
        test.expect("T:0.0:true;U:false;"); // old reverse flag during track write
        test.state.step(.25f,test); test.expect("T:0.25:false;U:true;");
        test.state.control(OwnerTimelineControl.STOP,test); test.expect("");
        test.state.control(OwnerTimelineControl.PLAY,test); test.expect("");
        if(test.state.position()!=.25f) throw new AssertionError("Play incorrectly resets position");
        float before=test.state.position();
        try { test.state.step(Float.NaN,test); throw new AssertionError("NaN accepted"); }
        catch(IllegalArgumentException expected) { }
        if(test.state.position()!=before) throw new AssertionError("invalid tick mutated state");
        test.expect("");
        System.out.println("OWNER_TIMELINE_PRIMITIVE_PASS_NOT_FULL_OWNER_EXECUTION");
    }
}
'''
        classes=REPO/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
        self.assertTrue(classes.is_dir(),'current runtime class dependencies missing')
        with tempfile.TemporaryDirectory(prefix='solum_owner_timeline_') as tmp:
            root=Path(tmp); fixture=root/'OwnerTimelineTest.java'; fixture.write_text(harness)
            source=REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'
            compiled=subprocess.run(['javac',str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java'),'-cp',str(classes),'-d',str(root),str(source),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/vfx/SolumNiagaraRandom.java'),
                str(REPO/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java'),str(fixture)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            run=subprocess.run(['java','-cp',str(root)+':'+str(classes),'OwnerTimelineTest'],
                check=True,capture_output=True,text=True)
            self.assertIn('OWNER_TIMELINE_PRIMITIVE_PASS',run.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_source_rate_step_carries_remainder_and_birth_interpolation_without_allocations(self):
        harness = r'''
import com.solum.engine.vfx.SolumVfxParticleClock;
public class SpawnRateTest {
    static void near(float actual, float expected) {
        if (Math.abs(actual-expected)>0.000002f) throw new AssertionError(actual+" != "+expected);
    }
    public static void main(String[] args) {
        float[] out = new float[3];
        int count = SolumVfxParticleClock.spawnRateStep(2,1,1,.25f,0,0,false,1,0,out);
        if (count != 0) throw new AssertionError("premature spawn");
        near(out[0],.5f); near(out[1],.5f); near(out[2],.5f);
        // Changed rate uses prior fractional state, NOT elapsedTime * currentRate.
        count = SolumVfxParticleClock.spawnRateStep(6,1,1,.25f,out[0],.25f,false,1,0,out);
        if (count != 2) throw new AssertionError("rate change lost remainder");
        near(out[0],0); near(out[1],1f/6f); near(out[2],1f/12f);
        // Preserve the actual saved curve's float, not a rounded artist value.
        count = SolumVfxParticleClock.spawnRateStep(19.999996185302734f,1,1,.1f,0,0,false,1,0,out);
        if (count != 1) throw new AssertionError("saved curve rounded to twenty / ceil used");
        near(out[0],.99999964f);
        count = SolumVfxParticleClock.spawnRateStep(10,1,1,.25f,0,0,true,.1f,.9f,out);
        if (count != 0) throw new AssertionError("probability reject lost");
        near(out[0],.5f);
        count = SolumVfxParticleClock.spawnRateStep(10,1,1,.25f,out[0],.25f,true,1,1,out);
        if (count != 3) throw new AssertionError("rejected births incorrectly restored remainder");
        near(out[0],0); near(out[2],.05f);
        count = SolumVfxParticleClock.spawnRateStep(10,1,1,.25f,.3f,-.1f,false,1,0,out);
        if (count != 0) throw new AssertionError("delay spawned particles");
        near(out[0],.3f); near(out[2],.07f);
        // UNKNOWN/zero reciprocal domain must not publish a fabricated schedule.
        out[0]=42;
        try { SolumVfxParticleClock.spawnRateStep(0,1,1,.25f,0,0,false,1,0,out);
            throw new AssertionError("uncertified reciprocal domain accepted");
        } catch (IllegalArgumentException expected) { near(out[0],42); }
        try { SolumVfxParticleClock.spawnRateStep(1,1,1,Float.NaN,0,0,false,1,0,out);
            throw new AssertionError("unknown clock accepted");
        } catch (IllegalArgumentException expected) { near(out[0],42); }
        System.out.println("SPAWN_RATE_STEP_PASS");
    }
}
'''
        with tempfile.TemporaryDirectory(prefix="solum_spawn_rate_") as directory:
            root = Path(directory)
            fixture = root / "SpawnRateTest.java"
            fixture.write_text(harness)
            source = REPO / "apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxParticleClock.java"
            compiled = subprocess.run(["javac", "-d", str(root), str(source), str(fixture)],
                                      capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            run = subprocess.run(["java", "-cp", str(root), "SpawnRateTest"],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), "SPAWN_RATE_STEP_PASS")


class ImportedParticleRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = DONORS / "ue50_builtin_selected/Modules/Update/Lifetime/ParticleState.uasset"
        saturate = DONORS / "ue50_builtin_selected/Functions/Math/SaturateFloat.uasset"
        if not path.is_file() or not saturate.is_file():
            raise unittest.SkipTest("exact official source packages unavailable")
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        cls.graphs = {version: compile_module_source(path, IDENTITY, version, sha)
                      for version in VERSIONS}
        child = compile_module_source(saturate,
            "/Niagara/Functions/Math/SaturateFloat.SaturateFloat", None,
            hashlib.sha256(saturate.read_bytes()).hexdigest())
        cls.functions = {child["source_identity"]: {"graph": child,
            "switches": resolve_compiler_static_switches(child,
                "ENiagaraScriptUsage::ParticleUpdateScript", "ENiagaraSimTarget::CPUSim")}}

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK unavailable")
    def test_exact_graph_matches_canonical_java_clock_across_policy_versions(self):
        cases, expected = [], []
        # Include threshold neighbourhoods, zero denominator, looping, inactive states,
        # and dead-particle latching. Avoid half-ULP threshold ambiguities: host graph
        # arithmetic is double precision, whereas the real Java/UE clock is float.
        samples = ((0.,0.,1.), (.5,.016,1.), (.99989,0.,1.), (.99991,0.,1.),
                   (1.1,.2,1.), (2.2,.05,1.), (.25,.1,.1), (0.,0.,0.))
        for version, kill, loop, die, inactive, previous_alive, engine_delta, sample in itertools.product(
                VERSIONS, (False,True), (False,True), (False,True),
                (False,True), (False,True), (0.016,0.5), samples):
            age, delta, lifetime = sample
            flags = int(kill) | int(loop)<<1 | int(die)<<2 | int(version == VERSIONS[1])<<3
            state = {"Particles.Age": age, "Module.DeltaTime": delta,
                "Module.Lifetime": lifetime, "DataInstance.Alive": previous_alive,
                "Module.Loop Particles Lifetime": loop,
                "Module.Let Infinitely Lived Particles Die When Emitter Deactivates": die,
                "Emitter.ExecutionState": "Inactive" if inactive else "Active",
                "System.ExecutionState": "Active", "Engine.DeltaTime": engine_delta}
            result = evaluate_graph(self.graphs[version], state,
                {"Kill Particles When Lifetime Has Elapsed": kill},
                function_graphs=self.functions)
            expected.append(result)
            cases.append(",".join(map(str, (age,delta,lifetime,flags,inactive,previous_alive,engine_delta))))
        with tempfile.TemporaryDirectory(prefix="solum_particle_clock_") as directory:
            root = Path(directory)
            (root / "ParticleClockTest.java").write_text(HARNESS)
            (root / "cases.csv").write_text("\n".join(cases))
            owner = REPO / "apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxParticleClock.java"
            subprocess.run(["javac", "-d", str(root), str(owner),
                            str(root / "ParticleClockTest.java")], check=True, capture_output=True)
            run = subprocess.run(["java", "-cp", str(root), "ParticleClockTest",
                str(root / "cases.csv")], check=True, text=True, capture_output=True)
        lines = run.stdout.splitlines()
        self.assertEqual(len(lines), len(expected))
        for index, (line, result) in enumerate(zip(lines, expected)):
            age, normalized, alive = line.split(",")
            with self.subTest(index=index, input=cases[index]):
                self.assertAlmostEqual(float(age), result["Particles.Age"], delta=2e-6)
                self.assertAlmostEqual(float(normalized), result["Particles.NormalizedAge"],
                                       delta=2e-5)
                self.assertEqual(alive == "true", result["DataInstance.Alive"])

    def test_source_context_auto_cache_and_cross_pack_default_policies(self):
        files = (DONORS / "translated/portal/NS_ArchGate.niagara.summary.json",
                 DONORS / "translated/heal/Vfx_HpUp.niagara.summary.json")
        if not all(path.is_file() for path in files):
            self.skipTest("saved two-pack source fixtures unavailable")
        source = DONORS / "ue50_builtin_selected/Modules/Update/Lifetime/ParticleState.uasset"
        observed = set()
        with tempfile.TemporaryDirectory(prefix="solum_policy_graphs_") as directory:
            for path in files:
                motion = plan_motion(json.loads(path.read_text()))
                calls = [call for stage in motion["stages"]
                         for call in stage.get("function_calls", [])
                         if call.get("function_script") == IDENTITY]
                versions = sorted({call["selected_script_version"] for call in calls})
                inventory = {"schema": "solum.niagara-module-sources/v1", "functions": [{
                    "identity": IDENTITY, "selected_script_version": version,
                    "source_path": str(source), "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                    "call_count": 1, "state": "PRESENT_HASHED_GRAPH_UNVERIFIED"} for version in versions]}
                first = attach_source_policy_graphs(motion, inventory, directory, "test-fingerprint")
                second = attach_source_policy_graphs(motion, inventory, directory, "test-fingerprint")
                self.assertEqual(first["blocked_count"], 0)
                self.assertEqual(second["new_compile_attempts"], 0)
                for stage in motion["stages"]:
                    if not any(c.get("function_script") == IDENTITY
                               for c in stage.get("function_calls", [])):
                        continue
                    policy = _particle_state_contract(stage, motion["source_module_graphs"])
                    policy_stage = stage
                    self.assertEqual(policy["execution_status"], "SOURCE_DERIVED_CLOCK_SUBSET")
                    self.assertEqual(policy["selected_script_version"],
                                     VERSIONS[0] if "heal/" in str(path) else VERSIONS[1])
                    observed.add(policy["kill_when_lifetime_elapsed"])
            self.assertEqual(observed, {False, True})
            # Caller policy cannot be certified using another source package.
            for graph in motion["source_module_graphs"].values():
                graph["source_sha256"] = "wrong"
            with self.assertRaisesRegex(ValueError, "SOURCE_VERSION_UNVERIFIED"):
                _particle_state_contract(policy_stage, motion["source_module_graphs"])


if __name__ == "__main__":
    unittest.main()
