"""Cold source-format extraction using original Blender math/mesh,NEVER render.
Only immutable births/local geometry are transferred;GPU remains runtime owner.
"""
import sys,json,random,math,hashlib,argparse
from pathlib import Path
import bpy
from mathutils import Vector,Euler
LAB=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024')
sys.path.insert(0,str(LAB/'src'))
import blender_adapter as source
from export_source_particles_blender import Capture,solid_mesh,basis
from particle_material import plane_basis

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--recipe',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:]);r=json.loads(args.recipe.read_bytes());out=args.output
    assert not out.exists(),'NO_OVERWRITE';out.mkdir(parents=True)
    rows=[];pos=Vector(r['camera']['position']);target=Vector(r['camera']['target']);q=(target-pos).to_track_quat('-Z','Y')
    right,up,normal=q@Vector((1,0,0)),q@Vector((0,1,0)),q@Vector((0,0,1))
    for ordinal,node in enumerate(r['nodes']):
        assert node['op']=='scatter'and node['distribution']=='box'and not node.get('animation'),'UNSUPPORTED_SOURCE_NODE'
        assert not set(node)&{'rotation','angular_velocity','size_over_life'},'SOURCE_PROFILE_REQUIRED'
        assert node['shape']in ('sprite','polyhedron','sphere')and len(node['materials'])==1,'SOURCE_DRAW_GROUP_REQUIRED'
        seed=r['seed']+ordinal*1009;rng=random.Random(seed);births=[];sprite=node['shape']=='sprite';aspect=node.get('aspect',[1,1,1]);motion=node['motion']
        for ident in range(node['count']):
            u=rng.random();p=Vector(node['center'])+Vector(tuple(rng.uniform(-s,s)for s in node['spread']))
            born=source.scalar(motion.get('birth',0),rng);life=source.scalar(motion.get('life',2),rng)
            direction=(p-Vector(motion.get('origin',node['center']))).normalized()
            velocity=Vector(motion['velocity'])if 'velocity'in motion else direction*source.scalar(motion.get('speed',0),rng)
            size=source.scalar(node.get('size',.1),rng)*source.lerp(*node.get('size_along',[1,1]),u)
            material=rng.choice(node['materials']);rotation=tuple(rng.uniform(-math.pi,math.pi)for _ in range(3))if not sprite else(0,0,0)
            births.append(dict(id=ident,birth=born,life=life,size=size,drag=motion.get('drag',0),p=basis(p),v=basis(velocity),g=basis(Vector(motion.get('gravity',[0,0,0]))),material=material,rotation=list(rotation)))
        captured={};mats={name:bpy.data.materials.new('capture_'+name)for name in node['materials']}
        def capture(name,data,material=None):
            o=Capture(name,data);captured[int(name.rsplit('_',1)[1])]=o;return o
        def capture_sprite(name,*args):captured[int(name.rsplit('_',1)[1])]=args
        old_obj,old_sprite=source.object_new,source.create_sprite;source.object_new=capture;source.create_sprite=capture_sprite
        try:source.scatter(node,mats,0,seed,r['materials'],(pos,target),None)
        finally:source.object_new=old_obj;source.create_sprite=old_sprite
        assert len(captured)==len(births),'SOURCE_CAPTURE_COUNT'
        local=[]
        for birth in births:
            obj=captured[birth['id']]
            if sprite:
                # Source camera-facing plane;capture camera is locked to this source view.
                vertices=[[*basis(right*(x*aspect[0])+up*(y*aspect[1])),*uv,*basis(normal)]for x,y,uv in[(-.5,-.5,(0,0)),(.5,-.5,(1,0)),(.5,.5,(1,1)),(-.5,.5,(0,1))]]
                indices=[0,1,2,0,2,3]
                assert abs(obj[3]-(0-birth['birth']))<1e-9,'SOURCE_BIRTH_PARITY'
            else:
                assert list(obj.rotation_euler)==list(Euler(birth['rotation'],'XYZ')),'SOURCE_ROTATION_PARITY'
                vertices=solid_mesh(obj.data,obj.rotation_euler.to_matrix(),aspect);indices=list(range(len(vertices)))
            local.append(dict(vertices=vertices,indices=indices))
        rows.append(dict(layer=node['id'],ordinal=ordinal,node=node,sprite=sprite,births=births,local=local))
    # Build the original source scene once,WITHOUT bpy.ops.render,so backdrop
    # topology/smooth normals are not approximated by a made-up ground plane.
    source.setup(r,0,320,4,0,True);scenery=[]
    for name in ('ground','cyclorama'):
        obj=bpy.data.objects.get(name)
        if obj is None:continue
        vertices=solid_mesh(obj.data,obj.rotation_euler.to_matrix(),obj.scale)
        delta=basis(obj.location)
        for vertex in vertices:
            for k in range(3):vertex[k]+=delta[k]
        scenery.append(dict(id=name,material=r['ground']['material'],vertices=vertices,indices=list(range(len(vertices)))))
    pins={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in[args.recipe,Path(__file__),LAB/'src/blender_adapter.py',LAB/'src/export_source_particles_blender.py']}
    result=dict(status='COLD_SOURCE_COEFFICIENTS_EXTRACTED_NO_RENDER',recipe=r,rows=rows,scenery=scenery,source_hashes=pins,blender=bpy.app.version_string,source_rng='MT19937_ORIGINAL_RANDOM_CALL_ORDER',camera_locked_to_source=True,renderer_executed=False)
    (out/'coefficients.json').write_text(json.dumps(result,indent=2)+'\n');print('SOURCE_COEFFICIENTS_EXTRACTED_NO_RENDER layers='+str(len(rows)))
if __name__=='__main__':main()
