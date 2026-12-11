"""Durable Reel recording session. Existing renderer, bounded raw FIFO, sealed video parts."""
import csv
import fcntl
import json
import math
import os
from pathlib import Path
import subprocess
import time

import reel
from reel_compile_cache import digest, key_for

R=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
Q=R/'queen_trial'
SEGMENT=180

def check_identity(state, identity):
    if state['identity']!=identity:raise ValueError('REEL_RESUME_INPUT_REVISION_MISMATCH')

def check_ranges(parts):
    cursor=0
    for part in parts:
        if part['start']!=cursor or part['frames']<=0:raise ValueError('REEL_PART_GAP_OR_OVERLAP')
        cursor+=part['frames']
    return cursor

def fixture_files(path):
    data=json.loads(path.read_text());result=[path,Path(data['glb'])]
    for name in ['map','material']:
        if name in data:result.append(Path(data[name]['path']))
    if 'child_fixture' in data:result+=fixture_files(Path(data['child_fixture']))
    return result

def inputs(movie, expected):
    paths=[reel.ROOT/'tools/device_reality_lab/reel_session.py',
        reel.ROOT/'tools/device_reality_lab/run_vfx_visual_proof.sh',
        reel.ROOT/'tools/device_reality_lab/run_queen_camera_trial.sh',
        reel.ROOT/'apps/engine/src/main/java/com/solum/engine/vfx',
        reel.ROOT/'tools/device_reality_lab/probes',
        reel.ROOT/'_work/vfx_compute_native_v1/renderer_candidate/source_view_meadow_profile/libfilament-jni.so',
        Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk'),Q/'camera.json']
    paths+=fixture_files(Q/'scene_fixture.json')
    paths+=[Q/'staged',Q/'movie_sequence.json',Q/'music.m4a'] if movie else [R/'portal_aura_capture_result/playback_portal/staged']
    import hashlib
    return hashlib.sha256((key_for(paths)+f':movie={movie}:frames={expected}:RGBA8:720x1280:60:CRF18:bf0:g180').encode()).hexdigest()

def pts_check(path, count):
    rows=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v',
        '-show_frames','-show_entries','frame=best_effort_timestamp_time','-of','json',str(path)]))['frames']
    if len(rows)!=count or any(abs(float(row['best_effort_timestamp_time'])-i/60)>.00002 for i,row in enumerate(rows)):
        raise ValueError('REEL_FRAME_PTS_MISMATCH')

def validate_parts(root,state):
    first=check_ranges(state['parts'])
    for part in state['parts']:
        path=root/part['path']
        if not path.is_file() or digest(path)!=part['sha256']:raise ValueError('REEL_RESUME_PART_CORRUPT')
        info=reel.video_info(path)
        if int(info['nb_read_frames'])!=part['frames']:raise ValueError('REEL_RESUME_PART_COUNT')
        pts_check(path,part['frames'])
    if first>state['expected_frames']:raise ValueError('REEL_RESUME_PAST_END')
    return first

def accept_closed(root,state,run,start,complete):
    listing=run/'segments.csv'
    if not listing.exists():return
    committed=check_ranges(state['parts'])
    cursor=start
    for row in csv.reader(listing.read_text().splitlines()):
        if len(row)!=3:continue
        path=Path(row[0]);path=path if path.is_absolute() else run/path
        if not path.is_file():continue
        try:count=int(reel.video_info(path)['nb_read_frames'])
        except (subprocess.SubprocessError,KeyError,ValueError):continue
        if cursor<committed:
            cursor+=count;continue
        if cursor!=committed:raise ValueError('REEL_CLOSED_PART_GAP')
        # Only a closed full segment is a recovery checkpoint. The final short
        # tail additionally requires successful native restoration and encoder EOF.
        if count!=SEGMENT and not (complete and count==state['expected_frames']-cursor):break
        pts_check(path,count)
        state['parts'].append({'start':cursor,'frames':count,
            'path':str(path.relative_to(root)),'sha256':digest(path)})
        cursor+=count;committed=cursor
        state['committed_frames']=committed
        reel.save(root/'recording_state.json',state)
        print(f'REEL_COMMITTED={committed}/{state["expected_frames"]}',flush=True)

def assert_no_gpu_owner():
    for path in Path('/proc').glob('[0-9]*/cmdline'):
        try:value=path.read_bytes()
        except OSError:continue
        executable=value.split(b'\0',1)[0].rsplit(b'/',1)[-1]
        if executable in [b'app_process',b'app_process64'] and (b'SolumVfxCoreV3VisualProof' in value or b'SolumReelCodecProof' in value):
            raise RuntimeError('REEL_BLOCKED_BY_ACTIVE_GPU_OWNER:'+path.parent.name)

