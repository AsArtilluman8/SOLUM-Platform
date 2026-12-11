#!/usr/bin/env python3
"""Device (Vulkan, offscreen app_process) stills of a check_anvil_outfit.py review folder, using the same
WaterLayoutStill runner, pinned JNI and review profile as render_anvil_stills.py. The 2026-11-18 APK was deleted by the
owner, so the Filament/gltfio/utils Java classes come from the hash-recorded classpath substitute
(claude_level_design_01/runtime_classpath), as render_preview.py already does. No APK build or install.
usage: render_outfit_stills.py <review_dir> name [name ...]
"""
import json, re, struct, sys, tempfile
from pathlib import Path
import render_anvil_stills as r

SUB = r.ROOT/'_work/anvil_3d_20261121/claude_level_design_01/runtime_classpath/filament_gltfio_utils_kotlin_classpath.jar'


def main(folder, *names):
    folder = Path(folder); receipt = json.loads((folder/'receipt.json').read_text())
    r.thermal_admission(folder)
    jni_dir, ident = r.stage_engine_jni()
    build = Path(tempfile.mkdtemp(prefix='still_source_', dir=folder))
    r.SOURCE = Path(__file__).with_name('device') / 'WaterLayoutStill.java'   # 32 MiB budget copy
    overlay = r.compile_overlay(build)
    # the linker namespace only admits the JNI next to the dex (same as render_preview.py / run_lugh_still.py)
    pinned = build/jni_dir.name; pinned.mkdir()
    r.shutil.copyfile(jni_dir/'libfilament-jni.so', pinned/'libfilament-jni.so')
    if r.sha(pinned/'libfilament-jni.so') != ident['filament_jni_sha256']: raise ValueError('OUTFIT_JNI_COPY')
    jni_dir = pinned
    out = dict(ident, runner_source=str(r.SOURCE), runner_source_sha256=r.sha(r.SOURCE), classpath_substitute=str(SUB), classpath_substitute_sha256=r.sha(SUB), overlay_sha256=r.sha(overlay), frames={})
    for name in names:
        scene, image = folder/(name+'.glb'), folder/(name+'.png')
        if r.sha(scene) != receipt['derived'][name]['sha256']: raise ValueError('OUTFIT_GLB_HASH')
        states = r.thermal_admission(folder)
        env = dict(r.os.environ, CLASSPATH=f'{overlay}:{SUB}', LD_LIBRARY_PATH=f'{jni_dir}:{r.LIB}:/system/lib64:/vendor/lib64',
                   SOLUM_ANVIL_EXPECTED_JNI_SUFFIX=f'/{jni_dir.name}/libfilament-jni.so')
        trace = r.run(['/system/bin/app_process', '-Xmx128m', '/system/bin', 'com.solum.engine.vfx.WaterLayoutStill',
                       scene, image, r.REVIEW_PROFILE], build, name, env, timeout=40)
        stamp = re.search(r'^LAYOUT_READBACK_PASS backend=VULKAN renderables=(\d+) extent=1280x720', trace, re.M)
        if not stamp or int(stamp[1]) != receipt['derived'][name]['renderables'] or 'LAYOUT_JNI_CANDIDATE_MAPPED' not in trace:
            raise ValueError('OUTFIT_READBACK_UNVERIFIED ' + name)
        with image.open('rb') as f: png = f.read(24)
        if png[:8] != b'\x89PNG\r\n\x1a\n' or struct.unpack('>II', png[16:24]) != (1280, 720): raise ValueError('OUTFIT_STILL_FORMAT')
        out['frames'][name] = dict(png_sha256=r.sha(image), preflight=states, backend_actual='VULKAN')
        print(name, 'VULKAN_READBACK_PASS', flush=True)
    (folder/'device_stills.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main(*sys.argv[1:])
