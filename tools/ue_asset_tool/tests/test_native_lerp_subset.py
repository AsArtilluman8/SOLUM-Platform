"""Pinned float Lerp/added-input subsets; not full typed-op or UE parity."""
import unittest
import tempfile
import subprocess
from pathlib import Path
from ueassettool.module_eval import _operator, _validate_numeric_position_contract
from ueassettool.birth_program import Builder
from test_birth_program import java_program

class NativeLerpSubsetTests(unittest.TestCase):
    def test_minmax_vectors_added_inputs_and_scalar_integer_kind(self):
        args=dict(A=(10.,20.),B=5.,C=(12.,1.),D=(6.,8.))
        self.assertEqual(_operator('Numeric::Min',args),(5.,1.))
        self.assertEqual(_operator('Numeric::Max',args),(12.,20.))
        result=_operator('Numeric::Min',dict(A=2147483647,B=-1,C=3))
        self.assertEqual(result,-1);self.assertIs(type(result),int)
        with self.assertRaisesRegex(ValueError,'MINMAX_SHAPE_INVALID'):
            _operator('Numeric::Min',dict(A=(1.,2.),B=(1.,2.,3.)))
    def test_nominal_position_policies_do_not_treat_all_float3_as_positions(self):
        p='/Script/Niagara.NiagaraPosition';v='/Script/CoreUObject.Vector3f';f='/Script/Niagara.NiagaraFloat'
        _validate_numeric_position_contract('Numeric::Add',[p,v,v],p)
        _validate_numeric_position_contract('Numeric::Subtract',[p,p,v],v)
        _validate_numeric_position_contract('Numeric::Lerp',[p,p,f],p)
        _validate_numeric_position_contract('Numeric::Min',[p,p],p)
        for op,types,out in (('Numeric::Add',[p,p,v],p),('Numeric::Mul',[p,f,f,f],p),
                             ('Numeric::Lerp',[p,v,f],p),('Numeric::Subtract',[p,p,v],p),
                             ('Numeric::Max',[p,v],p)):
            with self.subTest(op=op), self.assertRaises(ValueError):
                _validate_numeric_position_contract(op,types,out)
    def test_added_inputs_fold_in_source_order(self):
        args=dict(A=16.,B=2.,C=2.,D=2.)
        for op,expected in (('Numeric::Add',22.),('Numeric::Subtract',10.),('Numeric::Mul',128.)):
            self.assertEqual(_operator(op,args),expected)
        with self.assertRaisesRegex(ValueError,'ADDED_INPUT_FLOAT_CONTRACT_REQUIRED'):
            _operator('Numeric::Add',dict(A=1,B=2,C=3))
    def test_scalar_vector_and_extrapolation_without_clamp(self):
        for c,expected in ((0.,2.),(.25,3.),(1.,6.),(2.,10.)):
            self.assertEqual(_operator('Numeric::Lerp',dict(A=2.,B=6.,C=c)),expected)
        self.assertEqual(_operator('Numeric::Lerp',dict(A=(0.,2.),B=(4.,6.),C=.25)),(1.,3.))
        self.assertEqual(_operator('Numeric::Lerp',dict(A=(0.,2.),B=(4.,6.),C=(.25,.5))),(1.,4.))

    def test_unknown_integer_and_mismatched_shapes_reject(self):
        with self.assertRaisesRegex(ValueError,'LERP_FLOAT_CONTRACT_REQUIRED'):
            _operator('Numeric::Lerp',dict(A=0,B=4,C=1))
        b=Builder('ENiagaraSimTarget::CPUSim')
        with self.assertRaisesRegex(ValueError,'LERP_SHAPE_INVALID'):
            b.operator('Numeric::Lerp',dict(A=(0.,1.),B=(1.,2.,3.),C=.5))

    def test_float_lerp_runs_existing_java_executor(self):
        b=Builder('ENiagaraSimTarget::CPUSim')
        a=b.ref((0.,2.));result=b.operator('Numeric::Lerp',dict(A=a,B=(4.,6.),C=(.25,.5)))
        scalar=b.emit('COMPONENT',(result,),component=1)
        p=b.finish(dict(fields={'Particles.Age':scalar},source_identity='CONTROLLED_FLOAT_LERP',
            source_sha256='0'*64,source_version=None,context={'local_space':False}))
        p['update_program']=True
        additional=[]
        for op,expected in (('Numeric::Add',22.),('Numeric::Subtract',10.),('Numeric::Mul',128.)):
            builder=Builder('ENiagaraSimTarget::CPUSim')
            value=builder.operator(op,dict(A=16.,B=2.,C=2.,D=2.))
            program=builder.finish(dict(fields={'Particles.Age':value},source_identity='CONTROLLED_ADDED_INPUTS',
                source_sha256='0'*64,source_version=None,context={'local_space':False}))
            program['update_program']=True
            additional.append('p=%s;p.execute(c,new Workspace(),s);if(s.get(Field.AGE,0)!=%sf)throw new AssertionError("added input order");'%(java_program(program),expected))
        for op,expected in (('Numeric::Min',1.),('Numeric::Max',20.)):
            builder=Builder('ENiagaraSimTarget::CPUSim')
            vector=builder.operator(op,dict(A=(10.,20.),B=5.,C=(12.,1.),D=(6.,8.)))
            value=builder.emit('COMPONENT',(vector,),component=1)
            program=builder.finish(dict(fields={'Particles.Age':value},source_identity='CONTROLLED_VECTOR_MINMAX',
                source_sha256='0'*64,source_version=None,context={'local_space':False}))
            program['update_program']=True
            additional.append('p=%s;p.execute(c,new Workspace(),s);if(s.get(Field.AGE,0)!=%sf)throw new AssertionError("vector minmax");'%(java_program(program),expected))
        code='''import com.solum.engine.vfx.*;import com.solum.engine.vfx.SolumVfxBirthProgram.*;
public class FloatLerp { public static void main(String[] args){
SolumVfxBirthProgram p=%s;Context c=new Context();c.available=true;
State s=new State();c.currentParticleState=s;p.execute(c,new Workspace(),s);
if(Math.abs(s.get(Field.AGE,0)-4f)>1e-6)throw new AssertionError("float lerp");%s}}
'''%(java_program(p),'\n'.join(additional))
        repo=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory(prefix='solum-float-lerp-') as directory:
            root=Path(directory);source=root/'FloatLerp.java';source.write_text(code)
            compile_result=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(repo/'apps/engine/src/main/java'),'-d',str(root),str(source)],capture_output=True,text=True,timeout=30)
            self.assertEqual(compile_result.returncode,0,compile_result.stderr)
            run=subprocess.run(['java','-Xmx128m','-cp',str(root),'FloatLerp'],capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
