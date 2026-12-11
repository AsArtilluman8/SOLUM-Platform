"""Source-space independent fixtures for the actual WORLD sprite tangent owner.
Host math proof only, not GPU winding/light or a visual verdict.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest


class SourceSpriteFacingTests(unittest.TestCase):
    def test_source_renderer_sort_visibility_local_view_and_no_state_mutation(self):
        repo=Path(__file__).resolve().parents[3]
        source=r'''package com.solum.engine.vfx;
public class SourceOrderCheck {
 static SolumVfxBirthProgram.State state(float x,float y,float z,float custom,int tag){
  SolumVfxBirthProgram.State s=new SolumVfxBirthProgram.State();
  SolumVfxBirthProgram.Field[] f={SolumVfxBirthProgram.Field.POSITION,SolumVfxBirthProgram.Field.NORMALIZED_AGE,SolumVfxBirthProgram.Field.VISIBILITY_TAG};
  java.nio.ByteBuffer b=java.nio.ByteBuffer.allocate(48).order(java.nio.ByteOrder.LITTLE_ENDIAN);
  b.putFloat(0,-z*100);b.putFloat(4,x*100);b.putFloat(8,y*100);b.putFloat(16,custom);b.putInt(32,tag);
  s.publishNativeParticleSnapshot(f,new int[]{0,1,2},b.asReadOnlyBuffer().order(java.nio.ByteOrder.LITTLE_ENDIAN),0);return s;
 }
 static void check(long[] out,int n,int... expected){if(n!=expected.length)throw new AssertionError("count");
  for(int i=0;i<n;i++)if(SolumVfxSourceRendererOrder.particle(out[i])!=expected[i])throw new AssertionError("order "+i);}
 static int run(SolumVfxSourceRendererOrder.Profile p,boolean translucent,SolumVfxBirthProgram.State[] s,boolean[] alive,long[] out){
  return SolumVfxSourceRendererOrder.prepare(p,translucent,s,alive,0,s.length,null,false,0,0,0,0,0,1,out);}
 public static void main(String[]args){
  SolumVfxBirthProgram.State[] s={state(2,0,1,-2,0),state(0,0,8,3,1),state(0,0,3,-1,0)};
  boolean[] alive={true,true,true};long[] out=new long[3];
  SolumVfxSourceRendererOrder.Profile distance=new SolumVfxSourceRendererOrder.Profile(SolumVfxSourceRendererOrder.Mode.VIEW_DISTANCE,true,null,null,0);
  check(out,run(distance,true,s,alive,out),1,2,0);check(out,run(distance,false,s,alive,out),0,1,2);
  SolumVfxSourceRendererOrder.Profile depth=new SolumVfxSourceRendererOrder.Profile(SolumVfxSourceRendererOrder.Mode.VIEW_DEPTH,false,null,null,0);
  check(out,run(depth,true,s,alive,out),1,2,0);
  SolumVfxSourceRendererOrder.Profile ascending=new SolumVfxSourceRendererOrder.Profile(SolumVfxSourceRendererOrder.Mode.CUSTOM_ASCENDING,false,SolumVfxBirthProgram.Field.NORMALIZED_AGE,null,0);
  check(out,run(ascending,true,s,alive,out),0,2,1);
  SolumVfxSourceRendererOrder.Profile descending=new SolumVfxSourceRendererOrder.Profile(SolumVfxSourceRendererOrder.Mode.CUSTOM_DESCENDING,false,SolumVfxBirthProgram.Field.NORMALIZED_AGE,SolumVfxBirthProgram.Field.VISIBILITY_TAG,0);
  check(out,run(descending,true,s,alive,out),2,0);alive[2]=false;check(out,run(descending,true,s,alive,out),0);
  // Dataset field existing in State is not evidence of a bound renderer input.
  check(out,run(distance,true,s,alive,out),1,0);
  if(s[0].get(SolumVfxBirthProgram.Field.NORMALIZED_AGE,0)!=-2 || s[1].get(SolumVfxBirthProgram.Field.VISIBILITY_TAG,0)!=1)throw new AssertionError("mutated source state");
  float[] matrix={10,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};
  SolumVfxSpacePose pose=SolumVfxSpacePose.fromColumnMajor("source",1,SolumVfxSpacePose.Availability.LIVE,matrix);
  SolumVfxBirthProgram.State[] local={state(2,0,0,0,0),state(0,8,0,0,0)};
  int n=SolumVfxSourceRendererOrder.prepare(distance,true,local,new boolean[]{true,true},0,2,pose,true,0,0,0,0,0,1,out);
  check(out,n,1,0); // LOCAL metric, not scaled world distances (20 versus 8).
  try{SolumVfxSourceRendererOrder.prepare(distance,true,local,new boolean[]{true,true},0,2,null,true,0,0,0,0,0,1,out);throw new AssertionError("missing pose admitted");}catch(IllegalStateException expected){}
  try{run(descending,true,new SolumVfxBirthProgram.State[]{new SolumVfxBirthProgram.State()},new boolean[]{true},out);throw new AssertionError("missing bound input admitted");}catch(IllegalArgumentException expected){}
  System.out.println("SOURCE_RENDERER_ORDER_HOST_PASS;GPU_PRECISION_TIES_AND_SCENE_PARITY_UNVERIFIED");
 }
}'''
        with tempfile.TemporaryDirectory(prefix='solum-source-order-') as directory:
            path=Path(directory)/'SourceOrderCheck.java';path.write_text(source)
            classes=repo/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
            result=subprocess.run(['javac','-J-Xmx192m','-cp',str(classes),'-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-Xprefer:source','-d',directory,str(path)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',directory+':'+str(classes),'com.solum.engine.vfx.SourceOrderCheck'],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_raw_degrees_custom_vectors_velocity_fallback_and_missing_binding(self):
        repo=Path(__file__).resolve().parents[3]
        source=r'''package com.solum.engine.vfx;
public class SpriteFacingCheck {
 static void put(SolumVfxBirthProgram.State s,SolumVfxBirthProgram.Field f,int lane,float value){
   java.util.ArrayList<SolumVfxBirthProgram.Field> fields=new java.util.ArrayList<>();
   for(SolumVfxBirthProgram.Field field:SolumVfxBirthProgram.Field.values())if(s.has(field)||field==f)fields.add(field);
   java.nio.ByteBuffer bytes=java.nio.ByteBuffer.allocate(fields.size()*16).order(java.nio.ByteOrder.LITTLE_ENDIAN);
   int[] offsets=new int[fields.size()];
   for(int i=0;i<fields.size();i++){offsets[i]=i;SolumVfxBirthProgram.Field field=fields.get(i);
     for(int k=0;k<field.width;k++)bytes.putFloat(i*16+k*4,field==f&&k==lane?value:s.has(field)?s.get(field,k):0);}
   s.publishNativeParticleSnapshot(fields.toArray(new SolumVfxBirthProgram.Field[0]),offsets,
       bytes.asReadOnlyBuffer().order(java.nio.ByteOrder.LITTLE_ENDIAN),0);
 }
 static void close(float actual,float expected){if(Math.abs(actual-expected)>1e-5)throw new AssertionError(actual+" != "+expected);}
 static SolumVfxSpriteFacing.Profile profile(SolumVfxSpriteFacing.Alignment a,boolean custom,boolean bound){
   return new SolumVfxSpriteFacing.Profile(a,custom,bound,bound,bound,true,false,false,false,1,1,false,false);}
 static float[] mapped(float[] v){return new float[]{v[1],v[2],-v[0]};}
 // Independent UE-space GetTangents fixture then map C; no call into source helper.
 static float[] cross(float[]a,float[]b){return new float[]{a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
 static float[] norm(float[]v){float l=(float)Math.sqrt(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]);return l>0?new float[]{v[0]/l,v[1]/l,v[2]/l}:v;}
 public static void main(String[]args){
   SolumVfxBirthProgram.State s=new SolumVfxBirthProgram.State();
   put(s,SolumVfxBirthProgram.Field.SPRITE_ROTATION,0,90);
   float[] out=new float[6];
   SolumVfxSpriteFacing.tangents(profile(SolumVfxSpriteFacing.Alignment.UNALIGNED,false,false),s,
       1,0,0,0,1,0,0,0,1,out);
   close(out[0],0);close(out[1],-1);close(out[3],-1);close(out[4],0);
   float[] velocity={2,3,4};for(int k=0;k<3;k++)put(s,SolumVfxBirthProgram.Field.VELOCITY,k,velocity[k]);
   float[] ueFacing={-1,0,0},ueRight=norm(cross(ueFacing,norm(velocity))),ueUp=norm(velocity);
   float[] expectedRight=mapped(ueRight),expectedUp=mapped(ueUp);
   SolumVfxSpriteFacing.tangents(profile(SolumVfxSpriteFacing.Alignment.VELOCITY,false,true),s,
       1,0,0,0,1,0,0,0,1,out);
   for(int k=0;k<3;k++){close(out[k],expectedRight[k]);close(out[k+3],-expectedUp[k]);}
   // Rotation is ignored for VelocityAligned, including nonzero recorded rotation.
   for(int k=0;k<3;k++)put(s,SolumVfxBirthProgram.Field.VELOCITY,k,0);
   SolumVfxSpriteFacing.tangents(profile(SolumVfxSpriteFacing.Alignment.VELOCITY,false,true),s,
       1,0,0,0,1,0,0,0,1,out);close(out[0],1);close(out[4],-1);
   put(s,SolumVfxBirthProgram.Field.SPRITE_ROTATION,0,0);
   float[] facing={1,2,3},alignment={3,2,1};
   for(int k=0;k<3;k++){put(s,SolumVfxBirthProgram.Field.SPRITE_FACING,k,facing[k]);put(s,SolumVfxBirthProgram.Field.SPRITE_ALIGNMENT,k,alignment[k]);}
   ueRight=norm(cross(norm(facing),norm(alignment)));ueUp=cross(norm(facing),ueRight);
   expectedRight=mapped(ueRight);expectedUp=mapped(ueUp);
   SolumVfxSpriteFacing.tangents(profile(SolumVfxSpriteFacing.Alignment.CUSTOM,true,true),s,
       1,0,0,0,1,0,0,0,1,out);
   for(int k=0;k<3;k++){close(out[k],expectedRight[k]);close(out[k+3],expectedUp[k]);}
   // Source local vectors rotate through the component without its scale.
   // Independent +90deg SOLUM Y rotation: (x,y,z)->(z,y,-x).
   SolumVfxSpacePose local=new SolumVfxSpacePose("component",1,SolumVfxSpacePose.Availability.LIVE,
       7,8,9,0,0,-2,0,3,0,4,0,0);
   SolumVfxSpriteFacing.tangents(profile(SolumVfxSpriteFacing.Alignment.CUSTOM,true,true),s,
       1,0,0,0,1,0,0,0,1,local,out);
   float[] rotatedFacing={expectedRight[2],expectedRight[1],-expectedRight[0]};
   float[] rotatedUp={expectedUp[2],expectedUp[1],-expectedUp[0]};
   for(int k=0;k<3;k++){close(out[k],rotatedFacing[k]);close(out[k+3],rotatedUp[k]);}
   for(int k=0;k<3;k++){close(s.get(SolumVfxBirthProgram.Field.SPRITE_FACING,k),facing[k]);
       close(s.get(SolumVfxBirthProgram.Field.SPRITE_ALIGNMENT,k),alignment[k]);}
   try{SolumVfxSpriteFacing.tangents(profile(SolumVfxSpriteFacing.Alignment.CUSTOM,true,true),s,
       1,0,0,0,1,0,0,0,1,SolumVfxSpacePose.fromColumnMajor("bad",1,
       SolumVfxSpacePose.Availability.LIVE,null),out);throw new AssertionError("bad pose admitted");}
       catch(IllegalStateException expected){}
   // Unbound reader ignores present unrelated state values and uses pinned UE +X default.
   close(SolumVfxSpriteFacing.value(s,SolumVfxBirthProgram.Field.SPRITE_FACING,0,false,1),1);
   try{SolumVfxSpriteFacing.value(new SolumVfxBirthProgram.State(),SolumVfxBirthProgram.Field.VELOCITY,0,true,0);
       throw new AssertionError("missing source bound velocity admitted");}catch(IllegalArgumentException expected){}
   // Independent pinned VF vertex law: fullSize*(UV-pivot), versus
   // UE scales UV about .5 BEFORE cell offset, after negative-size flip.
   // Use literal grid2/cell1 expectations, including atlas-border extrapolation.
   close(SolumVfxSpriteFacing.textureCoordinate(0,1,2,2,1),.25f);
   close(SolumVfxSpriteFacing.textureCoordinate(1,1,2,2,1),1.25f);
   close(SolumVfxSpriteFacing.textureCoordinate(0,1,2,-1,1),1);
   close(SolumVfxSpriteFacing.textureCoordinate(1,1,2,-1,1),.5f);
   close(SolumVfxSpriteFacing.textureCoordinate(0,1,2,-1,-1),.5f);
   close(SolumVfxSpriteFacing.textureCoordinate(1,1,2,-1,-1),1);
   try{SolumVfxSpriteFacing.textureCoordinate(0,1,2,Float.NaN,1);throw new AssertionError("nonfinite UV admitted");}
       catch(IllegalArgumentException expected){}
   // centered billboard plus new static pivot residual. Includes offsets
   // outside [0,1], source Down orientation and post-coverage size scaling.
   float[] basis={1,0,0,0,-1,0};float[] shift=new float[3];
   for(float pu:new float[]{-.2f,0,.5f,1,1.2f})for(float pv:new float[]{0,.5f,1}){
     SolumVfxSpriteFacing.Profile pp=new SolumVfxSpriteFacing.Profile(
         SolumVfxSpriteFacing.Alignment.UNALIGNED,false,false,false,false,false,false,false,false,
         1,1,false,false,pu,pv);
     SolumVfxSpriteFacing.pivotShift(pp,2,3,basis,shift);
     for(int u=0;u<=1;u++)for(int v=0;v<=1;v++){
       close(shift[0]+4*(u-.5f),4*(u-pu));
       close(shift[1]-6*(v-.5f),-6*(v-pv));close(shift[2],0);
     }
   }
   SolumVfxSpriteFacing.pivotShift(profile(SolumVfxSpriteFacing.Alignment.UNALIGNED,false,false),2,3,basis,shift);
   for(float value:shift)close(value,0);
   System.out.println("SOURCE_SPRITE_TANGENTS_HOST_PASS");
 }
}'''
        with tempfile.TemporaryDirectory(prefix='solum-sprite-facing-') as d:
            path=Path(d)/'SpriteFacingCheck.java';path.write_text(source)
            classes=repo/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
            run=subprocess.run(['javac','-J-Xmx192m','-cp',str(classes),'-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-Xprefer:source','-d',d,str(path)],capture_output=True,text=True,timeout=60)
            self.assertEqual(run.returncode,0,run.stderr)
            run=subprocess.run(['java','-cp',d+':'+str(classes),'com.solum.engine.vfx.SpriteFacingCheck'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn('SOURCE_SPRITE_TANGENTS_HOST_PASS',run.stdout)
