"""Cold draw-order metadata for the declared fixed-camera finite recipe profile.

Not particle playback: only layer IDs/ranks reach the device; positions, velocity,
colour and lifetime remain evaluated by the existing native GPU programme.
"""
import argparse,hashlib,json,math
from pathlib import Path

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def centre(b,t):
    age=min(b['life'],max(0,t-b['birth']));drag=b['drag']
    k=-math.expm1(-drag*age)/drag if drag else age
    q=(age-k)/drag if drag else .5*age*age
    return [p+v*k+g*q for p,v,g in zip(b['p'],b['v'],b['g'])]
def make(data,manifest_hash,coefficient_hash):
    camera=data['recipe']['camera'];eye=camera['position'];target=camera['target']
    eye=[eye[0],eye[2],-eye[1]];target=[target[0],target[2],-target[1]]
    forward=[b-a for a,b in zip(eye,target)];length=math.sqrt(sum(x*x for x in forward));assert length>0
    forward=[x/length for x in forward];rows=[r for r in data['rows']if r['sprite']]
    assert all(len(r['births'])==1 for r in rows),'MULTIPARTICLE_BILLBOARD_SORT_REQUIRES_SEPARATE_DOMAIN'
    result=[];minimum=float('inf')
    for frame in range(117):
        t=frame/24;depths=[(sum((p-e)*f for p,e,f in zip(centre(r['births'][0],t),eye,forward)),r['layer'])for r in rows]
        depths.sort(reverse=True)
        minimum=min(minimum,*[a[0]-b[0]for a,b in zip(depths,depths[1:])])
        assert all(math.isfinite(d)for d,_ in depths)
        result.append([name for _,name in depths])
    return dict(schema='solum.vfx.fixed-camera-layer-order/v1',source_manifest_sha256=manifest_hash,
        source_coefficients_sha256=coefficient_hash,camera=camera,frames=117,fps=24,
        minimum_sampled_depth_gap_m=minimum,order_far_to_near=result,
        limits='Only the 117 declared capture samples;no off-camera or arbitrary live emitter sort claim')
def main():
    p=argparse.ArgumentParser();p.add_argument('--coefficients',type=Path,required=True);p.add_argument('--fixture',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    data=json.loads(a.coefficients.read_bytes());manifest=a.fixture/'manifest.json';m=json.loads(manifest.read_bytes())
    assert m['recipe']==data['recipe'] and m['source_hashes'][str(a.coefficients)]==digest(a.coefficients)
    result=make(data,digest(manifest),digest(a.coefficients));assert not a.output.exists()
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(layers=len(result['order_far_to_near'][0]),unique_orders=len({tuple(x)for x in result['order_far_to_near']}),minimum_sampled_depth_gap_m=result['minimum_sampled_depth_gap_m'])))
if __name__=='__main__':main()
