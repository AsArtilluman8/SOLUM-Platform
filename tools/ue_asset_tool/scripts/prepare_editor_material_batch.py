#!/usr/bin/env python3
"""Reuse collected loaded graphs in the existing material compiler, offline."""
import argparse
import hashlib
import json
from pathlib import Path

from ueassettool.editor_material import reflected_material_contract
from ueassettool.errors import UEAssetError
from ueassettool.material_functions import expand_functions
from ueassettool.material_plan import plan_material
from ueassettool.material_kernel import compile_kernel


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collection',type=Path,required=True)
    parser.add_argument('--capture-folder',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--instances',type=Path,nargs='*',default=[])
    parser.add_argument('--target-feature-level',choices=['ES3_1','SM5'])
    parser.add_argument('--source-face-contract',choices=['ue5.1.standard-view-positive-primitive-frontface/v1'])
    parser.add_argument('--matc',type=Path)
    parser.add_argument('--depth-contract',type=Path)
    args=parser.parse_args()
    collection=json.loads(args.collection.read_text())
    shared=collection.get('schema')=='solum.partial-shared-editor-resource-collection/v1'
    if len(args.instances)>(128 if shared else 32):
        raise ValueError('INSTANCE_BATCH_BUDGET')
    prefix='runtime_capture/shared_resources/' if shared else 'runtime_capture/'+args.capture_folder+'/resources/'
    files=sorted(f for f in collection['files'] if f.startswith(prefix) and f.endswith('.editor.json'))
    if shared:
        index_path=Path(collection['source_index'])
        if hashlib.sha256(index_path.read_bytes()).hexdigest()!=collection['source_index_sha256']:
            raise ValueError('SHARED_MATERIAL_INDEX_HASH_MISMATCH')
        index=json.loads(index_path.read_text())
        graph_files={r['file'] for r in index['rows'] if r.get('status')=='EXPORTED'
                     and r.get('class_name') in ('Material','MaterialFunction')}
        files=[f for f in files if Path(f).name in graph_files]
    if not 1<=len(files)<=(128 if shared else 32):
        raise ValueError('EDITOR_MATERIAL_BATCH_BUDGET')
    args.output.mkdir(parents=True,exist_ok=True)
    contracts=[];rows=[];errors=[]
    for member in files:
        try:
            path=args.collection.parent/member
            document=reflected_material_contract(path,args.collection)
            target=args.output/(path.stem+'.material.json')
            target.write_text(json.dumps(document,indent=2)+'\n')
            contracts.append(document)
            rows.append(dict(source=member,contract=str(target),root=document['roots'][0]['object'],
                             source_sha256=document['source']['sha256']))
        except (UEAssetError,ValueError,KeyError,TypeError,OSError) as exc:
            errors.append(dict(source=member,owner='ueassettool.editor_material',reason_code=str(exc),
                input_state=member,expected='hash-bound loaded material graph',actual='not prepared',
                action_taken='QUARANTINE_AND_CONTINUE_SIBLINGS'))
    instances=[]
    for path in args.instances:
        raw=path.read_bytes();instance=json.loads(raw)
        source=instance.get('source',{})
        source_path=Path(source.get('path',''))
        if (instance.get('status')!='VERIFIED' or not source_path.is_file()
                or source_path.suffix.lower()!='.uasset' or source_path.stat().st_size>8388608
                or hashlib.sha256(source_path.read_bytes()).hexdigest()!=source.get('sha256')):
            raise ValueError('INSTANCE_SOURCE_BYTES_NOT_VERIFIED:'+str(path))
        instance['_contract_path']=str(path)
        if shared:
            matches=[r for r in index['rows'] if r.get('status')=='EXPORTED'
                and r.get('class_name')=='MaterialInstanceConstant'
                and r.get('original_source_sha256')==source['sha256']]
            if len(matches)!=1:raise ValueError('INSTANCE_LOADED_SOURCE_NOT_UNIQUE')
            loaded=matches[0];loaded_path=index_path.parent/loaded['file']
            if hashlib.sha256(loaded_path.read_bytes()).hexdigest()!=loaded['sha256']:
                raise ValueError('INSTANCE_LOADED_GRAPH_HASH_CHANGED')
            receipt=json.loads(loaded_path.read_text())
            if (receipt.get('status')!='EXPORTED' or receipt.get('package_saved') is not False
                    or receipt.get('package_dirty_after_load') is not False
                    or not any(o.get('path')==loaded['object'] and
                        o.get('class')=='/Script/Engine.MaterialInstanceConstant' for o in receipt['objects'])):
                raise ValueError('INSTANCE_LOADED_SOURCE_PROOF_INVALID')
            instance['source']['loaded_execution']={'authority':'HASH_BOUND_UNCHANGED_EDITOR_INSTANCE',
                'engine':index['engine_version'],'original_source_sha256':source['sha256'],
                'loaded_graph_sha256':loaded['sha256'],'index_sha256':collection['source_index_sha256']}
        instances.append(instance)
    prepared_kernels=[]
    for document,row in zip(contracts,rows):
        if document['roots'][0]['class']!='Material':continue
        root=document['roots'][0]['object']
        selected=[i for i in instances if any(r.get('parent',{}).get('object')==root
                                             for r in i.get('material_instances',[]))]
        if not selected:selected=[None]
        row['executions']=[]
        for instance in selected:
            try:
                expanded,receipts=expand_functions(document,instance,contracts=contracts)
                kernel=compile_kernel(plan_material(expanded,instance),target_feature_level=args.target_feature_level,
                                      source_face_contract=args.source_face_contract)
                identity=hashlib.sha256((root+str(instance and instance['source']['sha256'])).encode()).hexdigest()[:16]
                target=args.output/(identity+'.kernel.json');target.write_text(json.dumps(kernel,indent=2)+'\n')
                row['executions'].append(dict(instance=instance and instance['source']['path'],
                    kernel=str(target),status=kernel['status'],expanded_functions=len(receipts),
                    blockers=kernel['blockers']))
                if kernel['status']=='LOWERED_HOST_ONLY':
                    prepared_kernels.append(dict(material=row['contract'],
                        instance=instance and instance['_contract_path'],kernel=kernel))
            except (UEAssetError,ValueError,KeyError,TypeError,OSError) as exc:
                row['executions'].append(dict(instance=instance and instance['source']['path'],
                    status='BLOCKED',reason_code=str(exc)))
    result=dict(schema='solum.editor-material-batch/v1',status='PREPARED_NOT_RENDERED',
        collection=str(args.collection),capture_folder=args.capture_folder,rows=rows,errors=errors)
    kernels_path=args.output/'source_material_kernels.json'
    kernels_path.write_text(json.dumps(dict(kernels=prepared_kernels),indent=2)+'\n')
    if bool(args.matc)!=bool(args.depth_contract):
        raise ValueError('MATC_DEPTH_CONTRACT_PAIR_REQUIRED')
    if args.matc:
        from stage_recorded_vfx_materials import prepare
        result['program_preparation']=prepare(kernels_path,args.output/'programs',args.matc,
                                             json.loads(args.depth_contract.read_text()))
    if (errors or any(e['status']=='BLOCKED' for r in rows for e in r.get('executions',[]))
            or result.get('program_preparation',{}).get('failures')):
        result['status']='PARTIAL_NOT_RENDERED'
    (args.output/'batch.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(status=result['status'],prepared=len(rows),errors=len(errors),
        program_status=result.get('program_preparation',{}).get('status'),
        execution_statuses=[dict(root=r['root'],statuses=[e['status'] for e in r.get('executions',[])]) for r in rows])))
    return 1 if errors or result.get('program_preparation',{}).get('failures') else 0


if __name__=='__main__':raise SystemExit(main())
