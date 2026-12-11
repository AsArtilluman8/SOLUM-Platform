#!/usr/bin/env python3
"""Actual native input -> existing graph/material owner -> native effect + Undo.
Bounded regression fixture, not product/AAA acceptance.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from PIL import Image
from vfx_graph import SCHEMA
from vfx_graph_session import GraphSession
from vfx_graph_warm_preview import WarmNativePreview
from vfx_native_studio_session import NativeStudioSession


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def review_parameter_sources(args):
    """Bounded authoring->same native host check; no source simulator here."""
    project=args.output/'project'
    args.output.mkdir(parents=True,exist_ok=True)
    if project.exists():raise FileExistsError('PARAMETER_PROOF_PROJECT_ALREADY_EXISTS')
    shutil.copytree(args.source,project)
    instance=json.loads((project/'material.instance.json').read_text())
    source=project/instance['derived_document'];pack=project/'shell.svfxpack'
    graph=dict(schema=SCHEMA,id='parameter.source.control',output='output',nodes=[
        dict(id='source',kind='Root',params=dict(file=source.name,sha256=sha(source),
            pack=dict(file=pack.name,sha256=sha(pack)))),
        dict(id='emitter',kind='Emitter',params=dict(layer=instance['layer'])),
        dict(id='output',kind='Output',params={})],links=[
            {'from':'source.out','to':'emitter.effect'},
            {'from':'emitter.out','to':'output.layers'},
            {'from':'source.out','to':'output.effect'}])
    session=GraphSession(project,graph)
    preview=WarmNativePreview(args.access)
    result=dict(status='IN_PROGRESS',scope='GRAPH_PARAMETER_SOURCE_NATIVE_BINDING',
        performance='NOT_MEASURED',visual_quality='NOT_ACCEPTED',cases=[])
    def save():(args.output/'parameter_receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    def capture():
        preview.synchronize(session.compiled()['document'],session.revision)
        return preview.image(session.compiled()['document'],'FRONT')
    def delta(a,b):
        import io
        with Image.open(io.BytesIO(a)) as x,Image.open(io.BytesIO(b)) as y:
            if x.size!=y.size:raise ValueError('PARAMETER_PROOF_CAPTURE_SIZE_MISMATCH')
            return sum(max(abs(p[i]-q[i]) for i in range(3))>8 for p,q in zip(
                x.convert('RGB').get_flattened_data(),y.convert('RGB').get_flattened_data()))
    specs=[dict(kind='CONSTANT',value=.4),dict(kind='RANDOM_RANGE',min=.3,max=.7),
        dict(kind='NOISE',min=.3,max=.7,frequency=2),
        dict(kind='SIMPLE_FORMULA',formula='IDENTITY',scale=0,bias=.4,frequency=0),
        dict(kind='CURVE_OVER_LIFETIME',times=[0,.4,1],values=[.3,.7,.3])]
    cases=[('position_'+s['kind'],'Position',dict(module_id='studio.source.proof',sources=dict(
        x=s,y=dict(kind='CONSTANT',value=0),z=dict(kind='CONSTANT',value=0)))) for s in specs]
    cases += [('mesh_scale','MeshScale',dict(sources=dict(value=dict(kind='CONSTANT',value=.65)))),
        ('opacity_curve','Opacity',dict(sources=dict(value=dict(kind='CURVE_OVER_LIFETIME',
            times=[0,.1,1],values=[1,.1,.1]))))]
    try:
        original=session.compiled()['document'];baseline=capture()
        (args.output/'01_SOURCE.png').write_bytes(baseline)
        result['source_document_sha256']=hashlib.sha256(original.encode()).hexdigest()
        for label,kind,params in cases:
            candidate=json.loads(json.dumps(graph))
            candidate['nodes'].append(dict(id='edit',kind=kind,params=params))
            candidate['links']=[l for l in candidate['links'] if l['to']!='output.layers']
            candidate['links'] += [{'from':'emitter.out','to':'edit.emitter'},{'from':'edit.out','to':'output.layers'}]
            session.apply(candidate,session.revision);edited=capture();changed=delta(baseline,edited)
            edited_sha=hashlib.sha256(session.compiled()['document'].encode()).hexdigest()
            session.undo(session.revision);restored=capture();undo_delta=delta(baseline,restored)
            if session.compiled()['document']!=original or undo_delta:raise ValueError('PARAMETER_SOURCE_RESTORE_MISMATCH:'+label)
            result['cases'].append(dict(id=label,status='VISIBLE_CONTRIBUTION' if changed else 'NO_VISIBLE_CONTRIBUTION',
                changed_pixels_gt8=changed,undo_pixels_gt8=undo_delta,
                document_sha256=edited_sha,native_frame=preview.describe(original)))
            save()
        session.redo(session.revision);saved=session.compiled()['document']
        session.save('parameter.source.graph',session.revision);session.undo(session.revision)
        session.load('parameter.source.graph',session.revision)
        if session.compiled()['document']!=saved:raise ValueError('PARAMETER_SOURCE_REOPEN_MISMATCH')
        replay=capture()
        if delta(replay,edited):raise ValueError('PARAMETER_SOURCE_REOPEN_NATIVE_MISMATCH')
        (args.output/'02_OPACITY_EDIT.png').write_bytes(replay)
        session.apply(graph,session.revision);restored=capture()
        if delta(baseline,restored):raise ValueError('PARAMETER_SOURCE_FINAL_RESTORE_MISMATCH')
        (args.output/'03_SOURCE_RESTORE.png').write_bytes(restored)
        observed=all(c['changed_pixels_gt8']>0 for c in result['cases'])
        result.update(status='GRAPH_PARAMETER_SOURCE_NATIVE_BINDING_PROVEN' if observed else 'GRAPH_PARAMETER_SOURCE_NATIVE_GAPS',
            save_reopen_exact=True,source_restore_pixels_gt8=0)
        if not observed:result['diagnostic']=dict(OWNER='VFX_GRAPH_NATIVE_BINDING_PROOF',
            REASON_CODE='NO_VISIBLE_CONTRIBUTION',INPUT_STATE=[c['id'] for c in result['cases'] if not c['changed_pixels_gt8']],
            EXPECTED='VISIBLE_SAME_CLOCK_CHANGE',ACTUAL='IDENTICAL_CAPTURE',ACTION_TAKEN='CHECKED_INDEPENDENT_CASES_RESTORED_SOURCE_NO_VISUAL_PASS')
    except Exception as error:
        result.update(status='FAIL',reason=str(error));raise
    finally:
        try:preview._request(dict(command='stop'))
        finally:save()
    print(json.dumps(result))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--access',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--prepare-only',action='store_true')
    parser.add_argument('--parameter-sources',action='store_true',help='Bounded same-host parameter binding/Undo/restore proof, no native UI gestures')
    parser.add_argument('--width',type=int,default=384);parser.add_argument('--height',type=int,default=384)
    args=parser.parse_args()
    if args.parameter_sources:
        if args.prepare_only:parser.error('--parameter-sources cannot be combined with --prepare-only')
        review_parameter_sources(args);return
    project=args.output/'project'
    args.output.mkdir(parents=True,exist_ok=True)
    if not project.exists():shutil.copytree(args.source,project)
    instance=json.loads((project/'material.instance.json').read_text())
    source=project/instance['derived_document'];master=project/instance['master_file'];pack=project/'shell.svfxpack'
    graph=dict(schema=SCHEMA,id='native.material.control',output='output',nodes=[
        # Material control deliberately visible first in the small native proof.
        dict(id='material',kind='MaterialInstance',label='Dissolve',
            params=dict(file=master.name,sha256=sha(master),overrides=instance['overrides'])),
        dict(id='source',kind='Root',params=dict(file=source.name,sha256=sha(source),
            pack=dict(file=pack.name,sha256=sha(pack)))),
        dict(id='emitter',kind='Emitter',params=dict(layer=instance['layer'])),
        dict(id='binding',kind='MaterialBinding',params={}),
        dict(id='output',kind='Output',params={})],links=[
            dict(**{'from':'source.out','to':'emitter.effect'}),
            dict(**{'from':'emitter.out','to':'binding.emitter'}),
            dict(**{'from':'material.out','to':'binding.material'}),
            dict(**{'from':'binding.out','to':'output.layers'}),
            dict(**{'from':'source.out','to':'output.effect'})])
    graph['ui']=dict(positions={n['id']:[i*210,0] for i,n in enumerate(graph['nodes'])})
    session=GraphSession(project,graph)
    if args.prepare_only:
        (args.output/'prepared.json').write_text(json.dumps(session.state(),indent=2)+'\n')
        print('NATIVE_GRAPH_SOURCE_PREPARED');return
    preview=WarmNativePreview(args.access);ui=NativeStudioSession(session,preview,dict(material='dissolve'))
    result=dict(status='IN_PROGRESS',scope='ONE_SHARED_MATERIAL_NATIVE_INPUT_E2E',events=[])
    def save():(args.output/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    def write_image(name):
        (args.output/name).write_bytes(preview.image(session.compiled()['document'],'FRONT'))
    def difference(a,b):
        # The existing UI is absent from this preview ROI (below toolbar, above
        # graph). Both native replacements render five fixed35ms steps: age.14.
        with Image.open(args.output/a) as x,Image.open(args.output/b) as y:
            if x.size!=(args.width,args.height) or y.size!=x.size:raise ValueError('NATIVE_UI_CAPTURE_DIMENSIONS')
            roi=(0,60,args.width,int(args.height*.46))
            x=x.convert('RGB').crop(roi);y=y.convert('RGB').crop(roi)
            return sum(max(abs(p[i]-q[i]) for i in range(3))>8 for p,q in zip(x.get_flattened_data(),y.get_flattened_data()))
    save()
    try:
        ui.synchronize();original=session.compiled()['document'];write_image('01_WORLD_SOURCE.png')
        ui.snapshot()
        nodeY=args.height*.46+84;valueY=args.height*.46+92
        inspector=args.width-min(300,args.width*.32)
        ui.pointer(95,nodeY,True);ui.pointer(95,nodeY,False)
        reply=ui.pointer(inspector+39,valueY,True);intents=[reply['ui_intent']]
        reply=ui.pointer(inspector+84,valueY,True);intents.append(reply['ui_intent'])
        # Slider may emit on initial press, not the subsequent drag. Read both.
        if intents[0][0]==0:
            reply=ui.pointer(inspector+19,valueY,True);intents.append(reply['ui_intent'])
        ui.pointer(inspector+84,valueY,False)
        intent=next((i for i in reversed(intents) if i[0]==1),None)
        if intent is None:raise ValueError('NATIVE_UI_VALUE_INTENT_NOT_OBSERVED')
        ui.apply_intent(intent);write_image('02_WORLD_EDITED.png')
        ui.snapshot();write_image('04_NATIVE_GRAPH_EDITED.png')
        result['actual_native_intent']=intent;result['edited_revision']=session.revision
        result['changed_document']=original!=session.compiled()['document']
        result['world_roi_changed_pixels_gt8']=difference('01_WORLD_SOURCE.png','02_WORLD_EDITED.png')
        if not result['changed_document'] or result['world_roi_changed_pixels_gt8']==0:
            raise ValueError('NATIVE_INPUT_NOT_PROVEN_IN_WORLD_ROI')
        session.save('effect.vfxgraph',session.revision)
        reopened=GraphSession(project,session.document());reopened.load('effect.vfxgraph',reopened.revision)
        if reopened.compiled()['document']!=session.compiled()['document']:raise ValueError('NATIVE_UI_SAVE_REOPEN_MISMATCH')
        result['save_reopen']=True
        session.undo(session.revision);ui.synchronize();write_image('03_WORLD_UNDO.png')
        if session.compiled()['document']!=original:raise ValueError('NATIVE_UI_UNDO_DOCUMENT_MISMATCH')
        result['undo_roi_pixels_gt8']=difference('01_WORLD_SOURCE.png','03_WORLD_UNDO.png')
        if result['undo_roi_pixels_gt8']!=0:raise ValueError('NATIVE_UI_UNDO_WORLD_MISMATCH')
        result.update(status='NATIVE_MATERIAL_UI_E2E_PROVEN',same_engine=True,visual_quality='NOT_ACCEPTED')
    except Exception as error:result.update(status='FAIL',reason=str(error));raise
    finally:
        try:preview._request(dict(command='stop'))
        finally:save()
    print(json.dumps(result))


if __name__=='__main__':main()
