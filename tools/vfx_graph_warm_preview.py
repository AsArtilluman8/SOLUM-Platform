"""Cold loopback adapter to the existing Filament host; no simulation here.

Returned frames are rendered on demand, not continuous/live playback. Only one
accepted frame is retained; identities and image hashes are verified before use.
"""
import base64
import hashlib
import json
import math
from pathlib import Path
import re
import secrets
import socket

LIMIT=3*1024*1024


class WarmNativePreview:
    def __init__(self,access_file):
        file=Path(access_file)
        if file.is_symlink() or not 0<file.stat().st_size<4096:raise ValueError('WARM_PREVIEW_ACCESS_FILE')
        config=json.loads(file.read_text())
        if (config.get('schema')!='solum.vfx.control-access/v1' or type(config.get('port'))is not int
                or not 1024<=config['port']<=65535 or not re.fullmatch('[0-9a-f]{64}',config.get('key',''))):
            raise ValueError('WARM_PREVIEW_ACCESS_CONFIG')
        self._port=config['port'];self._key=config['key'];self._frame=None;self._image=None
        self._session=secrets.token_hex(16);self._attached=False

    def _request(self,data):
        raw=json.dumps(dict(data,key=self._key,session=self._session),allow_nan=False,separators=(',',':')).encode()+b'\n'
        if len(raw)>1024*1024:raise ValueError('WARM_PREVIEW_REQUEST_BUDGET')
        with socket.create_connection(('127.0.0.1',self._port),timeout=12) as channel:
            channel.sendall(raw)
            with channel.makefile('rb') as stream:response=stream.readline(LIMIT+1)
        if not response.endswith(b'\n') or len(response)>LIMIT:raise ValueError('WARM_PREVIEW_RESPONSE_BUDGET')
        return json.loads(response)

    def _accept(self,response,document,revision,advancing=False):
        if response.get('status')!='NATIVE_FRAME':raise ValueError('WARM_PREVIEW_NATIVE_REJECT:'+str(response.get('REASON_CODE','NO_REASON')))
        key=hashlib.sha256(document.encode()).hexdigest();frame=response.get('frame');age=response.get('age_seconds')
        if (type(response.get('revision'))is not int or response.get('revision')!=revision or response.get('document_sha256')!=key
                or response.get('session')!=self._session
                or type(frame)is not int or frame<0 or type(age)not in (int,float) or not math.isfinite(age) or age<0
                or (advancing and self._frame and frame<=self._frame['frame'])):
            raise ValueError('WARM_PREVIEW_STALE_OR_INVALID_FRAME_IDENTITY')
        encoded=response.get('image_base64','')
        if not isinstance(encoded,str) or not 0<len(encoded)<LIMIT:raise ValueError('WARM_PREVIEW_IMAGE_BUDGET')
        try:raw=base64.b64decode(encoded,validate=True)
        except ValueError as error:raise ValueError('WARM_PREVIEW_IMAGE_ENCODING') from error
        if not raw.startswith(b'\x89PNG\r\n\x1a\n') or hashlib.sha256(raw).hexdigest()!=response.get('image_sha256'):
            raise ValueError('WARM_PREVIEW_IMAGE_IDENTITY')
        self._image=raw;self._frame={k:v for k,v in response.items() if k!='image_base64'}

    def synchronize(self,document,revision):
        if not self._attached:
            reply=self._request(dict(command='attach'))
            if reply.get('status')!='ATTACHED' or reply.get('session')!=self._session:
                raise ValueError('WARM_PREVIEW_OWNER_ATTACH_REJECTED')
            self._attached=True
        key=hashlib.sha256(document.encode()).hexdigest()
        if self._frame and self._frame['document_sha256']==key and self._frame['revision']==revision:return
        self._accept(self._request(dict(command='set',document=document,document_sha256=key,revision=revision)),document,revision)

    def close(self):
        try:
            if self._attached:self._request(dict(command='detach'))
        finally:self._attached=False;self._frame=None;self._image=None

    def control(self,document,revision,action):
        if (action not in ('step','restart') or not self._frame or self._frame['revision']!=revision
                or self._frame['document_sha256']!=hashlib.sha256(document.encode()).hexdigest()):
            raise ValueError('WARM_PREVIEW_CONTROL_STATE_OR_ACTION')
        self._accept(self._request(dict(command=action,revision=revision,
            document_sha256=self._frame['document_sha256'])),document,revision,advancing=True)

    def describe(self,document):
        key=hashlib.sha256(document.encode()).hexdigest()
        if not self._frame or self._frame['document_sha256']!=key:
            return dict(status='STALE_NATIVE_FRAME',views=[],live=False,backend='Filament',document_sha256=key)
        return dict(status='WARM_NATIVE_FRAME_MATCH',backend='Filament',document_sha256=key,
            revision=self._frame['revision'],frame=self._frame['frame'],age_seconds=self._frame['age_seconds'],
            views=['FRONT'],live=False,quality='NOT_ACCEPTED',controls=['step','restart'],
            native_execution={k:self._frame.get(k,'UNAVAILABLE')for k in ('native_gpu_stage_executed','native_gpu_stages',
                'native_gpu_accepted_stages','native_gpu_min_accepted_sequence','native_gpu_evidence_scope')},
            preview_world_time_seconds=self._frame.get('preview_world_time_seconds','UNAVAILABLE'),
            preview_clock_profile=self._frame.get('preview_clock_profile','UNAVAILABLE'),
            backend_actual=self._frame.get('backend_actual','UNAVAILABLE'),
            compiled_artifact_sha256=self._frame.get('compiled_artifact_sha256','UNAVAILABLE'),
            native_library_sha256=self._frame.get('native_library_sha256','UNAVAILABLE'),
            preview_profile_sha256=self._frame.get('preview_profile_sha256','UNAVAILABLE'))

    def image(self,document,view):
        if view!='FRONT' or self.describe(document)['status']!='WARM_NATIVE_FRAME_MATCH':
            raise ValueError('WARM_PREVIEW_NO_MATCHING_FRAME')
        return self._image
