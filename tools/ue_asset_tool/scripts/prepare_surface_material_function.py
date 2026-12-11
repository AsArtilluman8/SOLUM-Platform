#!/usr/bin/env python3
"""Compile a selected imported emissive closure into standard gltfio PBR."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess

from ueassettool.material_functions import expand_functions
from ueassettool.material_plan import plan_material
from ueassettool.material_kernel import compile_kernel
from ueassettool.material_surface import compose_surface_function, compose_surface_overlay


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--material',type=Path,required=True)
    p.add_argument('--instance',type=Path,required=True)
    p.add_argument('--functions',type=Path,nargs='*',default=[])
    p.add_argument('--engine-mount',type=Path,required=True)
    p.add_argument('--base-template',type=Path,required=True)
    p.add_argument('--matc',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--absent-base-textures',nargs='*',choices=['emissiveMap','clearCoatNormalMap'],default=[])
    p.add_argument('--coverage-mode',choices=['emissive-only','surface-mask'],default='emissive-only')
    a=p.parse_args();provenance={}
    def load(path):
        data=path.read_bytes()
        if len(data)>8388608:raise ValueError('SURFACE_CONTRACT_BUDGET')
        document=json.loads(data);source=document['source'];asset=Path(source['path'])
        if not asset.is_file() or asset.stat().st_size>8388608:
            raise ValueError('SURFACE_SOURCE_BYTES_BUDGET')
        if hashlib.sha256(asset.read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('SURFACE_SOURCE_BYTES_CHANGED')
        provenance[str(path)]=hashlib.sha256(data).hexdigest()
        return document
    material=copy.deepcopy(load(a.material));instance=load(a.instance)
    functions=[load(path) for path in a.functions]
    slots={'EmissiveColor','Opacity'} if a.coverage_mode=='surface-mask' else {'EmissiveColor'}
    material['graph']['material_outputs']=[o for o in material['graph']['material_outputs'] if o['slot'] in slots]
    if sum(o['slot']=='EmissiveColor' for o in material['graph']['material_outputs'])!=1:
        raise ValueError('SURFACE_EMISSIVE_OUTPUT_NOT_UNIQUE')
    expanded,receipts=expand_functions(material,instance,contracts=functions,
                                      mount_roots={'Engine':str(a.engine_mount)})
    domain_adaptations=[]
    if a.coverage_mode=='surface-mask':
        if not expanded['source']['engine'].startswith('5.1.'):
            raise ValueError('SURFACE_DEPTHFADE_DOMAIN_SOURCE_VERSION_REQUIRED')
        for node in expanded['graph']['nodes']:
            if node['class']!='MaterialExpressionDepthFade':continue
            incoming=[dict(i,slot='Input') for i in node['inputs'] if i['slot']=='InOpacity' and i.get('connected')]
            domain_adaptations.append(dict(node=node['object'],source_operation=node['class'],
                target_domain='OPAQUE_RECEIVER_EMISSIVE_COVERAGE',
                rule='KEEP_OPACITY_INPUT_NOT_TRANSLUCENT_SCENE_DEPTH_INTERSECTION',
                not_particle_material_parity=True))
            if incoming:
                node.update(**{'class':'MaterialExpressionReroute'},inputs=incoming,attributes={})
            else:
                value=node['attributes'].get('OpacityDefault',1.) # proven UE5.1 ctor
                node.update(**{'class':'MaterialExpressionConstant'},inputs=[],attributes={'R':value})
    kernel=compile_kernel(plan_material(expanded,instance))
    if kernel['status']!='LOWERED_HOST_ONLY':raise ValueError(str(kernel['blockers']))
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/'kernel.json').write_text(json.dumps(kernel,indent=2)+'\n')
    template=a.base_template.read_text();rows=[]
    for blend in ('opaque','masked'):
        for sides in (False,True):
            contract=compose_surface_function(template,kernel,blending=blend,two_sided=sides,
                                              absent_base_textures=a.absent_base_textures)
            stem=blend+('_two_sided' if sides else '_one_sided')
            shader=a.output/(stem+'.mat');binary=a.output/(stem+'.filamat')
            shader.write_text(contract.pop('shader'))
            run=subprocess.run([str(a.matc),'-p','mobile','-a','all','-S','-o',str(binary),str(shader)],
                               capture_output=True,text=True,timeout=120)
            if run.returncode:raise ValueError('SURFACE_MATC:'+run.stderr[-2048:])
            contract.update(material=str(binary),material_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                            shader=str(shader),shader_sha256=hashlib.sha256(shader.read_bytes()).hexdigest())
            rows.append(contract)
    result=dict(schema='solum.surface-material-function-package/v1',status='PREPARED_NOT_EXECUTED',
                source_material=str(a.material),source_instance=str(a.instance),provenance=provenance,
                function_expansions=receipts,variants=rows)
    result['coverage_mode']=a.coverage_mode;result['explicit_domain_adaptations']=domain_adaptations
    overlay=compose_surface_overlay(template,kernel)
    overlay_source=a.output/'overlay.mat';overlay_binary=a.output/'overlay.filamat'
    overlay_source.write_text(overlay.pop('shader'))
    run=subprocess.run([str(a.matc),'-p','mobile','-a','all','-S','-o',str(overlay_binary),str(overlay_source)],
                       capture_output=True,text=True,timeout=120)
    if run.returncode:raise ValueError('OVERLAY_MATC:'+run.stderr[-2048:])
    overlay.update(material=str(overlay_binary),material_sha256=hashlib.sha256(overlay_binary.read_bytes()).hexdigest())
    result['overlay']=overlay
    (a.output/'package.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(status=result['status'],variants=len(rows),required_inputs=kernel['required_inputs'])))


if __name__=='__main__':main()
