"""Real Java admission against a current targeted jar. Never GPU/art proof."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
from vfx_material_program import compile_program, binding_document
from test_vfx_material_program import surface_fixture, fixture

ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--compiled',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args()
    jar=a.compiled/'classes.jar'
    # Both edited admission owners must be current; stale jars must not PASS.
    import hashlib
    receipt=json.loads((a.compiled/'compile_receipt.json').read_text())
    for name in ('SolumVfxMaterialProgram','SolumFilamentHeroVfxPresenter'):
        p=ROOT/'apps/engine/src/main/java/com/solum/engine/vfx'/(name+'.java')
        assert receipt['inputs_sha256'][str(p)]==hashlib.sha256(p.read_bytes()).hexdigest(),'STALE_ADMISSION_OWNER'
    cases=[]
    with tempfile.TemporaryDirectory(prefix='solum-lit-profile-') as temporary:
        root=Path(temporary)
        subprocess.run(['javac','-J-Xmx64m','-source','8','-target','8','-cp',str(jar),'-d',str(root),
            str(ROOT/'tools/device_reality_lab/probes/SolumVfxNativeLitProfileProof.java')],check=True)
        lit=surface_fixture();unlit=fixture()
        clock=fixture();clock['nodes'].append(dict(id='age',function='ParticleAge',params={},inputs={}))
        clock['outputs']['opacity']=dict(node='age')
        dynamic=fixture();dynamic['nodes'].append(dict(id='custom',function='DynamicParameter',
            params={'default':[0,0,0,1]},inputs={}))
        dynamic['outputs']['color']=dict(node='custom',channels='rgb')
        trilinear=fixture();trilinear['nodes'][2]['params']['filter']='TRILINEAR'
        for name,graph,mask,expected in (
            ('lit_missing_tangent',lit,1,'NATIVE_MESH_LIT_TANGENTS_REQUIRED'),
            ('lit_wrong_port',lit,9,'NATIVE_MESH_LIT_TANGENTS_REQUIRED'),
            ('lit_tangent_bound',lit,17,'PASS'),
            ('unlit_unchanged',unlit,1,'PASS'),
            ('clock_still_rejected',clock,17,'NATIVE_MESH_PROFILE_UNSUPPORTED'),
            ('dynamic_still_rejected',dynamic,17,'NATIVE_MESH_PROFILE_UNSUPPORTED'),
            ('trilinear_profile_admitted',trilinear,1,'PASS')):
            path=root/(name+'.svfxmat')
            path.write_text(binding_document(compile_program(graph),b'HOST_DESCRIPTOR_ONLY_NOT_FILAMAT'))
            result=subprocess.run(['java','-Xmx64m','-cp',os.pathsep.join((str(root),str(jar))),
                'com.solum.engine.vfx.SolumVfxNativeLitProfileProof',str(path),str(mask),expected,
                *(['true'] if name=='trilinear_profile_admitted' else ['false'] if name=='unlit_unchanged' else [])],
                check=True,capture_output=True,text=True)
            cases.append(dict(id=name,status='PASS',output=result.stdout.strip()))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(dict(status='HOST_ADMISSION_PASS',cases=cases,
        gpu_executed=False,visual_acceptance=False),indent=2)+'\n')
    print(json.dumps(dict(status='HOST_ADMISSION_PASS',cases=len(cases))))

if __name__=='__main__':main()
