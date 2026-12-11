#!/usr/bin/env python3
"""Reel PROBE: bounded A0/B/A1 Queen recording, unchanged scene and source clock."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
import resource

ROOT = Path(__file__).resolve().parents[2]
PNG_END = b'\x00\x00\x00\x00IEND\xaeB`\x82'

def save(path, value):
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value, indent=2))
    tmp.replace(path)

def available_kib():
    for row in Path('/proc/meminfo').read_text().splitlines():
        if row.startswith('MemAvailable:'):
            return int(row.split()[1])
    raise RuntimeError('MEMAVAILABLE_UNAVAILABLE')

def battery():
    try:
        value=json.loads(subprocess.check_output(
            ['/data/data/com.termux/files/usr/bin/termux-battery-status'],timeout=4))
        return {'temperature_c':float(value['temperature']),'percentage':int(value['percentage'])}
    except (OSError,KeyError,ValueError,subprocess.SubprocessError):
        return None

def video_info(path):
    streams=json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-count_frames', '-show_streams', '-of', 'json', str(path)]))['streams']
    videos=[s for s in streams if s.get('codec_type')=='video']
    if not videos:raise ValueError('REEL_PART_HAS_NO_VIDEO_STREAM')
    return videos[0]

def own_rss_kib(pgid):
    total = 0
    for entry in Path('/proc').iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            if os.getpgid(int(entry.name)) == pgid:
                for row in (entry/'status').read_text().splitlines():
                    if row.startswith('VmRSS:'):
                        total += int(row.split()[1]);break
        except (OSError, ValueError, ProcessLookupError):
            pass
    return total

def stop_owned(proc):
    if proc is not None and proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try:proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL);proc.wait()

def run_case(root, mode, frames, rest):
    if shutil.disk_usage(root).free < 512*1024**2 or available_kib() < 1400*1024:
        raise RuntimeError('REEL_PREFLIGHT_STORAGE_OR_MEMORY')
    initial_battery=battery()
    if initial_battery and (initial_battery['temperature_c']>=42.5 or initial_battery['percentage']<20):
        raise RuntimeError('REEL_PREFLIGHT_THERMAL_OR_BATTERY')
    directory=root/mode;directory.mkdir()
    row={'mode': mode, 'frames': frames, 'rest_ms': rest, 'status': 'RUNNING',
         'width':720,'height':1280,'peak_owned_rss_kib':0,'minimum_available_kib':available_kib(),
         'thermal':initial_battery or 'UNAVAILABLE','codec_service_rss':'UNAVAILABLE',
         'quality':'PENDING_MATCHED_FRAME_COMPARISON'}
    save(directory/'benchmark.json',row)
    env=os.environ.copy()
    env.update(SOLUM_QUEEN_VIDEO='1',SOLUM_QUEEN_SECONDS='10',SOLUM_REEL_PROBE_FRAMES=str(frames),
               SOLUM_VFX_STREAM_ENCODE='1',SOLUM_VFX_LAYER_RECEIPTS='0',
               SOLUM_VFX_NATIVE_MATERIAL_RECEIPTS='0',SOLUM_VFX_CAPTURE_REST_MS=str(rest))
    if mode=='B':env['SOLUM_REEL_PROBE']='1'
    else:env.pop('SOLUM_REEL_PROBE',None)
    native=encoder=None
    cpu_before=resource.getrusage(resource.RUSAGE_CHILDREN)
    started=time.monotonic();first_frame=None
    with (directory/'host.log').open('w') as log, (directory/'encode.log').open('w') as encode_log:
        try:
            native=subprocess.Popen(['bash','tools/device_reality_lab/run_queen_camera_trial.sh',str(directory)],
                cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            row['native_runner_pid']=native.pid;save(directory/'benchmark.json',row)
            index=0
            last_monitor=-1
            last_thermal=-10
            while native.poll() is None or (mode!='B' and index<frames):
                elapsed=time.monotonic()-started
                if elapsed>300:raise RuntimeError('REEL_CASE_WATCHDOG_300_SECONDS')
                if elapsed-last_monitor>=1:
                    mem=available_kib();row['minimum_available_kib']=min(row['minimum_available_kib'],mem)
                    row['peak_owned_rss_kib']=max(row['peak_owned_rss_kib'],own_rss_kib(native.pid)
                        +(own_rss_kib(encoder.pid) if encoder is not None else 0))
                    if mem<600*1024:raise RuntimeError('REEL_AVAILABLE_MEMORY_FLOOR')
                    last_monitor=elapsed
                if elapsed-last_thermal>=10:
                    current=battery();last_thermal=elapsed
                    if current:
                        row['maximum_battery_temperature_c']=max(row.get('maximum_battery_temperature_c',0),current['temperature_c'])
                        if current['temperature_c']>=42.5 or current['percentage']<20:
                            raise RuntimeError('REEL_THERMAL_OR_BATTERY_STOP')
                if encoder is not None and encoder.poll() is not None:
                    raise RuntimeError('SOURCE_ENCODER_EARLY_EXIT')
                if mode!='B' and index<frames:
                    path=directory/'projectile_frames'/('frame_%03d.png'%index)
                    if path.exists():
                        data=path.read_bytes()
                        if data.endswith(PNG_END):
                            if first_frame is None:first_frame=time.monotonic()-started
                            if encoder is None:
                                encoder=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error',
                                    '-threads','1','-filter_threads','1','-f','image2pipe','-framerate','60',
                                    '-vcodec','png','-i','pipe:0','-an','-c:v','libx264','-threads','1',
                                    '-preset','fast','-crf','18','-pix_fmt','yuv420p',str(directory/'source.mp4')],
                                    stdin=subprocess.PIPE,stderr=encode_log,start_new_session=True)
                            encoder.stdin.write(data);encoder.stdin.flush()
                            # Retain exactly the same three quality frames as Reel.
                            if index not in {0,frames//2,frames-1}:path.unlink()
                            index+=1
                    elif native.poll() is not None:
                        raise RuntimeError('HOST_EXIT:'+str(native.returncode)+':MISSING_FRAME:'+str(index)+':SEE_HOST_LOG')
                time.sleep(.05)
            if native.returncode:raise RuntimeError('NATIVE_EXIT:'+str(native.returncode))
            if encoder is not None:
                encoder.stdin.close();encoder.wait(timeout=15)
                if encoder.returncode:raise RuntimeError('SOURCE_ENCODER_FAILED')
            receipt=json.loads((directory/'process_exit_receipt.json').read_text())
            if receipt['CAPTURE_COMPLETE']!=1:raise RuntimeError('NATIVE_CAPTURE_INCOMPLETE')
            render=json.loads((directory/'recorded_render_receipt.json').read_text())
            if render['rendered_frames']!=frames or render['restore_changed_pixels']!=0:
                raise RuntimeError('RANGE_OR_SOURCE_RESTORE_FAILED')
            video=directory/('reel.mp4' if mode=='B' else 'source.mp4')
            info=video_info(video)
            if int(info['nb_read_frames'])!=frames or (info['width'],info['height'])!=(720,1280):
                raise RuntimeError('VIDEO_RANGE_OR_RASTER_FAILED')
            row.update(status='MECHANICS_PASS_QUALITY_PENDING',
                wall_seconds=time.monotonic()-started,first_source_frame_seconds=first_frame,
                video=str(video),codec=info['codec_name'],video_bytes=video.stat().st_size)
            for line in (directory/'device.log').read_text().splitlines():
                if line.startswith('RECORDING_LOOP_WALL_MS='):
                    row['native_record_and_encode_loop_seconds']=int(line.split()[0].split('=')[1])/1000
            cpu_after=resource.getrusage(resource.RUSAGE_CHILDREN)
            row['owned_child_user_cpu_seconds']=cpu_after.ru_utime-cpu_before.ru_utime
            row['owned_child_system_cpu_seconds']=cpu_after.ru_stime-cpu_before.ru_stime
            row['cpu_scope']='WAITED_CHILD_PROCESS_TREES_INCLUDING_PREPARATION_AND_SOURCE_ENCODER; EXCLUDES_EXTERNAL_CODEC_SERVICE'
        except BaseException as error:
            row.update(status='FAILED',reason=str(error),wall_seconds=time.monotonic()-started)
            raise
        finally:
            stop_owned(native);stop_owned(encoder)
            save(directory/'benchmark.json',row)
    return row

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('--frames',type=int,default=12)
    parser.add_argument('--rest-ms',type=int,default=100)
    parser.add_argument('--cases',nargs='+',choices=['A0','B','A1'],default=None,
                        help='Explicit legacy comparison only; default uses compact raw stream.')
    parser.add_argument('--dex-cache',type=Path)
    parser.add_argument('--movie',action='store_true',help='Record complete existing42.43second Queen sequence.')
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--stop-after-frames',type=int,default=0,help='Diagnostic deliberate checkpoint interruption.')
    args=parser.parse_args()
    if not 2<=args.frames<=3000 or not 100<=args.rest_ms<=1000:raise ValueError('REEL_RANGE_OR_PACING')
    if args.cases is None:
        from reel_session import record
        record(args);return
    if args.movie or args.resume or args.frames>180:raise ValueError('LEGACY_COMPARISON_BOUNDED_ONLY')
    if args.dex_cache:
        os.environ['SOLUM_REEL_DEX_CACHE']=str(args.dex_cache.resolve())
    args.output.mkdir(parents=True,exist_ok=False)
    result={'schema':'solum.reel-probe/v1','status':'RUNNING','cases':[]}
    for case in args.cases:
        print('REEL_CASE='+case,flush=True)
        result['cases'].append(run_case(args.output,case,args.frames,args.rest_ms))
        save(args.output/'result.json',result)
        print(json.dumps(result['cases'][-1]),flush=True)
        time.sleep(2) # No overlapping native renders or encoders.
    result['status']='MECHANICS_COMPLETE_QUALITY_AND_VALUE_NOT_YET_ACCEPTED'
    save(args.output/'result.json',result)

if __name__=='__main__':main()
