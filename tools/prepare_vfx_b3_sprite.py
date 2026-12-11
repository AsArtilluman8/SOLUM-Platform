"""Retained B2 identities;explicit native sprite mechanical fixture,not benchmark."""
import hashlib,json,shutil
from pathlib import Path
from vfx_native_sprite_projection import billboard_projection
R=Path(__file__).resolve().parents[1]
def main():
    old=R/'_work/vfx_b2_material_20261108/fixture';out=R/'_work/vfx_b3_sprite_20261108/fixture'
    known=json.loads((old/'manifest.json').read_bytes());out.mkdir(parents=True,exist_ok=False)
    for name,h in known['files'].items():
        source=old/name;assert hashlib.sha256(source.read_bytes()).hexdigest()==h
        target=out/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
    d=json.loads((old/'projection.json').read_bytes());code=d['stages']['UPDATE']['instructions']
    code.append(dict(op='Numeric::Subtract',kind='float',width=3,args=[22,12]));center=len(code)-1
    d=billboard_projection(d,center,local=True)
    (out/'projection.json').write_text(json.dumps(d,sort_keys=True)+'\n')
    result=dict(known,native_sprite_profile=True,scope='Native sprite mechanics/current camera;not quality benchmark or AAA',
        files={p.relative_to(out).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in out.rglob('*') if p.is_file()},
        provenance={**known['provenance'],str(old/'manifest.json'):hashlib.sha256((old/'manifest.json').read_bytes()).hexdigest()})
    (out/'manifest.json').write_text(json.dumps(result,indent=2)+'\n');print('B3_SPRITE_FIXTURE_PREPARED')
if __name__=='__main__':main()
