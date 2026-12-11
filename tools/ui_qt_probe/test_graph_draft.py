#!/usr/bin/env python3
"""Real host GraphSession protocol proof:cancel fences stale draft commands."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

root=Path(__file__).resolve().parents[2]
output=root/'_work/ui_qt_probe/v13'
output.mkdir(parents=True,exist_ok=True)
requests=[dict(action='open'),dict(action='draft.begin',revision=1,draft_revision=0),
    dict(action='draft.cancel',revision=1,draft_revision=1),
    dict(action='number',node='amount',value=.3,revision=1,draft_revision=1),
    dict(action='draft.begin',revision=1,draft_revision=2),
    dict(action='number',node='amount',value=.4,revision=1,draft_revision=2),
    dict(action='number',node='amount',value=.4,revision=1,draft_revision=3)]
with tempfile.TemporaryDirectory(prefix='draft-protocol-',dir=output)as project:
    run=subprocess.run([sys.executable,'graph_worker.py',project,str(root/'_work/vfx_core111_java_profiles_02')],
        cwd=root/'tools/ui_qt_probe',input=''.join(json.dumps(r)+'\n'for r in requests),
        capture_output=True,text=True,timeout=90)
    rows=[json.loads(r)for r in run.stdout.splitlines()]
    checks=[]
    def check(name,value):
        checks.append(dict(name=name,pass_=bool(value)));print(('PASS 'if value else 'FAIL ')+name)
    check('protocol_complete',run.returncode==0 and len(rows)==len(requests))
    if len(rows)==len(requests):
        original=rows[0]['snapshot']['compiled_sha256']
        check('draft_begin_not_execution',rows[1]['reason']=='DRAFT_UPDATED_NOT_APPLIED' and rows[1]['snapshot']['compiled_sha256']==original)
        check('cancel_fences_old_request',not rows[3]['accepted'] and rows[3]['reason']=='GRAPH_DRAFT_REVISION_CONFLICT' and rows[3]['snapshot']['compiled_sha256']==original)
        check('reopen_fences_previous_draft',not rows[5]['accepted'] and rows[5]['reason']=='GRAPH_DRAFT_REVISION_CONFLICT')
        check('current_draft_edit_only',rows[6]['accepted'] and rows[6]['reason']=='DRAFT_UPDATED_NOT_APPLIED' and rows[6]['snapshot']['compiled_sha256']==original and rows[6]['snapshot']['state']['revision']==1)
failed=sum(not c['pass_']for c in checks)
(output/'draft_protocol_receipt.json').write_text(json.dumps(dict(owner='EXISTING_GRAPH_SESSION_HOST_PROTOCOL',checks=checks,failed=failed),indent=2)+'\n')
raise SystemExit(bool(failed))
