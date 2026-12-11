#!/usr/bin/env python3
"""Round-trip the Boolean recipe through the actual MCP edit and scene APIs."""
import json
from pathlib import Path

from check_anvil_mesh_recipe import call


def run(tool, **kw):
    reply = call('anvil.' + tool, dry_run=False, **kw)
    if not reply['ok']:
        raise RuntimeError(reply['errors'])
    return reply['result']


recipe = json.loads((Path(__file__).parent / 'examples/modifier_stack.json').read_text())
mesh = run('mesh.eval', recipe=recipe, with_mesh=True)['mesh_result']
edited = run('mesh.edit', recipe=recipe, actions=[
    dict(action='move', target='modifiers', index=4, to=3),
    dict(action='enable', target='modifiers', index=4, enabled=False),
])['recipe']
assert edited['modifiers'][4]['kind'] == 'boolean' and edited['modifiers'][4]['enabled'] is False
assert edited['base'] == recipe['base'] and edited['ops'] == recipe['ops']
assert run('mesh.eval', recipe=edited, with_mesh=False)['mesh_result']['volume_m3'] > mesh['volume_m3']
doc = run('create', document_id='scene:88bdac1e-c98a-46a1-82c6-11e7b243ab7f')['document']
model = dict(id='entity:e9c7420d-1776-42db-adb4-18b25a237fdb', role='panel', origin=[0, 0, 0],
             yaw_degrees=0, recipe=recipe)
doc = run('apply', document=doc, expected_revision=doc['revision'],
          operations=[dict(op='model_set', model=model)])['document']
doc = json.loads(json.dumps(doc))
assert doc['models'][0]['recipe'] == recipe
[obj] = run('inspect', document=doc)['geometry']['objects']
assert [x for point in obj['points'] for x in point] == mesh['mesh']['positions']
assert [x for tri in obj['triangles'] for x in tri[:3]] == mesh['mesh']['indices']
print('PASS MCP edit, evaluation, and saved scene share the Boolean stack')
