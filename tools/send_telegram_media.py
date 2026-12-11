#!/usr/bin/env python3
"""Send explicitly selected media to the configured owner. Never print credentials/recipient."""
import argparse
import json
from pathlib import Path
import uuid
import mimetypes
import re
from urllib import request, error
from send_telegram_report import load_telegram_config

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--photo',type=Path);g.add_argument('--video',type=Path);g.add_argument('--document',type=Path)
    p.add_argument('--caption',default='');a=p.parse_args()
    path=a.photo or a.video or a.document;kind='photo' if a.photo else 'video' if a.video else 'document'
    if not path.is_file() or path.is_symlink() or not 0<path.stat().st_size<=32*1024*1024 or len(a.caption)>1000:
        raise SystemExit('MEDIA_INPUT_REJECTED')
    config=load_telegram_config();boundary='solum-'+uuid.uuid4().hex;parts=[]
    for key,value in (('chat_id',config['TELEGRAM_CHAT_ID']),('caption',a.caption),('supports_streaming','true'),('disable_content_type_detection','true')):
        if key=='supports_streaming' and kind!='video':continue
        if key=='disable_content_type_detection' and kind!='document':continue
        parts.append(('--'+boundary+'\r\nContent-Disposition: form-data; name="'+key+'"\r\n\r\n'+value+'\r\n').encode())
    if any(c in path.name for c in '\r\n"'):raise SystemExit('MEDIA_FILENAME_REJECTED')
    content_type=mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
    parts.append(('--'+boundary+'\r\nContent-Disposition: form-data; name="'+kind+'"; filename="'+path.name+'"\r\nContent-Type: '+content_type+'\r\n\r\n').encode())
    parts.extend((path.read_bytes(),('\r\n--'+boundary+'--\r\n').encode()))
    endpoint='https://api.telegram.org/bot'+config['TELEGRAM_BOT_TOKEN']+'/send'+kind.title()
    req=request.Request(endpoint,data=b''.join(parts),headers={'Content-Type':'multipart/form-data; boundary='+boundary},method='POST')
    try:
        with request.urlopen(req,timeout=40) as response:result=json.loads(response.read())
    except error.HTTPError as exc:
        try:description=str(json.loads(exc.read(4096)).get('description',''))
        except (ValueError,UnicodeError):description='NO_JSON_DESCRIPTION'
        description=re.sub(r'https?://\S+|[A-Za-z0-9_-]{24,}|\d{6,}','[REDACTED]',description)[:200]
        raise SystemExit(json.dumps(dict(owner='TELEGRAM_MEDIA_DELIVERY',reason_code='HTTP_'+str(exc.code),
            input_state=kind,expected='accepted media',actual=description,action_taken='STOP_NO_RETRY'))) from None
    except (error.URLError,ValueError) as exc:
        raise SystemExit(json.dumps(dict(owner='TELEGRAM_MEDIA_DELIVERY',reason_code=type(exc).__name__,
            input_state=kind,expected='acknowledged media',actual='NO_VALID_ACK',action_taken='STOP_DELIVERY_UNCONFIRMED'))) from None
    if not result.get('ok'):raise SystemExit('TELEGRAM_MEDIA_REJECTED')
    print(json.dumps(dict(status='MEDIA_SENT',kind=kind,message_id=result['result']['message_id'])))

if __name__=='__main__':main()
