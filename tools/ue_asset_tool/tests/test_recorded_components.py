"""Source-component transport contracts, not a visual-parity certificate."""
import copy
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'tools/device_reality_lab'))
spec=importlib.util.spec_from_file_location('recorded_components',ROOT/'tools/device_reality_lab/stage_recorded_vfx_components.py')
components=importlib.util.module_from_spec(spec);spec.loader.exec_module(components)


def reflected(values):
    return dict(properties=[dict(name=k,value_ue_text=v,array_index=0) for k,v in values.items()])


class RecordedComponentTests(unittest.TestCase):
    def test_scalar_zero_default_and_explicit_values(self):
        self.assertEqual(components.scalar_overrides('((ParameterInfo=(Name="Gradient")))'),{'Gradient':0})
        self.assertEqual(components.scalar_overrides('((ParameterInfo=(Name="Gradient"),ParameterValue=0.604167))'),{'Gradient':.604167})
        self.assertEqual(components.scalar_overrides(''),{})
        with self.assertRaisesRegex(ValueError,'DUPLICATE'):
            components.scalar_overrides('((ParameterInfo=(Name="A")),(ParameterInfo=(Name="A")))')
        with self.assertRaisesRegex(ValueError,'UNSUPPORTED'):
            components.scalar_overrides('((UnknownThing=3))')

    def test_game_fade_source_boundaries(self):
        p=dict(FadeDuration='1',FadeStartDelay='2.5',FadeInDuration='.01',FadeInStartDelay='.2')
        for time,value in [(0,1),(.1,0),(.2,0),(.205,.5),(.21,1),(2.5,1),(3,.5),(3.5,0),(4,0)]:
            self.assertAlmostEqual(components.game_lifetime_opacity(time,0,p),value)
        # Defaults are the exact proxy defaults; don't silently force no-fade=1.
        p.update(FadeDuration='0',FadeInDuration='0')
        self.assertEqual(components.game_lifetime_opacity(.5,0,p),.5)

    def fixture(self):
        pose=dict(translation_cm=[0,0,0],scale=[1,1,1],quaternion_xyzw=[0,0,0,1])
        material='/Game/Test/MI.MI';package='/Game/Test/BP';sha='1'*64
        component=dict(name='a',class_='/Script/Engine.DecalComponent',world_pose=pose,
            decal_material=material,visible=True,registered=True,active=False,
            decal_state=reflected(dict(FadeScreenSize='.01',FadeDuration='1',FadeStartDelay='2.5',FadeInDuration='.01',FadeInStartDelay='.2')),
            dynamic_material_state=reflected(dict(Parent="/Script/Engine.MaterialInstanceConstant'"+material+"'",
                ScalarParameterValues='((ParameterInfo=(Name="Gradient"),ParameterValue=.6))',VectorParameterValues='',TextureParameterValues='')))
        component['class']=component.pop('class_')
        selected=dict(member_name='a',member_guid='1'*32,native_class=component['class'],
                      decal_volume=dict(source_revision=components.REVISION,status='VERIFIED_SOURCE_VOLUME_ONLY'))
        plan=dict(source=dict(package=package,sha256=sha),components=[selected])
        capture=dict(engine_version='5.1.1-23901901+++UE5+Release-5.1',scenario=dict(source=plan['source']),
            owner_gate=dict(status='PASS_OWNER_RECORDING_NOT_VISUAL_PARITY'),actor_class=package+'.BP_C',
            source_components_before_beginplay=[component],shared_steps=2)
        frames=[dict(step=0,world_time=.3,source_actor_exists=True,actors=[dict(class_=capture['actor_class'],pose=pose,components=[component])]),
                dict(step=1,world_time=.4,source_actor_exists=False,actors=[])]
        frames[0]['actors'][0]['class']=frames[0]['actors'][0].pop('class_')
        bindings=[dict(owner=package,material=material,runtime_scalar_parameters=[dict(name='Gradient',default=0,uniform='u')])]
        return capture,plan,frames,bindings

    def test_visible_inactive_decal_and_absent_owner(self):
        rows=components.project_components(*self.fixture())
        self.assertTrue(rows[0]['states'][0]['visible'])
        self.assertEqual(rows[0]['states'][0]['scalar_values'],[.6])
        self.assertFalse(rows[0]['states'][1]['exists'])
        self.assertEqual(rows[0]['states'][1]['lifetime_opacity'],0)

    def test_source_clock_pose_and_unknown_parameters_fail_closed(self):
        for defect,expected in [('clock','CLOCK'),('pose','MOVING_DECAL'),('parameter','SCALAR_UNBOUND'),('version','IDENTITY')]:
            args=copy.deepcopy(self.fixture());capture,plan,frames,bindings=args
            if defect=='clock':frames[1]['step']=4
            elif defect=='pose':
                frames[0]['actors'][0]['components'][0]=copy.deepcopy(frames[0]['actors'][0]['components'][0])
                frames[0]['actors'][0]['components'][0]['world_pose']['translation_cm'][0]=1
            elif defect=='version':capture['engine_version']='5.0'
            else:bindings[0]['runtime_scalar_parameters']=[]
            with self.assertRaisesRegex(ValueError,expected):components.project_components(*args)


if __name__=='__main__':unittest.main()
