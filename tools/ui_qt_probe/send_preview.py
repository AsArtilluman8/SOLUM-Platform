#!/usr/bin/env python3
"""Send an explicitly selected, validated UI preview album to configured private chat."""
import argparse
import json
import hashlib
import sys
import uuid
from pathlib import Path
from urllib import parse, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from send_telegram_report import load_telegram_config

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--images',nargs='+',required=True)
    parser.add_argument('--captions',nargs='+',required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[2]
    output=args.output.resolve()
    if not output.is_relative_to(root/'_work/ui_qt_probe'):
        raise ValueError('UI_OUTPUT_SCOPE_REQUIRED')
    if not 2<=len(args.images)<=10 or len(args.captions)!=len(args.images):
        raise ValueError('ALBUM_REQUIRES_MATCHED_2_TO_10_ITEMS')
    proof=json.loads((output/'receipt.json').read_text())
    if proof.get('failed')!=0 or proof.get('qml_warnings'):
        raise ValueError('UI_PROOF_NOT_CLEAN')
    # A failed new run can leave a previous clean receipt in the same folder.
    # Bind delivery to the source snapshot instead of trusting that receipt alone.
    manifest=(output/'source_manifest.sha256').read_text().splitlines()
    if not manifest:
        raise ValueError('UI_SOURCE_MANIFEST_REQUIRED')
    for line in manifest:
        digest,filename=line.split('  ',1)
        source=Path(filename)
        probe_root=(root/'tools/ui_qt_probe').resolve()
        # Root harness and Termux see the same bind-mounted files via different
        # absolute prefixes (/mnt/... versus /data/data/...). Verify inode identity,
        # not a string-prefix guess, before reading a manifest source.
        candidate=None
        for ancestor in source.parents:
            if ancestor.name=='ui_qt_probe' and ancestor.parent.name=='tools':
                candidate=(probe_root/source.relative_to(ancestor)).resolve()
                break
        if candidate is None or not candidate.is_relative_to(probe_root) or not candidate.samefile(source):
            raise ValueError('UI_SOURCE_EVIDENCE_STALE')
        # Outbound delivery is not an input to the Qt app or its captured pixels.
        # Editing this helper must not force unrelated UI/runtime tests again.
        if candidate==probe_root/'send_preview.py':
            continue
        if hashlib.sha256(candidate.read_bytes()).hexdigest()!=digest:
            raise ValueError('UI_SOURCE_EVIDENCE_STALE')
    captured={item['name'] for item in proof.get('captures',[]) if item.get('saved')}
    files=[]
    for name,caption in zip(args.images,args.captions):
        p=(output/(name+'.png')).resolve()
        if p.parent!=output or not p.is_file() or len(caption)>1024 or name not in captured:
            raise ValueError('MEDIA_INPUT_INVALID')
        files.append(p)
    cfg=load_telegram_config()
    base='https://api.telegram.org/bot'+cfg['TELEGRAM_BOT_TOKEN']
    chat=cfg['TELEGRAM_CHAT_ID']
    req=request.Request(base+'/getChat',data=parse.urlencode({'chat_id':chat}).encode())
    with request.urlopen(req,timeout=20) as response: info=json.load(response)
    if not info.get('ok') or info['result'].get('type')!='private':
        raise ValueError('PRIVATE_CHAT_REQUIRED')
    boundary='solum-ui-'+uuid.uuid4().hex
    parts=[]
    def field(name,value):
        parts.append(('--'+boundary+'\r\nContent-Disposition: form-data; name="'+name+'"\r\n\r\n'+value+'\r\n').encode())
    field('chat_id',chat)
    field('media',json.dumps([{'type':'photo','media':'attach://i'+str(i),'caption':caption} for i,caption in enumerate(args.captions)],ensure_ascii=False))
    for i,p in enumerate(files):
        parts.extend([('--'+boundary+'\r\nContent-Disposition: form-data; name="i'+str(i)+'"; filename="'+p.name+'"\r\nContent-Type: image/png\r\n\r\n').encode(),p.read_bytes(),b'\r\n'])
    parts.append(('--'+boundary+'--\r\n').encode())
    req=request.Request(base+'/sendMediaGroup',data=b''.join(parts),headers={'Content-Type':'multipart/form-data; boundary='+boundary})
    with request.urlopen(req,timeout=60) as response: result=json.load(response)
    if not result.get('ok'): raise ValueError('TELEGRAM_REJECTED')
    print(json.dumps({'sent':True,'photos':len(result['result']),'message_ids':[m['message_id'] for m in result['result']]}))
    return 0

if __name__=='__main__':
    try: sys.exit(main())
    except Exception as exc:
        # Never print URLs, config values, network exception bodies, or chat identity.
        print('SEND_FAILED: '+type(exc).__name__)
        sys.exit(1)
