"""Compile three existing review projects through Graph into the SAME native proof.

This is a bounded execution fixture, not a new renderer or final effect tuning.
Original projects remain immutable; graph sources and derived document hashes
are retained for independently matching existing GPU runner receipts.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
try:
    from .vfx_graph import SCHEMA, loads
    from .vfx_graph_session import GraphSession
except ImportError:
    from vfx_graph import SCHEMA, loads
    from vfx_graph_session import GraphSession


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(projects,capture):
    """Bind compiled graph identity to independently admitted native captures.

    This verifies snapshot execution, NOT interactive live updates, particle parity,
    image contribution of every layer, performance or final artistic quality.
    """
    projects=Path(projects).resolve(strict=True);capture=Path(capture).resolve(strict=True)
    run=json.loads((capture/'run_receipt.json').read_text())
    proof=json.loads((capture/'project_gpu_receipt.json').read_text())
    manifest=json.loads((projects/'examples.json').read_text())
    if (run.get('status')!='STUDIO_SPATIAL_REVIEW_CAPTURED' or not run.get('gpu_executed')
            or proof.get('status')!='STUDIO_SPATIAL_REVIEW_CAPTURED' or proof.get('restore_changed_pixels')!=0
            or sha(capture/'project_gpu_receipt.json')!=run.get('proof_sha256')):
        raise ValueError('GRAPH_NATIVE_CAPTURE_NOT_ACCEPTED')
    admitted=run['studio_inputs_sha256'];outputs=run['captures_sha256']
    rows=[]
    for example in manifest['examples']:
        name=example['id'];root=projects/name;metadata=example['graph']
        document=root/'effect.svfx';graph_file=root/metadata['file']
        if (sha(document)!=metadata['derived_document_sha256'] or sha(document)!=example['document_sha256']
                or sha(graph_file)!=metadata['sha256']):raise ValueError('GRAPH_DERIVED_INPUT_CHANGED')
        for file in (document,graph_file):
            if admitted.get(str(file))!=sha(file):raise ValueError('GRAPH_INPUT_NOT_ADMITTED_BY_GPU_RUNNER')
        graph=loads(graph_file.read_text());session=GraphSession(root,graph)
        if (session.compiled()['document'].encode()!=document.read_bytes()
                or session.state()['graph_sha256']!=metadata['graph_sha256']):
            raise ValueError('GRAPH_RECOMPILE_MISMATCH')
        captures=[r for r in proof['examples'] if r['id']==name]
        if len(captures)!=3 or {r['view'] for r in captures}!={'FRONT','SIDE','BACK'}:
            raise ValueError('GRAPH_NATIVE_VIEWS_INCOMPLETE')
        images={}
        for frame in captures:
            filename=frame['capture_id']+'.png'
            if frame['native_assignments']<=0 or outputs.get(filename)!=sha(capture/filename):
                raise ValueError('GRAPH_NATIVE_BINDING_OR_CAPTURE_CHANGED')
            images[frame['view']]=dict(file=filename,sha256=outputs[filename])
        observed=[r for r in run['example_layer_coverage'] if r['example']==name and r['execution_status']=='OBSERVED']
        if not observed:raise ValueError('GRAPH_NATIVE_NO_OBSERVED_LAYERS')
        rows.append(dict(id=name,graph_sha256=metadata['graph_sha256'],document_sha256=sha(document),
            images=images,observed_layers=sorted({r['id'] for r in observed}),
            status='GRAPH_NATIVE_SNAPSHOT_EXECUTION_PROVEN'))
    return dict(schema='solum.vfx.graph-native-proof/v1',status='GRAPH_NATIVE_SNAPSHOT_EXECUTION_PROVEN',
        projects=str(projects),native_run=str(capture),examples=rows,
        gpu_run_receipt_sha256=sha(capture/'run_receipt.json'),
        compiled_artifact_sha256=run['compiled_artifact_sha256'],native_sha256=run['native_sha256'],
        restore_changed_pixels=0,live_editing='NOT_CONNECTED',visual_quality='PROTOTYPE_NOT_ACCEPTED',
        performance='NOT_MEASURED')


def prepare(source,output):
    source=Path(source).resolve(strict=True);output=Path(output).absolute()
    if output.exists() or output.is_symlink():raise FileExistsError('GRAPH_FIXTURE_OUTPUT_EXISTS')
    if source in output.resolve().parents:raise ValueError('GRAPH_FIXTURE_INSIDE_SOURCE')
    files=list(source.rglob('*'))
    if len(files)>128 or any(p.is_symlink() for p in files):raise ValueError('GRAPH_FIXTURE_FILE_BUDGET')
    files=[p for p in files if p.is_file()]
    if sum(p.stat().st_size for p in files)>16*1024*1024:raise ValueError('GRAPH_FIXTURE_BYTE_BUDGET')
    hashes={p:sha(p) for p in files}
    manifest=json.loads((source/'examples.json').read_text())
    if manifest.get('schema')!='solum.vfx.studio-review/v2' or [r['id'] for r in manifest['examples']]!=['smoke','fire','slash']:
        raise ValueError('GRAPH_FIXTURE_THREE_REVIEW_PROJECTS_REQUIRED')
    output.parent.mkdir(parents=True,exist_ok=True)
    staging=Path(tempfile.mkdtemp(prefix='.studio-graph-',dir=output.parent))
    try:
        shutil.copytree(source,staging,dirs_exist_ok=True)
        for row in manifest['examples']:
            name=row['id'];root=staging/name
            if sha(root/'effect.svfx')!=row['document_sha256']:raise ValueError('GRAPH_FIXTURE_SOURCE_CHANGED')
            snapshot=root/'graph_input.svfx'
            if snapshot.exists():raise FileExistsError('GRAPH_FIXTURE_SOURCE_COLLISION')
            shutil.copyfile(root/'effect.svfx',snapshot)
            params=dict(file=snapshot.name,sha256=sha(snapshot))
            if row['resource_pack']:
                params['pack']=dict(file=row['resource_pack'],sha256=sha(root/row['resource_pack']))
            # All names below select existing fixture layers, never runtime branches.
            layer={'smoke':'smoke_body','fire':'fire_body','slash':'spatial.arc'}[name]
            graph=dict(schema=SCHEMA,id=name+'.review',output='output',nodes=[
                dict(id='source',kind='Root',params=params),
                dict(id='emitter',kind='Emitter',params=dict(layer=layer)),
                dict(id='amount',kind='Number',params=dict(value=1.2 if name!='slash' else 1.7,
                    unit='unitless' if name=='slash' else 'metres')),
                dict(id='size',kind='MeshScale' if name=='slash' else 'Size',params={}),
                dict(id='output',kind='Output',params={})],links=[
                    {'from':'source.out','to':'emitter.effect'},{'from':'emitter.out','to':'size.emitter'},
                    {'from':'amount.out','to':'size.value'},{'from':'size.out','to':'output.layers'},
                    {'from':'source.out','to':'output.effect'}],
                ui=dict(positions={'source':[30,70],'emitter':[250,70],'amount':[250,300],
                    'size':[480,160],'output':[700,70]}))
            session=GraphSession(root,graph)
            session.save('effect.vfxgraph',session.revision)
            compiled=session.compiled()
            (root/'effect.svfx').write_text(compiled['document'],encoding='utf-8')
            row['document_sha256']=sha(root/'effect.svfx')
            row['graph']=dict(file='effect.vfxgraph',sha256=sha(root/'effect.vfxgraph'),
                source_document_sha256=params['sha256'],derived_document_sha256=row['document_sha256'],
                graph_sha256=session.state()['graph_sha256'],runtime_status='NOT_RUN')
        manifest['graph_fixture']='ALL_THREE_DERIVED_DOCUMENTS_COMPILED_THROUGH_CANONICAL_GRAPH'
        (staging/'examples.json').write_text(json.dumps(manifest,indent=2)+'\n')
        if any(sha(p)!=value for p,value in hashes.items()):raise ValueError('GRAPH_FIXTURE_ORIGINAL_CHANGED')
        if output.exists() or output.is_symlink():raise FileExistsError('GRAPH_FIXTURE_OUTPUT_EXISTS')
        staging.rename(output)
        return dict(status='GRAPH_NATIVE_FIXTURES_PREPARED',runtime_status='NOT_RUN',
            documents={r['id']:r['document_sha256'] for r in manifest['examples']})
    finally:
        if staging.exists():shutil.rmtree(staging)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--verify',action='store_true',help='Verify projects against existing native runner output')
    args=parser.parse_args()
    result=verify(args.source,args.output) if args.verify else prepare(args.source,args.output)
    if args.verify:
        target=args.output/'graph_execution_receipt.json'
        if target.exists():raise FileExistsError('GRAPH_PROOF_OUTPUT_EXISTS')
        target.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
