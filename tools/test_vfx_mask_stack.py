"""Source-derived scalar oracle + cold image/resource path; not GPU/visual proof."""
import hashlib
import json
import math
from pathlib import Path
import tempfile
import unittest
from PIL import Image
try:
    from .vfx_mask_stack import compose,load_stack,MODES,rasterize_path
    from .vfx_prepare_image import prepare
except ImportError:
    from vfx_mask_stack import compose,load_stack,MODES,rasterize_path
    from vfx_prepare_image import prepare


class MaskStackTests(unittest.TestCase):
    def test_simple_path_repeat_winding_clip_and_antialias(self):
        points=[[.125,.125],[.875,.125],[.875,.875],[.125,.875]]
        path=dict(points=points,closed=True)
        first=rasterize_path((32,32),path)
        self.assertEqual(first.getpixel((16,16)),255);self.assertEqual(first.getpixel((0,0)),0)
        self.assertEqual(first.tobytes(),rasterize_path((32,32),path).tobytes())
        self.assertEqual(first.tobytes(),rasterize_path((32,32),dict(points=list(reversed(points)),closed=True)).tobytes())
        triangle=rasterize_path((32,32),dict(points=[[.1,.15],[.9,.2],[.4,.9]],closed=True))
        self.assertTrue(any(0<x<255 for x in triangle.get_flattened_data()))
        clipped=rasterize_path((32,32),dict(points=[[-1,-1],[2,-1],[2,2],[-1,2]],closed=True))
        self.assertEqual(clipped.getextrema(),(255,255))
        self.assertEqual(points,[[.125,.125],[.875,.125],[.875,.875],[.125,.875]])

    def test_path_rejects_ambiguous_geometry_and_budget(self):
        for points in ([[0,0],[1,1],[0,1],[1,0]], [[0,0],[1,0],[0,0]],
                       [[0,0],[.5,0],[1,0]], [[0,0],[1,0],[.5,0],[1,1]],
                       [[0,0],[4,0],[1,1]], [[0,0],[float('nan'),0],[1,1]], [[0,0]]*129):
            with self.assertRaisesRegex(ValueError,'IMAGE_MASK_PATH_'):
                rasterize_path((16,16),dict(points=points,closed=True))
        with self.assertRaisesRegex(ValueError,'PIXEL_BUDGET'):
            rasterize_path((2048,2048),dict(points=[[0,0],[1,0],[1,1]],closed=True))

    def test_v2_open_path_does_not_mask_and_v1_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);manifest=root/'mask.json';image=Image.new('L',(16,16),128);image.save(root/'gray.png')
            path=dict(points=[[0,0],[1,1]],closed=False)
            manifest.write_text(json.dumps(dict(schema='solum.vfx.mask-stack/v2',layers=[dict(path=path,mode='SUBTRACT')])))
            result=load_stack(manifest,(16,16))
            self.assertEqual(result.coverage.getextrema(),(255,255));self.assertFalse(result.provenance['layers'][0]['applied'])
            original=None
            for version in (1,2):
                manifest.write_text(json.dumps(dict(schema='solum.vfx.mask-stack/v'+str(version),layers=[dict(file='gray.png',opacity=.5)])))
                raw=load_stack(manifest,(16,16)).coverage.tobytes()
                if original is None:original=raw
                self.assertEqual(raw,original)
            manifest.write_text(json.dumps(dict(schema='solum.vfx.mask-stack/v1',layers=[dict(path=path)])))
            with self.assertRaisesRegex(ValueError,'PATH_REQUIRES_V2'):load_stack(manifest,(16,16))

    def test_v2_path_to_prepared_mask_contour_and_provenance(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);Image.new('RGBA',(32,32),(40,120,200,255)).save(root/'color.png')
            manifest=root/'mask.json';manifest.write_text(json.dumps(dict(schema='solum.vfx.mask-stack/v2',layers=[
                dict(path=dict(points=[[.1,.1],[.9,.1],[.9,.9],[.1,.9]],closed=True)),
                dict(path=dict(points=[[.4,.4],[.6,.4],[.6,.6],[.4,.6]],closed=True),mode='SUBTRACT')])) )
            first=prepare(root/'color.png',root/'out1',mask_stack=manifest)
            second=prepare(root/'color.png',root/'out2',mask_stack=manifest)
            self.assertEqual(first['outputs'],second['outputs'])
            self.assertFalse(first['parameters']['mask_stack']['layers'][0]['stochastic'])
            with Image.open(root/'out1/texture.png') as im:
                self.assertEqual(im.getpixel((8,8)),(40,120,200,255));self.assertEqual(im.getpixel((16,16))[3],0)
            with Image.open(root/'out1/contour.png') as im:
                self.assertGreater(im.getchannel('R').getbbox()[2],0)
            manifest.write_text(json.dumps(dict(schema='solum.vfx.mask-stack/v2',layers=[dict(
                path=dict(points=[[0,0],[1,1],[0,1],[1,0]],closed=True))])))
            with self.assertRaisesRegex(ValueError,'SELF_INTERSECTION'):prepare(root/'color.png',root/'bad',mask_stack=manifest)
            self.assertFalse((root/'bad').exists())

    def test_modes_against_source_scalar_formulas_and_first_mask_rules(self):
        # Independent arithmetic, including ordering/invert-before-opacity.
        for mode in MODES:
            for a,b in ((0,255),(255,0),(128,128),(64,224)):
                image=Image.new('L',(2,1),a);second=Image.new('L',(2,1),b)
                c=(1-b/255)*.75;x=a/255
                expected={'ADD':x+c-x*c,'SUBTRACT':x*(1-c),'INTERSECT':x*c,
                          'LIGHTEN':max(x,c),'DARKEN':min(x,c),'DIFFERENCE':abs(x-c),'NONE':x}[mode]
                result=compose((2,1),[dict(image=image),dict(image=second,mode=mode,invert=True,opacity=.75)])
                self.assertLessEqual(abs(result.getpixel((0,0))-math.floor(expected*255)),1)
                self.assertEqual(image.getpixel((0,0)),a)
        for mode in ('ADD','INTERSECT','DARKEN','LIGHTEN','DIFFERENCE'):
            self.assertEqual(compose((1,1),[dict(image=Image.new('L',(1,1),102),mode=mode)]).getpixel((0,0)),102)
        self.assertEqual(compose((1,1),[dict(image=Image.new('L',(1,1),102),mode='SUBTRACT')]).getpixel((0,0)),153)
        self.assertEqual(compose((1,1),[]).getpixel((0,0)),255)

    def test_feather_softens_boundary_and_controls_are_bounded(self):
        image=Image.new('L',(9,9));image.paste(255,(4,0,9,9))
        output=compose(image.size,[dict(image=image,feather=1)])
        self.assertGreater(output.getpixel((3,4)),0);self.assertLess(output.getpixel((4,4)),255)
        self.assertEqual(image.getpixel((3,4)),0)
        for bad in (dict(opacity=float('nan')),dict(invert=1),dict(feather=-1),dict(mode='INVALID'),dict(unknown=True)):
            with self.assertRaisesRegex(ValueError,'IMAGE_MASK_'):compose(image.size,[dict(image=image,**bad)])
        with self.assertRaisesRegex(ValueError,'LAYER_BUDGET'):compose(image.size,[dict(image=image)]*17)
        with self.assertRaisesRegex(ValueError,'PIXEL_BUDGET'):compose((4096,4096),[])

    def test_manifest_prepare_provenance_and_immutable_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);Image.new('RGBA',(32,32),(200,80,20,200)).save(root/'color.png')
            mask=Image.new('L',(32,32));mask.paste(255,(0,0,16,32));mask.save(root/'shape.png')
            recipe=dict(schema='solum.vfx.mask-stack/v1',layers=[dict(file='shape.png',mode='ADD')])
            manifest=root/'mask.json';manifest.write_text(json.dumps(recipe))
            before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (root/'color.png',root/'shape.png',manifest)}
            receipt=prepare(root/'color.png',root/'prepared',mask_stack=manifest)
            with Image.open(root/'prepared/texture.png') as image:
                self.assertEqual(image.getpixel((4,4)),(200,80,20,200));self.assertEqual(image.getpixel((20,4))[3],0)
            self.assertIn('effectcraft/',receipt['parameters']['mask_stack']['donor'])
            self.assertEqual(json.loads((root/'prepared/preparation.json').read_text()),receipt)
            for name,sha in before.items():self.assertEqual(hashlib.sha256((root/name).read_bytes()).hexdigest(),sha)
            loaded=load_stack(manifest,(32,32));Image.new('L',(32,32),128).save(root/'shape.png')
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):loaded.verify()
            with self.assertRaises(FileExistsError):prepare(root/'color.png',root/'prepared',mask_stack=manifest)

    def test_manifest_unknown_color_and_escape_reject_before_publication(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);Image.new('RGBA',(8,8),(1,2,3,255)).save(root/'color.png')
            manifest=root/'stack.json'
            for value in ('../outside.png','/outside.png','rgb.png'):
                Image.new('RGB',(8,8)).save(root/'rgb.png')
                manifest.write_text(json.dumps(dict(schema='solum.vfx.mask-stack/v1',layers=[dict(file=value)])))
                with self.assertRaises(ValueError):prepare(root/'color.png',root/'out',mask_stack=manifest)
                self.assertFalse((root/'out').exists())
            manifest.write_text('{"schema":"x","schema":"y","layers":[]}')
            with self.assertRaisesRegex(ValueError,'DUPLICATE_JSON_KEY'):load_stack(manifest,(8,8))


if __name__=='__main__':unittest.main()
