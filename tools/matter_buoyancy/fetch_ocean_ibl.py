#!/usr/bin/env python3
"""One CC0 1k photographic environment; bounded download,metadata and hash proof."""
import hashlib,json,shutil
from pathlib import Path
from fetch_beach import get
OUT=Path(__file__).resolve().parents[2]/'_work/water_system_20261119/beach_resources'
def main():
    if shutil.disk_usage(OUT).free<1024**3+8*1024**2:raise ValueError('DISK_RESERVE_1GIB')
    asset='kloofendal_48d_partly_cloudy_puresky'
    api=json.loads(get('https://api.polyhaven.com/files/'+asset,1024**2))
    resource=api['hdri']['1k']['hdr'];url=resource['url']
    if not url.startswith('https://dl.polyhaven.org/file/ph-assets/HDRIs/') or resource['size']>4*1024**2:raise ValueError('UNEXPECTED_HDRI_RESOURCE')
    path=OUT/url.rsplit('/',1)[-1]
    data=path.read_bytes() if path.exists() else get(url,4*1024**2)
    if len(data)!=resource['size'] or hashlib.md5(data).hexdigest()!=resource['md5']:raise ValueError('HDRI_SIZE_OR_HASH_MISMATCH')
    if not path.exists():path.write_bytes(data)
    report=dict(source='https://polyhaven.com/a/'+asset,license='CC0-1.0',license_url='https://polyhaven.com/license',
        authors=['Greg Zaal','Jarod Guest'],path=path.name,url=url,bytes=len(data),api_md5=resource['md5'],sha256=hashlib.sha256(data).hexdigest(),
        role='STATIC_PREPARED_SPECULAR_IBL_NOT_DYNAMIC_UDS_SKY_CAPTURE')
    (OUT/'IBL_PROVENANCE.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(status='HDRI_READY_NOT_YET_RENDERED',bytes=len(data),sha256=report['sha256'])))
if __name__=='__main__':main()
