"""Source-derived sprite geometry consumer; not whole renderer parity."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from ueassettool.birth_program import Builder
from test_birth_program import java_program

class SourceSpriteConsumerTests(unittest.TestCase):
    def test_texture_cache_identity_includes_gpu_sample_channels(self):
        code='''package com.solum.engine.vfx;
public class TextureChannelsTest {
static SolumVfxResourceCatalog.Resource resource(SolumVfxResourceCatalog.SampleChannels channels,
        SolumVfxResourceCatalog.ColorSpace space,SolumVfxResourceCatalog.Type type) {
    return new SolumVfxResourceCatalog.Resource("source.texture",type,"source.npy",true,1,
        SolumVfxResourceCatalog.MaterialPath.NONE,space,SolumVfxResourceCatalog.AlphaSemantic.NONE,
        SolumVfxResourceCatalog.Wrap.CLAMP,4,4,128,
        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",0,0,
        SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP,channels);
}
public static void main(String[] args) {
    SolumVfxResourceCatalog.SampleChannels identity=SolumVfxResourceCatalog.SampleChannels.IDENTITY;
    SolumVfxResourceCatalog.SampleChannels gray=SolumVfxResourceCatalog.SampleChannels.GRAY_RGB_ONE;
    SolumVfxResourceCatalog.ColorSpace linear=SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA;
    SolumVfxResourceCatalog.Resource red=resource(identity,linear,SolumVfxResourceCatalog.Type.TEXTURE);
    SolumVfxResourceCatalog.Resource rgb=resource(gray,linear,SolumVfxResourceCatalog.Type.TEXTURE);
    if(red.samePayload(rgb)||rgb.samePayload(red))throw new AssertionError("swizzle alias");
    if(!rgb.samePayload(resource(gray,linear,SolumVfxResourceCatalog.Type.MASK)))
        throw new AssertionError("same GPU texture cannot be shared with a mask");
    if(red.samePayload(resource(identity,SolumVfxResourceCatalog.ColorSpace.SRGB_COLOR,
            SolumVfxResourceCatalog.Type.TEXTURE)))throw new AssertionError("color-space alias");
    for(SolumVfxResourceCatalog.Type type:new SolumVfxResourceCatalog.Type[]{
            SolumVfxResourceCatalog.Type.MATERIAL,SolumVfxResourceCatalog.Type.MESH}) {
        try {resource(gray,linear,type);throw new AssertionError("nontexture swizzle admitted");}
        catch(IllegalArgumentException expected) {}
    }
    try {resource(gray,SolumVfxResourceCatalog.ColorSpace.SRGB_COLOR,SolumVfxResourceCatalog.Type.TEXTURE);
        throw new AssertionError("unverified sRGB swizzle admitted");}
    catch(IllegalArgumentException expected) {}
}}
'''
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-texture-channels-') as temporary:
            root=Path(temporary);path=root/'TextureChannelsTest.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-d',str(root),str(path)],capture_output=True,text=True,timeout=45)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root),'com.solum.engine.vfx.TextureChannelsTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)

    def test_texture_decode_policy_is_shared_straight_and_not_in_frame_loop(self):
        repo=Path(__file__).resolve().parents[3]
        src=repo/'apps/engine/src/main/java/com/solum/engine/vfx'
        resources=(src/'SolumVfxHeroResources.java').read_text()
        self.assertIn('options.inPremultiplied=false;',resources)
        self.assertIn('BitmapFactory.decodeByteArray(encoded,0,encoded.length,options)',resources)
        self.assertIn('SOLUM_VFX_TEXTURE_DECODE_RECEIPTS',resources)
        for name in ('SolumFilamentHeroVfxPresenter.java','SolumFilamentVfxBackend.java'):
            code=(src/name).read_text()
            self.assertIn('SolumVfxHeroResources.decodeTextureBitmap(encoded,',code)
            self.assertNotIn('BitmapFactory.decodeByteArray',code)

    def test_geometry_receipt_reads_actual_upload_without_mutation(self):
        code='''package com.solum.engine.vfx;
import java.nio.*;
public class GeometryReceiptTest {
public static void main(String[] args){
FloatBuffer v=FloatBuffer.allocate(3*25);IntBuffer i=IntBuffer.allocate(3);
SolumVfxIndexedMeshBatch b=new SolumVfxIndexedMeshBatch(v,i,3,3);
float[] mesh={0,0,0,0,0,0,1,0, 1,0,0,0,0,0,1,0, 0,1,1,0,0,0,1,0};
b.appendIndexed(3,3,mesh,new short[]{0,1,2},null,1,2,3,2,0,0,0,3,0,0,0,4,1,1,1,1,0,0,0,0,0,0,0,1);
int vp=v.position(),ip=i.position();
String receipt=b.diagnosticGeometry(0,3);
if(!receipt.contains("BOUNDS=1.0,2.0,3.0,3.0,5.0,7.0") || !receipt.contains("2,1.0,5.0,7.0"))
throw new AssertionError(receipt);
if(v.position()!=vp || i.position()!=ip)throw new AssertionError("diagnostic mutated upload cursor");
try{b.diagnosticGeometry(1,3);throw new AssertionError("invalid range admitted");}catch(IllegalArgumentException expected){}
}}'''
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-geometry-receipt-') as temporary:
            root=Path(temporary);path=root/'GeometryReceiptTest.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx128m','-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-d',str(root),str(path)],capture_output=True,text=True,timeout=45)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root),'com.solum.engine.vfx.GeometryReceiptTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)

    def test_recorded_indexed_capacity_keeps_legacy_and_source_abi_guards(self):
        code='''package com.solum.engine.vfx;
import java.nio.*;
public class RecordedBatchCapacityTest {
public static void main(String[] args){
int n=263703;FloatBuffer v=FloatBuffer.allocate(n*SolumVfxIndexedMeshBatch.SOURCE_FLOATS_PER_VERTEX);IntBuffer i=IntBuffer.allocate(n);
new SolumVfxIndexedMeshBatch(v,i,n,n,true,true);
try{new SolumVfxIndexedMeshBatch(v,i,n,n,true);throw new AssertionError("legacy limit relaxed");}
catch(IllegalArgumentException expected){}
try{new SolumVfxIndexedMeshBatch(v,i,n,n,false,true);throw new AssertionError("legacy ABI admitted");}
catch(IllegalArgumentException expected){}
try{new SolumVfxIndexedMeshBatch(v,i,393217,393217,true,true);throw new AssertionError("recorded cap relaxed");}
catch(IllegalArgumentException expected){}
try{new SolumVfxIndexedMeshBatch(FloatBuffer.allocate(117),IntBuffer.allocate(3),4,3,true,true);
throw new AssertionError("undersized upload admitted");}catch(IllegalArgumentException expected){}
}}'''
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-recorded-capacity-') as temporary:
            root=Path(temporary);path=root/'RecordedBatchCapacityTest.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx128m','-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-d',str(root),str(path)],capture_output=True,text=True,timeout=45)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root),'com.solum.engine.vfx.RecordedBatchCapacityTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)

    def test_prepared_source_material_admission_is_scoped_and_reversible(self):
        code='''package com.solum.engine.vfx;
import com.solum.engine.vfx.SolumVfxSystem.*;
public class PreparedMaterialTest {
static MaterialDefinition material(String id){return new MaterialDefinition(id,1,
SolumVfxColorSource.constant(1,1,1,1),SolumVfxParameterSource.constant(1),SolumVfxParameterSource.constant(1),
BlendMode.MASKED,DepthBehavior.TEST_AND_WRITE,"none",1,1,SolumVfxParameterSource.constant(0),
"none",false,false,false,false,false);}
public static void main(String[] args){
String hash="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
MaterialDefinition m=material("prepared.test");
if(SolumVfxResourceCatalog.materialExecutable(m))throw new AssertionError("unbound program");
SolumVfxResourceCatalog.Resource r=new SolumVfxResourceCatalog.Resource(m.id,
SolumVfxResourceCatalog.Type.MATERIAL,"source.filamat",true,1,
SolumVfxResourceCatalog.MaterialPath.PREPARED_SOURCE,SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA,
SolumVfxResourceCatalog.AlphaSemantic.NONE,SolumVfxResourceCatalog.Wrap.CLAMP,0,0,32,hash,0,0);
SolumVfxResourceCatalog.ImportedScope scope=SolumVfxResourceCatalog.installImported(new SolumVfxResourceCatalog.Resource[]{r});
try{if(!SolumVfxResourceCatalog.materialExecutable(m))throw new AssertionError("verified program rejected");
if(SolumVfxResourceCatalog.preparedSourceMaterial(material("other"))!=null)throw new AssertionError("wrong identity");}
finally{scope.close();}
if(SolumVfxResourceCatalog.materialExecutable(m))throw new AssertionError("stale resource admitted");
}}
'''
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-prepared-material-') as temporary:
            root=Path(temporary);path=root/'PreparedMaterialTest.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-d',str(root),str(path)],capture_output=True,text=True,timeout=45)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root),'com.solum.engine.vfx.PreparedMaterialTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)

    def test_source_mesh_camera_plane_composes_rotation_and_local_owner(self):
        code='''package com.solum.engine.vfx;
public class SourceFacingTest {
static void near(float a,float b){if(Math.abs(a-b)>1e-5)throw new AssertionError(a+" != "+b);}
static float[] identity(){return new float[]{1,0,0,0,1,0,0,0,1};}
public static void main(String[] args){
float[] r=identity();SolumVfxMeshFacing.cameraPlane(r,0,0,-1,0,1,0,null,false);
float[] want={-1,0,0,0,1,0,0,0,-1};for(int i=0;i<9;i++)near(r[i],want[i]);
// Rolled camera: source up must follow the camera, not global Y.
r=identity();SolumVfxMeshFacing.cameraPlane(r,0,0,-1,1,0,0,null,false);
float[] rolled={0,1,0,1,0,0,0,0,-1};for(int i=0;i<9;i++)near(r[i],rolled[i]);
// Particle's canonical 90-degree Z rotation must be composed, not replaced.
r=new float[]{0,1,0,-1,0,0,0,0,1};SolumVfxMeshFacing.cameraPlane(r,0,0,-1,0,1,0,null,false);
float[] composed={0,1,0,1,0,0,0,0,-1};for(int i=0;i<9;i++)near(r[i],composed[i]);
SolumVfxSpacePose p=new SolumVfxSpacePose("owner",1,SolumVfxSpacePose.Availability.LIVE,
0,0,0,0,0,-1,0,1,0,1,0,0);
r=identity();SolumVfxMeshFacing.cameraPlane(r,0,0,-1,0,1,0,p,true);
for(int a=0;a<3;a++){int i=a*3;float x=r[i],y=r[i+1],z=r[i+2];
near(p.rightX*x+p.upX*y+p.forwardX*z,want[i]);
near(p.rightY*x+p.upY*y+p.forwardY*z,want[i+1]);
near(p.rightZ*x+p.upZ*y+p.forwardZ*z,want[i+2]);}
try{SolumVfxMeshFacing.cameraPlane(identity(),0,0,-1,0,0,-1,null,false);throw new AssertionError("collinear up");}
catch(IllegalStateException expected){}
try{SolumVfxMeshFacing.cameraPlane(identity(),0,0,-1,Float.NaN,1,0,null,false);throw new AssertionError("unbound up");}
catch(IllegalStateException expected){}
}}'''
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-source-facing-') as temporary:
            root=Path(temporary);path=root/'SourceFacingTest.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-d',str(root),str(path)],capture_output=True,text=True,timeout=45)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root),'com.solum.engine.vfx.SourceFacingTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)

    def test_current_source_quad_preserves_geometry_and_material_in_one_stream(self):
        code='''package com.solum.engine.vfx;
import java.nio.*;
public class CurrentSourceQuadTest {public static void main(String[] args){
FloatBuffer original=FloatBuffer.allocate(68);
for(int i=0;i<68;i++)original.put(i+.125f);
int stride=SolumVfxIndexedMeshBatch.SOURCE_FLOATS_PER_VERTEX;
FloatBuffer stream=FloatBuffer.allocate(4*stride);IntBuffer indices=IntBuffer.allocate(6);
SolumVfxIndexedMeshBatch batch=new SolumVfxIndexedMeshBatch(stream,indices,4,6,true);
float[] material=new float[18];for(int i=0;i<17;i++)material[i]=i+.5f;material[17]=15;
if(batch.appendCurrentSourceQuad(original,0,material)!=0)throw new AssertionError("append");
for(int v=0;v<4;v++){
for(int c=0;c<17;c++)if(stream.get(v*stride+c)!=original.get(v*17+c))throw new AssertionError("geometry/UV/color/tangent");
for(int c=0;c<18;c++)if(stream.get(v*stride+21+c)!=material[c])throw new AssertionError("bank metadata");
for(int c=39;c<42;c++)if(stream.get(v*stride+c)!=0)throw new AssertionError("sprite advertised mesh local producer");}
int[] expected={0,1,2,2,3,0};for(int i=0;i<6;i++)if(indices.get(i)!=expected[i])throw new AssertionError("topology");
if(original.position()!=68 || batch.appendCurrentSourceQuad(original,0,material)!=-1
||stream.position()!=4*stride ||indices.position()!=6)throw new AssertionError("borrow/capacity mutation");
batch.reset();original.put(12,Float.NaN);
try{batch.appendCurrentSourceQuad(original,0,material);throw new AssertionError("nonfinite admitted");}
catch(IllegalArgumentException expectedFailure){}
if(stream.position()!=0||indices.position()!=0)throw new AssertionError("partial failed append");
original.put(12,12.125f);
float[] ribbon=new float[72];
for(int v=0;v<4;v++){for(int c=0;c<17;c++)ribbon[v*18+c]=v*100+c+.25f;ribbon[v*18+17]=v;}
if(batch.appendCurrentSourceRibbonQuad(original,0,ribbon)!=0)throw new AssertionError("ribbon append");
for(int v=0;v<4;v++)for(int c=0;c<18;c++)
if(stream.get(v*stride+21+c)!=ribbon[v*18+c])throw new AssertionError("ribbon endpoints collapsed");
if(original.position()!=68)throw new AssertionError("ribbon mutated producer");
batch.reset();ribbon[71]=16;
try{batch.appendCurrentSourceRibbonQuad(original,0,ribbon);throw new AssertionError("invalid endpoint mask accepted");}
catch(IllegalArgumentException expectedFailure){}
if(stream.position()!=0||indices.position()!=0)throw new AssertionError("partial ribbon append");
}}'''
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-source-quad-') as temporary:
            root=Path(temporary);path=root/'CurrentSourceQuadTest.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx256m','-sourcepath',
                str(repo/'apps/engine/src/main/java'),'-d',str(root),str(path)],
                capture_output=True,text=True,timeout=45)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root),
                'com.solum.engine.vfx.CurrentSourceQuadTest'],capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)
    def test_source_indexed_material_stream_packing_preserves_legacy_abi(self):
        code='''package com.solum.engine.vfx;
import java.nio.*;
public class SourceIndexedMaterialTest{public static void main(String[]a){
int stride=SolumVfxIndexedMeshBatch.SOURCE_FLOATS_PER_VERTEX;
FloatBuffer out=FloatBuffer.allocate(3*stride);IntBuffer indices=IntBuffer.allocate(3);
SolumVfxIndexedMeshBatch batch=new SolumVfxIndexedMeshBatch(out,indices,3,3,true);
float[] mesh=new float[3*SolumVfxIndexedMesh.COMPONENTS];short[] topology={0,1,2};
float[] material=new float[18];for(int i=0;i<17;i++)material[i]=i+.25f;material[17]=15;
if(batch.appendIndexedSourceMaterial(3,3,mesh,topology,null,
1,2,3,1,0,0,0,1,0,0,0,1,1,1,1,1,0,0,0,0,0,0,0,1,material)!=0)
throw new AssertionError("source append");
if(out.position()!=3*stride||batch.vertexCount()!=3||batch.indexCount()!=3)
throw new AssertionError("source stride/counters");
for(int v=0;v<3;v++){
if(out.get(v*stride)!=1||out.get(v*stride+1)!=2||out.get(v*stride+2)!=3)
throw new AssertionError("geometry changed");
for(int c=0;c<18;c++)if(out.get(v*stride+21+c)!=material[c])
throw new AssertionError("material offset/channel "+v+":"+c);}
int before=out.position();String diagnostic=batch.diagnosticGeometry(0,3);
if(!diagnostic.contains("MATERIAL_LAYOUT=UV0_COLOR_CUSTOM1_TO7")||out.position()!=before)
throw new AssertionError("material diagnostic/cursor");
String records=diagnostic.split(" MATERIAL_SAMPLES=",2)[1];
String[] record=records.split(";")[0].split(",");
if(record.length!=32)throw new AssertionError("material diagnostic width "+record.length);
for(int c=0;c<18;c++)if(Float.parseFloat(record[11+c])!=material[c])
throw new AssertionError("material diagnostic channel "+c);
// Changing the packed buffer must change the receipt (not a cached input).
out.put(21,123);String changed=batch.diagnosticGeometry(0,3);
if(!changed.contains(",123.0,"))throw new AssertionError("not actual upload receipt");out.put(21,material[0]);
int position=out.position();material[17]=1.5f;
try{batch.appendIndexedSourceMaterial(3,3,mesh,topology,null,
1,2,3,1,0,0,0,1,0,0,0,1,1,1,1,1,0,0,0,0,0,0,0,1,material);
throw new AssertionError("fractional mask accepted");}catch(IllegalArgumentException expected){}
if(out.position()!=position||batch.vertexCount()!=3)throw new AssertionError("partial invalid append");
FloatBuffer legacy=FloatBuffer.allocate(75);SolumVfxIndexedMeshBatch old=
new SolumVfxIndexedMeshBatch(legacy,IntBuffer.allocate(3),3,3);material[17]=15;
try{old.appendIndexedSourceMaterial(3,3,mesh,topology,null,
1,2,3,1,0,0,0,1,0,0,0,1,1,1,1,1,0,0,0,0,0,0,0,1,material);
throw new AssertionError("legacy ABI accepted source material");}catch(IllegalArgumentException expected){}
if(legacy.position()!=0)throw new AssertionError("legacy buffer mutated");
old.appendIndexedDynamic(3,3,mesh,topology,null,
1,2,3,1,0,0,0,1,0,0,0,1,1,1,1,1,0,0,0,0,0,0,0,1,2,3,4,5);
if(legacy.position()!=75||legacy.get(21)!=2||legacy.get(24)!=5)
throw new AssertionError("legacy bank0 ABI changed");
}}'''
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-source-indexed-material-') as d:
            root=Path(d);path=root/'SourceIndexedMaterialTest.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-d',str(root),str(path)],capture_output=True,text=True,timeout=45)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root),'com.solum.engine.vfx.SourceIndexedMaterialTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)

    def test_material_binding_validity_is_not_particle_field_presence(self):
        builder=Builder('ENiagaraSimTarget::CPUSim')
        program=builder.finish({'fields':{'Particles.DynamicMaterialParameter':(2.,3.,4.,5.),
            'Particles.DynamicMaterialParameter1':(6.,7.,8.,9.),'Particles.MaterialRandom':.375},
            'source_identity':'CONTROLLED_BINDING_VALUES',
            'source_sha256':'a'*64,'source_version':None,'context':{'local_space':False}})
        program['update_program']=True
        code='''import com.solum.engine.vfx.SolumVfxBirthProgram.*;
import com.solum.engine.vfx.SolumVfxBirthProgram;
public class SourceMaterialBindingsTest{public static void main(String[]a){
State state=new State();Context c=new Context();c.available=true;c.gpu=false;
c.currentParticleState=state;c.currentStepDeltaSeconds=0;
%s.execute(c,new Workspace(),state);
float[] defaults=new float[17];java.util.Arrays.fill(defaults,1f);defaults[16]=.25f;
float[] host=new float[16];java.util.Arrays.fill(host,11f);float[] out=new float[18];
RendererMaterialBindings bound=new RendererMaterialBindings(1,
new Field[]{Field.DYNAMIC_MATERIAL,null,null,null},Field.MATERIAL_RANDOM,defaults);
bound.write(state,6,host,true,.875f,out);
if(out[0]!=2||out[4]!=11||out[8]!=11||out[12]!=1||out[16]!=.375f||out[17]!=7)
throw new AssertionError("dataset/host/default/random precedence");
RendererMaterialBindings unbound=new RendererMaterialBindings(0,new Field[4],null,defaults);
unbound.write(state,0,null,false,Float.NaN,out);
if(out[0]!=1||out[4]!=1||out[16]!=.25f||out[17]!=0)
throw new AssertionError("particle presence invented validity or random");
for(int mask=0;mask<16;mask++){unbound.write(state,mask,host,true,.75f,out);
if(out[17]!=mask||out[16]!=.75f)throw new AssertionError("host mask/random");
for(int bank=0;bank<4;bank++)if(out[bank*4]!=((mask&(1<<bank))!=0?11:1))
throw new AssertionError("independent bank fallback");}
java.util.Arrays.fill(out,123f);
try{bound.write(new State(),0,null,false,0,out);throw new AssertionError("missing bound data accepted");}
catch(IllegalArgumentException expected){}
for(float value:out)if(value!=123f)throw new AssertionError("partial output on reject");
host[4]=Float.NaN;
try{unbound.write(state,2,host,false,0,out);throw new AssertionError("bad host data accepted");}
catch(IllegalArgumentException expected){}
for(float value:out)if(value!=123f)throw new AssertionError("partial host output");
try{new RendererMaterialBindings(1,new Field[]{Field.AGE,null,null,null},null,defaults);
throw new AssertionError("scalar bank admitted");}catch(IllegalArgumentException expected){}
}}'''%java_program(program)
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-source-material-') as d:
            root=Path(d);path=root/'SourceMaterialBindingsTest.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-d',str(root),str(path)],capture_output=True,text=True,timeout=45)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root),'SourceMaterialBindingsTest'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)

    def test_prepared_material_requires_attributes_in_actual_selected_stream(self):
        code='''package com.solum.engine.vfx;
import java.util.EnumSet;
import com.google.android.filament.VertexBuffer.VertexAttribute;
public class StreamContractConsumer {public static void main(String[] args){
SolumFilamentHeroVfxPresenter.requirePreparedVertexAttributes(EnumSet.of(
VertexAttribute.POSITION,VertexAttribute.COLOR,VertexAttribute.UV0,VertexAttribute.UV1,
VertexAttribute.TANGENTS,VertexAttribute.CUSTOM0),false,"source_sprite");
SolumFilamentHeroVfxPresenter.requirePreparedVertexAttributes(EnumSet.of(
VertexAttribute.CUSTOM1,VertexAttribute.CUSTOM2),true,"source_indexed_mesh");
SolumFilamentHeroVfxPresenter.requirePreparedVertexAttributes(EnumSet.of(
VertexAttribute.CUSTOM3,VertexAttribute.CUSTOM4,VertexAttribute.CUSTOM5,VertexAttribute.CUSTOM6),
true,"source_indexed_extended",true);
try{SolumFilamentHeroVfxPresenter.requirePreparedVertexAttributes(EnumSet.of(VertexAttribute.CUSTOM6),
false,"quad_extended",true);throw new AssertionError("quad missing stream accepted");}
catch(IllegalStateException expected){}
SolumFilamentHeroVfxPresenter.SourceMaterialHostInputs host=new SolumFilamentHeroVfxPresenter.SourceMaterialHostInputs();
SolumVfxBirthProgram.RendererMaterialBindings binding=new SolumVfxBirthProgram.RendererMaterialBindings(
0,new SolumVfxBirthProgram.Field[4],null,new float[17]);
float[] output=new float[18];
host.publish(7,9,0,null,false,0);host.write(7,9,binding,null,output);
if(!host.matches(7,9)||host.matches(8,9)||host.matches(7,10))throw new AssertionError("host reuse identity wrong");
for(int owner:new int[]{7,8})try{host.write(owner,10,binding,null,output);
throw new AssertionError("stale host publication accepted");}catch(IllegalStateException expected){}
try{host.write(8,9,binding,null,output);throw new AssertionError("wrong owner accepted");}
catch(IllegalStateException expected){}
host.invalidate();try{host.write(7,9,binding,null,output);throw new AssertionError("invalid host accepted");}
catch(IllegalStateException expected){}
host.publish(7,9,0,null,true,.7f);host.write(7,9,binding,null,output);
if(output[16]!=.7f)throw new AssertionError("source host random lost");
try{host.writeMesh(7,9,binding,null,output);throw new AssertionError("mesh unsupported host random accepted");}
catch(IllegalStateException expected){}
for(boolean indexed:new boolean[]{false,true}){
VertexAttribute missing=indexed?VertexAttribute.CUSTOM3:VertexAttribute.CUSTOM2;
try{SolumFilamentHeroVfxPresenter.requirePreparedVertexAttributes(
EnumSet.of(missing),indexed,"source");throw new AssertionError("missing stream accepted");}
catch(IllegalStateException expected){
if(!expected.getMessage().contains("PREPARED_MATERIAL_STREAM_ATTRIBUTE_MISSING")
||!expected.getMessage().contains("REJECT_BEFORE_DRAW"))throw new AssertionError(expected);}
}
}}'''
        repo=Path(__file__).resolve().parents[3]
        jars=[repo/'_work/device_twin_java_prereq'/part/'classes.jar'
              for part in ('filament','utils','gltfio')]
        android=Path('/data/data/com.termux/files/home/android-sdk/android.jar')
        cp=':'.join(map(str,[android,repo/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes',*jars]))
        # The current presenter uses the accepted fork's distortion API. The
        # prerequisite jar predates it; compile the real current wrapper, as
        # run_vfx_distortion_control.sh does, not a fabricated method stub.
        material_instance=repo/'_work/filament_v1714_patchcheck/android/filament-android/src/main/java/com/google/android/filament/MaterialInstance.java'
        view=material_instance.with_name('View.java')
        self.assertIn('enableSolumSourceDistortionRole',material_instance.read_text())
        annotations=sorted((repo/'tools/device_reality_lab/probes/androidx_annotations').glob('*.java'))
        with tempfile.TemporaryDirectory(prefix='solum-material-stream-') as d:
            root=Path(d);path=root/'StreamContractConsumer.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx256m','-cp',cp,'-sourcepath',
                str(repo/'apps/engine/src/main/java'),'-d',str(root),
                str(repo/'apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java'),
                str(repo/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java'),
                str(repo/'apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxBackend.java'),
                str(repo/'tools/device_reality_lab/probes/SolumVfxImportedLayerProof.java'),
                *map(str,annotations),str(material_instance),str(view),str(path)],
                capture_output=True,text=True,timeout=45)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root)+':'+cp,
                'com.solum.engine.vfx.StreamContractConsumer'],capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)

    def test_source_atlas_grid_does_not_choose_blend_and_never_silently_clamps(self):
        code='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxSystem.*;
public class AtlasPolicyConsumer {public static void main(String[] args){
MaterialDefinition original=new MaterialDefinition("source",1,
SolumVfxColorSource.constant(1,1,1,1),SolumVfxParameterSource.constant(2),
SolumVfxParameterSource.constant(1),BlendMode.ADDITIVE,DepthBehavior.TEST_NO_WRITE,
"original_texture",8,8,SolumVfxParameterSource.constant(0),"none",false,false,false,false,false);
MaterialDefinition noBlend=original.withSourceSpriteAtlas(8,8,false);
if(noBlend.atlasPlayback!=AtlasPlayback.STATIC||noBlend.flipbookColumns!=8)
throw new AssertionError("grid invented blend");
MaterialDefinition blend=noBlend.withSourceSpriteAtlas(1,1,true);
if(blend.atlasPlayback!=AtlasPlayback.ANIMATED||blend.flipbookColumns!=1)
throw new AssertionError("single cell suppressed source blend");
if(blend.color!=original.color||blend.opacity!=original.opacity||blend.emissive!=original.emissive
||!blend.textureId.equals(original.textureId)||blend.features!=original.features)
throw new AssertionError("material inputs changed");
if(blend.withSourceSpriteAtlas(1,1,true)!=blend)throw new AssertionError("unchanged policy allocates");
for(double bad:new double[]{0,-1,1.5,17,Double.NaN,Double.POSITIVE_INFINITY}){
try{original.withSourceSpriteAtlas(bad,8,false);throw new AssertionError("bad grid accepted");}
catch(IllegalArgumentException expected){}
try{original.withSourceSpriteAtlas(8,bad,false);throw new AssertionError("bad row accepted");}
catch(IllegalArgumentException expected){}
}
}}'''
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-atlas-policy-') as d:
            root=Path(d);path=root/'AtlasPolicyConsumer.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx256m','-sourcepath',
                str(repo/'apps/engine/src/main/java'),'-d',str(root),str(path)],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root),'AtlasPolicyConsumer'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)

    def test_subimage_source_attribute_preserves_last_mask_bit_and_no_clamp(self):
        statements=[]
        for index in (0.,5.25,24.25,25.25):
            b=Builder('ENiagaraSimTarget::CPUSim')
            p=b.finish(dict(fields={'Particles.SubImageIndex':b.ref(index)},
                source_identity='CONTROLLED_SUBIMAGE',source_sha256='0'*64,
                source_version=None,context={'local_space':False}))
            p['update_program']=True
            statements.append('p=%s;p.execute(c,new Workspace(),s);'
                'if(!s.has(Field.SUB_IMAGE_INDEX)||s.spriteSubImageIndex()!=%sf)'
                'throw new AssertionError("source index lost");'
                'copy.copyFrom(s);if(copy.spriteSubImageIndex()!=%sf)'
                'throw new AssertionError("copy lost bit63");'
                %(java_program(p),index,index))
        for index in (-.25,1048576.):
            b=Builder('ENiagaraSimTarget::CPUSim')
            p=b.finish(dict(fields={'Particles.SubImageIndex':b.ref(index)},
                source_identity='CONTROLLED_SUBIMAGE_DOMAIN',source_sha256='0'*64,
                source_version=None,context={'local_space':False}))
            p['update_program']=True
            statements.append('p=%s;p.execute(c,new Workspace(),s);'
                'try{s.spriteSubImageIndex();throw new AssertionError("unsupported index accepted");}'
                'catch(IllegalArgumentException expected){'
                'if(!expected.getMessage().contains("SPRITE_SUBIMAGE_INDEX_DOMAIN_UNSUPPORTED"))'
                'throw new AssertionError(expected);}'%java_program(p))
        code='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class SubimageConsumer {public static void main(String[] args){
if(Field.values().length<64||Field.values().length>256||Field.SUB_IMAGE_INDEX.ordinal()!=63)
throw new AssertionError("mask layout changed");
State s=new State(),copy=new State();
if(s.spriteSubImageIndex()!=0)throw new AssertionError("missing-reader fallback");
Context c=new Context();c.available=true;c.currentParticleState=s;
SolumVfxBirthProgram p;%s
}}'''%'\n'.join(statements)
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-subimage-consumer-') as d:
            root=Path(d);path=root/'SubimageConsumer.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx256m','-sourcepath',
                str(repo/'apps/engine/src/main/java'),'-d',str(root),str(path)],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root),'SubimageConsumer'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)

    def test_signed_size_is_absolute_geometry_without_mutating_source_state(self):
        programs=[]
        for size in ((100.,200.),(-100.,200.),(100.,-200.),(-100.,-200.),(0.,0.)):
            b=Builder('ENiagaraSimTarget::CPUSim')
            p=b.finish(dict(fields={'Particles.SpriteSize':b.ref(size)},
                source_identity='CONTROLLED_SIGNED_SPRITE_SIZE',source_sha256='0'*64,
                source_version=None,context={'local_space':False}))
            p['update_program']=True
            programs.append('p=%s;p.execute(c,new Workspace(),s);'
                'if(s.spriteHalfExtentMeters(0)!=%sf||s.spriteHalfExtentMeters(1)!=%sf)'
                'throw new AssertionError("absolute extent");'
                'if(s.get(Field.SPRITE_SIZE,0)!=%sf||s.get(Field.SPRITE_SIZE,1)!=%sf)'
                'throw new AssertionError("source mutated");'
                %(java_program(p),abs(size[0])*.005,abs(size[1])*.005,size[0],size[1]))
        code='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class SpriteConsumer {public static void main(String[] args){
Context c=new Context();c.available=true;State s=new State();c.currentParticleState=s;
SolumVfxBirthProgram p;%s
try{s.spriteHalfExtentMeters(2);throw new AssertionError("axis accepted");}
catch(IllegalArgumentException expected){} }}'''%'\n'.join(programs)
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-sprite-consumer-') as d:
            root=Path(d);path=root/'SpriteConsumer.java';path.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx256m','-sourcepath',
                str(repo/'apps/engine/src/main/java'),'-d',str(root),str(path)],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run(['java','-Xmx128m','-cp',str(root),'SpriteConsumer'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(ran.returncode,0,ran.stderr)
