"""Cold graph document transactions, not particle simulation or a renderer.

Owns authored graph source/history. The compiled .svfx is immutable derived data
from the canonical AuthoringApi. Failed candidate changes preserve both source
and last valid compiled output. UI can retain disabled draft nodes explicitly.
"""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
try:
    from .vfx_graph import GraphError,encode,loads,lower,execute,fail,MAX_BYTES
except ImportError:
    from vfx_graph import GraphError,encode,loads,lower,execute,fail,MAX_BYTES


def _read(file):
    try:
        if not file.is_file():fail('GRAPH_FILE_NOT_REGULAR')
        with file.open('rb') as stream:raw=stream.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:fail('GRAPH_DOCUMENT_BYTE_BUDGET')
        return raw
    except OSError as error:fail('GRAPH_FILE_READ_FAILED',actual=type(error).__name__)


class GraphSession:
    HISTORY=32

    def __init__(self,project,document):
        self.project=Path(project).resolve(strict=True)
        self._lock=threading.RLock();self._version=1
        self._text=encode(document);self._plan=lower(loads(self._text),self.project)
        self._compiled=execute(self._plan,self.project);self._undo=[];self._redo=[]
        self._saved_path=None;self._saved_sha=None

    @property
    def revision(self):
        with self._lock:return self._version

    def document(self):
        with self._lock:return loads(self._text)

    def import_material(self,name,sha,expected_revision):
        with self._lock:
            self._revision(expected_revision)
            try:
                try:from .vfx_material_assets import import_bundled_master,MaterialAssetError
                except ImportError:from vfx_material_assets import import_bundled_master,MaterialAssetError
                return import_bundled_master(self.project,name,sha)
            except MaterialAssetError as error:fail('GRAPH_MATERIAL_IMPORT_REJECTED',actual=error.receipt)

    def compiled(self):
        with self._lock:
            # Return a detached cold inspection, never mutable execution truth.
            return json.loads(json.dumps(self._compiled,allow_nan=False))

    def state(self):
        with self._lock:return dict(revision=self.revision,undo_depth=len(self._undo),redo_depth=len(self._redo),
            graph_sha256=self._plan.graph_sha256,source_format='GRAPH',execution_format='DERIVED_SVFX',
            runtime_visual_status='NOT_RUN',saved_path=str(self._saved_path.relative_to(self.project)) if self._saved_path else None)

    def _revision(self,expected):
        if type(expected)is not int or expected!=self.revision:fail('GRAPH_REVISION_CONFLICT')
        if self.revision>=2**53-1:fail('GRAPH_REVISION_EXHAUSTED')

    def _candidate(self,text):
        document=loads(text);plan=lower(document,self.project)
        if plan.command_json==self._plan.command_json and plan.inputs==self._plan.inputs:
            # UI position/label changes require no JVM launch and no playback reset.
            compiled=dict(self._compiled,graph_sha256=plan.graph_sha256,materials=json.loads(plan.material_json))
        else:compiled=execute(plan,self.project)
        return plan,compiled

    def apply(self,document,expected_revision):
        with self._lock:
            self._revision(expected_revision);text=encode(document)
            if text==self._text:return self.state()
            plan,compiled=self._candidate(text)
            self._undo.append(self._text);self._undo=self._undo[-self.HISTORY:];self._redo.clear()
            self._text=text;self._plan=plan;self._compiled=compiled;self._version+=1
            return self.state()

    def _restore(self,source,destination,expected):
        self._revision(expected)
        if not source:fail('GRAPH_HISTORY_EMPTY')
        text=source[-1];plan,compiled=self._candidate(text)
        source.pop();destination.append(self._text);destination[:]=destination[-self.HISTORY:]
        self._text=text;self._plan=plan;self._compiled=compiled;self._version+=1
        return self.state()

    def undo(self,expected_revision):
        with self._lock:return self._restore(self._undo,self._redo,expected_revision)

    def redo(self,expected_revision):
        with self._lock:return self._restore(self._redo,self._undo,expected_revision)

    def _path(self,name):
        if not isinstance(name,str) or not name or Path(name).is_absolute() or '..' in Path(name).parts:
            fail('GRAPH_SAVE_PATH_ESCAPE')
        file=(self.project/name).resolve()
        if self.project not in file.parents or not file.parent.is_dir():fail('GRAPH_SAVE_PATH_ESCAPE_OR_PARENT_MISSING')
        return file

    def save(self,name,expected_revision):
        with self._lock:
            self._revision(expected_revision);file=self._path(name)
            # Revalidate referenced snapshot/pack before claiming a saved graph valid.
            execute(lower(self.document(),self.project),self.project)
            current=hashlib.sha256(_read(file)).hexdigest() if file.exists() else None
            if file.exists() and (file!=self._saved_path or current!=self._saved_sha):fail('GRAPH_SAVE_FILE_CONFLICT')
            if not file.exists() and file==self._saved_path:fail('GRAPH_SAVE_FILE_CONFLICT')
            raw=self._text.encode();temporary=None
            try:
                fd,path=tempfile.mkstemp(prefix='.vfx-graph-',dir=file.parent);temporary=Path(path)
                with os.fdopen(fd,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
                # Optimistic external-writer guard immediately before publication.
                now=hashlib.sha256(_read(file)).hexdigest() if file.exists() else None
                if now!=current:fail('GRAPH_SAVE_FILE_CONFLICT')
                os.replace(temporary,file);temporary=None
            except OSError as error:fail('GRAPH_SAVE_FAILED',actual=type(error).__name__)
            finally:
                if temporary is not None:
                    try:temporary.unlink(missing_ok=True)
                    except OSError:pass  # Preserve the causal save failure, not cleanup failure.
            self._saved_path=file;self._saved_sha=hashlib.sha256(raw).hexdigest()
            return self.state()

    def load(self,name,expected_revision):
        with self._lock:
            self._revision(expected_revision);file=self._path(name);raw=_read(file)
            try:document=loads(raw.decode('utf-8'))
            except UnicodeDecodeError:fail('GRAPH_UTF8_INVALID')
            self.apply(document,expected_revision)
            self._saved_path=file;self._saved_sha=hashlib.sha256(raw).hexdigest()
            return self.state()
