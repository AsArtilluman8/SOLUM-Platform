import hashlib,json,tempfile,unittest,subprocess
from pathlib import Path
from PIL import Image
import vfx_prepare_image as cook
ROOT=Path(__file__).resolve().parents[1]
HARNESS=r'''
package com.solum.engine.vfx;
import java.nio.file.*;
import com.solum.engine.vfx.SolumVfxResourceCatalog.*;
public class CookedImageProof {
 public static void main(String[] args)throws Exception {
  Path root=Paths.get(args[0]);
  Resource color=SolumVfxProjectResources.texture(root,"texture.png","cook.color",MaterialPath.EMISSIVE_ADDITIVE,ColorSpace.SRGB_COLOR,AlphaSemantic.STRAIGHT_OPACITY,Wrap.CLAMP);
  Resource mask=SolumVfxProjectResources.texture(root,"mask.png","cook.mask",MaterialPath.NONE,ColorSpace.LINEAR_DATA,AlphaSemantic.DATA_MASK,Wrap.CLAMP);
  Resource contour=SolumVfxProjectResources.texture(root,"contour.png","cook.contour",MaterialPath.NONE,ColorSpace.LINEAR_DATA,AlphaSemantic.DATA_MASK,Wrap.CLAMP);
  Resource[] resources={color,SolumVfxProjectResources.maskView(color),mask,SolumVfxProjectResources.maskView(mask),contour,SolumVfxProjectResources.maskView(contour)};
  String provenance=new String(Files.readAllBytes(root.resolve("preparation.json")),"UTF-8");
  SolumVfxResourceManifest.save(root,root.resolve("resources.svfxpack"),resources,provenance);
  SolumVfxResourceManifest.Pack pack=SolumVfxResourceManifest.load(root,root.resolve("resources.svfxpack"));
  if(!pack.provenance.equals(provenance))throw new AssertionError("provenance lost");
  try(AutoCloseable scope=pack.activate()) {
   SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
   if(!api.apply(SolumVfxRecipe.heroProjectile().withSystem(new SolumVfxSystem("image.system",1,new SolumVfxSystem.Layer[]{SolumVfxSystem.authoringLayer("image.layer")},"native.authoring"))))throw new AssertionError(api.status());
   if(!api.setLayerTexture("image.layer",color.id,1,1))throw new AssertionError(api.status());
   String document=api.exportDocument();
   if(!api.saveToFile(root.resolve("image.svfx"),api.documentRevision()))throw new AssertionError(api.status());
   SolumVfxAuthoringApi reopened=new SolumVfxAuthoringApi();
   if(!reopened.loadFromFile(root.resolve("image.svfx"),reopened.documentRevision())||!document.equals(reopened.exportDocument()))throw new AssertionError("document reopen");
   if(!reopened.compiled().source.system.layers[0].material.textureId.equals(color.id))throw new AssertionError("cooked texture not assigned");
  }
  if(SolumVfxResourceCatalog.find(color.id)!=null)throw new AssertionError("catalog scope leak");
  System.out.println("COOKED_IMAGE_RESOURCE_DOCUMENT=PASS GPU=NOT_RUN");
 }
}
'''

