#!/usr/bin/env python3
"""Bounded offline SDR video -> flipbook resource; NOT a simulation or renderer."""
import argparse
import fcntl
import json
import math
import os
from pathlib import Path
import select
import shutil
import subprocess
import tempfile
import time
from PIL import Image
from vfx_prepare_image import digest, key_alpha, MAX_BYTES, MAX_PIXELS

MAX_SOURCE_BYTES = 64 * 1024 * 1024
MAX_FRAMES = 256
DECODE_SECONDS = 120


def number(value, minimum, maximum):
    return type(value) in (int, float) and math.isfinite(value) and minimum <= value <= maximum


def probe(source):
    command = ['ffprobe', '-v', 'error', '-protocol_whitelist', 'file,pipe',
        '-select_streams', 'v:0', '-show_entries',
        'stream=width,height,color_transfer,color_space,color_primaries,pix_fmt:format=duration',
        '-of', 'json', str(source)]
    try:
        result = subprocess.run(command, capture_output=True, timeout=10)
        if result.returncode or len(result.stdout) > 65536:
            raise ValueError('VIDEO_PROBE_REJECTED')
        value = json.loads(result.stdout)
        stream = value['streams'][0]
        width, height = int(stream['width']), int(stream['height'])
        duration = float(value['format']['duration'])
        if not (0 < width <= 8192 and 0 < height <= 8192 and width*height <= 16*1024*1024):
            raise ValueError('VIDEO_SOURCE_PIXEL_BUDGET')
        if not number(duration, .001, 86400):
            raise ValueError('VIDEO_SOURCE_DURATION_INVALID')
        if stream.get('color_transfer', 'unknown') not in ('unknown', 'unspecified', 'bt709', 'iec61966-2-1'):
            raise ValueError('VIDEO_HDR_OR_TRANSFER_UNSUPPORTED')
        return stream, duration
    except (KeyError, IndexError, json.JSONDecodeError) as error:
        raise ValueError('VIDEO_PROBE_METADATA_MISSING') from error


def read_frame(stream, count, deadline):
    data = bytearray()
    while len(data) < count:
        remaining = deadline-time.monotonic()
        if remaining <= 0:
            raise ValueError('VIDEO_DECODE_TIMEOUT')
        ready, _, _ = select.select([stream], [], [], remaining)
        if not ready:
            raise ValueError('VIDEO_DECODE_TIMEOUT')
        chunk = os.read(stream.fileno(), min(count-len(data), 65536))
        if not chunk:
            raise ValueError('VIDEO_DECODE_SHORT_FRAME')
        data.extend(chunk)
    return bytes(data)


