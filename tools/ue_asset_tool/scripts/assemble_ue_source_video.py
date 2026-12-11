"""Bounded original PNG recovery; source reference only, never SOLUM parity."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import urllib.request

import submit_ue_stage2_material_field as prior
from collect_ue_runtime_capture import list_outputs


def frame_number(name):
    match = re.fullmatch(r'reference_(\d{4})\.png', Path(name).name)
    if not match:
        raise ValueError('NOT_A_NUMBERED_SOURCE_FRAME')
    return int(match[1])


def image_codec(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if data.startswith(b'\xff\xd8\xff'):
        return 'mjpeg'
    raise ValueError('UNRECOGNIZED_SOURCE_IMAGE_SIGNATURE')


def encode(source, target, fps=15):
    frames = sorted(source.glob('reference_[0-9][0-9][0-9][0-9].png'))
    numbers = [frame_number(p.name) for p in frames]
    if not numbers or numbers != list(range(len(numbers))):
        raise ValueError('SOURCE_FRAME_SEQUENCE_INCOMPLETE')
    codecs = {image_codec(p.read_bytes()[:8]) for p in frames}
    if len(codecs) != 1:
        raise ValueError('MIXED_SOURCE_FRAME_CODECS')
    codec = codecs.pop()
    target.parent.mkdir(parents=True, exist_ok=True)
    command = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
               '-threads', '1', '-framerate', str(fps), '-c:v', codec, '-i',
               str(source / 'reference_%04d.png'), '-c:v', 'libx264',
               '-threads', '1', '-crf', '18', '-pix_fmt', 'yuv420p',
               '-movflags', '+faststart', str(target)]
    process = subprocess.run(command, capture_output=True, timeout=180)
    receipt = dict(status='ENCODE_FAILED', frames=len(frames), fps=fps,
                   source='ORIGINAL_UE_PNG_NOT_SOLUM', parity='NOT_TESTED',
                   input_codec=codec, extension='png',
                   exit_code=process.returncode,
                   stderr=process.stderr.decode(errors='replace')[-4096:])
    if process.returncode == 0 and target.is_file() and target.stat().st_size:
        probe = subprocess.run(['ffprobe', '-v', 'error', '-count_frames',
                                '-select_streams', 'v:0', '-show_entries',
                                'stream=nb_read_frames,width,height:format=duration',
                                '-of', 'json', str(target)], capture_output=True, timeout=30)
        if probe.returncode == 0:
            truth = json.loads(probe.stdout)
            receipt['probe'] = truth
            if int(truth['streams'][0]['nb_read_frames']) == len(frames):
                receipt.update(status='SOURCE_VIDEO_ENCODED',
                               sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                               bytes=target.stat().st_size)
    try:
        from PIL import Image, ImageChops
        restore = Image.open(source / 'reference_restore.png').convert('RGB')
        changed = [i for i, p in enumerate(frames)
                   if ImageChops.difference(Image.open(p).convert('RGB'), restore).getbbox()]
        receipt['image_control'] = dict(changed_frames=len(changed),
                                        total_frames=len(frames),
                                        first_changed=changed[0] if changed else None,
                                        visible_effect='NOT_CERTIFIED_BY_PIXEL_DIFFERENCE')
    except (ImportError, OSError) as error:
        receipt['image_control'] = dict(status='UNAVAILABLE', reason=type(error).__name__)
    target.with_suffix('.json').write_text(json.dumps(receipt, indent=2))
    return receipt


def download(folder, destination, headers, inventory):
    if not re.fullmatch('[0-9a-f]{32}', folder):
        raise ValueError('INVALID_CAPTURE_FOLDER')
    prefix = 'runtime_capture/' + folder + '/'
    selected = [f for f in inventory if f['fileName'].startswith(prefix)
                and re.fullmatch(r'reference_(\d{4}|restore)\.png', Path(f['fileName']).name)]
    if not selected or len(selected) > 302:
        raise ValueError('SOURCE_IMAGE_COUNT_BOUND')
    if shutil.disk_usage(destination.parent).free < 600 * 1024**2:
        raise ValueError('STORAGE_BLOCKER')
    destination.mkdir(parents=True, exist_ok=True)
    def fetch(item):
        target = destination / Path(item['fileName']).name
        if target.exists():
            return target.stat().st_size
        with urllib.request.urlopen(item['url'], timeout=60) as response:
            data = response.read(2 * 1024**2 + 1)
        if len(data) > 2 * 1024**2:
            raise ValueError('SOURCE_PNG_INVALID_OR_OVERSIZE')
        image_codec(data)
        target.write_bytes(data)
        return len(data)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        sizes = list(pool.map(fetch, selected))
    return dict(images=len(sizes), bytes=sum(sizes))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--folders', nargs='+', required=True)
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    if len(args.folders) > 3:
        raise ValueError('MAX_THREE_SOURCE_FIXTURES')
    args.destination.mkdir(parents=True, exist_ok=True)
    headers = {'Authorization': 'Bearer ' + prior.TOKEN.read_text().strip()}
    files = list_outputs('solum-vfx50-original-runtime-capture', headers)['files']
    for folder in args.folders:
        directory = args.destination / folder
        got = download(folder, directory, headers, files)
        result = encode(directory, args.destination / (folder + '.mp4'))
        print(json.dumps(dict(folder=folder, download=got, result=result)), flush=True)
