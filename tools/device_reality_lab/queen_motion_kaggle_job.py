"""One bounded private GPU health job using current Kaggle API, same account."""
import argparse
import json
from pathlib import Path
import urllib.request
import urllib.parse
from queen_motion_kaggle_probe import request

OWNER='illuman8'
SLUG='solum-queen-gvhmr-gpu-preflight-20261015'
SERVICE='kernels.KernelsApiService/'


def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['submit','status','collect']);p.add_argument('receipt',type=Path);a=p.parse_args()
    token=Path('/data/data/com.termux/files/home/.kaggle/access_token').read_text().strip()
    if a.mode=='submit':
        control,data=request(SERVICE+'ListKernels',{'pageSize':20,'group':'PROFILE','search':SLUG},token)
        if control['http']!=200:raise RuntimeError('DUPLICATE_CHECK_NOT_AVAILABLE')
        rows=data.get('kernels',[])
        if any(SLUG in json.dumps(row) for row in rows):raise RuntimeError('PREFLIGHT_ALREADY_EXISTS_USE_STATUS')
        code=Path(__file__).with_name('queen_motion_kaggle_worker.py').read_text();compile(code,'queen_gpu_worker.py','exec')
        payload={'slug':OWNER+'/'+SLUG,'newTitle':'SOLUM Queen GVHMR GPU preflight 20261015',
            'text':code,'language':'python','kernelType':'script','isPrivate':True,
            'enableGpu':True,'enableInternet':False,'sessionTimeoutSeconds':120,
            'datasetDataSources':[],'kernelDataSources':[]}
        result,data=request(SERVICE+'SaveKernel',payload,token)
        result.update(mode='submit',slug=SLUG,private=True,timeout_seconds=120,
            version=data.get('versionNumber'),server_error=data.get('error'))
    elif a.mode=='collect':
        result,data=request(SERVICE+'ListKernelSessionOutput',{'userName':OWNER,'kernelSlug':SLUG},token)
        if result['http']!=200:raise RuntimeError('GPU_RECEIPT_LIST_UNAVAILABLE')
        files=[f for f in data.get('files',[]) if Path(f.get('fileName','')).name=='queen_gpu_preflight.json']
        if len(files)!=1:raise RuntimeError('GPU_RECEIPT_MISSING_OR_AMBIGUOUS')
        url=files[0]['url']
        if urllib.parse.urlsplit(url).scheme!='https':raise RuntimeError('GPU_RECEIPT_URL_NOT_HTTPS')
        with urllib.request.urlopen(url,timeout=20) as stream:
            raw=stream.read(65537)
        if len(raw)>65536:raise RuntimeError('GPU_RECEIPT_SIZE_LIMIT')
        worker=json.loads(raw)
        result.update(mode='collect',slug=SLUG,worker_receipt={k:worker.get(k) for k in
            ['OWNER','EXPECTED','ACTION_TAKEN','status','REASON_CODE','ACTUAL','torch_version','gpu_class','wall_seconds']},
            physical_gpu_pass=worker.get('status')=='PASS' and worker.get('ACTUAL')==262144.)
    else:
        result,data=request(SERVICE+'GetKernelSessionStatus',{'userName':OWNER,'kernelSlug':SLUG},token)
        result.update(mode='status',slug=SLUG,kernel_status=data.get('status'))
    a.receipt.write_text(json.dumps(result,indent=2));print(json.dumps(result))


if __name__=='__main__':main()
