"""Tiny sequential offline fixtures; does not start a GPU or download models."""
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
BINDING_HARNESS=r'''
package com.solum.engine.vfx;
import java.nio.file.*;
import com.solum.engine.vfx.SolumVfxSystem.*;
import com.solum.engine.vfx.SolumVfxResourceCatalog.*;
public class BakedClipProof {
 static void check(boolean value,String reason){if(!value)throw new AssertionError(reason);}
 static Layer layer(String texture,boolean repeat)throws Exception{
  try{return (Layer)Class.forName("com.solum.engine.vfx.SolumVfxBakedClip").getMethod("layer",
   String.class,String.class,int.class,int.class,int.class,float.class,float.class,
   boolean.class,float.class,float.class,float.class).invoke(null,"baked",texture,2,2,3,1f,.25f,repeat,.1f,.2f,.5f);
  }catch(ClassNotFoundException e){throw new AssertionError("A06 canonical baked-clip binding missing",e);}
 }
 public static void main(String[]args)throws Exception{
  Path root=Paths.get(args[0]);
  Resource color=SolumVfxProjectResources.texture(root,"atlas.png","baked.texture",MaterialPath.EMISSIVE_ADDITIVE,ColorSpace.SRGB_COLOR,AlphaSemantic.STRAIGHT_OPACITY,Wrap.CLAMP);
  Resource[] resources={color,SolumVfxProjectResources.maskView(color)};
  SolumVfxResourceManifest.save(root,root.resolve("clip.svfxpack"),resources,new String(Files.readAllBytes(root.resolve("preparation.json")),"UTF-8"));
  try(AutoCloseable scope=SolumVfxResourceManifest.load(root,root.resolve("clip.svfxpack")).activate()){
   for(boolean repeat:new boolean[]{false,true}){
    Layer layer=layer(color.id,repeat);
    check(layer.budget==1&&layer.spawnShape==SpawnShape.POINT,"not a bounded baked card");
    check(layer.lifetime.a==1,"duration lost");
    check(layer.material.opacity.sample(0,0,0,0,1)==0,"fadein missing");
    check(layer.material.opacity.sample(.5f,0,0,0,1)==1,"plateau missing");
    check(layer.material.opacity.sample(1,0,0,0,1)==0,"fadeout missing");
    boolean loop=false,delay=false,animation=false;
    for(SolumVfxSystem.Module module:layer.modules){
     if(module.type==ModuleType.CONTINUOUS_EMISSION)loop=true;
     if(module.type==ModuleType.LAYER_DELAY)delay=module.value.a==.25f;
     if(module.type==ModuleType.UV_ANIMATION)animation=Math.abs(module.value.a-2f/3)<1e-6;
    }
    check(loop==repeat&&delay&&animation,"playback bindings not canonical");
    SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
    String before=api.exportDocument();
    check(api.apply(SolumVfxRecipe.heroProjectile().withDuration(1.25f).withSystem(new SolumVfxSystem("baked.system",1,new Layer[]{layer},"native.authoring"))),api.status());
    String document=api.exportDocument();check(api.undo(),"undo");check(before.equals(api.exportDocument()),"undo mismatch");
    check(api.redo(),"redo");check(document.equals(api.exportDocument()),"redo mismatch");
    check(api.saveToFile(root.resolve("clip.svfx"),api.documentRevision()),api.status());
    SolumVfxAuthoringApi reopened=new SolumVfxAuthoringApi();
    check(reopened.loadFromFile(root.resolve("clip.svfx"),reopened.documentRevision()),reopened.status());
    check(document.equals(reopened.exportDocument()),"reopen mismatch");
   }
  }
  check(SolumVfxResourceCatalog.find(color.id)==null,"catalog not restored");
  System.out.println("BAKED_CLIP_AUTHORING=PASS GPU=NOT_RUN");
 }
}
'''


