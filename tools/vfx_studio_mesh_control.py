"""One baked arc pitch control using canonical mesh registration/binding.

The selected existing fixture is a test input, not a named renderer branch.
No material, population, camera or clock changes. Source remains immutable.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
try:
    from .vfx_studio_examples import commands
    from .vfx_mesh_shapes import arc_ribbon
except ImportError:
    from vfx_studio_examples import commands
    from vfx_mesh_shapes import arc_ribbon


def prepare(source,output,*,effect,layer,pitch,width=.25,width_profile=None):
    source=Path(source).resolve(strict=True);output=Path(output).absolute()
    if output.exists() or output.is_symlink():raise FileExistsError('MESH_CONTROL_OUTPUT_EXISTS')
    if source in output.resolve().parents:raise ValueError('MESH_CONTROL_INSIDE_SOURCE')
    files=list(source.rglob('*'))
    if len(files)>128 or any(p.is_symlink() for p in files):raise ValueError('MESH_CONTROL_FILE_BUDGET')
    files=[p for p in files if p.is_file()]
    if sum(p.stat().st_size for p in files)>16*1024*1024:raise ValueError('MESH_CONTROL_BYTE_BUDGET')
    hashes={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    manifest=json.loads((source/'examples.json').read_text())
    if manifest.get('schema')!='solum.vfx.studio-review/v2':raise ValueError('MESH_CONTROL_SCHEMA')
    item=next(row for row in manifest['examples'] if row['id']==effect)
    if not item.get('resource_pack') or item.get('graph'):raise ValueError('MESH_CONTROL_REQUIRES_NATIVE_FIXTURE_NOT_GRAPH_SOURCE')
    output.parent.mkdir(parents=True,exist_ok=True)
    staging=Path(tempfile.mkdtemp(prefix='.studio-mesh-control-',dir=output.parent))
    try:
        shutil.copytree(source,staging,dirs_exist_ok=True);root=staging/effect
        payload,geometry=arc_ribbon(pitch=pitch,width=width,width_profile=width_profile)
        file=root/'control_arc.svxm'
        with file.open('xb') as out:out.write(payload)
        # Re-register the original resources from their proven preparation receipt,
        # plus new geometry. Keep old IDs so the original document can load first.
        old=json.loads((root/'commands.json').read_text())['commands']
        resources=[op for op in old if op['op'] in ('resource.mesh','resource.texture')]
        if not 1<=len(resources)<=16:raise ValueError('MESH_CONTROL_RESOURCE_PREPARATION_MISSING')
        ops=resources+[dict(op='resource.mesh',path=file.name,alias='control.arc',
            max_vertices=geometry['vertices'],max_indices=geometry['indices'],basis='SOLUM_Y_UP'),
            dict(op='resources.save',path=item['resource_pack'],provenance='Own baked arc pitch diagnostic; material/population/clock unchanged'),
            dict(op='pack.open',path=item['resource_pack']),dict(op='load',path='effect.svfx'),
            dict(op='layer.mesh',id=layer,mesh='@control.arc'),dict(op='save',path='effect.svfx'),dict(op='export')]
        rows=commands(root,ops)
        reopened=commands(root,[dict(op='pack.open',path=item['resource_pack']),dict(op='load',path='effect.svfx'),dict(op='export')])[-1]
        if rows[-1]['document']!=reopened['document']:raise ValueError('MESH_CONTROL_REOPEN_MISMATCH')
        item['document_sha256']=hashlib.sha256((root/'effect.svfx').read_bytes()).hexdigest()
        manifest['mesh_control']=dict(effect=effect,layer=layer,geometry=geometry,
            method='ONLY_BAKED_MESH_GEOMETRY_CHANGED_OTHER_INPUTS_RETAINED')
        (root/'mesh_control_commands.json').write_text(json.dumps(dict(schema='solum.vfx.commands/v1',commands=ops),indent=2)+'\n')
        (staging/'examples.json').write_text(json.dumps(manifest,indent=2)+'\n')
        if any(hashlib.sha256(p.read_bytes()).hexdigest()!=h for p,h in hashes.items()):raise ValueError('MESH_CONTROL_ORIGINAL_CHANGED')
        if output.exists() or output.is_symlink():raise FileExistsError('MESH_CONTROL_OUTPUT_EXISTS')
        staging.rename(output);return manifest['mesh_control']
    finally:
        if staging.exists():shutil.rmtree(staging)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--effect',required=True);parser.add_argument('--layer',required=True);parser.add_argument('--pitch',type=float,required=True)
    parser.add_argument('--width',type=float,default=.25);parser.add_argument('--width-profile')
    args=parser.parse_args()
    if args.width_profile and len(args.width_profile)>4096:parser.error('Width profile byte budget')
    profile=json.loads(args.width_profile) if args.width_profile else None
    print(json.dumps(prepare(args.source,args.output,effect=args.effect,layer=args.layer,pitch=args.pitch,width=args.width,width_profile=profile)))
