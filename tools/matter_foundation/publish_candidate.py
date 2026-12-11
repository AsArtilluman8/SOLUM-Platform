#!/usr/bin/env python3
"""Publish the checked generated APK, not a second copy of 286 MiB build cache."""
from pathlib import Path
import hashlib, json, os, shutil
ROOT=Path(__file__).resolve().parents[2];BASE=ROOT/'_work/matter_foundation_20261106'
DEST=Path('/storage/emulated/0/Download/SOLUM_MATTER/SOLUM_MATTER_CPP_20261106.apk')
def sha(path):
    value=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):value.update(chunk)
    return value.hexdigest()
def main():
    verification=json.loads((BASE/'apk_receipt.json').read_text())
    device=json.loads((BASE/'candidate_device/receipt.json').read_text())
    if verification.get('stage')!='VERIFIED_APK_NOT_USER_ACCEPTED' or device.get('stage')!='PASS_ACTIVITY_UI_NOT_TESTED':
        raise RuntimeError('CANDIDATE_NOT_READY')
    if device['apk_sha256']!=verification['sha256']:raise RuntimeError('DEVICE_PROOF_IDENTITY_MISMATCH')
    source=Path(verification['apk']);DEST.parent.mkdir(parents=True,exist_ok=True)
    if source.exists() and sha(source)!=verification['sha256']:raise RuntimeError('SOURCE_APK_CHANGED')
    if DEST.exists():
        if sha(DEST)!=verification['sha256']:raise RuntimeError('PUBLISHED_PATH_HAS_DIFFERENT_ARTIFACT')
    else:
        if not source.is_file():raise RuntimeError('SOURCE_APK_MISSING')
        if shutil.disk_usage(DEST.parent).free<source.stat().st_size+384*1024**2:
            raise RuntimeError('PUBLISH_STORAGE_RESERVE')
        partial=DEST.with_suffix('.apk.partial')
        if partial.exists():raise RuntimeError('EXISTING_PARTIAL_REQUIRES_REVIEW')
        with source.open('rb') as src,partial.open('xb') as dst:
            shutil.copyfileobj(src,dst,1024*1024);dst.flush();os.fsync(dst.fileno())
        if sha(partial)!=verification['sha256']:raise RuntimeError('PUBLISHED_HASH_MISMATCH')
        partial.rename(DEST)
    # This is a generated build output; the same verified bytes now survive in Download.
    if source!=DEST and source.exists():source.unlink()
    verification.update(apk=str(DEST),original_build_output=str(source),published=True,
        output_relocated_not_deleted=True,installed=False)
    (BASE/'apk_receipt.json').write_text(json.dumps(verification,indent=2)+'\n')
    device['published_apk']=str(DEST)
    (BASE/'candidate_device/receipt.json').write_text(json.dumps(device,indent=2)+'\n')
    for src,name in ((BASE/'candidate_device/render/frame.png','MATTER_VULKAN_CONTROL.png'),
        (BASE/'candidate_device/receipt.json','DEVICE_CHECK.json'),(BASE/'apk_receipt.json','APK_CHECK.json')):
        destination=DEST.parent/name
        if destination.exists() and sha(destination)!=sha(src):raise RuntimeError('EXISTING_PUBLIC_EVIDENCE_DIFFERS:'+name)
        if not destination.exists():shutil.copyfile(src,destination)
    print(json.dumps({'published_apk':str(DEST),'sha256':verification['sha256'],'canonical_apk_replaced':False,'installed':False}))
if __name__=='__main__':main()
