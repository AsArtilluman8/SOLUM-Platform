"""Typed offline Anvil authoring through the existing MCP service."""
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tools/creator_core/anvil_profile.cpp"
NATIVE = ROOT / "apps/engine/src/main/cpp/creator"
INCLUDE = ROOT / "_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include"
POLY2TRI = INCLUDE.parents[1] / "poly2tri"
if not (INCLUDE / "rapidjson/document.h").is_file():
    INCLUDE = Path("/usr/include")
INCLUDE_FLAGS = [] if INCLUDE == Path("/usr/include") else ["-isystem", str(INCLUDE)]
CACHE = ROOT / "_work/creator_core_checks/anvil"
DONOR = ROOT / "apps/engine/src/main/assets/anvil/hm08-a8bc2d54"
BASES = {"adventurer_v30": ROOT / "_work/anvil_3d_20261121/character_base_adventurer_01/base.solum.json"}
BASE_DIGESTS = {"adventurer_v30": "651461a8a8bdac29ed80e17cb12f2c7e01538e1f9c25d7e0b232aff17503086b"}
DIGESTS = {
    "base.obj": "8e761e6624b8f54536409135d1636da63b32486a90d4897f84e121d144f6fb4c",
    "torso-width.target": "73f278c2be9c6eebead7ac4cd206879810a9e0202519493af0ed8b2e3842fbb5",
}
LIMIT = 1024 * 1024
FLAGS = ["-std=c++17", "-O0", "-Wall", "-Wextra", "-Werror"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def put_json(path, record):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        json.dump(record, out, sort_keys=True)
    os.replace(out.name, path)


def manifold_inputs():
    prefix = ROOT / "_work/anvil-manifold"
    headers = sorted((prefix / "include/manifold").glob("*.h"))
    archive = prefix / "lib/libmanifold.a"
    if not ((prefix / "include/manifold/manifold.h").is_file() and archive.is_file()):
        return [], [], []
    return [*headers, archive], ["-DSOLUM_ANVIL_HAS_MANIFOLD", "-isystem", str(prefix / "include")], [str(archive)]


def helper():
    compiler = shutil.which("clang++")
    if not compiler or not (INCLUDE / "rapidjson/document.h").is_file():
        raise ValueError("ANVIL_EXISTING_HOST_TOOLCHAIN_UNAVAILABLE")
    files = [SOURCE, *(NATIVE / p for p in ("SolumAnvilProfile.h", "SolumAnvilCharacter.h",
                                            "SolumAnvilMaterial.h", "SolumAnvilMeasure.h", "SolumSceneDocument.h",
                                            "SolumBlockoutPrism.h", "SolumCreatorContract.h", "SolumAnvilHead.h",
                                            "SolumAnvilEditMesh.h", "SolumAnvilEditRecipe.h", "SolumAnvilOutfit.h", "SolumAnvilHair.h", "SolumAnvilBaseShape.h", "SolumAnvilSkin.h")),
             *sorted((INCLUDE / "rapidjson").rglob("*.h"))]
    extra = []
    if (POLY2TRI / "poly2tri/poly2tri.h").is_file():
        implementation = sorted(POLY2TRI.rglob("*.cc"))
        if len(implementation)!=5:
            raise ValueError("ANVIL_PIERCE_DONOR_INCOMPLETE")
        files += implementation + sorted(POLY2TRI.rglob("*.h"))
        extra = ["-DSOLUM_ANVIL_HAS_POLY2TRI","-isystem",str(POLY2TRI),*map(str,implementation)]
    manifold_files, manifold_flags, manifold_libs = manifold_inputs()
    files += manifold_files
    inputs = [subprocess.check_output([compiler, "--version"], text=True, timeout=5), FLAGS, extra, manifold_flags, manifold_libs,
              {str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path): sha(path.read_bytes()) for path in files}]
    key = sha(json.dumps(inputs, sort_keys=True).encode())
    with (CACHE / "build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        target, stamp = CACHE / "native-profile", CACHE / "native-profile.json"
        if target.is_file() and stamp.is_file() and stamp.stat().st_size <= 4096:
            record = json.loads(stamp.read_text())
            if record == dict(key=key, sha256=sha(target.read_bytes())):
                return target
        if shutil.disk_usage(CACHE).free < 2**30 + 8 * 2**20:
            raise ValueError("ANVIL_DISK_RESERVE")
        battery = shutil.which("termux-battery-status")
        if battery:
            sensor = json.loads(subprocess.check_output([battery], timeout=8)).get("temperature")
            if type(sensor) not in (int, float) or not 0 < sensor < 65:
                raise ValueError("ANVIL_THERMAL_GUARD_65C")
        with tempfile.TemporaryDirectory(dir=CACHE) as build:
            binary = Path(build) / "anvil"
            # first build on a cold host can exceed 3 min; checks prebuild with a longer limit
            try:
                done = subprocess.run([compiler, *FLAGS, *INCLUDE_FLAGS, *extra, *manifold_flags,
                                       str(SOURCE), *manifold_libs, "-o", str(binary)], capture_output=True,
                                      timeout=int(os.environ.get("SOLUM_ANVIL_COMPILE_TIMEOUT", "180")))
            except subprocess.TimeoutExpired:
                raise ValueError("ANVIL_COMPILE_TIMEOUT") from None
            if done.returncode:
                (CACHE / "compile_error.txt").write_bytes(done.stderr[-12000:])
                raise ValueError("ANVIL_COMPILE_FAILED_SEE_LOCAL_RECEIPT")
            record = dict(key=key, sha256=sha(binary.read_bytes()))
            os.replace(binary, target)
            put_json(stamp, record)
    return target


def receipt(reason, state, actual, action):
    return dict(OWNER="ANVIL_NATIVE_PROFILE", REASON_CODE=reason, INPUT_STATE=state,
                EXPECTED="VALIDATED_BLOCKOUT_V3_TRANSACTION", ACTUAL=actual, ACTION_TAKEN=action,
                backend="OFFLINE_CPP", project_written=False)


def keep(value):
    try:
        put_json(CACHE / "last_run.json", value)
    except OSError:
        pass


def compose(description):
    """Small deterministic brief language. Never guess dimensions or ignore extra words."""
    if not isinstance(description, str) or len(description) > 128:
        raise ValueError('ANVIL_BRIEF_INVALID')
    match = re.fullmatch(
        r'(box|куб|коробка|cylinder|цилиндр|panel|панель)'
        r'(?: ([0-9]+(?:\.[0-9]+)?(?: *x *[0-9]+(?:\.[0-9]+)?){1,2}))?'
        r'(?: (?:cut|срез) ([0-9]+(?:\.[0-9]+)?))?'
        r'( rounded| скруглить)?(?: (?:group|группа) ([0-9]{1,2}))?',
        ' '.join(description.lower().replace('×', 'x').replace('х', 'x').split()))
    if not match:
        raise ValueError('ANVIL_BRIEF_INVALID')
    shape, dims, cut, rounded, group = match.groups()
    cylinder = shape in ('cylinder', 'цилиндр')
    panel = shape in ('panel', 'панель')
    size = [float(v) for v in dims.split('x')] if dims else ([0.5, 1] if cylinder else [1, 1] if panel else [1]*3)
    if len(size) != (2 if cylinder or panel else 3) or not all(0.001 <= x <= 1000 for x in size):
        raise ValueError('ANVIL_BRIEF_DIMENSIONS')
    ops, stack = [], []
    if cylinder:
        base = dict(primitive='cylinder', radius=size[0], height=size[1], segments=24, base=[0, 0, 0])
    elif panel:
        base = dict(primitive='grid', size=size, divisions=[2, 2], center=[0, 0, 0])
        stack.append(dict(kind='solidify', thickness=min(size)*0.01))
    else:
        base = dict(primitive='box', size=size, center=[0, 0, 0])
    if cut:
        # `cut H`: keep the part below H metres above the model bottom and cap it (native bisect + fill_holes),
        # so the cap is the new top face that `group N` then selects.
        bottom, height = (0.0, size[1]) if cylinder else (-size[1] / 2, size[1])
        if panel or not 0.001 <= float(cut) <= height - 0.001:
            raise ValueError('ANVIL_BRIEF_CUT')
        ops += [dict(op='bisect', normal=[0, 1, 0], offset=bottom + float(cut), keep='negative'),
                dict(op='fill_holes')]
    if group:
        if int(group) > 63:
            raise ValueError('ANVIL_BRIEF_GROUP')
        ops.append(dict(op='assign_group', faces=dict(normal=[0, 1, 0]), group=int(group)))
    if rounded:
        stack.append(dict(kind='subdivide', levels=1))
    return dict(schema='solum.anvil.mesh_recipe', version=1, base=base, ops=ops, modifiers=stack)


# Model kinds for `anvil.model.build`: name -> parameter (min, max, default) in metres, Y up, floor at y=0.
MODELS = {
    'restaurant_table': dict(width=(0.4, 3, 1.2), depth=(0.4, 3, 0.8), height=(0.4, 1.2, 0.75),
                             top=(0.02, 0.1, 0.05), leg=(0.03, 0.2, 0.08)),
    'restaurant_chair': dict(seat=(0.3, 0.7, 0.46), seat_height=(0.3, 0.7, 0.46), back=(0.2, 0.8, 0.5),
                             thickness=(0.02, 0.08, 0.04), leg=(0.02, 0.08, 0.04)),
}


def model_recipe(spec):
    """Typed model recipe -> ordinary editable mesh recipe (same ops the editor UI applies)."""
    if not isinstance(spec, dict) or set(spec) - {'kind', 'params'} or spec.get('kind') not in MODELS:
        raise ValueError('ANVIL_MODEL_KIND')
    given = spec.get('params', {})
    limits = MODELS[spec['kind']]
    if not isinstance(given, dict) or set(given) - set(limits):
        raise ValueError('ANVIL_MODEL_PARAM_UNKNOWN')
    p = {}
    for name, (low, high, default) in limits.items():
        value = given.get(name, default)
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError('ANVIL_MODEL_PARAM_' + name.upper())
        p[name] = float(value)
    # min_dot 0.99: flat faces only, never the tilted bevel strips (default 0.9 would take the 22.5° row)
    down = lambda hx, hz, sx, sz: dict(normal=[0, -1, 0], min_dot=0.99, box=dict(
        min=[-9 if sx < 0 else hx, -9, -9 if sz < 0 else hz], max=[-hx if sx < 0 else 9, 9, -hz if sz < 0 else 9]))
    if spec['kind'] == 'restaurant_table':
        w, d, h, t, leg = p['width'], p['depth'], p['height'], p['top'], p['leg']
        if 2 * leg > min(w, d) - 0.1:
            raise ValueError('ANVIL_MODEL_PARAM_LEG')
        hx, hz = w / 2 - leg, d / 2 - leg
        ops = [dict(op='loop_cut', axis=0, at=-hx), dict(op='loop_cut', axis=0, at=hx),
               dict(op='loop_cut', axis=2, at=-hz), dict(op='loop_cut', axis=2, at=hz),
               # rounded slab edges first, so the legs grow from the flat bottom corner faces
               dict(op='bevel', edges=dict(min_angle=45), width=round(min(t / 4, 0.01), 6), segments=2),
               *[dict(op='extrude', faces=down(hx, hz, sx, sz), distance=h - t, individual=True)
                 for sx in (-1, 1) for sz in (-1, 1)],
               dict(op='assign_group', faces=dict(normal=[0, 1, 0], min_dot=0.99, box=dict(min=[-9, h - t / 4, -9], max=[9, 9, 9])),
                    group=1)]
        return dict(schema='solum.anvil.mesh_recipe', version=1,
                    base=dict(primitive='box', size=[w, t, d], center=[0, h - t / 2, 0]), ops=ops, modifiers=[])
    s, top, back, t, leg = p['seat'], p['seat_height'], p['back'], p['thickness'], p['leg']
    if 2 * leg > s - 0.1:
        raise ValueError('ANVIL_MODEL_PARAM_LEG')
    hx = s / 2 - leg
    ops = [dict(op='loop_cut', axis=0, at=-hx), dict(op='loop_cut', axis=0, at=hx),
           dict(op='loop_cut', axis=2, at=-hx), dict(op='loop_cut', axis=2, at=hx),
           *[dict(op='extrude', faces=down(hx, hx, sx, sz), distance=top - t, individual=True)
             for sx in (-1, 1) for sz in (-1, 1)],
           dict(op='assign_group', faces=dict(normal=[0, 1, 0]), group=1),
           # back rises from the rear strip (+Z) of the seat
           dict(op='extrude', faces=dict(normal=[0, 1, 0], box=dict(min=[-9, -9, hx], max=[9, 9, 9])),
                distance=back, individual=False),
           dict(op='crease_by_angle', degrees=60)]
    return dict(schema='solum.anvil.mesh_recipe', version=1,
                base=dict(primitive='box', size=[s, t, s], center=[0, top - t / 2, 0]), ops=ops,
                modifiers=[dict(kind='subdivide', levels=1)])


def check_candidate(result):
    mesh = result['mesh']
    uv = mesh['uv0']
    checks = dict(closed=result['closed'], sphere_topology=result['euler'] == 2,
                  positive_volume=result['volume_m3'] > 0, surface=result['area_m2'] > 0,
                  uv_complete=len(uv)*3 == len(mesh['positions'])*2 > 0)
    if not all(checks.values()):
        raise ValueError('ANVIL_QA_' + next(k.upper() for k, ok in checks.items() if not ok))
    return checks


JOURNAL = 'solum.anvil.mesh_journal'
# typed step -> (list in the recipe, value written into it); undo/redo pass through, qa writes nothing
STEP_TARGET = dict(bevel='ops', uv='ops', mirror='modifiers', solidify='modifiers', boolean='modifiers',
                   array_path='modifiers')
STEP_FIELDS = dict(bevel=('edges', 'width', 'segments'), uv=('faces', 'axis'), mirror=('axis',),
                   solidify=('thickness',), boolean=('operation', 'operand', 'enabled'),
                   array_path=('path', 'count', 'spacing', 'closed'))


def step_action(step, current):
    """Typed step -> one RecipeEdits action (the JSON the editor panel sends), or None for `qa`."""
    if not isinstance(step, dict) or not isinstance(step.get('op'), str):
        raise ValueError('ANVIL_STEP_INVALID')
    name = step['op']
    if name in ('undo', 'redo', 'qa'):
        if set(step) != {'op'}:
            raise ValueError('ANVIL_STEP_FIELDS')
        return None if name == 'qa' else dict(action=name)
    if name not in STEP_TARGET:
        raise ValueError('ANVIL_STEP_UNKNOWN')
    fields = STEP_FIELDS[name]
    optional = {'index', 'enabled'} if name == 'boolean' else {'index'}
    if set(step) - {'op', *fields, *optional} or not set(fields) - optional <= set(step):
        raise ValueError('ANVIL_STEP_FIELDS')
    target = STEP_TARGET[name]
    index = step.get('index', len(current[target]))
    if type(index) is not int or not 0 <= index <= len(current[target]):
        raise ValueError('ANVIL_STEP_INDEX')
    body = {k: step[k] for k in fields if k in step}
    if name == 'bevel':
        value = dict(op='bevel', **body)
    elif name == 'uv':
        value = dict(op='uv_project', **body)
    else:
        value = dict(kind=name, **body)
    return dict(action='add', target=target, index=index, value=value)


def mesh_checks(mesh_result):
    """Mesh QA of the current recipe. Unlike `anvil.mesh.qa` it does not demand one shell (Euler 2):
    an arcade from array_path is several closed shells; the Euler number is reported, not judged."""
    uv, mesh = None, mesh_result.get('mesh')
    if mesh is not None:
        uv = len(mesh['uv0']) * 3 == len(mesh['positions']) * 2 > 0
    return dict(closed=mesh_result['closed'], euler=mesh_result['euler'], even_euler=mesh_result['euler'] % 2 == 0,
                positive_volume=mesh_result['volume_m3'] > 0, surface=mesh_result['area_m2'] > 0,
                uv_complete=uv, triangles=mesh_result['triangles'])


def step(args):
    """`anvil.mesh.step`: one typed operation on a journal {recipe (start), actions, current, revision}.

    Every call replays the journal's actions plus the new one through the native RecipeEdits
    (`mesh_edit`, the same class the editor panel holds in its JNI session), so undo/redo, the 32-deep
    history and rejection rules are the C++ ones. `revision` is the native count of accepted changes;
    `expected_revision` must match the journal (optimistic lock). A rejected step returns the
    OWNER/REASON receipt and no new journal: the caller keeps the previous one unchanged."""
    tool = 'anvil.mesh.step'
    dry = args.get('dry_run', True)
    result = dict(tool=tool, ok=False, dry_run=dry, errors=[], result=None)
    state = dict(tool=tool)

    def reject(reason, location=None):
        evidence = receipt(reason[:100], state, 'REJECTED_OR_NOT_EXECUTED', 'KEEP_JOURNAL_NO_CANDIDATE')
        if location:
            evidence['LOCATION'] = location
        if dry is False:
            keep(evidence)
        return dict(result, errors=[reason[:100]], result=dict(accepted=False, receipt=evidence))

    try:
        if set(args) - {'journal', 'recipe', 'expected_revision', 'step', 'with_mesh', 'dry_run'}:
            raise ValueError('ANVIL_STEP_ARGUMENTS')
        if ('journal' in args) == ('recipe' in args):
            raise ValueError('ANVIL_STEP_JOURNAL_OR_RECIPE')
        journal = args['journal'] if 'journal' in args else dict(schema=JOURNAL, version=1, recipe=args['recipe'],
                                                                  current=args['recipe'], actions=[], revision=0)
        if (not isinstance(journal, dict) or set(journal) != {'schema', 'version', 'recipe', 'current', 'actions',
                                                                'revision'}
                or journal['schema'] != JOURNAL or journal['version'] != 1
                or not isinstance(journal['actions'], list) or not isinstance(journal['current'], dict)
                or type(journal['revision']) is not int):
            raise ValueError('ANVIL_JOURNAL_INVALID')
        for target in ('ops', 'modifiers'):
            if not isinstance(journal['current'].get(target), list):
                raise ValueError('ANVIL_JOURNAL_INVALID')
        expected = args.get('expected_revision')
        if type(expected) is not int:
            raise ValueError('ANVIL_STEP_REVISION_INVALID')
        if expected != journal['revision']:
            state.update(journal_revision=journal['revision'], expected_revision=expected)
            raise ValueError('ANVIL_STEP_REVISION_STALE')
        action = step_action(args.get('step'), journal['current'])
        actions = journal['actions'] + ([action] if action else [])
        if len(actions) > 64:
            raise ValueError('ANVIL_JOURNAL_FULL')
    except ValueError as exc:
        return reject(str(exc))
    if dry:
        return dict(result, ok=True, result=dict(executed=False, semantics_verified=False, action=action,
                    note='dry_run=false replays the journal in C++ RecipeEdits with no project writes'))
    with_mesh = args.get('with_mesh', False) is True
    edited = call('anvil.mesh.edit', dict(recipe=journal['recipe'], actions=actions, dry_run=False))
    if not edited['ok']:
        return dict(edited, tool=tool)
    native = edited['result']
    if native['revision'] != journal['revision'] + (1 if action else 0):
        return reject('ANVIL_JOURNAL_REPLAY_MISMATCH')
    evaluated = call('anvil.mesh.eval', dict(recipe=native['recipe'], with_mesh=True, dry_run=False))
    if not evaluated['ok']:
        return dict(evaluated, tool=tool)
    mesh_result = evaluated['result']['mesh_result']
    qa = mesh_checks(mesh_result)
    if not with_mesh:
        mesh_result.pop('mesh')
    new = dict(schema=JOURNAL, version=1, recipe=journal['recipe'], current=native['recipe'],
               actions=actions, revision=native['revision'])
    evidence = receipt('NATIVE_ACCEPTED', dict(state, revision=native['revision']), 'CANDIDATE_VALIDATED',
                       'RETURN_JOURNAL_NO_DISK_WRITE')
    return dict(result, ok=True, result=dict(accepted=True, journal=new, revision=native['revision'],
                recipe=native['recipe'], mesh_result=mesh_result, qa=qa, receipt=evidence))


def call(tool, args):
    if tool == 'anvil.mesh.step':
        return step(args)
    dry = args.get("dry_run", True)
    state = dict(tool=tool)
    result = dict(tool=tool, ok=False, dry_run=dry, errors=[], result=None)
    location = None
    try:
        action = tool.partition(".")[2]
        action = {"character.create":"char_create", "character.shape":"char_shape",
                  "character.inspect":"char_inspect","character.outfit":"char_outfit","base.outfit":"base_outfit","base.hair":"base_hair","base.body":"base_body","base.jiggle":"base_jiggle","base.skin":"base_skin","material.bake":"material_bake",
                  "mesh.surface":"mesh_surface", "mesh.eval":"mesh_eval", "mesh.edit":"mesh_edit"}.get(action, action)
        body = {"action": action, **{k: v for k, v in args.items() if k != "dry_run"}}
        composing = tool in ('anvil.mesh.compose', 'anvil.model.build', 'anvil.mesh.qa')
        if composing:
            source = (compose(args.get('description')) if tool == 'anvil.mesh.compose' else
                      model_recipe(args.get('model')) if tool == 'anvil.model.build' else args.get('recipe'))
            body = dict(action='mesh_eval', recipe=source, with_mesh=True)
        encoded = json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        if len(encoded) > LIMIT:
            raise ValueError("ANVIL_REQUEST_BYTE_BUDGET")
        if dry:
            return dict(result, ok=True, result=dict(executed=False, semantics_verified=False,
                        note="dry_run=false executes isolated C++ with no project writes"))
        CACHE.mkdir(parents=True, exist_ok=True)
        state.update(sha256=sha(encoded), bytes=len(encoded))
        keep(receipt("STARTED_NOT_PASS", state, "NATIVE_RESULT_PENDING", "KEEP_INPUT"))
        with (CACHE / "execution.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            extra = []
            if action in ("char_inspect","char_outfit"):
                for name, expected in DIGESTS.items():
                    path = DONOR / name
                    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=2*LIMIT:
                        raise ValueError("ANVIL_CHARACTER_FIXED_DONOR_UNAVAILABLE")
                    if sha(path.read_bytes())!=expected:
                        raise ValueError("ANVIL_CHARACTER_DONOR_HASH_MISMATCH")
                    extra.append(str(path))
            if action in ("base_outfit","base_hair","base_body","base_jiggle","base_skin"):
                # stored character bases, pinned by digest (content import: tools/creator_core/make_adventurer_base.py)
                path = BASES.get(args.get("base"))
                if path is None or path.is_symlink() or not path.is_file():
                    raise ValueError("ANVIL_BASE_UNAVAILABLE")
                if sha(path.read_bytes()) != BASE_DIGESTS[args["base"]]:
                    raise ValueError("ANVIL_BASE_HASH_MISMATCH")
                extra.append(str(path))
            native = helper()
            started = time.perf_counter()
            try:
                run = subprocess.run([str(native),*extra], input=encoded, capture_output=True, timeout=12)
            except subprocess.TimeoutExpired:
                raise ValueError("ANVIL_RUN_TIMEOUT") from None
            process_ms = (time.perf_counter() - started) * 1000
        if run.returncode not in (0, 2):
            raise ValueError("ANVIL_PROCESS_EXIT_" + str(run.returncode))
        if len(run.stdout) > (16 if action in ("char_outfit","base_outfit","base_hair","base_body","base_skin") else 3 if action=="char_inspect" else 2) * LIMIT:
            raise ValueError("ANVIL_RESPONSE_BYTE_BUDGET")
        value = json.loads(run.stdout)
        if type(value.get("accepted")) is not bool or value["accepted"] != (run.returncode == 0):
            raise ValueError("ANVIL_RESPONSE_PROTOCOL")
        if not value["accepted"]:
            at = value.get("at")
            if type(at) is str and 0 < len(at) <= 200:
                location = at
            raise ValueError(value["reason"])
        if composing:
            value.update(qa=check_candidate(value['mesh_result']), recipe=body['recipe'])
            # measurement for the agent: native evaluation vs whole helper process, triangle budget
            value.update(triangles=value['mesh_result']['triangles'],
                         timing=dict(eval_ms=value['mesh_result']['eval_ms'], process_ms=round(process_ms, 3)))
            if tool == 'anvil.mesh.qa' or (tool == 'anvil.model.build' and not args.get('with_mesh', True)):
                value['mesh_result'].pop('mesh')
        evidence = receipt("NATIVE_ACCEPTED", state, "CANDIDATE_VALIDATED", "RETURN_RESULT_NO_DISK_WRITE")
        keep(evidence)
        return dict(result, ok=True, result=dict(value, receipt=evidence))
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and str(exc).replace("_", "").isalnum() else (
            "ANVIL_WORKER_BUSY" if isinstance(exc, BlockingIOError) else "ANVIL_" + type(exc).__name__.upper())
        evidence = receipt(reason[:100], state, "REJECTED_OR_NOT_EXECUTED", "KEEP_INPUT_NO_CANDIDATE")
        if location:
            evidence["LOCATION"] = location
        if dry is False:
            keep(evidence)
        return dict(result, errors=[reason[:100]], result=dict(accepted=False, receipt=evidence))
