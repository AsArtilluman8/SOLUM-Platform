"""Five pinned DI signatures through translator and current Java executor.

Controlled numerical contracts, not UE runtime/Mali or imported-effect parity.
"""
import copy
import json
import math
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from ueassettool.birth_program import Builder
from ueassettool.module_eval import evaluate_graph
from ueassettool.curve import NIAGARA_NATIVE_CURVE_CHANNELS
from test_birth_program import java_program

VERSION='5.1.1-23901901 ++UE5+Release-5.1'
CONTRACTS=(
    ('SampleCurve','Curve',1,'/Script/Niagara.NiagaraFloat'),
    ('SampleVector2DCurve','Vector2DCurve',2,'/Script/CoreUObject.Vector2f'),
    ('SampleVectorCurve','VectorCurve',3,'/Script/CoreUObject.Vector3f'),
    ('SampleColorCurve','Vector4Curve',4,'/Script/CoreUObject.LinearColor'),
    ('SampleColorCurve','ColorCurve',4,'/Script/CoreUObject.LinearColor'))

def graph_for(contract):
    function,receiver,width,result_type=contract
    cls='/Script/Niagara.NiagaraDataInterface'+receiver
    def pin(key,name,direction,typ,literal=None):
        return dict(id=key,name=name,direction=direction,type={'object':typ},literal=literal)
    return dict(schema='solum.niagara-versioned-graph-ir/v1',status='STRUCTURAL_IR_ONLY',executable=False,
        nodes=[dict(id=1,kind='NiagaraNodeInput',source_properties={'Input':{'name':'Receiver'}},
                    pins=[pin('r','Receiver','output',cls)]),
               dict(id=2,kind='NiagaraNodeFunctionCall',source_properties={'Signature':{'properties':[
                   dict(name='Name',value=function,decode_status='decoded'),
                   dict(name='bMemberFunction',value=True,decode_status='decoded')]}},
                    pins=[pin('receiver',receiver,'input',cls),pin('x','X','input','/Script/Niagara.NiagaraFloat','0.25'),
                          pin('value','Value','output',result_type)]),
               dict(id=3,kind='NiagaraNodeOutput',pins=[pin('result','Result','input',result_type)])],
        edges=[dict(source_node=1,source_pin='r',target_node=2,target_pin='receiver'),
               dict(source_node=2,source_pin='value',target_node=3,target_pin='result')])

def lower(contract,graph=None):
    b=Builder('ENiagaraSimTarget::CPUSim')
    receiver=dict(schema='solum.native-curve-current-receiver/v1',channels=contract[2],receiver='/Fixture.Curve',
                  source_sha256='0'*64,minimum=0.,inverse=1.,intervals=1)
    result=evaluate_graph(graph or graph_for(contract),{'Receiver':receiver},
        intrinsics={'Solum.SourceEngine':VERSION,'Solum.BirthLowering':b})['Result']
    return b,result

