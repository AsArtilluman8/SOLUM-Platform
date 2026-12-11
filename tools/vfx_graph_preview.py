"""Read-only native snapshot binding, never a live renderer or capture scheduler.

Only a matching derived native document may display its independently captured
Filament frame. Any semantic edit without a matching capture explicitly goes stale.
"""
import hashlib
import json
from pathlib import Path


def bounded(file,limit=4*1024*1024):
    with file.open('rb') as stream:raw=stream.read(limit+1)
    if len(raw)>limit:raise ValueError('PREVIEW_FILE_BYTE_BUDGET')
    return raw


def digest(file):return hashlib.sha256(bounded(file)).hexdigest()


class NativeSnapshotPreview:
    def __init__(self,proof_file):
        self.proof_file=Path(proof_file).resolve(strict=True)
        self.root=self.proof_file.parent
        raw=bounded(self.proof_file,128*1024);self.proof_sha256=hashlib.sha256(raw).hexdigest()
        proof=json.loads(raw)
        if (proof.get('schema')!='solum.vfx.graph-native-proof/v1'
                or proof.get('status')!='GRAPH_NATIVE_SNAPSHOT_EXECUTION_PROVEN'
                or proof.get('restore_changed_pixels')!=0):raise ValueError('PREVIEW_NATIVE_PROOF_REQUIRED')
        run_file=self.root/'run_receipt.json'
        if digest(run_file)!=proof['gpu_run_receipt_sha256']:raise ValueError('PREVIEW_GPU_RUN_RECEIPT_CHANGED')
        run=json.loads(bounded(run_file))
        if (run.get('status')!='STUDIO_SPATIAL_REVIEW_CAPTURED' or not run.get('gpu_executed')
                or digest(self.root/'project_gpu_receipt.json')!=run['proof_sha256']):
            raise ValueError('PREVIEW_GPU_EXECUTION_NOT_PROVEN')
        self.run_sha256=proof['gpu_run_receipt_sha256'];self.native_proof_sha256=run['proof_sha256']
        self.by_document={}
        if not 1<=len(proof['examples'])<=16:raise ValueError('PREVIEW_CASE_BUDGET')
        for example in proof['examples']:
            document=example['document_sha256']
            if document in self.by_document:raise ValueError('PREVIEW_AMBIGUOUS_DOCUMENT')
            if example['status']!='GRAPH_NATIVE_SNAPSHOT_EXECUTION_PROVEN':raise ValueError('PREVIEW_CASE_NOT_PROVEN')
            if set(example['images'])!={'FRONT','SIDE','BACK'}:raise ValueError('PREVIEW_THREE_VIEWS_REQUIRED')
            for image in example['images'].values():
                file=self._path(image['file'])
                if run['captures_sha256'].get(file.name)!=image['sha256'] or digest(file)!=image['sha256']:
                    raise ValueError('PREVIEW_CAPTURE_CHANGED')
            self.by_document[document]=example

    def _path(self,name):
        if not isinstance(name,str) or Path(name).name!=name:raise ValueError('PREVIEW_PATH_ESCAPE')
        file=self.root/name
        if file.is_symlink() or not file.is_file() or not 0<file.stat().st_size<=4*1024*1024:
            raise ValueError('PREVIEW_IMAGE_MISSING_OR_BYTE_BUDGET')
        return file

    def _verify_receipts(self):
        if (digest(self.proof_file)!=self.proof_sha256 or digest(self.root/'run_receipt.json')!=self.run_sha256
                or digest(self.root/'project_gpu_receipt.json')!=self.native_proof_sha256):
            raise ValueError('PREVIEW_EVIDENCE_CHANGED')

    def describe(self,document):
        self._verify_receipts()
        key=hashlib.sha256(document.encode()).hexdigest()
        if key not in self.by_document:
            return dict(status='STALE_NO_MATCHING_NATIVE_CAPTURE',backend='Filament',
                        document_sha256=key,live=False,views=[])
        return dict(status='NATIVE_SNAPSHOT_MATCH',backend='Filament',document_sha256=key,
                    live=False,views=['FRONT','SIDE','BACK'],quality='NOT_ACCEPTED')

    def image(self,document,view):
        state=self.describe(document)
        if state['status']!='NATIVE_SNAPSHOT_MATCH' or view not in state['views']:
            raise ValueError('PREVIEW_NO_MATCHING_NATIVE_FRAME')
        image=self.by_document[state['document_sha256']]['images'][view]
        raw=bounded(self._path(image['file']))
        if hashlib.sha256(raw).hexdigest()!=image['sha256']:raise ValueError('PREVIEW_CAPTURE_CHANGED')
        return raw
