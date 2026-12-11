"""Collect one already-submitted private material source job, without resubmission.

Only bounded named outputs are downloaded. Signed URLs/credentials are never
persisted or printed; original exports and previous captures remain untouched.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import urllib.parse
import urllib.request

import submit_ue_stage2_material_cook as submit

NAMES=('stage2_material_shader_debug_execution_receipt.json',
       'stage2_material_shader_debug_index.json',
       'stage2_material_shader_debug_supplement.tar.gz')


def collect(receipt_path, output):
    receipt=json.loads(receipt_path.read_bytes())
    ref=receipt['remote']['ref'].removeprefix('/code/')
    if (not ref.startswith('illuman8/solum-') or len(ref.split('/'))!=2 or
        receipt['remote'].get('versionNumber')!=1 or receipt.get('private') is not True):
        raise ValueError('SHADER_COLLECTION_PRIVATE_JOB_IDENTITY_CHANGED')
    headers={'Authorization':'Bearer '+submit.prior.TOKEN.read_text().strip()}
    owner,slug=ref.split('/')
    body=json.dumps({'userName':owner,'kernelSlug':slug}).encode()
    q=urllib.request.Request('https://api.kaggle.com/v1/kernels.KernelsApiService/GetKernelSessionStatus',
                            data=body,headers={**headers,'Content-Type':'application/json'},method='POST')
    status=json.load(urllib.request.urlopen(q,timeout=30)).get('status')
    if status!='COMPLETE':raise ValueError('SHADER_COLLECTION_NOT_COMPLETE:'+str(status))
    q=urllib.request.Request('https://www.kaggle.com/api/v1/kernels/output?'+urllib.parse.urlencode({'userName':owner,'kernelSlug':slug}),headers=headers)
    remote=json.load(urllib.request.urlopen(q,timeout=30))
    files={f['fileName']:f for f in remote['files']}
    if any(n not in files for n in NAMES):raise ValueError('SHADER_COLLECTION_OUTPUT_MISSING')
    output.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(output).free<400*1024*1024:raise ValueError('SHADER_COLLECTION_STORAGE_RESERVE_REQUIRED')
    rows={}
    for name in NAMES:
        target=output/name
        limit=320*1024*1024 if name.endswith('.gz') else 8*1024*1024
        if not target.exists():
            temporary=target.with_suffix(target.suffix+'.download')
            total=0
            try:
                with urllib.request.urlopen(files[name]['url'],timeout=60) as response, temporary.open('wb') as stream:
                    while chunk:=response.read(1024*1024):
                        total+=len(chunk)
                        if total>limit:raise ValueError('SHADER_COLLECTION_OUTPUT_SIZE_LIMIT')
                        stream.write(chunk)
                if not total:raise ValueError('SHADER_COLLECTION_EMPTY_OUTPUT')
                temporary.replace(target)
            except Exception:
                # Preserve an incomplete download for diagnosis; never name it a
                # completed archive or consume it as source proof.
                raise
        if not 0<target.stat().st_size<=limit:raise ValueError('SHADER_COLLECTION_EXISTING_OUTPUT_SIZE_INVALID')
        with target.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        rows[name]={'bytes':target.stat().st_size,'sha256':digest}
    result={'status':'DOWNLOADED_NOT_YET_SOURCE_VALIDATED','remote':receipt['remote'],
            'submission_source_sha256':receipt['source_sha256'],'targets_sha256':receipt['targets_sha256'],
            'files':rows,'proof_credit':0}
    (output/'collection_receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--receipt',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();print(json.dumps(collect(a.receipt,a.output)))
