"""Bounded animation fixture adapter to existing Reel raw transport/Filament proof.

No second renderer. Keep completed Reel identity/code intact. No source fixture edits.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import math
import re
import reel
import reel_session

R = reel_session.R


def capture_interval(frames):
    # Native source starts at 1/60s and uses an exclusive timestamp end.
    # Give it one-step headroom; the independent frame limit still caps output.
    return (frames+1)/60.


def validate_receipts(native, render, frames):
    if native.get('ACTUAL') != 0 or native.get('CAPTURE_COMPLETE') != 1 or render.get('rendered_frames') != frames or render.get('restore_changed_pixels') != 0:
        raise ValueError('QUEEN_PREVIEW_INCOMPLETE_OR_RESTORE_MISMATCH')


def thermal_blocked(battery, max_temp_c=42.5):
    if not math.isfinite(max_temp_c) or not 40<=max_temp_c<=45:
        raise ValueError('QUEEN_PREVIEW_THERMAL_LIMIT_BOUND')
    return battery is not None and (battery['temperature_c']>=max_temp_c or battery['percentage']<20)


def environment_overrides(profile):
    if profile=='neutral':return {}
    if profile=='vfx-empty':return dict(SOLUM_VFX_STAGE='0',SOLUM_VFX_REVIEW_FLOOR_ONLY='0',SOLUM_VFX_REVIEW_SCENE_LIGHT='0')
    if profile not in ('city-day','city-night'):raise ValueError('QUEEN_PREVIEW_ENVIRONMENT_UNKNOWN')
    return dict(SOLUM_VFX_MEADOW_TIME='DAY' if profile=='city-day' else 'NIGHT',
        SOLUM_VFX_REVIEW_CITY_SET='1',SOLUM_REEL_CANONICAL_ENV='1',
        SOLUM_VFX_STAGE='0',SOLUM_VFX_REVIEW_SCENE_LIGHT='0')


def memory_limit_kib(min_available_mib=600):
    # User-authorized bounded movie capture floor; default remains600MiB.
    if not math.isfinite(min_available_mib) or not 500<=min_available_mib<=600:
        raise ValueError('QUEEN_PREVIEW_MEMORY_LIMIT_BOUND')
    return int(min_available_mib*1024)

def recorded_window_options(assets,binding,start_frame):
    if not isinstance(start_frame,int) or start_frame<0 or start_frame>9999 or not isinstance(binding,str) or not re.fullmatch(r'[A-Za-z0-9_.-]+\.json',binding) or '..' in binding:
        raise ValueError('RECORDED_WINDOW_INPUT_BOUND')
    root=Path(assets).resolve()
    if not (root/'assets/env/p63/vfx/imported_layer'/binding).is_file():raise ValueError('RECORDED_WINDOW_BINDING_MISSING')
    return dict(SOLUM_VFX_RECORDED_ASSETS=str(root),SOLUM_VFX_RECORDED_BINDING=binding,SOLUM_VFX_SOURCE_WINDOW_START_FRAME=str(start_frame))

def render(fixture, camera, output, frames,start=0.,rest_ms=100,queue=False,max_temp_c=42.5,floor_y=0.,environment='neutral',min_available_mib=600,source_assets=None,source_binding=None,source_start_frame=0):
    memory_limit=memory_limit_kib(min_available_mib)
    thermal_blocked(None,max_temp_c)
    environment_options=environment_overrides(environment)
    if not math.isfinite(floor_y) or not -.5<=floor_y<=0:
        raise ValueError('QUEEN_PREVIEW_FLOOR_BOUND')
    if not 2 <= frames <= 180:
        raise ValueError('QUEEN_PREVIEW_FRAME_BOUND')
    if not math.isfinite(start) or not 0<=start<=42.433333 or not 100<=rest_ms<=750:
        raise ValueError('QUEEN_PREVIEW_TIME_OR_REST_BOUND')
    output.mkdir(parents=True, exist_ok=False)
    if reel.available_kib() < 1400*1024 or shutil.disk_usage(output).free < 768*1024**2:
        raise RuntimeError('QUEEN_PREVIEW_PREFLIGHT_MEMORY_OR_STORAGE')
    b = reel.battery()
    if thermal_blocked(b,max_temp_c):
        raise RuntimeError('QUEEN_PREVIEW_PREFLIGHT_THERMAL')
    if not queue:reel_session.assert_no_gpu_owner()
    read_fd, write_fd = os.pipe()
    env = os.environ.copy()
    env.update(SOLUM_VFX_PROOF_PHASE='imported_layer', SOLUM_VFX_IMPORTED_LAYER='1',
        SOLUM_VFX_IMPORTED_DEPTH_SUBUV='1', SOLUM_VFX_DIAGNOSTIC_PANIC='1',
        SOLUM_VFX_RECORDED_ASSETS=str(R/'portal_aura_capture_result/playback_portal/staged'),
        SOLUM_VFX_RECORDED_BINDING='59e87b4acce07edad0c5256e0d26d2da.binding.json',
        SOLUM_VFX_NATIVE_LIBRARY='_work/vfx_compute_native_v1/renderer_candidate/source_view_meadow_profile/libfilament-jni.so',
        SOLUM_VFX_RECORDED_EXPOSURE='NEUTRAL_DIAGNOSTIC', SOLUM_VFX_RECORDED_VIEW_PROFILE='UE51_CONSTRUCTOR',
        SOLUM_VFX_REVIEW_PNG_MIPS='1', SOLUM_VFX_REVIEW_FLOAT_MIPS='1', SOLUM_VFX_STAGE='1',
        SOLUM_VFX_REVIEW_FLOOR_STYLE='GRAPHITE', SOLUM_VFX_REVIEW_FLOOR_ONLY='1',
        SOLUM_VFX_REVIEW_SCENE_LIGHT='1', SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX='5',
        SOLUM_VFX_REVIEW_BLOOM='ON', SOLUM_VFX_REVIEW_FLOOR_Y=str(floor_y),
        SOLUM_VFX_REVIEW_GLTF_FIXTURE=str(fixture.resolve()) if fixture is not None else '',
        SOLUM_VFX_PRESENTATION_CAMERA=str(camera.resolve()), SOLUM_VFX_PRESENTATION_TIME_OFFSET=str(start),
        SOLUM_VFX_PRESENTATION_ORIGIN='0,1.12,-34', SOLUM_VFX_CAPTURE_PORTRAIT='1',
        SOLUM_VFX_CAPTURE_REST_MS=str(rest_ms), SOLUM_VFX_PRESENTATION_CAPTURE_SECONDS=str(capture_interval(frames)),
        SOLUM_VFX_RECORDED_CAPTURE_SIZE='1280', SOLUM_REEL_PROBE_FRAMES=str(frames),
        SOLUM_REEL_RAW_PIPE='/proc/self/fd/'+str(write_fd), SOLUM_VFX_STREAM_ENCODE='1',
        SOLUM_REEL_DEX_CACHE=str(R/'reel_probe_v1/dex_cache'),
        SOLUM_REEL_PREPARATION_CACHE=str(R/'reel_probe_v1/preparation_cache'),
        SOLUM_VFX_LAYER_RECEIPTS='0', SOLUM_VFX_NATIVE_MATERIAL_RECEIPTS='0')
    # Environment owner is canonical SolumSceneRuntimeCore, not another light
    # rig in front of a generated sky. Neutral captures stay byte-compatible.
    for key in ['SOLUM_VFX_MEADOW_TIME','SOLUM_VFX_REVIEW_CITY_SET','SOLUM_REEL_CANONICAL_ENV']:
        env.pop(key,None)
    env.update(environment_options)
    if fixture is None:env.pop('SOLUM_VFX_REVIEW_GLTF_FIXTURE',None)
    if source_assets is not None:
        env.update(recorded_window_options(source_assets,source_binding,source_start_frame))
        # A source owner keeps its recorded world space. Portal relocation is
        # exclusive to the existing actor/city fixture path above.
        env.pop('SOLUM_VFX_PRESENTATION_ORIGIN',None)
        env.pop('SOLUM_VFX_PRESENTATION_CAPTURE_SECONDS',None)
        # The legacy prepared-resource cache is per asset root, not per
        # binding; don't reuse another binding's zipped closure from that root.
        env.pop('SOLUM_REEL_PREPARATION_CACHE',None)
    for k in ['SOLUM_REEL_PROBE', 'SOLUM_REEL_PREPARE_ONLY', 'SOLUM_VFX_PRESENTATION_SEQUENCE',
              'SOLUM_VFX_RECORDED_SINGLE_FRAME', 'SOLUM_VFX_PRESENTATION_START_FRAME']:
        env.pop(k, None)
    native = encoder = None
    metrics = {'peak_owned_rss_kib': 0, 'minimum_available_kib': reel.available_kib(), 'max_battery_temperature_c': None,
               'battery_temperature_limit_c':max_temp_c,'minimum_available_limit_mib':min_available_mib}
    began = time.monotonic()
    failure = None
    with (R/'reel_probe_v1/recording.lock').open('a') as lock, (output/'host.log').open('w') as log, (output/'encode.log').open('w') as elog:
        fcntl.flock(lock, fcntl.LOCK_EX | (0 if queue else fcntl.LOCK_NB))
        try:
            metrics['queue_wait_seconds']=time.monotonic()-began;began=time.monotonic()
            reel_session.assert_no_gpu_owner()
            b=reel.battery()
            if thermal_blocked(b,max_temp_c):raise RuntimeError('QUEEN_PREVIEW_PREFLIGHT_THERMAL')
            encoder = subprocess.Popen(['ffmpeg', '-v', 'error', '-threads', '1', '-filter_threads', '1',
                '-f', 'rawvideo', '-pixel_format', 'rgba', '-video_size', '720x1280', '-framerate', '60', '-i', 'pipe:0',
                '-an', '-c:v', 'libx264', '-threads', '1', '-preset', 'fast', '-crf', '18', '-pix_fmt', 'yuv420p',
                '-bf', '0', '-g', '180', '-movflags', '+faststart', str(output/'Reel.mp4')],
                stdin=read_fd, stdout=subprocess.DEVNULL, stderr=elog, start_new_session=True)
            os.close(read_fd); read_fd = None
            native = subprocess.Popen(['bash', 'tools/device_reality_lab/run_vfx_visual_proof.sh',
                '/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk', str(output)],
                cwd=reel.ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True, pass_fds=(write_fd,))
            os.close(write_fd); write_fd = None
            next_thermal = 0
            while native.poll() is None:
                elapsed = time.monotonic()-began
                if elapsed > 300 or encoder.poll() is not None:
                    raise RuntimeError('QUEEN_PREVIEW_WATCHDOG_OR_ENCODER_EXIT')
                mem = reel.available_kib()
                metrics['minimum_available_kib'] = min(metrics['minimum_available_kib'], mem)
                metrics['peak_owned_rss_kib'] = max(metrics['peak_owned_rss_kib'], reel.own_rss_kib(native.pid)+reel.own_rss_kib(encoder.pid))
                if mem < memory_limit:
                    raise RuntimeError('QUEEN_PREVIEW_MEMORY_GUARD')
                if elapsed >= next_thermal:
                    next_thermal = elapsed+10; b = reel.battery()
                    if b:
                        metrics['max_battery_temperature_c'] = max(metrics['max_battery_temperature_c'] or 0, b['temperature_c'])
                        if thermal_blocked(b,max_temp_c):
                            raise RuntimeError('QUEEN_PREVIEW_THERMAL_GUARD')
                time.sleep(1)
            encoder.wait(timeout=15)
            if native.returncode or encoder.returncode:
                raise RuntimeError('QUEEN_PREVIEW_PROCESS_EXIT:'+str((native.returncode, encoder.returncode)))
            validate_receipts(json.loads((output/'process_exit_receipt.json').read_text()),
                json.loads((output/'recorded_render_receipt.json').read_text()), frames)
            info = reel.video_info(output/'Reel.mp4')
            if int(info['nb_read_frames']) != frames:
                raise ValueError('QUEEN_PREVIEW_ENCODE_COUNT')
            reel_session.pts_check(output/'Reel.mp4', frames)
        except BaseException as error:
            failure = str(error)
            raise
        finally:
            reel.stop_owned(native); reel.stop_owned(encoder)
            for fd in [read_fd, write_fd]:
                if fd is not None:
                    os.close(fd)
            metrics.update(wall_seconds=time.monotonic()-began, failure=failure,
                fixture=str(fixture), camera=str(camera), frames=frames, environment=environment,mode='EXISTING_REEL_RAW_TRANSPORT')
            reel.save(output/'preview_receipt.json', metrics)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('fixture', type=Path); p.add_argument('camera', type=Path); p.add_argument('output', type=Path)
    p.add_argument('--frames', type=int, default=78)
    p.add_argument('--start',type=float,default=0.)
    p.add_argument('--rest-ms',type=int,default=100)
    p.add_argument('--queue',action='store_true',help='Wait for existing recorder ownership; never overlap GPU owners')
    p.add_argument('--max-temp-c',type=float,default=42.5,help='Explicit battery-temperature stop threshold,40..45C;default42.5 unchanged')
    p.add_argument('--floor-y',type=float,default=0.,help='Lower diagnostic floor beneath an explicit city ground; bounded-.5..0m')
    p.add_argument('--environment',choices=['neutral','city-day','city-night'],default='neutral')
    p.add_argument('--min-available-mib',type=int,default=600,help='Explicit user-authorized560..600MiB stop; default600 unchanged')
    a = p.parse_args(); render(a.fixture, a.camera, a.output, a.frames,a.start,a.rest_ms,a.queue,a.max_temp_c,a.floor_y,a.environment,a.min_available_mib)
