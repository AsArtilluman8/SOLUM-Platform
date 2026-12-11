#!/usr/bin/env python3
"""Bounded Qt design preview. No APK, loader emulation, app data or install."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import argparse
import re

ROOT=Path(__file__).resolve().parents[2]
UI=ROOT/'tools/ui_qt_probe'
parser=argparse.ArgumentParser()
parser.add_argument('--stills-only', action='store_true')
parser.add_argument('--pages-only', action='store_true', help='Review project pages without rerendering accepted loading video')
parser.add_argument('--output', type=Path, help='Separate review revision; never replaces accepted loading')
parser.add_argument('--ux-checks', action='store_true', help='Pointer/key checks of presentation fixtures, not engine acceptance')
options=parser.parse_args()
OUT=options.output or ROOT/'_work/editor_resource_batch_20261117/presentation_v2'
OUT.mkdir(parents=True,exist_ok=True)
VIDEO=Path('/storage/emulated/0/Download/67504228_1794877580995783.mp4')
LOGO=UI/'assets/brand/solum-lockup-teal.png'
BACKDROP=ROOT/'_work/editor_resource_batch_20261117/loading_video_source_frame.png'
env=dict(os.environ,PKG_CONFIG_LIBDIR='/data/data/com.termux/files/usr/lib/pkgconfig',
    QT_QPA_PLATFORM='offscreen',QT_SCALE_FACTOR='3',QT_QUICK_BACKEND='software',QT_QUICK_CONTROLS_STYLE='Basic')
def run(command,log,timeout=90,extra_env=None):
    result=subprocess.run(list(map(str,command)),env=dict(env,**(extra_env or {})),capture_output=True,timeout=timeout)
    (OUT/log).write_bytes((result.stdout+result.stderr)[-30000:])
    if result.returncode:raise RuntimeError(log+':EXIT_'+str(result.returncode))
if not VIDEO.is_file() or not LOGO.is_file():raise RuntimeError('EXPLICIT_PREVIEW_INPUT_MISSING')
if shutil.disk_usage(OUT).free<1024**3:raise RuntimeError('PREVIEW_STORAGE_RESERVE')
resources=[*sorted((UI/'assets/icons/original').glob('*.svg')),*sorted((UI/'assets/fonts').glob('*'))]
build_inputs=[UI/'previews/capture.cpp', UI/'UiPreferences.h', *resources]
identity=hashlib.sha256(b''.join(p.read_bytes() for p in build_inputs)).hexdigest()
binary=OUT/'capture'
cache=OUT/'capture.sha256'
if not binary.is_file() or not cache.is_file() or cache.read_text().strip()!=identity:
 with tempfile.TemporaryDirectory(prefix='solum-presentation-') as folder:
    temp=Path(folder)
    xml=ET.Element('RCC');group=ET.SubElement(xml,'qresource',prefix='/qt/qml/Solum/EditorProbe')
    for p in resources:ET.SubElement(group,'file',alias=str(p.relative_to(UI))).text=str(p)
    ET.ElementTree(xml).write(temp/'assets.qrc',encoding='utf-8')
    qt=Path('/data/data/com.termux/files/usr/lib/qt6')
    run([qt/'rcc','-name','presentation',temp/'assets.qrc','-o',temp/'assets.cpp'],'rcc.log')
    run([qt/'moc',UI/'UiPreferences.h','-o',temp/'prefs.cpp'],'moc.log')
    flags=shlex.split(subprocess.check_output(['pkg-config','--cflags','--libs','Qt6Quick','Qt6Qml'],env=env,text=True))
    run(['clang++','-std=c++17','-O0','-fPIC','-I'+str(UI),UI/'previews/capture.cpp',temp/'prefs.cpp',temp/'assets.cpp','-o',temp/'capture',*flags],'compile.log')
    binary=OUT/'capture';shutil.copy2(temp/'capture',binary)
    cache.write_text(identity+'\n')
qml=UI/'previews/PresentationPreview.qml'
base=[str(binary),str(qml)]
run([*base,'create',LOGO,OUT/'CREATE_PROJECT_PREVIEW.png','24',BACKDROP],'create.log')
run([*base,'home',LOGO,OUT/'PROJECT_HOME_PREVIEW.png','24',BACKDROP],'home.log')
if options.ux_checks:
    run([*base,'home',LOGO,OUT/'UX_FINAL_STATE.png','24',BACKDROP],'ux.log',extra_env={'SOLUM_PRESENTATION_UX_CHECKS':'1'})
page_sources=[UI/'previews'/name for name in ['ProjectHomePresentation.qml','ProjectCreatePresentation.qml','LauncherButton.qml','LauncherSurface.qml','LauncherText.qml','PresentationPreview.qml','BrandHeader.qml','capture.cpp','assets/user-circle.svg','assets/projects-light.svg','assets/search-light.svg','assets/back-light.svg']]+[Path(__file__),UI/'assets/brand/project-alpine-concept.png',UI/'assets/fonts/Exo2.ttf',UI/'assets/fonts/EXO2-OFL.txt']
ux_count=None
if options.ux_checks:
    ux_match=re.search(r'PRESENTATION_UX_CHECKS=(\d+) PASS_FIXTURES_ONLY_NO_ENGINE_WRITE',(OUT/'ux.log').read_text())
    if not ux_match:raise RuntimeError('UX_RECEIPT_MISSING')
    ux_count=int(ux_match.group(1))
page_receipt=dict(owner='QT_LAUNCHER_PRESENTATION',status='RENDERED_REVIEW_NOT_ACCEPTED',
    dimensions=[1080,1920],logical_viewport=[360,640],ux_checks=ux_count,
    ux_scope='QT_POINTER_KEY_FIXTURES_ONLY_320_AND_360',engine_write=False,apk_build=False,
    covers='EXPLICIT_CONCEPT_AND_EMPTY_TEMPLATE_FIXTURES_NOT_ACTUAL_MAP_PREVIEWS',
    source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in page_sources})
(OUT/'PAGE_REVIEW_RECEIPT.json').write_text(json.dumps(page_receipt,ensure_ascii=False,indent=2)+'\n')
if options.pages_only:
    print('PROJECT_PAGES_READY_NOT_RUNTIME');raise SystemExit(0)
run([*base,'folders',LOGO,OUT/'FOLDER_SVG_QT.png','24',BACKDROP],'folders.log')
run([*base,'loading-still',LOGO,OUT/'loading_overlay.png','24',BACKDROP],'still.log')
run(['ffmpeg','-hide_banner','-loglevel','error','-threads','1','-i',BACKDROP,'-i',OUT/'loading_overlay.png',
    '-filter_complex_threads','1','-filter_complex','[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=brightness=-0.06:saturation=0.9[bg];[bg][1:v]overlay=0:0:format=auto',
    '-frames:v','1','-threads','1','-y',OUT/'LOADING_STILL.png'],'still_composite.log')
if options.stills_only:
    print('PRESENTATION_STILLS_READY_NOT_RUNTIME');raise SystemExit(0)
renderer_log=(OUT/'loading_qt.log').open('wb');encoder_log=(OUT/'encode.log').open('wb')
renderer=subprocess.Popen([*base,'loading',str(LOGO),'unused','24',str(BACKDROP)],env=env,stdout=subprocess.PIPE,stderr=renderer_log)
output=OUT/'LOADING_PREVIEW.mp4'
filters='[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=brightness=-0.06:saturation=0.9[bg];[bg][1:v]overlay=shortest=1:format=auto,format=yuv420p,fade=t=in:st=0:d=0.65,fade=t=out:st=13.75:d=0.75[v]'
encoder=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-threads','1','-stream_loop','-1','-i',str(VIDEO),
    '-f','rawvideo','-pixel_format','rgba','-video_size','1080x1920','-framerate','24','-i','pipe:0',
    '-filter_complex_threads','1','-filter_complex',filters,'-map','[v]','-an','-t','14.5',
    '-c:v','libx264','-preset','veryfast','-crf','20','-maxrate','4000k','-bufsize','8000k','-threads','1',
    '-movflags','+faststart','-y',str(output)],stdin=renderer.stdout,stdout=subprocess.DEVNULL,stderr=encoder_log)
renderer.stdout.close()
try:
    encoded=encoder.wait(timeout=120);rendered=renderer.wait(timeout=15)
except subprocess.TimeoutExpired:
    encoder.terminate();renderer.terminate();encoder.wait(timeout=10);renderer.wait(timeout=10);raise
finally:renderer_log.close();encoder_log.close()
if encoded or rendered:raise RuntimeError('PREVIEW_RENDER_OR_ENCODING_FAILED_SEE_LOG')
info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,width,height:format=duration,size','-of','json',str(output)],text=True))
if len(info['streams'])!=1 or info['streams'][0].get('codec_type')!='video' or float(info['format']['duration'])<14.4:raise RuntimeError('PREVIEW_MEDIA_CLOSURE')
run(['ffmpeg','-hide_banner','-loglevel','error','-threads','1','-i',output,'-f','null','-'],'decode.log',timeout=60)
sources=[qml,UI/'previews/capture.cpp',UI/'previews/LoadingPresentation.qml',UI/'previews/ProjectCreatePresentation.qml',Path(__file__),LOGO]
receipt=dict(owner='QT_PRESENTATION_PREVIEW',status='PASS_DESIGN_NOT_RUNTIME',video=info,
    progress_authority='EXPLICIT_DEMO_FIXTURE_NOT_ENGINE_PROGRESS',logo='IMAGEGEN_TRANSPARENT_REFERENCE_DERIVED_LOCKUP',
    apk_build=False,installed=False,source_video_bytes=VIDEO.stat().st_size,source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
(OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({'status':receipt['status'],'video_bytes':output.stat().st_size,'duration':info['format']['duration']}))
