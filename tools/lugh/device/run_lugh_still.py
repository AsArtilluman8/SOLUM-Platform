#!/usr/bin/env python3
"""Device A/B still of Lugh interior light on the Yellow Parrot restaurant (Vulkan, offscreen app_process, no APK build).

Same scene, camera, sun/local-light rig (lighting_preview.source_direct_light_profile), source HDRI and exposure as the
restaurant harness; only the material provider differs:
  off : solum_lugh_lit_* bound with lughEnabled=0 -> standard Filament IBL path (= current SOLUM)
  on  : Lugh probe volume + reflection probes (atlases exported by the host lab from the C++ Lugh modules)
usage: run_lugh_still.py <lugh_dir> <out_dir> [camera ...]
"""
import json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
YP = ROOT / '_work/anvil_3d_20261121/gothic_street_01/ue_yellow_parrot_01'
sys.path[:0] = [str(YP), str(ROOT / 'tools/creator_core')]
import render_anvil_stills as runner                      # noqa: E402  pinned JNI staging
from lighting_preview import source_direct_light_profile  # noqa: E402
from environment_preview import checked_environment      # noqa: E402
from assemble_preview import BASE, json_at               # noqa: E402

SDK = ROOT.parent / 'android-sdk'
CLASSPATH = ROOT / '_work/anvil_3d_20261121/claude_level_design_01/runtime_classpath/filament_gltfio_utils_kotlin_classpath.jar'
GLB = YP / 'yp_window_capture_51/verified_input.glb'
PREVIEW = YP / 'yp_window_capture_51_host/preview.json'
TEMP_LIMIT = 42.5   # same guard as the restaurant harness


def temperature():
    return json.loads(subprocess.run(['termux-battery-status'], capture_output=True, text=True, timeout=20).stdout)['temperature']


def overlay(out):
    a = SDK / 'platforms/android-34/android.jar'; f = runner.FILAMENT; g = runner.GLTFIO
    cls = out / 'classes'; cls.mkdir(parents=True, exist_ok=True)
    src = [str(ROOT / 'tools/lugh/device' / n) for n in ('LughStill.java', 'LughProvider.java')]
    subprocess.run(['javac', '-J-Xmx160m', '-J-XX:ActiveProcessorCount=2', '--release', '8', '-proc:none', '-nowarn',
                    '-cp', f'{a}:{f}:{g}', '-d', str(cls), *src], check=True)
    subprocess.run(['jar', 'cf', str(out / 'lugh.jar'), '-C', str(cls), '.'], check=True)
    subprocess.run([str(SDK / 'build-tools/35.0.0/d8'), '--min-api', '26', '--lib', str(a), '--classpath', str(f),
                    '--classpath', str(g), '--output', str(out / 'overlay.zip'), str(out / 'lugh.jar')], check=True,
                   env=dict(os.environ, JAVA_TOOL_OPTIONS='-Xmx160m -XX:ActiveProcessorCount=2'))
    return out / 'overlay.zip'


def main(lugh_dir, out, *cameras):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    cameras = cameras or ('CineCam_Shot1',)
    preview = json_at(PREVIEW)
    dex = overlay(out)
    pin, ident = runner.stage_engine_jni()
    jni = out / pin.name   # the linker namespace only admits libraries next to the dex (as render_preview.py does)
    jni.mkdir(exist_ok=True)
    import shutil, hashlib
    shutil.copyfile(pin / 'libfilament-jni.so', jni / 'libfilament-jni.so')
    if hashlib.sha256((jni / 'libfilament-jni.so').read_bytes()).hexdigest() != ident['filament_jni_sha256']:
        raise ValueError('LUGH_JNI_COPY_HASH')
    rig = source_direct_light_profile(json_at(BASE / 'batch/placement.json'))
    d = rig['directional']
    ibl_texture, _ = checked_environment(BASE / 'hdr_environment_02')
    with open(GLB, 'rb') as f:
        f.seek(12); n = int.from_bytes(f.read(4), 'little'); f.read(4); g = json.loads(f.read(n))
    lights = g['extensions']['KHR_lights_punctual']['lights']
    env = dict(os.environ, CLASSPATH=f'{dex}:{CLASSPATH}',
               LD_LIBRARY_PATH=f'{jni}:{runner.LIB}:/system/lib64:/vendor/lib64',
               SOLUM_ANVIL_EXPECTED_JNI_SUFFIX=f'/{jni.name}/libfilament-jni.so',
               SOLUM_UE_PREVIEW_SUN=','.join(map(str, preview['sun_forward'])),
               SOLUM_UE_PREVIEW_GLB_BYTES=str(GLB.stat().st_size),
               SOLUM_UE_LOCAL_LIGHT_COUNT=str(len(lights)),
               SOLUM_UE_PREVIEW_SOURCE_IBL=str(ibl_texture),
               SOLUM_UE_SOURCE_DIRECT_RIG=','.join(map(str, [d['runtime_intensity_lux'], *d['runtime_linear_color'],
                    rig['exposure']['linear_multiplier'], rig['ibl']['gain_lux'], int(d['cast_shadows'])])),
               SOLUM_UE_SOURCE_SPOT_SHADOWS=','.join(sorted(rig['spot_shadows'])),
               SOLUM_LUGH_DIR=str(Path(lugh_dir).resolve()))
    receipt = dict(glb=str(GLB), rig=rig, jni=ident, frames={}, classpath=str(CLASSPATH))
    for cam in cameras:
        for mode in ('off', 'on'):
            t = temperature()
            if t >= TEMP_LIMIT:
                receipt['stopped'] = f'TEMP {t}'; break
            png = out / f'{cam}_lugh_{mode}.png'
            e = dict(env, SOLUM_LUGH_MODE=mode, SOLUM_UE_PREVIEW_CAMERA=','.join(map(str, preview['cameras'][cam])))
            t0 = time.time()
            r = subprocess.run(['/system/bin/app_process', '-Xmx288m', f'-Djava.library.path={jni}:{runner.LIB}:/system/lib64:/vendor/lib64', '/system/bin',
                                'com.solum.engine.vfx.LughStill', str(GLB), str(png), 'ao-compact'],
                               env=e, capture_output=True, text=True, timeout=120)
            (out / f'{cam}_lugh_{mode}.log').write_text(r.stdout + r.stderr)
            lines = [l for l in r.stdout.splitlines() if l.startswith(('LUGH_PROVIDER', 'LAYOUT_READBACK_PASS'))]
            receipt['frames'][f'{cam}_{mode}'] = dict(exit=r.returncode, seconds=round(time.time() - t0, 1), temp_before=t, lines=lines)
            print(cam, mode, r.returncode, lines, flush=True)
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=1))


if __name__ == '__main__':
    main(*sys.argv[1:])
