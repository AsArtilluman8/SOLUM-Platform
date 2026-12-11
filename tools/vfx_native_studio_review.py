#!/usr/bin/env python3
"""Bounded native UI interaction proof over existing control transport.
Not a renderer, animation implementation, or aesthetic acceptance gate.
"""
import argparse
import base64
import hashlib
import json
import re
from pathlib import Path
from vfx_graph_warm_preview import WarmNativePreview


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--access',type=Path,required=True)
    parser.add_argument('--document',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    document=args.document.read_text()
    if len(document.encode())>1024*1024:raise ValueError('REVIEW_DOCUMENT_BUDGET')
    fields=dict(line.split('\t',1) for line in document.splitlines()[1:] if '\t' in line)
    selected=None
    for prefix in sorted(k[:-3] for k in fields if re.fullmatch(r'layer\.\d+\.id',k)):
        for field in ('dissolve','opacity','edgeSoftness','emissive'):
            if fields.get(prefix+'.material.'+field+'.kind')=='CONSTANT':
                value=float.fromhex(fields[prefix+'.material.'+field+'.a'])
                maximum=64 if field=='emissive' else 1
                if 0<=value<=maximum:
                    selected=(fields[prefix+'.id'],field,value,maximum);break
        if selected:break
    if selected is None:raise ValueError('REVIEW_NO_CONSTANT_MATERIAL_PARAMETER')
    layer,field,value,maximum=selected
    client=WarmNativePreview(args.access);revision=1
    result=dict(schema='solum.vfx.native-ui-review/v1',status='IN_PROGRESS',
        source_sha256=hashlib.sha256(document.encode()).hexdigest(),
        layer=layer,field=field,initial=value,scope='NATIVE_DRAW_INPUT_INTENTS_NOT_FULL_STUDIO',events=[])
    def save():
        (args.output/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    def request(command,**payload):
        reply=client._request(dict(command=command,revision=revision,
            document_sha256=result['source_sha256'],**payload))
        client._accept(reply,document,revision,advancing=True)
        result['events'].append({k:v for k,v in reply.items() if k!='image_base64'})
        save();return reply
    def image(reply,name):
        (args.output/name).write_bytes(base64.b64decode(reply['image_base64'],validate=True))
    save()
    try:
        client.synchronize(document,revision)
        nodes=[dict(id=layer+'.'+field,label=field.title(),type=0,x=0,y=0,value=value,min=0,max=maximum)]
        reply=request('ui_snapshot',nodes=nodes,links=[]);image(reply,'01_NATIVE_GRAPH.png')
        request('ui_pointer',x=95,y=260,down=True)
        reply=request('ui_pointer',x=95,y=260,down=False);image(reply,'02_NATIVE_INSPECTOR.png')
        request('ui_pointer',x=300,y=268,down=True)
        reply=request('ui_pointer',x=345,y=268,down=True);image(reply,'03_NATIVE_INPUT.png')
        request('ui_pointer',x=345,y=268,down=False)
        intents=[row['ui_intent'] for row in result['events'] if row.get('ui_intent',[0])[0]!=0]
        result.update(status='NATIVE_UI_CAPTURED',intents=intents,
            canonical_edit='NOT_APPLIED_BY_THIS_DRAW_INPUT_PROBE',visual_quality='NOT_ACCEPTED')
    except Exception as error:
        result.update(status='FAIL',owner='NATIVE_STUDIO_REVIEW',reason=str(error));raise
    finally:
        try:client._request(dict(command='stop'))
        finally:save()
    print(json.dumps({k:v for k,v in result.items() if k!='events'}))


if __name__=='__main__':main()