def prepare(source, output, *, start=0, duration=1, fps=24, width=128, height=128,
            key=None, threshold=0, feather=0, onset=0, loop=False, fade_in=0, fade_out=0):
    source, output = Path(source).resolve(), Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError('VIDEO_OUTPUT_EXISTS')
    if not source.is_file() or source.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError('VIDEO_SOURCE_BYTE_BUDGET')
    if source.suffix.lower() not in ('.mp4', '.mkv', '.mov', '.webm', '.avi'):
        raise ValueError('VIDEO_CONTAINER_UNSUPPORTED')
    if not (number(start, 0, 86400) and number(duration, .001, 60) and number(fps, 1, 60)):
        raise ValueError('VIDEO_TIME_OR_FPS_INVALID')
    # Include the endpoint sample. The final partial sampling interval is explicit.
    count = math.floor(duration*fps+1e-8)+1
    if not 2 <= count <= MAX_FRAMES:
        raise ValueError('VIDEO_FRAME_BUDGET')
    if any(type(v) is not int or not 1 <= v <= 4096 for v in (width, height)):
        raise ValueError('VIDEO_TILE_SIZE_INVALID')
    columns = math.ceil(math.sqrt(count)); rows = math.ceil(count/columns)
    capacity = columns*rows
    aw, ah = columns*width, rows*height
    if aw > 4096 or ah > 4096 or aw*ah > MAX_PIXELS:
        raise ValueError('VIDEO_ATLAS_PIXEL_BUDGET')
    length = (count-1)/fps
    if length < .05:
        raise ValueError('VIDEO_NATIVE_LIFETIME_MINIMUM_0_05_SECONDS')
    if type(loop) is not bool or not number(onset,0,5) or any(
            not number(v,0,length) for v in (fade_in,fade_out)) or fade_in+fade_out > length:
        raise ValueError('VIDEO_PLAYBACK_RANGE_INVALID')
    # Validate shared key parameters before any decoder is started.
    key_alpha(Image.new('RGBA',(1,1)),key,threshold,feather)
    source_hash = digest(source)
    metadata, source_duration = probe(source)
    if start+length >= source_duration-1e-6:
        raise ValueError('VIDEO_TRIM_RANGE_NO_ENDPOINT_SAMPLE')
    output.parent.mkdir(parents=True,exist_ok=True)
    with (output.parent/'.vfx-video-cook.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if output.exists() or output.is_symlink():
            raise FileExistsError('VIDEO_OUTPUT_EXISTS')
        staging=Path(tempfile.mkdtemp(prefix='.vfx-video-',dir=output.parent))
        try:
            filters = (f'setpts=PTS-STARTPTS,fps={fps},'
                       f'scale={width}:{height}:force_original_aspect_ratio=decrease,'
                       f'format=rgba,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black@0')
            command=['ffmpeg','-v','error','-nostdin','-threads','1','-filter_threads','1',
                '-protocol_whitelist','file,pipe','-i',str(source),'-ss',str(start),
                '-an','-sn','-dn','-vf',filters,'-frames:v',str(count),'-threads','1',
                '-pix_fmt','rgba','-f','rawvideo','pipe:1']
            atlas=Image.new('RGBA',(aw,ah))
            hashes=[];frame=None
            # stderr is bounded by an error-only decoder and a120s deadline. It is
            # not printed or retained; source paths never enter public diagnostics.
            with tempfile.TemporaryFile() as errors:
                process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=errors,bufsize=0)
                try:
                    deadline=time.monotonic()+DECODE_SECONDS
                    for index in range(count):
                        raw=read_frame(process.stdout,width*height*4,deadline)
                        frame=key_alpha(Image.frombytes('RGBA',(width,height),raw),key,threshold,feather)
                        import hashlib
                        hashes.append(hashlib.sha256(frame.tobytes()).hexdigest())
                        atlas.paste(frame,((index%columns)*width,(index//columns)*height))
                    process.stdout.close()
                    if process.wait(timeout=max(.1,deadline-time.monotonic())):
                        raise ValueError('VIDEO_DECODE_PROCESS_FAILED')
                finally:
                    if process.poll() is None:
                        process.kill();process.wait()
                    if not process.stdout.closed:process.stdout.close()
            # Pad with the final frame, never an unrelated black cell. Existing
            # UV_ANIMATION ratio skips these cells without a new runtime clock.
            for index in range(count,capacity):
                atlas.paste(frame,((index%columns)*width,(index//columns)*height))
            dest=staging/'atlas.png';atlas.save(dest)
            if dest.stat().st_size > MAX_BYTES:
                raise ValueError('VIDEO_ATLAS_BYTE_BUDGET')
            with Image.open(dest) as check:check.verify()
            if digest(source)!=source_hash:
                raise ValueError('VIDEO_SOURCE_CHANGED')
            receipt=dict(schema='solum.vfx.video-preparation/v1',tool_sha256=digest(Path(__file__)),
                image_key_tool_sha256=digest(Path(__file__).with_name('vfx_prepare_image.py')),
                source_name=source.name,source_sha256=source_hash,source_unchanged=True,
                source_metadata=metadata,color_assumption='decoded SDR RGB; untagged assumed SDR/sRGB; HDR rejected',
                parameters=dict(start_seconds=start,requested_duration_seconds=duration,fps=fps,
                    tile_width=width,tile_height=height,key_rgb=list(key) if key is not None else None,
                    threshold=threshold,feather=feather,key_distance='MAX_RGB_CHANNEL_DIFFERENCE_0_255',
                    sizing='FIT_ASPECT_TRANSPARENT_LETTERBOX'),
                frame_count=count,grid=[columns,rows],padding_frames=capacity-count,
                sample_times_seconds=[start+i/fps for i in range(count)],frame_rgba_sha256=hashes,
                discarded_tail_seconds=duration-length,
                playback=dict(onset_seconds=onset,duration_seconds=length,loop=loop,
                    fade_in_seconds=fade_in,fade_out_seconds=fade_out,animation_cycles=(count-1)/(capacity-1)),
                outputs=[dict(file='atlas.png',sha256=digest(dest),bytes=dest.stat().st_size,
                    width=aw,height=ah,color_space='SRGB_COLOR',alpha_semantic='STRAIGHT_OPACITY')],
                runtime_status='PREPARED_NOT_EXECUTED',representation='BAKED_2D_NOT_VOLUMETRIC_SIMULATION',
                resource_registration='EXISTING_PROJECT_RESOURCES_REQUIRED')
            (staging/'preparation.json').write_text(json.dumps(receipt,indent=2)+'\n')
            if output.exists() or output.is_symlink():raise FileExistsError('VIDEO_OUTPUT_EXISTS')
            staging.rename(output)
            return receipt
        finally:
            if staging.exists():shutil.rmtree(staging)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    for name,default in [('start',0),('duration',1),('fps',24),('threshold',0),('feather',0),
                         ('onset',0),('fade-in',0),('fade-out',0)]:
        parser.add_argument('--'+name,type=float,default=default)
    parser.add_argument('--width',type=int,default=128);parser.add_argument('--height',type=int,default=128)
    parser.add_argument('--key-color',type=int,nargs=3);parser.add_argument('--loop',action='store_true')
    args=vars(parser.parse_args());args['key']=args.pop('key_color')
    try:
        receipt=prepare(**args)
        print(json.dumps(dict(status='VIDEO_PREPARED',frames=receipt['frame_count'],
            grid=receipt['grid'],runtime_status=receipt['runtime_status'])))
        return 0
    except (OSError,ValueError,subprocess.TimeoutExpired) as error:
        reason=str(error) if isinstance(error,ValueError) and str(error).startswith(('VIDEO_','IMAGE_')) else type(error).__name__
        print(json.dumps(dict(status='REJECTED',OWNER='VFX_VIDEO_PREPARATION',REASON_CODE=reason,
            INPUT_STATE='CONTROLLED_LOCAL_SDR_VIDEO',EXPECTED='BOUNDED_BAKED_ATLAS',
            ACTUAL='NOT_PREPARED',ACTION_TAKEN='PRESERVE_SOURCE_AND_EXISTING_OUTPUT')))
        return 1

if __name__=='__main__':raise SystemExit(main())
