#!/usr/bin/env python3
"""Sequential native readback + one-thread encoder; bounded PNG retention, resumable parts."""
import argparse,hashlib,json,os,shutil,signal,subprocess,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
Q=Path('/root/.local/state/solum-codex/644af050bc09e8fe/queen_trial')
DEST=Path('/storage/emulated/0/Download/SOLUM_QUEEN_TRIAL')
PNG_END=b'\x00\x00\x00\x00IEND\xaeB\x60\x82'
def save(path,data):
    temporary=path.with_suffix(path.suffix+'.tmp');temporary.write_text(json.dumps(data,indent=2));temporary.replace(path)
def video_frames(path):
    r=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-count_frames','-show_entries','stream=nb_read_frames','-of','json',str(path)],check=True,capture_output=True,text=True)
    return int(json.loads(r.stdout)['streams'][0]['nb_read_frames'])
def main():
    p=argparse.ArgumentParser();p.add_argument('--rest-ms',type=int,default=250);a=p.parse_args()
    if not 150<=a.rest_ms<=1000:raise ValueError('REST_BUDGET')
    DEST.mkdir(parents=True,exist_ok=True)
    expected=round(json.loads((Q/'movie_sequence.json').read_text())['duration']*60)
    progress=DEST/'recording_state.json'
    state=json.loads(progress.read_text()) if progress.exists() else {'schema':'solum.native-movie-recording/v1','parts':[],'encoded_frames':0}
    # Only declared, verified existing parts establish resume authority.
    first=0
    for part in state['parts']:
        if part['start_frame']!=first or video_frames(Path(part['path']))!=part['frames']:raise ValueError('RESUME_PART_MISMATCH')
        first+=part['frames']
    if first<expected:
        capture=DEST/('capture_from_%04d'%first)
        if capture.exists():raise ValueError('CAPTURE_EXISTS_CHECK_PROCESS_RECEIPT_BEFORE_RETRY')
        capture.mkdir();part_file=DEST/('native_part_%04d.mp4'%first)
        env=os.environ.copy();env.update(SOLUM_QUEEN_MOVIE='1',SOLUM_QUEEN_VIDEO='1',SOLUM_VFX_STREAM_ENCODE='1',SOLUM_VFX_PRESENTATION_START_FRAME=str(first),SOLUM_VFX_CAPTURE_REST_MS=str(a.rest_ms))
        log=(capture/'host.log').open('w')
        native=subprocess.Popen(['bash','tools/device_reality_lab/run_queen_camera_trial.sh',str(capture)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        ffmpeg=None;encoded=0;encode_log=(capture/'encode.log').open('w')
        try:
            for index in range(first,expected):
                path=capture/'projectile_frames'/('frame_%03d.png'%index)
                while True:
                    if path.exists() and 0<path.stat().st_size<16*1024*1024:
                        data=path.read_bytes()
                        if data.endswith(PNG_END):break
                    if native.poll() is not None:raise RuntimeError('NATIVE_EXIT_BEFORE_FRAME:'+str(index)+':'+str(native.returncode))
                    time.sleep(.1)
                if ffmpeg is None:
                    ffmpeg=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','1','-filter_threads','1','-f','image2pipe','-framerate','60','-vcodec','png','-i','pipe:0','-an','-c:v','libx264','-threads','1','-preset','fast','-crf','18','-pix_fmt','yuv420p','-movflags','frag_keyframe+empty_moov',str(part_file)],stdin=subprocess.PIPE,stderr=encode_log)
                ffmpeg.stdin.write(data);ffmpeg.stdin.flush();encoded+=1
                if index in {0,400,1020,1565,2050,expected-1}:
                    representative=DEST/'representative_png';representative.mkdir(exist_ok=True);shutil.copyfile(path,representative/path.name)
                # Owned generated frame accepted by encoder; source assets/ZIP untouched.
                path.unlink()
                if encoded%30==0:
                    state.update(encoded_frames=first+encoded,expected_frames=expected,status='RECORDING',native_pid=native.pid)
                    save(progress,state);print('ENCODED=%d/%d'%(first+encoded,expected),flush=True)
            native.wait()
            if native.returncode:raise RuntimeError('NATIVE_EXIT:'+str(native.returncode))
            receipt=json.loads((capture/'process_exit_receipt.json').read_text())
            if receipt['CAPTURE_COMPLETE']!=1:raise RuntimeError('CAPTURE_NOT_COMPLETE')
        finally:
            if native.poll() is None:
                os.killpg(native.pid,signal.SIGTERM);native.wait(timeout=15)
            if ffmpeg is not None:
                ffmpeg.stdin.close();ffmpeg.wait()
            log.close();encode_log.close()
            if encoded and part_file.exists() and video_frames(part_file)==encoded:
                state['parts'].append({'start_frame':first,'frames':encoded,'path':str(part_file),'native_complete':native.poll()==0})
                state['encoded_frames']=first+encoded;save(progress,state)
    if sum(p['frames'] for p in state['parts'])!=expected:raise RuntimeError('MOVIE_FRAME_COVERAGE')
    concat=DEST/'native_parts.concat.txt';concat.write_text(''.join("file '"+p['path']+"'\n" for p in state['parts']))
    final=DEST/'SOLUM_QUEEN_CAMERA_TRIAL.mp4'
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','1','-f','concat','-safe','0','-i',str(concat),'-i',str(Q/'music.m4a'),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k','-t',str(expected/60),'-movflags','+faststart',str(final)],check=True)
    if video_frames(final)!=expected:raise RuntimeError('FINAL_FRAME_COUNT')
    state.update(status='COMPLETE_REQUIRES_VISUAL_REVIEW',video=str(final),expected_frames=expected)
    save(progress,state);print(str(final),flush=True)
if __name__=='__main__':main()
