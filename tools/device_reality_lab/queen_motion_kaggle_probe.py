"""Bounded read-only Kaggle access diagnosis. Never print/store credentials."""
import argparse
import json
from pathlib import Path
import urllib.error
import urllib.request


def request(route,body,token=None):
    headers={'Content-Type':'application/json','User-Agent':'solum-motion-access-probe/1'}
    if token:headers['Authorization']='Bearer '+token
    req=urllib.request.Request('https://api.kaggle.com/v1/'+route,
        data=json.dumps(body).encode(),headers=headers,method='POST')
    try:
        with urllib.request.urlopen(req,timeout=20) as response:
            payload=json.loads(response.read(1024*1024));return {'http':response.status},payload
    except urllib.error.HTTPError as error:
        try:payload=json.loads(error.read(65536))
        except (ValueError,UnicodeError):payload={}
        detail=payload.get('error',payload)
        status=detail.get('status') if isinstance(detail,dict) else None
        message=detail.get('message','') if isinstance(detail,dict) else ''
        permissions=[p for p in ['kernels.get','kernels.list','kernels.create','kernels.update'] if p in message]
        return {'http':error.code,'status':status,'denied_permissions':permissions},{}


def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
    token=Path('/data/data/com.termux/files/home/.kaggle/access_token').read_text().strip()
    if not token:raise ValueError('KAGGLE_TOKEN_EMPTY_NO_AUTH_MUTATION')
    service='kernels.KernelsApiService/'
    result={'schema':'solum.motion-kaggle-access/v1','read_only':True,'auth_mutated':False,'checks':{}}
    for name,route,body,authenticated in [
        ('public_list',service+'ListKernels',{'pageSize':1},False),
        ('authenticated_profile_list',service+'ListKernels',{'pageSize':20,'group':'PROFILE'},True),
        ('legacy_worker_status',service+'GetKernelSessionStatus',{'userName':'illuman8','kernelSlug':'solum-ue51-private-capacity-preflight'},True)]:
        receipt,data=request(route,body,token if authenticated else None)
        if receipt['http']==200:
            receipt['response_keys']=list(data) if isinstance(data,dict) else ['array']
            if name=='authenticated_profile_list':
                rows=data.get('kernels',[]) if isinstance(data,dict) else data
                receipt['returned_count']=len(rows) if isinstance(rows,list) else None
            if name=='legacy_worker_status':receipt['kernel_status']=data.get('status')
        result['checks'][name]=receipt
    a.output.write_text(json.dumps(result,indent=2));print(json.dumps(result))


if __name__=='__main__':main()
