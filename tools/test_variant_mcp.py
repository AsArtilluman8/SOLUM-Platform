"""Parity: actual JSON-RPC server -> native variant owner vs the C++ host fixture."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/mcp_server'))
import solum_mcp_server as server
from engine_api_index import catalogue


def rpc(op, args, ok=True):
    response = server.handle_json_rpc(dict(jsonrpc='2.0', id=1, method='tools/call',
        params=dict(name='variants.' + op, arguments=args)))['result']
    assert response['isError'] is not ok, response
    return json.loads(response['content'][0]['text'])


def run(native_fixture, output):
    expected = json.loads(native_fixture.read_text())
    names = {t['name'] for t in server.tool_list_payload()['tools']}
    assert {'variants.' + op for op in ('create', 'override', 'reset', 'list')} <= names
    indexed = {t['id'] for t in catalogue()['functions']}
    assert {'variants.create', 'variants.override', 'variants.reset', 'variants.list'} <= indexed
    root = next(entry for entry in expected['entries'] if entry['id'] == 'water')
    params = dict(root['parameters'], **{'matter.density': dict(value=998., provenance='base-table')})
    base_args = dict(id='water', expected_revision=0, graph=root['graph'], parameters=params)
    assert rpc('create', base_args)['result']['executed'] is False
    current = rpc('create', dict(base_args, dry_run=False))['result']['document']

    def edit(op, id, revision=None, ok=True, **kwargs):
        args = dict(document=current, id=id, dry_run=False, **kwargs)
        if op != 'list':
            args['expected_revision'] = current['revision'] if revision is None else revision
        result = rpc(op, args, ok)
        return result['result'] if ok else result

    current = edit('create', 'river', parent='water')['document']
    current = edit('create', 'rapids', parent='river')['document']
    key = 'matter.density'
    for id, number, provenance in [('river', 999, 'river-sample'), ('rapids', 1000, 'rapids-sample'),
                                    ('water', 997, 'new-base')]:
        current = edit('override', id, key=key, parameter=dict(value=number, provenance=provenance))['document']
    assert edit('list', 'rapids')['resolved'][key]['definedBy'] == 'rapids'
    error = edit('reset', 'rapids', revision=0, ok=False, key=key)
    assert error['error'] == 'VARIANT_REVISION_STALE'
    stripped = edit('reset', 'rapids', key=key)
    assert stripped['resolved'][key]['definedBy'] == 'river'
    current = stripped['document']
    # Native fixture did an undo/redo here, which adds two revisions but restores identical content.
    current = edit('reset', 'river', key=key)['document']
    inspected = edit('list', 'rapids')
    assert inspected['resolved'][key] == dict(definedBy='water', parameter=root['parameters'][key])
    assert inspected['document'] == dict(expected, revision=expected['revision'] - 2)
    assert not edit('reset', 'rapids', key=key)['changed']

    native = (native_fixture.parent / 'test').resolve()
    current = json.loads(subprocess.check_output([native, '--export-fluxter']))
    current = edit('create', 'review_lake', parent='lake_water')['document']
    lake = edit('override', 'review_lake', key='appearance.absorption',
                parameter=dict(value=[0.6, 0.18, 0.12], provenance='host review fixture, not measurement'))
    assert lake['resolved']['matter.density']['definedBy'] == 'fresh_water'
    output.write_text(json.dumps(lake['document']), encoding='utf-8')
    print('PASS JSON-RPC create/override/reset/list matches the C++ document')


if __name__ == '__main__':
    run(Path(sys.argv[1]), Path(sys.argv[2]))