class VideoCookTests(unittest.TestCase):
    def cooker(self):
        self.assertIsNotNone(importlib.util.find_spec('vfx_prepare_video'),
                             'A06 bounded video preparation must exist')
        import vfx_prepare_video
        return vfx_prepare_video

    def fixture(self, root):
        source = root / 'source.mkv'
        frames = b''.join(bytes(color) * (16 * 16) for color in
                          [(255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255)])
        result = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-threads', '1',
            '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', '16x16', '-r', '2', '-i', 'pipe:0',
            '-c:v', 'ffv1', '-threads', '1', str(source)], input=frames, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return source

    def test_sample_order_key_time_and_immutable_publication(self):
        cook = self.cooker()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = self.fixture(root)
            before = source.read_bytes()
            receipt = cook.prepare(source, root/'out', start=0, duration=1, fps=2,
                                   width=16, height=16, key=(0,255,0), feather=1)
            self.assertEqual(source.read_bytes(), before)
            self.assertEqual(receipt['frame_count'], 3)
            self.assertEqual(receipt['sample_times_seconds'], [0, .5, 1])
            self.assertEqual(receipt['playback']['duration_seconds'], 1)
            self.assertAlmostEqual(receipt['playback']['animation_cycles'], 2/3)
            self.assertEqual(receipt['grid'], [2, 2])
            with Image.open(root/'out/atlas.png') as atlas:
                self.assertEqual(atlas.getpixel((8,8)), (255,0,0,255))
                self.assertEqual(atlas.getpixel((24,8)), (0,255,0,0))
                self.assertEqual(atlas.getpixel((8,24)), (0,0,255,255))
                self.assertEqual(atlas.getpixel((24,24)), (0,0,255,255))
            self.assertEqual(json.loads((root/'out/preparation.json').read_text()), receipt)
            self.assertFalse([p for p in root.glob('.vfx-video-*') if p.is_dir()])
            with self.assertRaises(FileExistsError):
                cook.prepare(source,root/'out',duration=1,fps=2,width=16,height=16)

    def test_budgets_truncated_source_and_bad_input_leave_no_output(self):
        cook = self.cooker()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=self.fixture(root)
            for options in [dict(fps=0), dict(fps=float('nan')), dict(duration=0),
                            dict(duration=10,fps=60),dict(width=4097),
                            dict(key=(0,400,0)),dict(fade_in=2),dict(start=-1),
                            dict(duration=.02,fps=60)]:
                values=dict(duration=1,fps=2,width=16,height=16);values.update(options)
                with self.assertRaises(ValueError):cook.prepare(source,root/'bad',**values)
                self.assertFalse((root/'bad').exists())
            with self.assertRaisesRegex(ValueError,'VIDEO_.*(SHORT|RANGE)'):
                cook.prepare(source,root/'short',duration=4,fps=2,width=16,height=16)
            self.assertFalse((root/'short').exists())
            (root/'broken.mp4').write_bytes(b'not a movie')
            with self.assertRaises(ValueError):
                cook.prepare(root/'broken.mp4',root/'broken',duration=1,fps=2,width=16,height=16)
            self.assertFalse((root/'broken').exists())

    def test_trim_playback_parameters_are_explicit(self):
        cook=self.cooker()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=self.fixture(root)
            receipt=cook.prepare(source,root/'out',start=.5,duration=.5,fps=2,
                width=16,height=16,onset=.25,loop=True,fade_in=.1,fade_out=.2)
            self.assertEqual(receipt['sample_times_seconds'],[.5,1])
            self.assertEqual(receipt['playback'],dict(onset_seconds=.25,duration_seconds=.5,
                loop=True,fade_in_seconds=.1,fade_out_seconds=.2,animation_cycles=1.0))
            with Image.open(root/'out/atlas.png') as atlas:
                self.assertEqual(atlas.getpixel((8,8)),(0,255,0,255))
                self.assertEqual(atlas.getpixel((24,8)),(0,0,255,255))

    def test_cooked_atlas_canonical_binding_save_reopen(self):
        cook=self.cooker()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=self.fixture(root)
            cook.prepare(source,root/'out',duration=1,fps=2,width=16,height=16)
            file=root/'BakedClipProof.java';file.write_text(BINDING_HARNESS)
            binding=ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBakedClip.java'
            sources=[str(file)]+([str(binding)] if binding.exists() else [])
            build=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),'-d',str(root),*sources],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            run=subprocess.run(['java','-Xmx128m','-cp',str(root),'com.solum.engine.vfx.BakedClipProof',str(root/'out')],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn('BAKED_CLIP_AUTHORING=PASS',run.stdout)

if __name__=='__main__':unittest.main()
