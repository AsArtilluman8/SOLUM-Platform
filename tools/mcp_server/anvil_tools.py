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
            done = subprocess.run([compiler, *FLAGS, *INCLUDE_FLAGS, *extra, *manifold_flags,
                                   str(SOURCE), *manifold_libs, "-o", str(binary)], capture_output=True, timeout=180)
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


def check_candidate(result):
    mesh = result['mesh']
    uv = mesh['uv0']
    checks = dict(closed=result['closed'], sphere_topology=result['euler'] == 2,
                  positive_volume=result['volume_m3'] > 0, surface=result['area_m2'] > 0,
                  uv_complete=len(uv)*3 == len(mesh['positions'])*2 > 0)
    if not all(checks.values()):
        raise ValueError('ANVIL_QA_' + next(k.upper() for k, ok in checks.items() if not ok))
    return checks


def call(tool, args):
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
        composing = tool == 'anvil.mesh.compose'
        if composing:
            body = dict(action='mesh_eval', recipe=compose(args.get('description')), with_mesh=True)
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
            run = subprocess.run([str(helper()),*extra], input=encoded, capture_output=True, timeout=12)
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