def record(args):
    root=args.output.resolve()
    expected=math.ceil(json.loads((Q/'movie_sequence.json').read_text())['duration']*60) if args.movie else args.frames
    identity=inputs(args.movie,expected)
    if args.resume:
        state=json.loads((root/'recording_state.json').read_text());check_identity(state,identity)
    else:
        root.mkdir(parents=True,exist_ok=False)
        state={'schema':'solum.reel-session/v1','identity':identity,'movie':args.movie,
            'expected_frames':expected,'parts':[],'committed_frames':0,'status':'PREPARING'}
        reel.save(root/'recording_state.json',state)
    cache=args.dex_cache or R/'reel_probe_v1/dex_cache'
    with (R/'reel_probe_v1/recording.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        start=validate_parts(root,state)
        if start==expected and state.get('status')=='COMPLETE':
            final=root/'Reel.mp4'
            if not final.is_file() or digest(final)!=state['video_sha256']:
                raise ValueError('REEL_COMPLETE_VIDEO_MISSING_OR_CHANGED')
            print('REEL_ALREADY_COMPLETE='+str(root/'Reel.mp4'));return
        if start<expected:
            assert_no_gpu_owner()
            if reel.available_kib()<1400*1024 or __import__('shutil').disk_usage(root).free<768*1024**2:
                raise RuntimeError('REEL_PREFLIGHT_STORAGE_OR_MEMORY')
            initial=reel.battery()
            if initial and (initial['temperature_c']>=42.5 or initial['percentage']<20):
                raise RuntimeError('REEL_PREFLIGHT_THERMAL_OR_BATTERY')
            run=root/f'run_{len(list(root.glob("run_*"))):03d}_{start:04d}';run.mkdir()
            read_fd,write_fd=os.pipe()
            pipe=Path('/proc/self/fd')/str(write_fd)
            env=os.environ.copy();env.update(SOLUM_QUEEN_VIDEO='1',SOLUM_QUEEN_SECONDS='10',
                SOLUM_REEL_PROBE_FRAMES=str(expected-start),SOLUM_REEL_RAW_PIPE=str(pipe),
                SOLUM_REEL_DEX_CACHE=str(cache.resolve()),SOLUM_REEL_PREPARATION_CACHE=str(R/'reel_probe_v1/preparation_cache'),
                SOLUM_VFX_STREAM_ENCODE='1',SOLUM_VFX_CAPTURE_REST_MS=str(args.rest_ms),
                SOLUM_VFX_LAYER_RECEIPTS='0',SOLUM_VFX_NATIVE_MATERIAL_RECEIPTS='0')
            for key in ['SOLUM_REEL_PROBE','SOLUM_REEL_PREPARE_ONLY','SOLUM_VFX_PRESENTATION_START_FRAME']:
                env.pop(key,None)
            if args.movie:
                env.update(SOLUM_QUEEN_MOVIE='1',SOLUM_VFX_PRESENTATION_START_FRAME=str(start))
            elif start:raise RuntimeError('REEL_EXCERPT_RESUME_REQUIRES_MOVIE')
            else:env.pop('SOLUM_QUEEN_MOVIE',None)
            native=encoder=None;intentional=False;failure=None;began=time.monotonic()
            metrics={'peak_owned_rss_kib':0,'minimum_available_kib':reel.available_kib(),
                     'max_battery_temperature_c':None,'rest_ms':args.rest_ms,'first_frame':start}
            state.update(status='RECORDING',active_run=str(run.relative_to(root)))
            reel.save(root/'recording_state.json',state)
            with (run/'host.log').open('w') as host,(run/'encode.log').open('w') as elog:
                try:
                    encoder=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-threads','1',
                        '-filter_threads','1','-f','rawvideo','-pixel_format','rgba','-video_size','720x1280',
                        '-framerate','60','-i','pipe:0','-an','-c:v','libx264','-threads','1','-preset','fast',
                        '-crf','18','-pix_fmt','yuv420p','-bf','0','-g',str(SEGMENT),'-keyint_min',str(SEGMENT),
                        '-sc_threshold','0','-f','segment','-segment_time','3','-reset_timestamps','1',
                        '-segment_list',str(run/'segments.csv'),str(run/'part_%03d.mp4')],
                        stdin=read_fd,stdout=subprocess.DEVNULL,stderr=elog,start_new_session=True)
                    os.close(read_fd);read_fd=None
                    native=subprocess.Popen(['bash','tools/device_reality_lab/run_queen_camera_trial.sh',str(run)],
                        cwd=reel.ROOT,env=env,stdout=host,stderr=subprocess.STDOUT,
                        start_new_session=True,pass_fds=(write_fd,))
                    os.close(write_fd);write_fd=None
                    state['native_runner_pid']=native.pid;reel.save(root/'recording_state.json',state)
                    tick=-1;thermal=-10;last_parts_check=-3
                    while native.poll() is None:
                        elapsed=time.monotonic()-began
                        if elapsed>max(300,(expected-start)*1.0+180):raise RuntimeError('REEL_WATCHDOG')
                        if encoder.poll() is not None:raise RuntimeError('REEL_ENCODER_EARLY_EXIT')
                        if elapsed-tick>=1:
                            tick=elapsed;mem=reel.available_kib()
                            metrics['minimum_available_kib']=min(metrics['minimum_available_kib'],mem)
                            metrics['peak_owned_rss_kib']=max(metrics['peak_owned_rss_kib'],
                                reel.own_rss_kib(native.pid)+reel.own_rss_kib(encoder.pid))
                            if mem<600*1024:raise RuntimeError('REEL_MEMORY_GUARD')
                        if elapsed-thermal>=10:
                            thermal=elapsed;b=reel.battery()
                            if b:
                                metrics['max_battery_temperature_c']=max(metrics['max_battery_temperature_c'] or 0,b['temperature_c'])
                                if b['temperature_c']>=42.5 or b['percentage']<20:raise RuntimeError('REEL_THERMAL_GUARD')
                        if elapsed-last_parts_check>=3:
                            accept_closed(root,state,run,start,False);last_parts_check=elapsed
                            if args.stop_after_frames and state['committed_frames']>=args.stop_after_frames:
                                intentional=True;break
                        time.sleep(.2)
                    if intentional:reel.stop_owned(native)
                    elif native.returncode:raise RuntimeError('REEL_NATIVE_EXIT:'+str(native.returncode))
                    if not intentional:
                        native_receipt=json.loads((run/'process_exit_receipt.json').read_text())
                        render=json.loads((run/'recorded_render_receipt.json').read_text())
                        if native_receipt['CAPTURE_COMPLETE']!=1 or render['rendered_frames']!=expected-start or render['restore_changed_pixels']!=0:
                            raise RuntimeError('REEL_NATIVE_COUNT_OR_RESTORE')
                    encoder.wait(timeout=20)
                    if encoder.returncode:raise RuntimeError('REEL_ENCODER_EXIT:'+str(encoder.returncode))
                    accept_closed(root,state,run,start,not intentional)
                except BaseException as error:
                    failure=error;reel.stop_owned(native)
                    try:encoder.wait(timeout=5)
                    except (subprocess.TimeoutExpired,AttributeError):reel.stop_owned(encoder)
                    accept_closed(root,state,run,start,False)
                finally:
                    reel.stop_owned(native);reel.stop_owned(encoder)
                    for fd in [read_fd,write_fd]:
                        if fd is not None:os.close(fd)
                    metrics['wall_seconds']=time.monotonic()-began
                    reel.save(run/'metrics.json',metrics)
                    state.update(status='PAUSED_CONTROL' if intentional else 'INTERRUPTED' if failure else 'CAPTURED',
                        reason=str(failure) if failure else 'INTENTIONAL_RESUME_CONTROL' if intentional else None,
                        active_run=None,native_runner_pid=None)
                    reel.save(root/'recording_state.json',state)
                    if intentional or failure:
                        reel.save(run/'interruption_receipt.json',{
                            'OWNER':'ReelSession','REASON_CODE':'INTENTIONAL_CHECKPOINT_CONTROL' if intentional else 'CAPTURE_INTERRUPTED',
                            'INPUT_STATE':{'start':start,'expected_frames':expected,'identity':identity},
                            'EXPECTED':'COMPLETE_CAPTURE_OR_SEALED_RECOVERY_CHECKPOINT',
                            'ACTUAL':str(failure) if failure else 'USER_AUTHORIZED_CONTROL_STOP',
                            'ACTION_TAKEN':'STOP_OWNED_PROCESSES_PRESERVE_ONLY_SEALED_CLOSED_PARTS',
                            'committed_frames':state['committed_frames']})
            if failure:raise failure
            if intentional:
                print('REEL_PAUSED_SAFE_AT='+str(state['committed_frames']),flush=True);return
        if check_ranges(state['parts'])!=expected:raise RuntimeError('REEL_FINAL_FRAME_COVERAGE')
        concat=root/'parts.concat.txt'
        concat.write_text(''.join("file '"+str(root/p['path']).replace("'","'\\''")+"'\n" for p in state['parts']))
        final=root/'Reel.mp4';temp=root/'Reel.finalizing.mp4'
        command=['ffmpeg','-hide_banner','-loglevel','error','-threads','1','-f','concat','-safe','0','-i',str(concat)]
        if args.movie:command+=['-i',str(Q/'music.m4a'),'-map','0:v:0','-map','1:a:0','-c:a','aac','-b:a','192k']
        command+=['-c:v','copy','-t',str(expected/60),'-movflags','+faststart','-y',str(temp)]
        subprocess.run(command,check=True)
        info=reel.video_info(temp)
        if int(info['nb_read_frames'])!=expected or (info['width'],info['height'])!=(720,1280):raise RuntimeError('REEL_FINAL_VIDEO_INVALID')
        pts_check(temp,expected)
        if temp.stat().st_size>max(4*1024**2,expected/60*1.2*1024**2):raise RuntimeError('REEL_OUTPUT_SIZE_BUDGET_EXCEEDED')
        temp.replace(final)
        state.update(status='COMPLETE',video='Reel.mp4',video_bytes=final.stat().st_size,
            video_sha256=digest(final),frame_count=expected,pts='PASS',user_visual_verdict='PENDING')
        reel.save(root/'recording_state.json',state)
        print('REEL_COMPLETE='+str(final),flush=True)
