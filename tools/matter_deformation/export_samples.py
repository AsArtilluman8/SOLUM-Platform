#!/usr/bin/env python3
"""Three true-speed impact excerpts, 0.4s before and ~3.1s after each strong impact."""
from pathlib import Path
import hashlib, json, subprocess

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / '_work/matter_deformation_20261107'
OUTPUT = Path('/storage/emulated/0/Download/SOLUM_MATTER/SOLUM_MATTER_THREE_IMPACTS_20261107.mp4')
CASES = (
    ('capture_480_elastic_short', 0, 'УПРУГИЙ ОБРАЗЕЦ', 'Возврат формы · демонстрационный профиль'),
    ('capture_720_metal_raking', 1, 'ПЛАСТИЧНЫЙ МЕТАЛЛ — ЛИСТ 1 мм', 'Остаточная вмятина · матовое покрытие'),
    ('capture_480_brittle_short', 2, 'ХРУПКИЙ ОБРАЗЕЦ — ЭКСПЕРИМЕНТ', 'Отделение фрагментов по сетке · не готовое стекло'),
)

def main():
    font = subprocess.check_output(['fc-match', '-f', '%{file}', 'sans'], text=True).strip()
    args = ['ffmpeg', '-nostdin', '-v', 'error', '-n', '-threads', '1', '-filter_complex_threads', '1']
    inputs, filters = [], []
    baseline = (BASE / 'capture_720_metal_raking/trace.csv').read_text().splitlines()
    for i, (folder, focus, title, subtitle) in enumerate(CASES):
        path = BASE / folder
        receipt = json.loads((path / 'receipt.json').read_text())
        if receipt['stage'] != 'CAPTURE_PASS_VISUAL_REVIEW_PENDING':
            raise RuntimeError('CAPTURE_INCOMPLETE_' + folder)
        if receipt.get('panel_focus', 1) != focus:
            raise RuntimeError('CAPTURE_FOCUS_MISMATCH_' + folder)
        trace = (path / 'trace.csv').read_text().splitlines()
        if trace != baseline[:len(trace)]:
            raise RuntimeError('PHYSICS_CHANGED_WITH_RENDER_FOCUS_' + folder)
        args += ['-i', str(path / 'reel.mp4')]
        filters.append(
            f'[{i}:v]trim=start_frame=246:end_frame=456,setpts=PTS-STARTPTS,'
            'drawbox=x=0:y=0:w=iw:h=72:color=black@0.72:t=fill,'
            f"drawtext=fontfile='{font}':text='{title}':x=22:y=12:fontsize=23:fontcolor=white,"
            f"drawtext=fontfile='{font}':text='{subtitle}':x=22:y=43:fontsize=16:fontcolor=white,"
            f"drawtext=fontfile='{font}':text='Одинаковый ударник 4 кг · импульс 36 Н·с':x=22:y=h-35:fontsize=19:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=6[v{i}]"
        )
        inputs.append({'folder': folder, 'panel': focus, 'state_trace_equal_to_baseline': True,
                       'video_sha256': hashlib.sha256((path / 'reel.mp4').read_bytes()).hexdigest()})
    filters.append('[v0][v1][v2]concat=n=3:v=1:a=0[out]')
    args += ['-filter_complex', ';'.join(filters), '-map', '[out]', '-c:v', 'libx264', '-threads', '1',
             '-preset', 'fast', '-crf', '20', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an', str(OUTPUT)]
    subprocess.run(args, check=True, timeout=120)
    stream = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
                        '-show_entries', 'stream=width,height,nb_read_frames,duration', '-of', 'json', str(OUTPUT)], text=True))['streams'][0]
    if int(stream['nb_read_frames']) != 630 or abs(float(stream['duration']) - 10.5) > .02:
        raise RuntimeError('EXPORT_LENGTH_MISMATCH')
    (BASE / 'three_impacts_receipt.json').write_text(json.dumps({'OWNER': 'MATTER_THREE_IMPACTS', 'stage': 'PASS',
        'inputs': inputs, 'output': str(OUTPUT), 'video': stream, 'source_frame_range': [246, 456],
        'processing': 'TRIM_LABEL_CONCAT_NO_RETIME', 'visual_verdict': 'UNAVAILABLE',
        'fracture_realism': 'UNQUALIFIED_GRID_EXPERIMENT_NOT_WOOD_OR_GLASS'}, ensure_ascii=False, indent=2) + '\n')
    print(OUTPUT)

if __name__ == '__main__':
    main()