class ImageCookTests(unittest.TestCase):
 def test_key_preserves_foreground_rgb_and_original_alpha(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);source=root/'original.png';out=root/'prepared'
   im=Image.new('RGBA',(8,8),(0,255,0,255))
   for y in range(2,6):
    for x in range(2,6):im.putpixel((x,y),(255,0,0,128))
   im.save(source);original=source.read_bytes()
   receipt=cook.prepare(source,out,key=(0,255,0),threshold=0,feather=1)
   with Image.open(out/'texture.png') as result:
    self.assertEqual(result.getpixel((0,0)),(0,255,0,0))
    self.assertEqual(result.getpixel((3,3)),(255,0,0,128))
   with Image.open(out/'mask.png') as result:self.assertEqual(result.getpixel((3,3)),(128,128,128,255))
   self.assertEqual(receipt['mean_foreground_srgb'],[1.0,0.0,0.0])
   self.assertEqual(source.read_bytes(),original)
   for row in receipt['outputs']:
    self.assertEqual(hashlib.sha256((out/row['file']).read_bytes()).hexdigest(),row['sha256'])
   self.assertEqual(json.loads((out/'preparation.json').read_text()),receipt)

 def test_rejects_invalid_and_never_overwrites(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);source=root/'source.png';Image.new('RGBA',(2,2),(1,2,3,4)).save(source)
   original=source.read_bytes();out=root/'existing';out.mkdir();(out/'keep').write_text('keep')
   with self.assertRaises(FileExistsError):cook.prepare(source,out)
   with self.assertRaises(ValueError):cook.prepare(source,root/'negative',threshold=-1)
   with self.assertRaises(ValueError):cook.prepare(source,root/'badkey',key=(1,2,300))
   Image.new('RGB',(4097,1)).save(root/'wide.png')
   with self.assertRaises(ValueError):cook.prepare(root/'wide.png',root/'wide-out')
   Image.new('RGB',(2,2)).save(root/'profile.png',icc_profile=b'unknown-profile')
   with self.assertRaises(ValueError):cook.prepare(root/'profile.png',root/'profile-out')
   broken=bytearray(source.read_bytes());index=broken.index(b'IDAT');length=int.from_bytes(broken[index-4:index],'big');broken[index+4+length]^=1
   (root/'broken.png').write_bytes(broken)
   with self.assertRaises((ValueError,OSError,SyntaxError)):cook.prepare(root/'broken.png',root/'broken-out')
   self.assertFalse((root/'wide-out').exists());self.assertEqual(source.read_bytes(),original)
   self.assertEqual((out/'keep').read_text(),'keep')

 def test_alpha_without_key_is_exact(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);im=Image.new('RGBA',(2,1));im.putdata([(1,2,3,0),(40,80,160,200)])
   im.save(root/'source.png');cook.prepare(root/'source.png',root/'out')
   with Image.open(root/'out/texture.png') as result:self.assertEqual(list(result.get_flattened_data()),[(1,2,3,0),(40,80,160,200)])

 def test_contour_includes_canvas_boundary_without_filling_interior(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);Image.new('RGBA',(5,5),(255,0,0,255)).save(root/'source.png')
   cook.prepare(root/'source.png',root/'out')
   with Image.open(root/'out/contour.png') as edge:
    self.assertEqual(edge.getpixel((0,0)),(255,255,255,255))
    self.assertEqual(edge.getpixel((2,2)),(0,0,0,255))

 def test_existing_resource_manifest_api_file_reopen(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);Image.new('RGBA',(32,32),(255,0,0,200)).save(root/'original.png')
   cook.prepare(root/'original.png',root/'prepared')
   source=root/'CookedImageProof.java';source.write_text(HARNESS)
   result=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),'-d',str(root),str(source)],capture_output=True,text=True)
   self.assertEqual(result.returncode,0,result.stderr)
   result=subprocess.run(['java','-Xmx128m','-cp',str(root),'com.solum.engine.vfx.CookedImageProof',str(root/'prepared')],capture_output=True,text=True)
   self.assertEqual(result.returncode,0,result.stderr);self.assertIn('COOKED_IMAGE_RESOURCE_DOCUMENT=PASS',result.stdout)
   Image.new('L',(32,32),128).save(root/'linear_mask.png')
   (root/'stack.json').write_text(json.dumps(dict(schema='solum.vfx.mask-stack/v1',layers=[dict(file='linear_mask.png',mode='ADD',invert=True,opacity=.8)])))
   cook.prepare(root/'original.png',root/'masked',mask_stack=root/'stack.json')
   result=subprocess.run(['java','-Xmx128m','-cp',str(root),'com.solum.engine.vfx.CookedImageProof',str(root/'masked')],capture_output=True,text=True)
   self.assertEqual(result.returncode,0,result.stderr);self.assertIn('COOKED_IMAGE_RESOURCE_DOCUMENT=PASS',result.stdout)

if __name__=='__main__':unittest.main()
