"""Real JVM authoring/compile/persistence checks; no device/visual claim."""
import pathlib,subprocess,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
HARNESS=r'''
package com.solum.engine.vfx;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import com.solum.engine.vfx.SolumVfxSystem.*;
public class GestureCurveProof {
 static void check(boolean b,String r){if(!b)throw new AssertionError(r);}
 static void near(double a,double b){check(Math.abs(a-b)<.000001,"expected "+b+" got "+a);}
 interface Run{void run();}
 static void reject(Run r){try{r.run();throw new AssertionError("invalid gesture accepted");}catch(IllegalArgumentException expected){}}
 public static void main(String[] args) {
  SolumVfxGestureCurve.Mapping screen=SolumVfxGestureCurve.Mapping.screen(10,20,100,200,0,1);
  SolumVfxGestureCurve.Mapping time=SolumVfxGestureCurve.Mapping.time(4,6,0,1);
  SolumVfxGestureCurve.Mapping unit=SolumVfxGestureCurve.Mapping.normalized(0,1);
  SolumCurveAssetV1 a=SolumVfxGestureCurve.prepare("same",7,new double[]{10,35,110},new double[]{220,20,120},screen,0,0);
  SolumCurveAssetV1 b=SolumVfxGestureCurve.prepare("same",7,new double[]{4,4.5,6},new double[]{0,1,.5},time,0,0);
  check(a.serialize().equals(b.serialize()),"CLI/screen canonical divergence");
  near(a.sample(0),0);near(a.sample(.25),1);near(a.sample(1),.5);
  SolumCurveAssetV1 smooth=SolumVfxGestureCurve.prepare("smoothed",1,new double[]{0,.2,.8,1},new double[]{0,1,.2,.5},unit,1,.07);
  near(smooth.keys.get(0).value,0);near(smooth.keys.get(3).value,.5);
  near(smooth.keys.get(1).time,.2);near(smooth.keys.get(2).time,.8);
  near(smooth.keys.get(1).value,.93);
  reject(()->SolumVfxGestureCurve.prepare("bad",1,new double[]{0,0},new double[]{0,1},unit,0,0));
  reject(()->SolumVfxGestureCurve.prepare("bad",1,new double[]{1,0},new double[]{0,1},unit,0,0));
  reject(()->SolumVfxGestureCurve.prepare("bad",1,new double[]{0,Double.NaN},new double[]{0,1},unit,0,0));
  reject(()->SolumVfxGestureCurve.prepare("bad",1,new double[]{0,1},new double[]{0,2},unit,0,0));
  reject(()->SolumVfxGestureCurve.prepare("bad",1,new double[257],new double[257],unit,0,0));
  reject(()->SolumVfxGestureCurve.Mapping.screen(0,0,0,1,0,1));
  SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
  String layer=api.recipe().system.layers[0].id, before=api.exportDocument();long revision=api.documentRevision();
  check(api.setLayerGesture(layer,SolumVfxAuthoringApi.CurveTarget.OPACITY,"opacity",new double[]{0,.25,1},new double[]{0,1,.5},unit,0,0,revision),api.status());
  near(api.compiled().source.system.layers[0].material.opacity.sample(.25f,0,0,0,1),1);
  check(api.documentRevision()==revision+1,"gesture is not one transaction");
  String changed=api.exportDocument();
  SolumCurveAssetV1 overflow=SolumCurveAssetV1.of("overflow",
   new SolumCurveAssetV1.Key(0,.5,0,1e300,SolumCurveAssetV1.Interpolation.CUBIC),
   new SolumCurveAssetV1.Key(1,.5,-1e300,0,SolumCurveAssetV1.Interpolation.LINEAR));
  check(!api.setLayerCurve(layer,SolumVfxAuthoringApi.CurveTarget.OPACITY,overflow,api.documentRevision()),"overflow cubic accepted");
  check(changed.equals(api.exportDocument()),"overflow mutated state");
  check(!api.setLayerCurve(layer,SolumVfxAuthoringApi.CurveTarget.SIZE,a,revision),"stale accepted");
  check(changed.equals(api.exportDocument()),"stale changed document");
  check(!api.setLayerGesture(layer,SolumVfxAuthoringApi.CurveTarget.SIZE,"bad",new double[]{0,0},new double[]{1,1},unit,0,0,revision+1),"degenerate accepted");
  check(changed.equals(api.exportDocument())&&api.documentRevision()==revision+1,"invalid changed document");
  check(api.undo(),"undo");check(before.equals(api.exportDocument()),"undo lost fields");
  check(api.redo(),"redo");check(changed.equals(api.exportDocument()),"redo lost fields");
  SolumVfxAuthoringApi reopened=new SolumVfxAuthoringApi();
  check(reopened.loadDocument(changed,reopened.documentRevision()),reopened.status());
  check(changed.equals(reopened.exportDocument()),"gesture save/load mismatch");
  String ribbon=null;
  for(Layer l:api.recipe().system.layers)if(l.renderer==RendererType.RIBBON&&l.spawnShape==SpawnShape.LINE){ribbon=l.id;break;}
  check(ribbon!=null,"fixture ribbon missing");
  SolumCurveAssetV1 width=SolumVfxGestureCurve.prepare("width",1,new double[]{0,.5,1},new double[]{.1,1,.2},unit,0,0);
  check(api.setLayerCurve(ribbon,SolumVfxAuthoringApi.CurveTarget.RIBBON_WIDTH,width,api.documentRevision()),api.status());
  Layer target=null;for(Layer l:api.compiled().source.system.layers)if(l.id.equals(ribbon))target=l;
  boolean found=false;for(SolumVfxSystem.Module m:target.modules)if(m.type==ModuleType.RIBBON_PROFILE){near(m.x.sample(.5f,0,0,0,1),1);found=true;}
  check(found,"path width not bound to executed module");
  String profileId=null;for(SolumVfxSystem.Module m:target.modules)if(m.type==ModuleType.RIBBON_PROFILE)profileId=m.id;
  check(api.removeModule(ribbon,profileId),"remove explicit profile");
  check(api.setLayerCurve(ribbon,SolumVfxAuthoringApi.CurveTarget.RIBBON_WIDTH,width,api.documentRevision()),api.status());
  for(Layer l:api.compiled().source.system.layers)if(l.id.equals(ribbon))target=l;
  for(SolumVfxSystem.Module m:target.modules)if(m.type==ModuleType.RIBBON_PROFILE){
   near(m.y.sample(.25f,0,0,0,1),.4);near(m.z.sample(.25f,0,0,0,1),Math.sqrt(.5));
  }
  System.out.println("GESTURE_CURVE_AUTHORING=PASS DOMAINS=3 ATOMIC_UNDO_REDO_REOPEN=PASS GPU=NOT_RUN");
 }
}
'''
class GestureTests(unittest.TestCase):
 def test_real_authoring_curve_boundary(self):
  with tempfile.TemporaryDirectory(prefix='solum-gesture-') as temporary:
   file=pathlib.Path(temporary)/'GestureCurveProof.java';file.write_text(HARNESS)
   build=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),'-d',temporary,str(file)],capture_output=True,text=True)
   self.assertEqual(build.returncode,0,build.stderr)
   result=subprocess.run(['java','-Xmx128m','-cp',temporary,'com.solum.engine.vfx.GestureCurveProof'],capture_output=True,text=True)
   self.assertEqual(result.returncode,0,result.stderr)
   self.assertIn('GESTURE_CURVE_AUTHORING=PASS',result.stdout)
   print(result.stdout.strip())
if __name__=='__main__':unittest.main()
