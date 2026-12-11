"""Actual R1 capture checks and bounded image measurements;not aesthetic acceptance."""
import argparse,hashlib,json,subprocess
from pathlib import Path
from PIL import Image

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);a=p.parse_args();r=json.loads((a.run/'run.json').read_bytes());n=json.loads((a.run/'native.json').read_bytes())
    checks={}
    def check(key,value):checks[key]=bool(value)
    check('native_vulkan',n.get('backendActual')=='VULKAN'and r.get('gpu_executed')is True)
    check('complete_sequence',n.get('frames')==117 and all((a.run/f'frame_{i:03d}.png').is_file()for i in range(117)))
    check('six_layers_visible',len(n['isolated_layers'])==6 and all(x['verdict']=='VISIBLE_SIGNAL'and x['native_ready']==0 for x in n['isolated_layers']))
    check('release',n.get('release_completed')is True and n.get('release_exact_floor')is True)
    check('source_published',n.get('authoring_published')is True and n.get('java_particle_mirror')is False)
    check('five_transparent_layers_sorted',len(n.get('source_far_to_near_order',[]))==5 and len(set(n.get('source_far_to_near_order',[])))==5)
    check('no_billboard_shadow_rectangle',len(n.get('shadow_bindings',[]))==6 and sum(x['cast']for x in n.get('shadow_bindings',[]))==1)
    check('environment_light_response',len(n.get('environment_flash_samples',[]))==2 and all(x['verdict']=='VISIBLE_LIGHT_RESPONSE'for x in n.get('environment_flash_samples',[])))
    check('receiver_shadow_path',n.get('receiver_shadow_control',{}).get('verdict')=='VISIBLE_RECEIVER_SHADOW')
    for name in ('solum_r1.mp4','blender_left_solum_right.mp4'):
        subprocess.run(['ffmpeg','-v','error','-i',str(a.run/name),'-f','null','-'],check=True,timeout=20)
    check('movies_decode',True)
    check('input_hashes',all(sha(Path(path))==pin for path,pin in r['runtime_inputs_sha256'].items()))
    metrics={}
    for i in (3,18,60,96):
        pixels=list(Image.open(a.run/f'frame_{i:03d}.png').convert('RGB').getdata());levels=sorted(max(x)for x in pixels)
        metrics[str(i)]={'maximum_channel':levels[-1],'p99_channel':levels[int(.99*(len(levels)-1))],'all_channels_ge_250_pixels':sum(min(x)>=250 for x in pixels),'pixels':len(pixels)}
    result=dict(status='MECHANICS_CHECKS_PASS_NOT_AAA_ACCEPTANCE'if all(checks.values())else'INCOMPLETE',checks=checks,
        measurements_not_visual_verdict=metrics,shadow_image_evidence=n.get('shadow_image_evidence'),
        missing_source_requirements=n.get('missing'),limits='Fixed finite camera profile;billboards not volumetric scattering;no Cycles GI/AREA parity or device FPS claim',
        output_sha256={f.name:sha(f)for f in a.run.iterdir()if f.suffix in ('.png','.mp4')})
    (a.run/'quality_checks.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items()if k!='output_sha256'},indent=2));return 0 if all(checks.values())else 1
if __name__=='__main__':raise SystemExit(main())
