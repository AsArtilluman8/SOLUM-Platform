#!/usr/bin/env python3
"""Exercise the shared recipe edit evaluator through real MCP stdio."""
import json
from check_anvil_mesh_recipe import call, recipe


initial = recipe(dict(primitive="box", size=[1, 1, 1], center=[0, 0, 0]), [])
ops = [dict(op="crease_by_angle", degrees=40.25), dict(op="subdivide", levels=1)]
actions = [dict(action="add", target="ops", index=i, value=op) for i, op in enumerate(ops)]
actions.append(dict(action="move", target="ops", index=0, to=1))
actions.append(dict(action="add", target="modifiers", index=0, value=dict(kind="weld", distance=0.01)))


def edit(commands):
    return call("anvil.mesh.edit", recipe=initial, actions=commands, dry_run=False)


def encoded(commands):
    result = edit(commands)
    assert result["ok"], result
    return json.dumps(result["result"]["recipe"], separators=(",", ":")).encode()


undos = [dict(action="undo")] * len(actions)
redos = [dict(action="redo")] * len(actions)
assert encoded(actions + undos) == encoded([])
assert encoded(actions + undos + redos) == encoded(actions)
invalid = edit(actions + [dict(action="remove", target="ops", index=2)])
assert not invalid["ok"] and invalid["errors"] == ["RECIPE_EDIT_INDEX"], invalid
assert "recipe" not in invalid["result"], invalid
print("PASS Anvil MCP edit, undo/redo, and batch rejection")
