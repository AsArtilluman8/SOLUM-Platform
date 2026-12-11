#!/usr/bin/env python3
"""Bounded Android review of Anvil's MCP-derived meshes, not in-app evidence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/"_work/anvil_3d_20261121"
LIB = ROOT/"_work/matter_foundation_20261106/candidate_device/libs"
APK = Path("/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_PROJECTS_20261118.apk")
SOURCE = ROOT / 'tools/matter_buoyancy/WaterLayoutStill.java'
SDK = ROOT.parent / 'android-sdk'
ANDROID = SDK / 'platforms/android-34/android.jar'
FILAMENT = ROOT / '_work/matter_foundation_20261106/filament_bundle/package/classes.jar'
GLTFIO = FILAMENT.parent.parent / 'device/gltfio_classes.jar'
REVIEW_PROFILE = 'ao-compact'
MAVEN = ROOT/'third_party/filament-solum/maven/com/solum/filament/filament-android'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(cmd, cwd, tag, env=None, timeout=45, *, process_cwd=None):
    with (cwd / (tag + '.log')).open('w') as log:
        result = subprocess.run(cmd, cwd=process_cwd, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'{tag.upper()}_EXIT_{result.returncode}')
    return (cwd / (tag + '.log')).read_text(errors='replace')


def compile_overlay(out):
    cls = out / 'classes'
    cls.mkdir()
    jar, overlay = out / 'still.jar', out / 'overlay.zip'
    run(['javac', '-J-Xmx128m', '-J-XX:ActiveProcessorCount=2', '--release', '8', '-proc:none', '-cp',
         os.pathsep.join(map(str, (ANDROID, FILAMENT, GLTFIO))), '-d', cls, SOURCE], out, 'javac')
    run(['jar', 'cf', jar, '-C', cls, '.'], out, 'jar')
    d8_env = dict(os.environ, JAVA_TOOL_OPTIONS='-Xmx160m -XX:ActiveProcessorCount=2')
    run([SDK / 'build-tools/35.0.0/d8', '--min-api', '26', '--lib', ANDROID,
         '--classpath', FILAMENT, '--classpath', GLTFIO, '--output', overlay, jar], out, 'd8', d8_env)
    return overlay


def stage_engine_jni():
    gradle = (ROOT/'apps/engine/build.gradle').read_text()
    matches = re.findall(r'com\.solum\.filament:filament-android:([0-9a-zA-Z.-]+)"', gradle)
    if len(matches) != 1:
        raise ValueError('ANVIL_ENGINE_FILAMENT_PIN_AMBIGUOUS')
    version = matches[0]
    aar = MAVEN/version/('filament-android-' + version + '.aar')
    with zipfile.ZipFile(aar) as archive:
        entry = archive.getinfo('jni/arm64-v8a/libfilament-jni.so')
        if not 0 < entry.file_size <= 12 << 20:
            raise ValueError('ANVIL_ENGINE_JNI_SIZE_UNEXPECTED')
        payload = archive.read(entry)
    expected = hashlib.sha256(payload).hexdigest()
    stage = BASE/'filament_jni_cache'/('jni_' + expected[:24])
    stage.mkdir(parents=True, exist_ok=True)
    module = stage/'libfilament-jni.so'
    if not module.exists():
        with module.open('xb') as out:
            out.write(payload)
    if module.is_symlink() or sha(module) != expected:
        raise ValueError('ANVIL_ENGINE_JNI_CACHE_MISMATCH')
    return stage, dict(filament_maven_version=version, filament_jni_sha256=expected, filament_aar_sha256=sha(aar))


def reuse_overlay(folder, review_id, identity):
    origin = folder / review_id
    proof = origin / 'device_stills.json'
    if (folder.is_symlink() or folder.resolve().parent != BASE.resolve()
            or origin.resolve().parent != folder.resolve() or origin.is_symlink() or proof.is_symlink()):
        raise ValueError('ANVIL_OVERLAY_RECEIPT_PATH_MISMATCH')
    prior = json.loads(proof.read_text())
    if prior.get('OWNER') != 'ANVIL_FILAMENT_STILL' or any(prior.get(k) != v for k, v in identity.items()):
        raise ValueError('ANVIL_OVERLAY_IDENTITY_MISMATCH')
    name = prior.get('compile_logs', '')
    if not re.fullmatch(r'still_source_[a-z0-9_]{8}', name):
        raise ValueError('ANVIL_OVERLAY_COMPILE_DIRECTORY_INVALID')
    build = origin / name
    overlay = build / 'overlay.zip'
    if (build.is_symlink() or overlay.is_symlink() or not overlay.is_file()
            or not 0 < overlay.stat().st_size <= 256 * 1024
            or sha(overlay) != prior.get('overlay_sha256')):
        raise ValueError('ANVIL_OVERLAY_DIGEST_MISMATCH')
    with zipfile.ZipFile(overlay) as archive:
        if archive.namelist() != ['classes.dex'] or not 0 < archive.getinfo('classes.dex').file_size <= 1024**2:
            raise ValueError('ANVIL_OVERLAY_ZIP_UNEXPECTED')
    return overlay


def thermal_admission(folder):
    battery = json.loads(subprocess.check_output(["termux-battery-status"], timeout=8))
    temp = battery["temperature"]
    ram = int(next(s for s in Path("/proc/meminfo").read_text().splitlines()
                   if s.startswith("MemAvailable:")).split()[1])
    free = shutil.disk_usage(folder).free
    state = dict(temperature_c=temp, memory_kib=ram, free_bytes=free)
    if not 0 < temp < 45:
        raise AdmissionBlocked('ANVIL_STILL_TEMPERATURE', state)
    if ram < 768*1024:
        raise AdmissionBlocked('ANVIL_STILL_MEMORY_RESERVE', state)
    if free < 2**30 + 8*2**20:
        raise AdmissionBlocked('ANVIL_STILL_DISK_RESERVE', state)
    return state


class AdmissionBlocked(ValueError):
    def __init__(self, reason, state):
        super().__init__(reason)
        self.state = state


def main():
    p = argparse.ArgumentParser(description=__doc__)
    cases=("gothic_street_01","architecture_01","props_01","character_01","materials_01","pins_coupe_01",
                                      "pins_coupe_02","pins_coupe_03","pins_coupe_04","pins_coupe_05","pins_coupe_06","pins_coupe_07",
                                      "portrait_pins_01","portrait_brunette_01","portrait_brunette_02","portrait_brunette_03",
                                      "portrait_brunette_04","portrait_brunette_face_05","portrait_brunette_face_06",
                                      "portrait_brunette_finish_07","portrait_brunette_finish_08","portrait_brunette_blockout_09",
                                      "portrait_brunette_aperture_10","portrait_brunette_secondary_11",
                                      "portrait_brunette_forms_12","portrait_brunette_ink_13","portrait_brunette_anatomy_14",
                                      "portrait_brunette_body_look_16","portrait_brunette_body_look_17",
                                      "portrait_brunette_custom_head_18","portrait_brunette_custom_head_19",
                                      "portrait_brunette_custom_head_20","portrait_brunette_custom_head_21",
                                      "portrait_brunette_fitted_groom_23","portrait_brunette_fitted_groom_24",
                                      "reference_fit_pin_01","reference_fit_pin_02","reference_fit_pin_03",
                                      "reference_fit_pin_04")
    p.add_argument("--case", choices=cases, default="architecture_01")
    p.add_argument("names",nargs="+", choices=("street_hero","street_overview","street_reverse","facade","detail","linked","lantern","scroll",
                                             "character_compare","character_side","swatches",
                                             "coupe_front","coupe_side","coupe_rear","coupe_wheel","portrait_front","brunette_front",
                                             "brunette_three_quarter","neutral_front","neutral_side","neutral_back",
                                             "neut_head_front","neut_head_three_quarter","hair_head_front",
                                             "hair_head_three_quarter","look_body_front","look_body_back",
                                             "look_head_front","look_bare_front","look_head_three_quarter",
                                             "custom_head_front","custom_head_profile","custom_head_three_quarter",
                                             "custom_head_back","custom_figure_front","custom_figure_three_quarter",
                                             "custom_figure_profile","custom_figure_back","groom_front",
                                             "groom_three_quarter","groom_profile","pin_source","pin_fit",
                                             "pin_fit_three_quarter","pin_fit_rear","pin_fit_portrait"))
    p.add_argument('--review-id', help='Save a new immutable review without replacing prior evidence')
    p.add_argument('--reuse-overlay-from', metavar='REVIEW_ID', help='Use a hash-verified overlay from a prior review of this case')
    p.add_argument('--overlay-case', choices=cases, help='Use another known review case with the exact same runner identity')
    p.add_argument('--isolate-caster', metavar='NODE', help='Compare the same GLB with one exact shadow caster disabled')
    args = p.parse_args()
    choice = args.names
    if args.isolate_caster and (not args.review_id or len(choice)!=1
            or not re.fullmatch(r'[a-zA-Z0-9_./-]{1,100}', args.isolate_caster)):
        p.error('Caster isolation needs one named view and a new review id')
    profile = 'isolate-caster' if args.isolate_caster else REVIEW_PROFILE
    extra = [args.isolate_caster] if args.isolate_caster else []
    folder = BASE/args.case
    assets = json.loads((folder/"receipt.json").read_text())
    if not set(choice)<=set(assets["derived"]):
        p.error("Review scene is not present in the selected case")
    if args.overlay_case and not args.reuse_overlay_from:
        p.error('An overlay case requires a prior review id')
    if args.reuse_overlay_from and (not args.review_id
            or ((args.overlay_case or args.case) == args.case and args.reuse_overlay_from == args.review_id)
            or not re.fullmatch(r'[a-z][a-z0-9_]{2,60}', args.reuse_overlay_from)):
        p.error('Overlay reuse requires separate local review ids')
    output = folder
    if args.review_id:
        if not re.fullmatch(r'[a-z][a-z0-9_]{2,60}', args.review_id):
            p.error('Invalid review id')
        output = folder / args.review_id
        output.mkdir()
    out = output/"device_stills.json"
    receipt = dict(OWNER="ANVIL_FILAMENT_STILL",EXPECTED="HASH_BOUND_VULKAN_READBACK",
                   mode="OFFSCREEN_NO_APK_BUILD_OR_INSTALL",model_sha256=assets["source_sha256"],
                   frames={}, runtime_editor=False, review_profile=profile)
    if extra:
        receipt['excluded_caster'] = extra[0]
    try:
        thermal_admission(output)
        jni_dir, jni_receipt = stage_engine_jni()
        identity = dict(jni_receipt, runner_source_sha256=sha(SOURCE), apk_sha256=sha(APK))
        receipt.update(identity)
        if args.reuse_overlay_from:
            overlay_case = args.overlay_case or args.case
            overlay = reuse_overlay(BASE/overlay_case, args.reuse_overlay_from, identity)
            build = output
            receipt['overlay_reused_from'] = overlay_case+'/'+args.reuse_overlay_from
        else:
            build = Path(tempfile.mkdtemp(prefix='still_source_', dir=output))
            receipt['compile_logs'] = build.name
            overlay = compile_overlay(build)
        receipt['overlay_sha256'] = sha(overlay)
        for name in choice:
            scene, image = folder/(name+".glb"), output/(name+".png")
            scene_hash = sha(scene)
            if not 0 < scene.stat().st_size < 8*2**20 or scene_hash != assets["derived"][name]["sha256"]:
                raise ValueError("ANVIL_STILL_SOURCE_MISMATCH")
            states = thermal_admission(output)
            env = dict(os.environ, CLASSPATH=f"{overlay}:{APK}",
                       LD_LIBRARY_PATH=f"{jni_dir}:{LIB}:/system/lib64:/vendor/lib64",
                       SOLUM_ANVIL_EXPECTED_JNI_SUFFIX=f'/{jni_dir.name}/libfilament-jni.so')
            trace = run(["/system/bin/app_process","-Xmx128m","/system/bin",
                "com.solum.engine.vfx.WaterLayoutStill",scene,image,profile,*extra],
                build, name, env, timeout=25)
            stamp = re.search(r"^LAYOUT_READBACK_PASS backend=VULKAN renderables=(\d+) extent=1280x720"
                rf" simulation=NOT_EXECUTED review={profile} shadowing=true ao=true radius=0\.55"
                r" resolution=0\.5 upsampling=LOW map=1024 normalBias=1\.0 constantBias=0\.001"
                rf" shadowFilter=PCF casterExclusions={len(extra)}$", trace, re.M)
            want = assets["derived"][name].get("renderables",
                assets["solids"]*(assets["linked_placements"] if name=="linked" else 1))
            if not stamp or int(stamp[1])!=want or 'LAYOUT_JNI_CANDIDATE_MAPPED' not in trace.splitlines():
                raise ValueError("ANVIL_FILAMENT_READBACK_UNVERIFIED")
            with image.open("rb") as f:
                png = f.read(24)
            if png[:8]!=b"\x89PNG\r\n\x1a\n" or struct.unpack(">II",png[16:24])!=(1280,720):
                raise ValueError("ANVIL_STILL_FORMAT_UNEXPECTED")
            receipt["frames"][name]=dict(glb_sha256=scene_hash,png_sha256=sha(image),renderables=want,
                exit=0,preflight=states,device_extent="1280x720",backend_actual='VULKAN',
                shadows=True,ao=True,ao_radius=.55)
        receipt.update(REASON_CODE="READBACK_PASS",INPUT_STATE=choice,ACTUAL="DEVICE_FRAMES_CAPTURED",
                       ACTION_TAKEN="REVIEW_OUTPUT_BEFORE_DELIVERY")
    except (OSError, ValueError, RuntimeError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError) as e:
        receipt.update(REASON_CODE=str(e) if isinstance(e,(ValueError,RuntimeError)) else type(e).__name__,
            INPUT_STATE=choice,ACTUAL="INCOMPLETE",ACTION_TAKEN="KEEP_CANONICAL_MODEL_DO_NOT_CLAIM_DEVICE_PASS")
        if isinstance(e, AdmissionBlocked):
            receipt['blocked_preflight'] = e.state
        raise
    finally:
        out.write_text(json.dumps(receipt,indent=2)+"\n")
        print(json.dumps(receipt))


if __name__=="__main__":
    main()
