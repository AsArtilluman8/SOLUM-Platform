import base64
import copy
import importlib.util
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys
import subprocess
import tempfile
import unittest

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import pack_ue_recorded_source as pack


class RecordedPackTests(unittest.TestCase):
    def test_recorded_recipe_needs_no_fake_particle_program_and_live_source_stays_guarded(self):
        repo=Path(__file__).resolve().parents[3]
        code='''package com.solum.engine.vfx;
public class RecordedRecipeCheck{public static void main(String[]args){
SolumVfxRecipe base=SolumVfxRecipe.heroProjectile();SolumVfxSystem.Layer seed=null;
for(SolumVfxSystem.Layer l:base.system.layers)if(l.renderer==SolumVfxSystem.RendererType.SPRITE){seed=l;break;}
String asset="/Game/Fixture.Fixture";
SolumVfxSystem.Layer layer=new SolumVfxSystem.Layer("_Game_Fixture.Fixture.recorded_fixture",1,true,SolumVfxSystem.Space.WORLD,
SolumVfxSystem.SpawnShape.POINT,SolumVfxSystem.RendererType.SPRITE,SolumVfxSystem.SurfaceFilter.ANY,2,
SolumVfxParameterSource.constant(1),SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(1),
seed.material,new SolumVfxSystem.Module[0],new SolumVfxSystem.EventBinding[0],seed.meshResourceId,seed.maskResourceId);
SolumVfxSystem system=new SolumVfxSystem("_Game_Fixture.Fixture",1,new SolumVfxSystem.Layer[]{layer},base.system.capabilityId,base.system.eventChannelId);
String sha="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
SolumVfxRecipe live=SolumVfxRecipe.fromSourceSystem(asset,sha,"5.1.1-23901901 ++UE5+Release-5.1",1,system);
SolumVfxRecipeCompiler compiler=new SolumVfxRecipeCompiler();
if(compiler.compile(live).accepted())throw new AssertionError("live source lost Initialize gate");
SolumVfxRecipe recorded=SolumVfxRecipe.fromRecordedSourceSystem(asset,sha,"5.1.1-23901901 ++UE5+Release-5.1",1,system,sha);
SolumVfxRecipeCompiler.Result result=compiler.compile(recorded);
if(!result.accepted())throw new AssertionError(result.reason);
if(recorded.system.layers[0].birthProgram!=null)throw new AssertionError("invented particle body");
SolumVfxSystem.Layer instanceLayer=new SolumVfxSystem.Layer("component_0000._Game_Fixture.Fixture.recorded_fixture",1,true,SolumVfxSystem.Space.WORLD,
SolumVfxSystem.SpawnShape.POINT,SolumVfxSystem.RendererType.SPRITE,SolumVfxSystem.SurfaceFilter.ANY,2,
SolumVfxParameterSource.constant(1),SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(1),
seed.material,new SolumVfxSystem.Module[0],new SolumVfxSystem.EventBinding[0],seed.meshResourceId,seed.maskResourceId);
SolumVfxSystem instanceSystem=new SolumVfxSystem("_Game_Fixture.Fixture",1,new SolumVfxSystem.Layer[]{instanceLayer},base.system.capabilityId,base.system.eventChannelId);
SolumVfxRecipe scoped=SolumVfxRecipe.fromRecordedSourceSystem(asset,sha,"5.1.1-23901901 ++UE5+Release-5.1",1,instanceSystem,sha,"component_0000");
if(!compiler.compile(scoped).accepted())throw new AssertionError("recorded instance scope rejected");
try{SolumVfxRecipe.fromRecordedSourceSystem(asset,sha,"5.1.1-23901901 ++UE5+Release-5.1",1,instanceSystem,sha,"component_0001");throw new AssertionError("wrong instance accepted");}
catch(IllegalArgumentException expected){}
try{SolumVfxRecipe.fromSourceSystem(asset,sha,"5.1.1-23901901 ++UE5+Release-5.1",1,instanceSystem);throw new AssertionError("live namespace guard relaxed");}
catch(IllegalArgumentException expected){}
System.out.println("RECORDED_RECIPE_DISTINCT_FROM_LIVE_SOURCE_PASS");}}
'''
        with tempfile.TemporaryDirectory(prefix='solum-recorded-recipe-') as d:
            root=Path(d);source=root/'RecordedRecipeCheck.java';source.write_text(code)
            classes=repo/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
            result=subprocess.run(['javac','-J-Xmx256m','-cp',str(classes),'-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-Xprefer:source','-d',str(root),str(source)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(root)+':'+str(classes),'com.solum.engine.vfx.RecordedRecipeCheck'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
    def test_namespace_join_requires_handle_and_unique_name_not_suffix_guess(self):
        metadata=dict(emitters=[dict(emitter_handle='AB-CD',emitter_name='display',cache_emitter_name='unique')])
        namespace=dict(plan=dict(emitters={'source.actual_42':dict(handle_id='abcd',unique_emitter_name='unique')}))
        self.assertEqual(pack.source_bindings(metadata,namespace),{'unique':'source.actual_42.EmitterUpdateScript'})
        namespace['plan']['emitters']['source.actual_42']['unique_emitter_name']='other'
        with self.assertRaisesRegex(ValueError,'NAMESPACE_MISMATCH'):pack.source_bindings(metadata,namespace)
    def fixture(self):
        attr=dict(name='Position',float_components=3,half_components=0,int_components=0,
            float32_le_aos_base64=base64.b64encode(struct.pack('<6f',1,2,3,4,5,6)).decode(),
            float16_le_aos_base64='',int32_le_aos_base64='')
        return dict(step=0,world_time=.1,cache_frame_accepted=True,attribute_layout='PARTICLE_AOS_V2',
            emitters=[dict(emitter_index=0,emitter_name='emitter',instances=2,attributes=[attr])])
    def test_current_values_and_missing_fields_not_defaulted(self):
        data,receipt=pack.pack_frames([self.fixture()],dict(system='source',emitters=[dict(emitter_name='emitter')]),
            {'Particles.Position':(3,'FLOAT')})
        self.assertTrue(data.startswith(b'SVRP0001'))
        self.assertIn(struct.pack('<3f',1,2,3)+bytes(4)+struct.pack('<3f',4,5,6)+bytes(4),data)
        self.assertEqual(receipt['tracks'],{'emitter':1})
        self.assertEqual(len(receipt['canonical_frame_sha256']),64)
        self.assertEqual(receipt['renderer_binding_parity'],'NOT_TESTED')
    def test_full_ribbon_identity_preserves_both_signed_int_lanes(self):
        frame=self.fixture()
        ids=(16777217,42,-1,7)
        frame['emitters'][0]['attributes']=[dict(name='RibbonID',float_components=0,
            half_components=0,int_components=2,float32_le_aos_base64='',float16_le_aos_base64='',
            int32_le_aos_base64=base64.b64encode(struct.pack('<4i',*ids)).decode())]
        data,receipt=pack.pack_frames([frame],dict(system='source',emitters=[dict(emitter_name='emitter')]),
            {'Particles.RibbonID':(2,'INT')})
        self.assertIn(struct.pack('<2i',*ids[:2])+bytes(8)+struct.pack('<2i',*ids[2:])+bytes(8),data)
        self.assertEqual(receipt['unmapped_attributes'],{'emitter':[]})
    def test_light_enabled_preserves_source_bool_mask_not_float(self):
        frame=self.fixture()
        frame['emitters'][0]['attributes']=[dict(name='LightEnabled',float_components=0,
            half_components=0,int_components=1,float32_le_aos_base64='',float16_le_aos_base64='',
            int32_le_aos_base64=base64.b64encode(struct.pack('<2i',-1,0)).decode())]
        data,_=pack.pack_frames([frame],dict(system='source',emitters=[dict(emitter_name='emitter')]),
            {'Particles.LightEnabled':(1,'BOOL')})
        self.assertIn(struct.pack('<i',-1)+bytes(12)+struct.pack('<i',0)+bytes(12),data)
    def test_missing_emitter_and_bad_layout_rejected(self):
        frame=self.fixture();frame['emitters']=[]
        with self.assertRaisesRegex(ValueError,'EMITTER_FRAME_UNAVAILABLE'):
            pack.pack_frames([frame],dict(system='source',emitters=[dict(emitter_name='emitter')]),{})
    def test_standalone_complete_tail_and_fname_alias_preserve_source_state(self):
        frame=self.fixture();frame['emitters'][0]['emitter_name']='Clouds'
        tail=dict(step=1,world_time=.2,cache_frame_accepted=False,component_active=False,
            component_complete=True,emitters=[])
        data,receipt=pack.pack_frames([frame,tail],dict(system='source',emitters=[dict(emitter_name='CLouds')]),
            {'Particles.Position':(3,'FLOAT')})
        self.assertEqual(receipt['tracks'],{'CLouds':2})
        self.assertEqual(receipt['observed_emitter_aliases'],{'Clouds':'CLouds'})
        self.assertEqual(frame['emitters'][0]['emitter_name'],'Clouds')
        self.assertIn(struct.pack('>dqIII',.2,1,0,0,0),data)
        with self.assertRaisesRegex(ValueError,'FNAME_AMBIGUOUS'):
            pack.pack_frames([frame],dict(system='source',emitters=[dict(emitter_name='Clouds'),dict(emitter_name='CLouds')]),{})
        frame=self.fixture();frame['attribute_layout']='UNKNOWN'
        with self.assertRaisesRegex(ValueError,'LAYOUT_UNAVAILABLE'):
            pack.pack_frames([frame],dict(system='source',emitters=[dict(emitter_name='emitter')]),{})
    def test_half_and_legacy_soa_are_decoded_explicitly(self):
        frame=self.fixture();frame['attribute_layout']='UE51_COMPONENT_SOA_V1'
        attr=frame['emitters'][0]['attributes'][0]
        attr.update(float_components=0,half_components=3,float32_le_aos_base64='',
            float16_le_aos_base64=base64.b64encode(struct.pack('<6e',1,4,2,5,3,6)).decode())
        data,_=pack.pack_frames([frame],dict(system='source',emitters=[dict(emitter_name='emitter')]),
            {'Particles.Position':(3,'FLOAT')})
        self.assertIn(struct.pack('<3f',1,2,3)+bytes(4)+struct.pack('<3f',4,5,6)+bytes(4),data)
    def test_time_regression_and_integer_kind_rejected(self):
        frame=self.fixture()
        with self.assertRaisesRegex(ValueError,'TIME_NOT_MONOTONIC'):
            pack.pack_frames([frame,copy.deepcopy(frame)],dict(system='source',emitters=[dict(emitter_name='emitter')]),
                {'Particles.Position':(3,'FLOAT')})
        with self.assertRaisesRegex(ValueError,'FIELD_TYPE_MISMATCH'):
            pack.pack_frames([frame],dict(system='source',emitters=[dict(emitter_name='emitter')]),
                {'Particles.Position':(3,'INT')})

    def test_owner_clock_keeps_complete_gaps_without_stale_particles(self):
        live=self.fixture();live['step']=1;live['world_time']=.2
        empty=dict(step=0,world_time=.1,cache_frame_accepted=False,component_active=False,
                   component_complete=True,emitters=[])
        tail=copy.deepcopy(empty);tail.update(step=2,world_time=.3)
        data,receipt=pack.pack_frames([empty,live,tail],dict(system='source',emitters=[dict(emitter_name='emitter')]),
            {'Particles.Position':(3,'FLOAT')},preserve_owner_clock=True)
        self.assertEqual(receipt['tracks'],{'emitter':3})
        self.assertEqual(receipt['frame_dispositions'],dict(captured=1,complete_empty=2,same_source_tick=0))
        self.assertIn(struct.pack('>dqIII',.3,2,0,0,0),data)

    def test_owner_hold_requires_exact_source_tick_and_death_clears_it(self):
        live=self.fixture();live['source_tick_count']=9
        held=dict(step=1,world_time=.2,cache_frame_accepted=False,component_exists=True,
                  component_complete=False,same_source_tick_as_last_capture=True,source_tick_count=9,emitters=[])
        meta=dict(system='source',emitters=[dict(emitter_name='emitter')]);schema={'Particles.Position':(3,'FLOAT')}
        _,receipt=pack.pack_frames([live,held],meta,schema,preserve_owner_clock=True)
        self.assertEqual(receipt['frame_dispositions']['same_source_tick'],1)
        held['source_tick_count']=10
        with self.assertRaisesRegex(ValueError,'NO_SOURCE_PROOF'):pack.pack_frames([live,held],meta,schema,preserve_owner_clock=True)
        held.update(component_complete=True,component_active=False,source_tick_count=9)
        _,receipt=pack.pack_frames([live,held],meta,schema,preserve_owner_clock=True)
        self.assertEqual(receipt['frame_dispositions']['same_source_tick'],0)
        self.assertEqual(receipt['frame_dispositions']['complete_empty'],1)

    def test_owner_unknown_rejection_gap_and_duplicate_are_fail_closed(self):
        live=self.fixture(); meta=dict(system='source',emitters=[dict(emitter_name='emitter')])
        schema={'Particles.Position':(3,'FLOAT')}
        bad=dict(step=1,world_time=.2,cache_frame_accepted=False,component_complete=False,emitters=[])
        with self.assertRaisesRegex(ValueError,'NO_SOURCE_PROOF'):pack.pack_frames([live,bad],meta,schema,preserve_owner_clock=True)
        bad.update(step=2,component_complete=True,component_active=False)
        with self.assertRaisesRegex(ValueError,'STEP_GAP'):pack.pack_frames([live,bad],meta,schema,preserve_owner_clock=True)
        live['emitters'].append(copy.deepcopy(live['emitters'][0]))
        with self.assertRaisesRegex(ValueError,'DUPLICATE_EMITTER'):pack.pack_frames([live],meta,schema,preserve_owner_clock=True)

    def test_ue_disabled_default_layout_not_misidentified_as_particle_layer(self):
        frame=self.fixture();frame['emitters'].append(dict(emitter_index=1,emitter_name='None',instances=0,attributes=[]))
        meta=dict(system='source',emitters=[dict(emitter_name='emitter')]);schema={'Particles.Position':(3,'FLOAT')}
        _,receipt=pack.pack_frames([frame],meta,schema,preserve_owner_clock=True)
        self.assertEqual(receipt['empty_disabled_cache_slot_samples'],1)
        frame['emitters'][-1]['instances']=1
        with self.assertRaisesRegex(ValueError,'EMITTER_FRAME_UNAVAILABLE'):pack.pack_frames([frame],meta,schema,preserve_owner_clock=True)

    def test_owner_packet_contains_exact_pose_and_actual_renderer_outer_bindings(self):
        live=self.fixture();live.update(instance_id='component_0000',component_exists=True,component_active=True,
            component_complete=False,component_pose=dict(translation_cm=[100.,200.,300.],scale=[2.,3.,4.],
            quaternion_xyzw=[0.,0.,0.,1.]))
        empty=dict(live);empty.update(step=1,world_time=.2,component_active=False,component_complete=True,
                                     cache_frame_accepted=False,emitters=[])
        rows=[live,empty];raw=(''.join(json.dumps(f,separators=(',',':'))+'\n' for f in rows)).encode()
        compressed=gzip.compress(raw);identity='component_0000'
        emitter=dict(emitter_name='emitter',local_space=True,emitter_handle='a'*32,
            renderers=[dict(owner='/Game/Fixture.Fixture:emitter_actual.NiagaraMeshRendererProperties_0')])
        meta=dict(owner_gate=dict(status='PASS_OWNER_RECORDING_NOT_VISUAL_PARITY'),actor_class='source',shared_steps=2,
            component_tracks=[dict(instance_id=identity,system='/Game/Fixture.Fixture',path='component.path',name='fixture',emitters=[emitter])],
            trace_audit={identity:dict(bytes=len(compressed),steps=2,first_step=0,
                canonical_state_sha256=hashlib.sha256(raw).hexdigest())})
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);trace=root/'components'/identity/'frames.jsonl.gz';trace.parent.mkdir(parents=True);trace.write_bytes(compressed)
            capture=root/'capture.json';capture.write_text(json.dumps(meta));out=root/'output'
            manifest=pack.pack_owner(capture,{'Particles.Position':(3,'FLOAT')},out)
            data=(out/(identity+'.svrp')).read_bytes();self.assertEqual(data[:8],b'SVRP0002')
            self.assertTrue(data.endswith(struct.pack('>10d',100,200,300,2,3,4,0,0,0,1)))
            receipt=json.loads((out/(identity+'.svrp.json')).read_text())
            self.assertEqual(receipt['cache_to_source']['emitter'],'/Game/Fixture.Fixture.emitter_actual.EmitterUpdateScript')
            self.assertFalse(receipt['source_binding_origins']['emitter']['live_script_execution_certified'])
            self.assertEqual(manifest['shared_steps'],2)

    def test_canonical_source_pose_and_world_velocity_facing_not_legacy_scale_change(self):
        repo=Path(__file__).resolve().parents[3]
        code='''package com.solum.engine.vfx;
public class RecordedPoseFacingCheck{
static void near(float a,float b){if(Math.abs(a-b)>0.0001f)throw new AssertionError(a+" != "+b);}
static float[] identity(){return new float[]{1,0,0,0,1,0,0,0,1};}
public static void main(String[]args){
double q=Math.sqrt(.5);float[] v=new float[3];
SolumVfxSpacePose pose=SolumVfxSpacePose.fromUeTrs("source",0,100,200,300,2,3,4,0,0,q,q);
near(pose.positionX,2);near(pose.positionY,3);near(pose.positionZ,-1);
pose.transformSourceVector(2,3,-1,v);near(v[0],2);near(v[1],12);near(v[2],6);
pose.transformVector(2,3,-1,v);near(v[0],1);near(v[1],3);near(v[2],2);
try{SolumVfxSpacePose.fromUeTrs("bad",0,0,0,0,1,1,1,0,0,0,2);throw new AssertionError("bad quat");}
catch(IllegalArgumentException expected){}
try{SolumVfxSpacePose.fromUeTrs("bad",0,0,0,0,-1,1,1,0,0,0,1);throw new AssertionError("reflection");}
catch(IllegalArgumentException expected){}
float[] r=identity();SolumVfxMeshFacing.velocityWorld(r,0,0,-1);
for(int i=0;i<9;i++)near(r[i],identity()[i]);
r=identity();SolumVfxMeshFacing.velocityWorld(r,0,1,0);
float[] up={1,0,0,0,0,1,0,-1,0};for(int i=0;i<9;i++)near(r[i],up[i]);
r=identity();SolumVfxMeshFacing.velocityWorld(r,0,0,0);
for(int i=0;i<9;i++)near(r[i],up[i]);
// UE owner rotates90deg aboutY, with nonuniformscale. Local velocityY
// remainslocal; inverse-rotatedworldZ is -localX. Expectedfacing columns
// map from UE(Y=-Z,Z=-X,-X=-Y), not an invented world-velocity rotation.
SolumVfxSpacePose localPose=SolumVfxSpacePose.fromUeTrs("local",0,0,0,0,2,3,4,0,q,0,q);
r=identity();SolumVfxMeshFacing.velocity(r,1,0,0,localPose,true);
float[] localExpected={0,-1,0,0,0,1,-1,0,0};
for(int i=0;i<9;i++)near(r[i],localExpected[i]);
SolumVfxSpacePose unitPose=SolumVfxSpacePose.fromUeTrs("unit",0,0,0,0,1,1,1,0,q,0,q);
r=identity();SolumVfxMeshFacing.velocity(r,1,0,0,unitPose,true);
for(int i=0;i<9;i++)near(r[i],localExpected[i]);
try{SolumVfxMeshFacing.velocity(r,1,0,0,null,true);throw new AssertionError("missing pose");}
catch(IllegalStateException expected){}
try{SolumVfxMeshFacing.velocityWorld(r,Float.NaN,0,0);throw new AssertionError("NaN");}
catch(IllegalArgumentException expected){}
System.out.println("SOURCE_TRS_AND_WORLD_VELOCITY_LITERAL_CONTRACT_PASS;MALI_NOT_TESTED");}}
'''
        with tempfile.TemporaryDirectory(prefix='solum-recorded-pose-') as d:
            root=Path(d);source=root/'RecordedPoseFacingCheck.java';source.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx128m','-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            checked=subprocess.run(['java','-cp',str(root),'com.solum.engine.vfx.RecordedPoseFacingCheck'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(checked.returncode,0,checked.stderr)


if __name__=='__main__': unittest.main()
