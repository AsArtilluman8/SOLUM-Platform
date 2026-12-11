#!/usr/bin/env python3
"""Bounded CC0 beach resource preparation; no engine/material edit or model import."""
import hashlib,json,shutil
from pathlib import Path
from urllib.request import Request,urlopen
OUT=Path(__file__).resolve().parents[2]/'_work/water_system_20261119/beach_resources'
def get(url,limit):
    with urlopen(Request(url,headers={'User-Agent':'SOLUM-water-resource-preparation/1'}),timeout=30) as r:
        data=r.read(limit+1)
    if len(data)>limit:raise ValueError('DONOR_DOWNLOAD_SIZE_BUDGET')
    return data
def main():
    OUT.mkdir(exist_ok=True)
    if shutil.disk_usage(OUT).free<1024**3+8*1024**2:raise ValueError('DISK_RESERVE_1GIB')
    raw=get('https://api.polyhaven.com/files/aerial_beach_01',1024**2);api=json.loads(raw)
    info=dict(source='https://polyhaven.com/a/aerial_beach_01',license='CC0-1.0',author='Rob Tuytel / Poly Haven',world_width_metres=30,files=[])
    for role in ('Diffuse','nor_gl','Rough'):
        f=api[role]['1k']['jpg'];url=f['url']
        if not url.startswith('https://dl.polyhaven.org/file/ph-assets/') or f['size']>4*1024**2:raise ValueError('UNEXPECTED_DONOR_URL_OR_SIZE')
        path=OUT/url.rsplit('/',1)[-1]
        data=path.read_bytes() if path.exists() else get(url,4*1024**2)
        if len(data)!=f['size'] or hashlib.md5(data).hexdigest()!=f['md5']:raise ValueError('DONOR_SIZE_OR_MD5_MISMATCH')
        if not path.exists():path.write_bytes(data)
        info['files'].append(dict(role=role,path=path.name,url=url,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),api_md5=f['md5']))
    (OUT/'PROVENANCE.json').write_text(json.dumps(info,indent=2)+'\n')
    print(json.dumps(dict(status='DONOR_RESOURCES_PREPARED_NOT_INTEGRATED',files=len(info['files']),bytes=sum(f['bytes'] for f in info['files']))))
if __name__=='__main__':main()
