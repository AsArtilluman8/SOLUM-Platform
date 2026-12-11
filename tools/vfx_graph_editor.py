"""Loopback-only technical Graph editor; canonical GraphSession owns all edits.

No web particle renderer. Preview remains explicitly unavailable until a receipt
from the existing Filament execution path is bound to the compiled document.
"""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
try:
    from .vfx_material_assets import bundled_masters
    from .vfx_graph import GraphError, catalogue, encode, loads, from_preset, MAX_BYTES
    from .vfx_graph_session import GraphSession
    from .vfx_graph_preview import NativeSnapshotPreview
    from .vfx_graph_warm_preview import WarmNativePreview
except ImportError:
    from vfx_material_assets import bundled_masters
    from vfx_graph import GraphError, catalogue, encode, loads, from_preset, MAX_BYTES
    from vfx_graph_session import GraphSession
    from vfx_graph_preview import NativeSnapshotPreview
    from vfx_graph_warm_preview import WarmNativePreview


class EditorServer(HTTPServer):
    def __init__(self, session, port=0, preview=None):
        self.session = session
        self.preview = preview
        super().__init__(('127.0.0.1', port), EditorHandler)

    def server_close(self):
        try:super().server_close()
        finally:
            if isinstance(self.preview,WarmNativePreview):
                try:self.preview.close()
                except (OSError,ValueError) as error:self.preview_release_error=type(error).__name__

    def snapshot(self):
        compiled=self.session.compiled()
        try:
            if self.preview and hasattr(self.preview,'synchronize'):
                self.preview.synchronize(compiled['document'],self.session.revision)
            preview=self.preview.describe(compiled['document']) if self.preview else dict(
                status='NOT_RENDERED',backend='Filament',reason='NATIVE_PREVIEW_BINDING_NOT_CONNECTED')
        except (ValueError,OSError,KeyError) as error:
            preview=dict(status='PREVIEW_UNAVAILABLE',backend='Filament',views=[],live=False,
                OWNER='VFX_GRAPH_PREVIEW_BINDING',REASON_CODE=str(error)[:160] if isinstance(error,ValueError) else type(error).__name__,
                INPUT_STATE=hashlib.sha256(compiled['document'].encode()).hexdigest(),
                EXPECTED='CURRENT_DOCUMENT_NATIVE_FRAME',ACTUAL='NO_ADMITTED_FRAME',ACTION_TAKEN='HIDE_STALE_FRAME_KEEP_CANONICAL_DOCUMENT')
        return dict(state=self.session.state(), graph=self.session.document(),
                    inspection=compiled['inspection'],materials=compiled.get('materials',{}),preview=preview)


class EditorHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # No per-request document/user-data logging.

    def reply(self, status, data, mime='application/json; charset=utf-8'):
        raw = json.dumps(data, allow_nan=False).encode() if isinstance(data, dict) else data
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(raw)

    def trusted(self):
        authority = '127.0.0.1:' + str(self.server.server_port)
        if self.headers.get('Host') != authority:
            self.reply(403, dict(error='LOOPBACK_HOST_REQUIRED')); return False
        if self.headers.get('Origin') not in (None, 'http://' + authority):
            self.reply(403, dict(error='SAME_ORIGIN_REQUIRED')); return False
        return True

    def do_GET(self):
        if not self.trusted(): return
        path = urlsplit(self.path).path
        assets = {'/': ('vfx_graph_editor.html', 'text/html; charset=utf-8'),
                  '/editor.js': ('vfx_graph_editor.js', 'text/javascript; charset=utf-8'),
                  '/interactions.js': ('vfx_graph_interactions.js', 'text/javascript; charset=utf-8'),
                  '/editor.css': ('vfx_graph_editor.css', 'text/css; charset=utf-8')}
        if path in assets:
            name, mime = assets[path]
            self.reply(200, Path(__file__).with_name(name).read_bytes(), mime)
        elif path == '/api/state': self.reply(200, self.server.snapshot())
        elif path == '/api/catalogue': self.reply(200, dict(catalogue(),material_library=bundled_masters()))
        elif path.startswith('/api/preview/') and self.server.preview:
            try:
                document=self.server.session.compiled()['document']
                expected={'doc':[hashlib.sha256(document.encode()).hexdigest()]}
                if isinstance(self.server.preview,WarmNativePreview):expected['frame']=[str(self.server.preview.describe(document).get('frame'))]
                if parse_qs(urlsplit(self.path).query)!=expected:
                    raise ValueError('PREVIEW_REQUEST_DOCUMENT_STALE')
                raw=self.server.preview.image(document,path.rsplit('/',1)[1])
                self.reply(200,raw,'image/png')
            except (ValueError,OSError,KeyError):self.reply(409,dict(error='NO_VALID_MATCHING_NATIVE_SNAPSHOT'))
        else: self.reply(404, dict(error='NOT_FOUND'))

    def do_POST(self):
        if not self.trusted(): return
        if self.headers.get('Content-Type') != 'application/json' or self.headers.get('Transfer-Encoding'):
            self.reply(415, dict(error='BOUNDED_JSON_REQUIRED')); return
        try:
            length = int(self.headers.get('Content-Length', '-1'))
            if not 0 < length <= MAX_BYTES:
                self.reply(413, dict(error='REQUEST_BYTE_BUDGET')); return
            self.connection.settimeout(5)
            data = loads(self.rfile.read(length).decode('utf-8'))
            if not isinstance(data, dict): raise ValueError('REQUEST_OBJECT_REQUIRED')
            action = urlsplit(self.path).path
            session = self.server.session
            expected = data.get('revision')
            if action=='/api/material/import' and set(data)=={'revision','name','sha256'}:
                material=session.import_material(data['name'],data['sha256'],expected)
                self.reply(200,dict(material=material));return
            elif action == '/api/apply' and set(data) == {'revision', 'graph'}:
                session.apply(data['graph'], expected)
            elif action in ('/api/undo', '/api/redo') and set(data) == {'revision'}:
                getattr(session, action.rsplit('/', 1)[1])(expected)
            elif action in ('/api/save', '/api/load') and set(data) == {'revision', 'path'}:
                getattr(session, action.rsplit('/', 1)[1])(data['path'], expected)
            elif action=='/api/playback' and set(data)=={'revision','action'}:
                if type(expected)is not int or expected!=session.revision:raise GraphError('GRAPH_REVISION_CONFLICT')
                if not isinstance(self.server.preview,WarmNativePreview):raise GraphError('GRAPH_NATIVE_CONTROL_NOT_CONNECTED')
                self.server.preview.control(session.compiled()['document'],expected,data['action'])
            else:
                self.reply(400, dict(error='REQUEST_SCHEMA_OR_ACTION')); return
            self.reply(200, self.server.snapshot())
        except GraphError as error:
            self.reply(409, dict(receipt=error.receipt))
        except OSError as error:
            self.reply(503,dict(error='NATIVE_PREVIEW_TRANSPORT_UNAVAILABLE',OWNER='VFX_GRAPH_PREVIEW_BINDING',REASON_CODE=type(error).__name__,INPUT_STATE='LOCAL_NATIVE_REQUEST',EXPECTED='CURRENT_NATIVE_RESPONSE',ACTUAL='TRANSPORT_UNAVAILABLE',ACTION_TAKEN='KEEP_CANONICAL_DOCUMENT_HIDE_UNVERIFIED_FRAME'))
        except (ValueError, UnicodeError, TimeoutError) as error:
            if str(error).startswith('WARM_PREVIEW_'):
                self.reply(409,dict(error='NATIVE_PREVIEW_CONTROL_REJECTED',OWNER='VFX_GRAPH_PREVIEW_BINDING',REASON_CODE=str(error)[:160],INPUT_STATE='CURRENT_CANONICAL_GRAPH',EXPECTED='ADMITTED_NATIVE_CONTROL',ACTUAL='REJECTED',ACTION_TAKEN='KEEP_CANONICAL_DOCUMENT'))
            else:self.reply(400, dict(error='INVALID_OR_INCOMPLETE_JSON'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--graph', help='Existing graph path inside project')
    parser.add_argument('--preset', default='SMOKE')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--native-proof',type=Path,help='Verified graph_execution_receipt.json; snapshot only, NOT live preview')
    parser.add_argument('--native-control',type=Path,help='Private control_access.json from bounded native host; actual on-demand frames, NOT continuous live')
    args = parser.parse_args()
    if args.native_control and args.native_proof:parser.error('Choose one native binding')
    project = args.project.resolve(strict=True)
    if args.graph:
        # Reuse the session path guard before opening user-selected data.
        guard = object.__new__(GraphSession); guard.project = project
        from_file = guard._path(args.graph)
        with from_file.open('rb') as stream: raw = stream.read(MAX_BYTES + 1)
        document = loads(raw.decode('utf-8'))
    else: document = from_preset(project, args.preset, 'studio.graph')
    session = GraphSession(project, document)
    if args.graph: session.load(args.graph, session.revision)
    preview=WarmNativePreview(args.native_control) if args.native_control else NativeSnapshotPreview(args.native_proof) if args.native_proof else None
    with EditorServer(session, args.port, preview) as server:
        server.timeout = 5
        print('VFX_GRAPH_EDITOR=http://127.0.0.1:' + str(server.server_port), flush=True)
        print('PREVIEW='+server.snapshot()['preview']['status']+'; on-demand/snapshot, NOT continuous live; no second renderer', flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass


if __name__ == '__main__': main()