class NativeCurveDimensionTests(unittest.TestCase):
    def test_selected_original_lut_resources_execute_current_lookup_in_one_batch(self):
        """Retained original LUTs, not invented four-key animation curves.

        CPU scalar source Curve.cpp173-184; vector/color use the same
        clamp/trunc/stride/lerp rule per channel. Tolerances cover float vs
        LWC-vector intermediate precision, not a bit-exact UE VM claim.
        Selected invocation/current overrides and GPU dispatch are NOT tested.
        """
        repo=Path(__file__).resolve().parents[3]
        base=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior')
        selection=base/'ultimate_chain_shield/import_pipeline/parent_closure.json'
        catalog=base/'source_native_curve_bindings.json'
        supplied=getattr(self,'selected_lut_inputs',None)
        if supplied is not None:
            native=supplied
            parent={'current_native_curve_catalog':{'rows':[{'lookup_ref':r}
                for r in supplied['lookup_resources']]}}
        else:
            if not selection.is_file() or not catalog.is_file():self.skipTest('Retained donor inputs unavailable')
            self.assertLess(selection.stat().st_size,16*1024*1024)
            parent=json.loads(selection.read_bytes())
            native=json.loads(catalog.read_bytes())
        self.assertEqual(native['source_version'],VERSION)
        refs=sorted({r['lookup_ref'] for r in parent['current_native_curve_catalog']['rows']})
        def f32(x):return struct.unpack('f',struct.pack('f',x))[0]
        records=[];samples=0;errors=[]
        for ref in refs:
            try:
                r=native['lookup_resources'][ref];width=r['channels'];n=r['intervals']
                lo=f32(r['minimum']);inv=f32(r['inverse']);values=[f32(v) for v in r['values']]
                if width not in (1,2,3,4) or len(values)!=width*(n+1) or not 0<=n<=4096:
                    raise ValueError('Invalid original layout')
                indices=[f32(lo+(t/inv if inv else t)) for t in (-.25,0,.125,.333,.5,.875,1,1.25)]
                row=[width,n,lo,inv,len(values),*values,len(indices)]
                for index in indices:
                    # Pinned source CPU NormalizeTime -> clamp -> trunc ->
                    # stride -> lerp. Explicit binary32 domain operations.
                    x=max(0,min(n,f32(f32(f32(index-lo)*inv)*n)))
                    a=int(x);b=min(a+1,n);fraction=f32(x-a)
                    expected=[values[a*width+c]+fraction*(values[b*width+c]-values[a*width+c])
                        for c in range(width)]
                    if not all(math.isfinite(v) for v in [index,*expected]):raise ValueError('Nonfinite source data')
                    row.extend([index,*expected]);samples+=width
                records.append(' '.join(str(v) for v in row))
            except (ValueError,KeyError,TypeError,OverflowError) as error:errors.append((ref,str(error)))
        self.assertEqual(errors,[],'Independent original-resource failures')
        self.assertTrue(records)
        code=r'''import java.util.Scanner;
import java.nio.file.Files;import java.nio.file.Paths;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup;
public class OriginalLutBatch {public static void main(String[]args)throws Exception{
Scanner input=new Scanner(Files.newBufferedReader(Paths.get(args[0])));
input.useLocale(java.util.Locale.ROOT);int failures=0,resources=0,samples=0;
while(input.hasNextInt()){
int width=input.nextInt(),intervals=input.nextInt();float minimum=input.nextFloat(),inverse=input.nextFloat();
int count=input.nextInt();float[] values=new float[count];for(int i=0;i<count;i++)values[i]=input.nextFloat();
NativeLookup lut=new NativeLookup(values,width,minimum,inverse,intervals,
"0000000000000000000000000000000000000000000000000000000000000000");
int times=input.nextInt();for(int t=0;t<times;t++){float index=input.nextFloat();
for(int c=0;c<width;c++){double expected=input.nextDouble();float actual=lut.sample(index,c,false);
if(!Float.isFinite(actual)||Math.abs(actual-expected)>1e-5+2e-6*Math.abs(expected)){
failures++;if(failures<=8)System.err.println("resource="+resources+" channel="+c+" index="+index+" actual="+actual+" expected="+expected);}
samples++;}}resources++;}
input.close();System.out.println("ORIGINAL_LUT_CORE resources="+resources+" samples="+samples+" failures="+failures);
if(failures!=0)throw new AssertionError("Independent numerical mismatches="+failures);
}}
'''
        with tempfile.TemporaryDirectory(prefix='solum-original-lut-') as directory:
            root=Path(directory);source=root/'OriginalLutBatch.java';source.write_text(code)
            data=root/'inputs.txt';data.write_text('\n'.join(records)+'\n')
            compiled=subprocess.run(['javac','-J-Xmx96m','-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            run=subprocess.run(['java','-Xmx64m','-cp',str(root),'OriginalLutBatch',str(data)],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn('resources='+str(len(refs))+' samples='+str(samples)+' failures=0',run.stdout)
            self.selected_lut_result=dict(resources=len(refs),samples=samples,failures=0,
                precision='EDITOR_EXPORT_TEXT_BINARY32_TOLERANCE_NOT_BIT_EXACT_VM',
                absolute_tolerance=1e-5,relative_tolerance=2e-6,
                boundary='HOST_CPU_LOOKUP_CORE_NOT_CURRENT_PARENT_BINDING_OR_GPU_DISPATCH')

    def test_actual_adapter_method_accepts_all_supported_widths_and_keeps_layout_rejects(self):
        repo=Path(__file__).resolve().parents[3]
        code=(repo/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java').read_text()
        start=code.index('    public static SolumCurveAssetV1.NativeLookup nativeCurveLookup(')
        end=code.index('    /** Opt-in residual execution.',start)
        # Compile the actual production method with bounded JSON API fixture
        # objects, not a second copy of its dimension/validation logic.
        fixture='''import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
public class AdapterCurveDimensions {
static class JSONArray {double[] values;JSONArray(double[]v){values=v;}
int length(){return values.length;}double getDouble(int i){return values[i];}}
static class JSONObject {int width;double[] values;JSONObject(int w,double[]v){width=w;values=v;}
int getInt(String s){return s.equals("channels")?width:1;}
double getDouble(String s){return s.equals("minimum")?0:1;}
String getString(String s){return "0000000000000000000000000000000000000000000000000000000000000000";}
JSONArray getJSONArray(String s){return new JSONArray(values);}}
%s
public static void main(String[]args)throws Exception{
for(int width=1;width<=4;width++){double[] v=new double[width*2];
for(int i=0;i<width;i++){v[i]=i;v[width+i]=i+4;}
SolumCurveAssetV1.NativeLookup lut=nativeCurveLookup(new JSONObject(width,v));
for(boolean gpu:new boolean[]{false,true})for(int i=0;i<width;i++)
if(lut.sample(.25f,i,gpu)!=i+1)throw new AssertionError("transport width "+width);
if(!lut.matchesLayout(width,0,1,1))throw new AssertionError("layout lost");}
for(JSONObject invalid:new JSONObject[]{new JSONObject(0,new double[0]),new JSONObject(5,new double[10]),
new JSONObject(2,new double[3]),new JSONObject(2,new double[]{0,0,Double.NaN,1})}){
try{nativeCurveLookup(invalid);throw new AssertionError("invalid payload accepted");}
catch(IllegalArgumentException expected){}}
}}
'''%code[start:end]
        with tempfile.TemporaryDirectory(prefix='solum-adapter-curve-') as directory:
            root=Path(directory);source=root/'AdapterCurveDimensions.java';source.write_text(fixture)
            compiled=subprocess.run(['javac','-J-Xmx96m','-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            executed=subprocess.run(['java','-Xmx64m','-cp',str(root),'AdapterCurveDimensions'],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(executed.returncode,0,executed.stderr)

    def test_all_five_source_signatures_lower_to_matching_width(self):
        self.assertEqual(len(NIAGARA_NATIVE_CURVE_CHANNELS),5)
        for contract in CONTRACTS:
            with self.subTest(receiver=contract[1]):
                b,result=lower(contract)
                self.assertEqual(result.width,contract[2])
                self.assertEqual(b.instructions[-1]['op'],'NATIVE_CURVE')

    def test_shared_name_keeps_distinct_receiver_contract(self):
        bad=graph_for(CONTRACTS[3])
        bad['nodes'][1]['pins'][0]['name']='ColorCurve'
        with self.assertRaisesRegex(ValueError,'NATIVE_CURVE_SIGNATURE_OR_ENGINE_INVALID'):
            lower(CONTRACTS[3],bad)

    def test_wrong_output_type_and_receiver_fail_closed(self):
        for field,value in [('object','/Script/CoreUObject.Vector3f'),('object','/Script/Niagara.NiagaraFloat')]:
            bad=copy.deepcopy(graph_for(CONTRACTS[1]))
            bad['nodes'][1]['pins'][-1]['type'][field]=value
            with self.assertRaisesRegex(ValueError,'NATIVE_CURVE_SIGNATURE_OR_ENGINE_INVALID'):
                lower(CONTRACTS[1],bad)

    def test_five_signatures_execute_current_java_lut_cpu_and_gpu_math(self):
        repo=Path(__file__).resolve().parents[3]
        declarations=[]
        for i,contract in enumerate(CONTRACTS):
            b,result=lower(contract)
            value=result if result.width==1 else b.emit('COMPONENT',(result,),component=result.width-1)
            p=b.finish(dict(fields={'Particles.Age':value},source_identity='CONTROLLED_TYPED_CURVE',
                source_version=None,source_sha256='0'*64,context={'local_space':False}))
            p['update_program']=True
            width=contract[2]
            lut=','.join(str(v)+'f' for v in [*range(width),*(v+4 for v in range(width))])
            declarations.append('''{
SolumVfxBirthProgram p=%s;
NativeLookup lut=new NativeLookup(new float[]{%s},%d,0,1,1,"%s");
Context c=new Context();c.available=true;c.currentCurveResolver=id->id.equals("/Fixture.Curve")?lut:null;
Workspace w=new Workspace();State s=new State();c.currentParticleState=s;p.execute(c,w,s);
if(Math.abs(s.get(Field.AGE,0)-%sf)>1e-6)throw new AssertionError("typed curve %d");
for(boolean gpu:new boolean[]{false,true})
if(Math.abs(lut.sample(.25f,%d,gpu)-%sf)>1e-6)throw new AssertionError("lookup lane");
}'''%(java_program(p),lut,width,'0'*64,width,i,width-1,width))
        code='''import com.solum.engine.vfx.*;
import com.solum.engine.vfx.SolumVfxBirthProgram.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup;
public class CurveDimensions {public static void main(String[] args){%s}}
'''%'\n'.join(declarations)
        with tempfile.TemporaryDirectory(prefix='solum-curve-dimensions-') as directory:
            root=Path(directory);source=root/'CurveDimensions.java';source.write_text(code)
            compiled=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(repo/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            executed=subprocess.run(['java','-Xmx128m','-cp',str(root),'CurveDimensions'],capture_output=True,text=True,timeout=30)
            self.assertEqual(executed.returncode,0,executed.stderr)
