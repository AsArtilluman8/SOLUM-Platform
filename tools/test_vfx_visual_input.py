"""ROI/context/opacity separation and immutable source packages, not model accuracy."""
import json,tempfile,unittest,subprocess,sys
from pathlib import Path
from PIL import Image
from vfx_visual_input import prepare,load,ObservationError
MODEL='test/vision';REV='b'*40
def response(decision='ACCEPT'):
    return json.dumps(dict(decision=decision,summary='luminous effect',effect_bbox=[.4,.4,.6,.6],context_objects=['actor','floor'],
        observed=['glow'],proposed_layers=[dict(role='primary',representation='particles',reason='luminous particles')],unknowns=['opacity','depth']))
def create(root):
    source=root/'source.png';Image.new('RGBA',(32,24),(80,190,230,255)).save(source);return source
def cook(source,out,**kwargs):return prepare(source,response(kwargs.pop('decision','ACCEPT')),model=MODEL,revision=REV,output=out,**kwargs)
class VisualInputTests(unittest.TestCase):
    def test_model_box_is_not_destructive_crop_or_alpha(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=create(root);raw=src.read_bytes();d=cook(src,root/'out')
            self.assertEqual((root/'out/reference.png').read_bytes(),raw)
            self.assertEqual(d['state'],'READY_FOR_ANALYSIS');self.assertEqual(d['alpha']['state'],'UNAVAILABLE')
            self.assertFalse((root/'out/opacity.png').exists())
            with Image.open(root/'out/support.png') as im:self.assertEqual(im.getextrema(),(255,255))
            self.assertEqual(load(root/'out'),d)
    def test_uncertainty_and_user_refinement_never_create_floor_geometry(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=create(root)
            first=cook(src,root/'wait',decision='NEEDS_REGION');self.assertEqual(first['state'],'WAIT_FOR_REGION')
            fixed=cook(src,root/'fixed',decision='NEEDS_REGION',region=[.1,.1,.9,.9],exclusions=[[.1,.1,.3,.3]])
            self.assertEqual(fixed['state'],'READY_FOR_REOBSERVATION');self.assertFalse(fixed['observation']['construction_candidates'])
            self.assertFalse(fixed['construction_authorized'])
            with Image.open(root/'fixed/support.png') as im:self.assertEqual(im.getpixel((5,4)),0);self.assertEqual(im.getpixel((16,12)),255)
            load(root/'fixed')
    def test_sam_support_never_turns_into_smoke_opacity(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=create(root);Image.new('L',(32,24),127).save(root/'region.png')
            d=cook(src,root/'out',support_mask=root/'region.png',support_origin='MODEL_REGION_PROPOSAL')
            self.assertEqual(d['alpha']['state'],'UNAVAILABLE');self.assertFalse((root/'out/opacity.png').exists())
            self.assertEqual(d['roi']['support']['semantic'],'REGION_WEIGHT_NOT_OPACITY');load(root/'out')
    def test_explicit_opacity_and_source_alpha_remain_distinct(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=create(root);Image.new('L',(32,24),63).save(root/'matte.png')
            a=cook(src,root/'matte',alpha_matte=root/'matte.png');b=cook(src,root/'alpha',source_alpha='EFFECT_STRAIGHT_OPACITY')
            self.assertEqual(a['alpha']['state'],'EXPLICIT_USER_MATTE');self.assertEqual(b['alpha']['state'],'EXPLICIT_SOURCE_ALPHA')
            with Image.open(root/'matte/opacity.png') as im:self.assertEqual(im.getpixel((16,12)),63)
            load(root/'matte');load(root/'alpha')
            with self.assertRaises(ObservationError):cook(src,root/'bad',alpha_matte=root/'matte.png',source_alpha='EFFECT_STRAIGHT_OPACITY')
    def test_invalid_regions_profiles_and_existing_output_preserved(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=create(root);out=root/'existing';out.mkdir();(out/'keep').write_bytes(b'keep')
            with self.assertRaises(ObservationError):cook(src,out)
            for i,region in enumerate(([0,0,float('nan'),1],[.8,0,.1,1],[True,0,1,1])):
                with self.assertRaises(ObservationError):cook(src,root/str(i),region=region)
                self.assertFalse((root/str(i)).exists())
            Image.new('RGB',(32,24)).save(root/'rgb.png')
            with self.assertRaises(ObservationError):cook(src,root/'rgbout',support_mask=root/'rgb.png')
            self.assertEqual((out/'keep').read_bytes(),b'keep')
    def test_new_process_reopen_and_tamper_cannot_authorize(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=create(root);out=root/'out';cook(src,out)
            result=subprocess.run([sys.executable,'-B','-c','import sys;from vfx_visual_input import load;print(load(sys.argv[1])["state"])',str(out)],
                cwd=Path(__file__).parent,capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr);self.assertIn('READY_FOR_ANALYSIS',result.stdout)
            path=out/'input.json';d=json.loads(path.read_text());d['construction_authorized']=True;path.write_text(json.dumps(d))
            with self.assertRaises(ObservationError):load(out)
    def test_empty_selection_is_explicit(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=create(root);d=cook(src,root/'out',region=[0,0,1,1],exclusions=[[0,0,1,1]])
            self.assertEqual(d['state'],'EMPTY_SELECTION');load(root/'out')
    def test_high_confidence_rejection_can_be_refined_not_overridden(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=create(root)
            raw=json.loads(response('NEEDS_REGION'))
            raw.update(decision='REJECT_HIGH_CONFIDENCE',effect_bbox=[0,0,0,0],proposed_layers=[])
            a=prepare(src,json.dumps(raw),model='fixture',revision='a'*40,output=root/'reject')
            b=prepare(src,json.dumps(raw),model='fixture',revision='a'*40,output=root/'refine',region=[0,0,1,1])
            self.assertEqual(a['state'],'NO_EFFECT');self.assertEqual(b['state'],'READY_FOR_REOBSERVATION')
            self.assertFalse(b['observation']['construction_candidates']);load(root/'reject');load(root/'refine')
    def test_unknown_alpha_semantics_rejected_on_reopen(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=create(root);out=root/'out';cook(src,out)
            p=out/'input.json';d=json.loads(p.read_text());d['alpha']['state']='INFERRED_PERFECT_MATTE';p.write_text(json.dumps(d))
            with self.assertRaises(ObservationError):load(out)
    def test_invalid_png_has_causal_rejection_no_publication(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'bad.png';src.write_bytes(b'not a PNG')
            with self.assertRaises(ObservationError) as caught:cook(src,root/'out')
            self.assertEqual(caught.exception.receipt['REASON_CODE'],'VISUAL_INPUT_PNG_DECODE_REJECTED')
            self.assertFalse((root/'out').exists())
if __name__=='__main__':unittest.main()
