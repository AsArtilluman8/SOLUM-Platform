"""Kaggle GPU-only readiness receipt. No assets, installs, UE, or secrets."""
import json
import time
from pathlib import Path

started=time.monotonic()
receipt={'OWNER':'QUEEN_GVHMR_GPU_PREFLIGHT','EXPECTED':'real CUDA tensor execution',
    'ACTION_TAKEN':'NO_INSTALL_NO_ASSET_DOWNLOAD_NO_UE'}
try:
    import torch
    if not torch.cuda.is_available():raise RuntimeError('CUDA_NOT_AVAILABLE')
    x=torch.ones((64,64),device='cuda');y=x@x;torch.cuda.synchronize()
    result=float(y.sum().item())
    if result!=262144.:raise RuntimeError('CUDA_RESULT_MISMATCH')
    receipt.update(status='PASS',REASON_CODE='CUDA_PHYSICAL_EXECUTION',ACTUAL=result,
        torch_version=torch.__version__,gpu_class=torch.cuda.get_device_name(0))
except Exception as error:
    receipt.update(status='FAIL',REASON_CODE=type(error).__name__,ACTUAL=str(error)[:300])
finally:
    receipt['wall_seconds']=time.monotonic()-started
    Path('/kaggle/working/queen_gpu_preflight.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt),flush=True)
if receipt['status']!='PASS':raise SystemExit(1)
