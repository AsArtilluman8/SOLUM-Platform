"""HTTP boundary checks with a fake session; canonical semantics tested separately."""
import http.client
import hashlib
import json
import threading
import unittest
from unittest.mock import Mock
from .vfx_graph_editor import EditorServer
from .vfx_graph import GraphError
from .vfx_graph_warm_preview import WarmNativePreview


class Session:
    revision=1
    def state(self):return dict(revision=self.revision)
    def document(self):return dict(nodes=[])
    def compiled(self):return dict(inspection=dict(layers=[]))
    def apply(self, graph, expected):
        if expected!=self.revision:raise GraphError('GRAPH_REVISION_CONFLICT')
        self.revision+=1
    def save(self, path, expected):raise GraphError('GRAPH_SAVE_PATH_ESCAPE')


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.server=EditorServer(Session())
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def call(self,method,path,body=None,headers=None):
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        conn.request(method,path,body,headers or {})
        response=conn.getresponse();raw=response.read();status=response.status;conn.close()
        return status,raw
    def test_assets_and_state_no_fake_preview(self):
        for path in ('/','/editor.js','/interactions.js','/editor.css','/api/catalogue'):
            self.assertEqual(self.call('GET',path)[0],200)
        status,raw=self.call('GET','/api/state')
        self.assertEqual(status,200);self.assertEqual(json.loads(raw)['preview']['status'],'NOT_RENDERED')
        self.assertEqual(self.call('GET','/../vfx_graph.py')[0],404)
    def test_origin_host_and_content_boundaries(self):
        self.assertEqual(self.call('GET','/api/state',headers={'Host':'evil.test'})[0],403)
        self.assertEqual(self.call('GET','/api/state',headers={'Origin':'https://evil.test'})[0],403)
        self.assertEqual(self.call('POST','/api/apply','{}')[0],415)
        headers={'Content-Type':'application/json'}
        self.assertEqual(self.call('POST','/api/apply','{"revision":1,"revision":2}',headers)[0],409)
        self.assertEqual(self.call('POST','/api/apply','[]',headers)[0],400)
    def test_revision_errors_and_project_guard_receipts(self):
        headers={'Content-Type':'application/json'}
        status,_=self.call('POST','/api/apply',json.dumps(dict(revision=1,graph={})),headers)
        self.assertEqual(status,200)
        status,raw=self.call('POST','/api/apply',json.dumps(dict(revision=1,graph={})),headers)
        self.assertEqual(status,409);self.assertIn(b'GRAPH_REVISION_CONFLICT',raw)
        status,raw=self.call('POST','/api/save',json.dumps(dict(revision=2,path='../escape')),headers)
        self.assertEqual(status,409);self.assertIn(b'GRAPH_SAVE_PATH_ESCAPE',raw)

    def warm_binding(self):
        document='canonical';key=hashlib.sha256(document.encode()).hexdigest()
        self.server.session.compiled=lambda:dict(document=document,inspection={})
        preview=object.__new__(WarmNativePreview);preview._attached=True
        preview._frame=dict(document_sha256=key,revision=1,frame=4,age_seconds=.14)
        preview._image=b'\x89PNG\r\n\x1a\n';preview.close=Mock()
        self.server.preview=preview
        return key

    def test_warm_frame_endpoint_requires_exact_document_and_frame(self):
        key=self.warm_binding()
        self.assertEqual(self.call('GET','/api/preview/FRONT?doc='+key)[0],409)
        self.assertEqual(self.call('GET','/api/preview/FRONT?doc='+key+'&frame=3')[0],409)
        status,raw=self.call('GET','/api/preview/FRONT?doc='+key+'&frame=4')
        self.assertEqual(status,200);self.assertTrue(raw.startswith(b'\x89PNG'))

    def test_warm_controls_reject_stale_revision_and_unimplemented_play(self):
        self.warm_binding();headers={'Content-Type':'application/json'}
        status,raw=self.call('POST','/api/playback',json.dumps(dict(revision=0,action='step')),headers)
        self.assertEqual(status,409);self.assertIn(b'GRAPH_REVISION_CONFLICT',raw)
        status,raw=self.call('POST','/api/playback',json.dumps(dict(revision=1,action='play')),headers)
        self.assertEqual(status,409);self.assertIn(b'WARM_PREVIEW_CONTROL_STATE_OR_ACTION',raw)


if __name__=='__main__':unittest.main()
