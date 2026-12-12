"""Run after check_anvil_recipe_editor.sh. Compare actual Java/JNI and stdio outputs."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from jsonschema import Draft202012Validator
from check_anvil_mesh_recipe import call, MCP, ROOT, recipe


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def execute(tool, **args):
    response = call('anvil.' + tool, dry_run=False, **args)
    assert response['ok'], response
    return response['result']


build = ROOT / '_work/creator_core_checks/recipe_edit'
request = dict(jsonrpc='2.0', id=1, method='tools/list')
listing = subprocess.check_output(['python3', str(MCP), 'serve-stdio'], text=True,
                                  input=json.dumps(request)+'\n')
schemas = {t['name']: t['inputSchema'] for t in json.loads(listing)['result']['tools']}
edit = Draft202012Validator(schemas['anvil.mesh.edit'])
edit.check_schema(edit.schema)
initial = recipe(dict(primitive='box', size=[2, 1, 1], center=[0, 0, 0]), [])
actions = [dict(action='add', target='ops', index=0, value=dict(
               op='assign_group', faces=dict(normal=[0, 1, 0]), group=3)),
           dict(action='add', target='modifiers', index=0,
                value=dict(kind='subdivide', levels=1, enabled=False)),
           dict(action='enable', target='modifiers', index=0, enabled=True),
           dict(action='undo'), dict(action='redo')]
edit.validate(dict(recipe=initial, actions=actions))
for wrong in [dict(actions[0], target='modifiers'), dict(actions[1], value=dict(kind='mirror', axis=3)),
              dict(actions[0], value=dict(actions[0]['value'], extra=1))]:
    assert not edit.is_valid(dict(recipe=initial, actions=[wrong]))
with tempfile.TemporaryDirectory(dir=build) as tmp:
    path = Path(tmp)
    (path/'scenario.jsonl').write_text('\n'.join(map(json.dumps, [initial, *actions])))
    subprocess.run(['java', '-Djava.library.path='+str(build), '-cp', str(build),
                    'CheckAnvilRecipeEditor', '--parity', tmp], check=True)
    ui_recipe = json.loads((path/'recipe.json').read_text())
    ui_mesh = json.loads((path/'result.json').read_text())['mesh']
remote = execute('mesh.edit', recipe=initial, actions=actions)['recipe']
mesh = execute('mesh.eval', recipe=remote, with_mesh=True)['mesh_result']['mesh']
assert 3 in mesh['groups'] and len(mesh['uv0'])*3 == len(mesh['positions'])*2 > 0
for label, a, b in [('recipe', ui_recipe, remote), ('mesh', ui_mesh, mesh)]:
    assert digest(a) == digest(b), label
    print('PASS UI/JNI = MCP', label, digest(a))
for brief in ['коробка 2×1×1 скруглить группа 3', 'cylinder 1x2', 'panel 2x3']:
    result = execute('mesh.compose', description=brief)
    assert all(result['qa'].values())
    Draft202012Validator(schemas['anvil.mesh.eval']).validate(dict(recipe=result['recipe'], with_mesh=True))
    replay = execute('mesh.eval', recipe=result['recipe'], with_mesh=True)
    assert digest(replay['mesh_result']['mesh']) == digest(result['mesh_result']['mesh'])
    print('PASS QA and replay', brief)
assert not call('anvil.mesh.compose', description='box 2x3', dry_run=False)['ok']
assert not call('anvil.mesh.compose', description='box')['result']['executed']
material = dict(schema='solum.anvil.material', version=1, pattern='brushed', size=64,
                cells=4, seed=7, roughness=.4, metallic=1, relief=.5,
                dark=[.1, .2, .3], light=[.7, .8, .9])
uv = dict(scale=[2, 3], offset=[1, -1])
surface = dict(recipe=remote, group=3, material=material, uv=uv)
Draft202012Validator(schemas['anvil.mesh.surface']).validate(surface)
bound = execute('mesh.surface', **surface)
assert bound['maps'] == execute('material.bake', recipe=material)['maps']
assert [row[0] for row in bound['triangles']] == [i for i, g in enumerate(mesh['groups']) if g == 3]
for i, *corners in bound['triangles']:
    assert corners == [mesh['uv0'][2*v+k]*uv['scale'][k]+uv['offset'][k]
                       for v in mesh['indices'][3*i:3*i+3] for k in range(2)]
missing = call('anvil.mesh.surface', dry_run=False, **dict(surface, group=63))
assert missing['errors'] == ['ANVIL_GROUP_EMPTY'], missing
print('PASS UV coordinates, group selection and PBR bake')
