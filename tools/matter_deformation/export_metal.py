#!/usr/bin/env python3
"""Label the unchanged, real native capture. No retiming, displacement or composited dent."""
from pathlib import Path
import json, subprocess

ROOT = Path(__file__).resolve().parents[2]
CAPTURE = ROOT / '_work/matter_deformation_20261107/capture_720_metal_raking'
OUTPUT = Path('/storage/emulated/0/Download/SOLUM_MATTER/SOLUM_MATTER_METAL_20261107.mp4')

def main():
    receipt = json.loads((CAPTURE / 'receipt.json').read_text())
    if receipt['stage'] != 'CAPTURE_PASS_VISUAL_REVIEW_PENDING':
        raise RuntimeError('NATIVE_CAPTURE_NOT_COMPLETE')
    font = subprocess.check_output(['fc-match', '-f', '%{file}', 'sans'], text=True).strip()
    filters = [
        'drawbox=x=0:y=0:w=iw:h=66:color=black@0.65:t=fill',
        f"drawtext=fontfile='{font}':text='МЕТАЛЛ — ЛИСТ 1 мм · матовое покрытие':x=24:y=12:fontsize=25:fontcolor=white",
        f"drawtext=fontfile='{font}':text='Ударник 4 кг · закрепление по краям':x=24:y=42:fontsize=16:fontcolor=white",
    ]
    for text, start, end in (
        ('До удара', 0, .49),
        ('Слабый удар · 0,5 Н·с', .5, 4.49),
        ('Сильный удар · 36 Н·с', 4.5, 7.99),
        ('Остаточная вмятина', 8, 12),
    ):
        filters.append(f"drawtext=fontfile='{font}':text='{text}':x=24:y=h-47:fontsize=23:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=8:enable='between(t,{start},{end})'")
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-n', '-threads', '1', '-i', str(CAPTURE / 'reel.mp4'),
                    '-vf', ','.join(filters), '-c:v', 'libx264', '-threads', '1', '-preset', 'fast', '-crf', '20',
                    '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an', str(OUTPUT)], check=True, timeout=120)
    stream = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
                        '-show_entries', 'stream=width,height,nb_read_frames,duration', '-of', 'json', str(OUTPUT)], text=True))['streams'][0]
    if int(stream['nb_read_frames']) != 720 or abs(float(stream['duration']) - 12) > .02:
        raise RuntimeError('EXPORT_FRAME_OR_DURATION_MISMATCH')
    (CAPTURE / 'export_receipt.json').write_text(json.dumps({'OWNER': 'METAL_VIDEO_EXPORT', 'stage': 'PASS',
         'output': str(OUTPUT), 'video': stream, 'processing': 'TEXT_ONLY_NO_RETIME', 'user_verdict': 'UNAVAILABLE'}, ensure_ascii=False, indent=2))
    print(OUTPUT)

if __name__ == '__main__':
    main()
