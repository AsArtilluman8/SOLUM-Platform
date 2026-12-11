#!/usr/bin/env python3
"""Canonical per-pin native gesture/reject/reconnect regression, not art tuning."""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
from PIL import Image
from vfx_graph import SCHEMA,GraphError
from vfx_graph_session import GraphSession
from vfx_graph_warm_preview import WarmNativePreview
from vfx_native_studio_session import NativeStudioSession


def sha(file):return hashlib.sha256(file.read_bytes()).hexdigest()


def prepare(source,output):
    project=output/'project';output.mkdir(parents=True,exist_ok=True)
    if not project.exists():shutil.copytree(source,project)
    instance=json.loads((project/'material.instance.json').read_text())
    source_file=project/instance['derived_document'];master=project/instance['master_file'];pack=project/'shell.svfxpack'
    fields=dict(line.split('\t',1) for line in source_file.read_text().splitlines()[1:] if '\t' in line)
    layers=[fields[k] for k in sorted(fields) if re.fullmatch(r'layer\.\d+\.id',k)]
    if len(layers)!=3:raise ValueError('PIN_REVIEW_REQUIRES_EXISTING_THREE_LAYER_FIXTURE')
    graph=dict(schema=SCHEMA,id='native.pin.review',output='output',nodes=[
        dict(id='materialB',kind='MaterialInstance',label='Dissolve / alternate',
             params=dict(file=master.name,sha256=sha(master),overrides={'dissolve':1})),
        dict(id='binding0',kind='MaterialBinding',label='Surface material',params={}),
        dict(id='materialA',kind='MaterialInstance',label='Flow / source',
             params=dict(file=master.name,sha256=sha(master),overrides={})),
        dict(id='source',kind='Root',params=dict(file=source_file.name,sha256=sha(source_file),
            pack=dict(file=pack.name,sha256=sha(pack)))),
        dict(id='output',kind='Output',params={})],links=[])
    graph['ui']=dict(positions={'materialB':[0,0],'binding0':[270,0],'materialA':[0,145],
                              'source':[1100,0],'output':[1100,170]})
    for i,layer in enumerate(layers):
        emitter='emitter'+str(i);binding='binding'+str(i)
        graph['nodes'].append(dict(id=emitter,kind='Emitter',params=dict(layer=layer)))
        graph['ui']['positions'][emitter]=[1400+i*210,0]
        if i:
            graph['nodes'].append(dict(id=binding,kind='MaterialBinding',params={}))
            graph['ui']['positions'][binding]=[1400+i*210,170]
        graph['links'] += [dict(**{'from':'source.out','to':emitter+'.effect'}),
            dict(**{'from':emitter+'.out','to':binding+'.emitter'}),
            dict(**{'from':('materialB' if i==2 else 'materialA')+'.out','to':binding+'.material'}),
            dict(**{'from':binding+'.out','to':'output.layers'})]
    # Retain emitter0 reachability in the deliberate wrong-type reconnection;
    # otherwise orphan validation would preempt the intended type check.
    graph['links'] += [dict(**{'from':'source.out','to':'output.effect'}),
                       dict(**{'from':'emitter0.out','to':'output.layers'})]
    return project,graph


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--access',type=Path,required=True);parser.add_argument('--prepare-only',action='store_true')
    args=parser.parse_args();project,graph=prepare(args.source,args.output);session=GraphSession(project,graph)
    if args.prepare_only:print('CANONICAL_PIN_GRAPH_PREPARED');return
    preview=WarmNativePreview(args.access);ui=NativeStudioSession(session,preview)
    result=dict(status='IN_PROGRESS',scope='PER_PIN_NATIVE_REJECT_AND_RECONNECT',graph_nodes=len(graph['nodes']))
    def save():(args.output/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    def capture(name):(args.output/name).write_bytes(preview.image(session.compiled()['document'],'FRONT'))
    def delta(a,b):
        with Image.open(args.output/a) as x,Image.open(args.output/b) as y:
            if x.size!=(960,540) or y.size!=x.size:raise ValueError('PIN_REVIEW_VIEWPORT')
            x=x.convert('RGB').crop((0,60,960,248));y=y.convert('RGB').crop((0,60,960,248))
            return sum(max(abs(p[i]-q[i]) for i in range(3))>8 for p,q in zip(x.get_flattened_data(),y.get_flattened_data()))
    def gesture(target_y):
        # C++ canvas logical frame: title/padding + pan + explicit schema pin row.
        ui.pointer(214,371,True);ui.pointer(214,371,False)
        reply=ui.pointer(304,target_y,True);ui.pointer(304,target_y,False)
        intent=reply.get('ui_intent')
        if not intent or intent[0]!=2:raise ValueError('PIN_REVIEW_NATIVE_LINK_INTENT_MISSING')
        return intent
    save()
    try:
        ui.synchronize();original=session.compiled()['document'];capture('01_WORLD_SOURCE.png');ui.snapshot()
        state=session.state();bad=gesture(371)
        result['rejected_native_intent']=bad
        try:ui.apply_intent(bad)
        except GraphError as error:
            result['canonical_reject']=error.receipt
            if error.receipt['REASON_CODE']!='GRAPH_TYPE_OR_UNIT_MISMATCH':raise
        else:raise ValueError('PIN_REVIEW_WRONG_TYPE_ACCEPTED')
        if session.state()!=state or session.compiled()['document']!=original:
            raise ValueError('PIN_REVIEW_REJECT_CHANGED_SOURCE')
        capture('02_TYPE_REJECTED.png');result['reject_preserved_graph_history_and_document']=True
        good=gesture(415);result['accepted_native_intent']=good
        source=ui.pins[int(good[2])]['id'];target=ui.pins[int(good[4])]['id']
        if (source,target)!=('materialB.out','binding0.material'):raise ValueError('PIN_REVIEW_WRONG_SOCKET')
        ui.apply_intent(good);capture('03_WORLD_RECONNECTED.png')
        result['world_roi_changed_pixels_gt8']=delta('01_WORLD_SOURCE.png','03_WORLD_RECONNECTED.png')
        if result['world_roi_changed_pixels_gt8']==0:raise ValueError('PIN_REVIEW_WORLD_UNCHANGED')
        ui.snapshot();capture('04_PER_PIN_GRAPH.png')
        session.save('effect.vfxgraph',session.revision)
        reopened=GraphSession(project,session.document());reopened.load('effect.vfxgraph',reopened.revision)
        if reopened.compiled()['document']!=session.compiled()['document']:raise ValueError('PIN_REVIEW_REOPEN')
        result['save_reopen_exact']=True;session.undo(session.revision);ui.synchronize();capture('05_WORLD_UNDO.png')
        result['undo_roi_pixels_gt8']=delta('01_WORLD_SOURCE.png','05_WORLD_UNDO.png')
        if session.compiled()['document']!=original or result['undo_roi_pixels_gt8']:
            raise ValueError('PIN_REVIEW_UNDO_MISMATCH')
        result.update(status='NATIVE_PER_PIN_E2E_PROVEN',pins=len(ui.pins),connections=len(graph['links']),
                      play_button='DISABLED_NOT_FAKE_PLAYBACK',visual_quality='NOT_ACCEPTED')
    except Exception as error:result.update(status='FAIL',reason=str(error));raise
    finally:
        try:preview._request(dict(command='stop'))
        finally:save()
    print(json.dumps(result))


if __name__=='__main__':main()
