#!/usr/bin/env python3
"""Stream a target hierarchy/skin/material subset without loading whole GLB BIN."""
import argparse
import copy
import hashlib
import json
import struct
from pathlib import Path


def extract(source, target_name, output, animation_index=None):
    source,output=Path(source),Path(output)
    with source.open('rb') as src:
        magic,version,total=struct.unpack('<III',src.read(12))
        if magic!=0x46546c67 or version!=2 or total!=source.stat().st_size:raise ValueError('TARGET_GLB_HEADER')
        size,kind=struct.unpack('<II',src.read(8))
        if kind!=0x4e4f534a or size>8388608:raise ValueError('TARGET_JSON_BUDGET')
        old=json.loads(src.read(size));bin_size,bin_kind=struct.unpack('<II',src.read(8));bin_offset=src.tell()
        if bin_kind!=0x004e4942 or bin_offset+bin_size>total:raise ValueError('TARGET_BIN_LAYOUT')
        nodes=old['nodes'];roots=[i for i,n in enumerate(nodes) if n.get('name')==target_name]
        if len(roots)!=1:raise ValueError('TARGET_NODE_NOT_UNIQUE')
        parents={}
        for i,n in enumerate(nodes):
            for c in n.get('children',[]):
                if c in parents:raise ValueError('TARGET_MULTIPLE_PARENTS')
                parents[c]=i
        selected=set();pending=roots.copy()
        while pending:
            i=pending.pop()
            if i in selected:raise ValueError('TARGET_HIERARCHY_CYCLE')
            selected.add(i);pending+=nodes[i].get('children',[])
        # Keep ancestry transforms verbatim, but exclude unrelated siblings.
        root=roots[0]
        while root in parents:
            root=parents[root]
            if root in selected:raise ValueError('TARGET_PARENT_CYCLE')
            selected.add(root)
        # A skinned mesh can be a sibling of its skeleton, not its parent.
        # Include exact joint ancestry without importing attached prop meshes.
        for i in tuple(selected):
            if 'skin' not in nodes[i]:continue
            skin=old['skins'][nodes[i]['skin']]
            for joint in skin['joints']+([skin['skeleton']] if 'skeleton' in skin else []):
                chain=set()
                while True:
                    if joint in chain:raise ValueError('TARGET_JOINT_PARENT_CYCLE')
                    chain.add(joint);selected.add(joint)
                    if joint not in parents:break
                    joint=parents[joint]
        node_map={v:i for i,v in enumerate(sorted(selected))}
        scene_roots=[node_map[i] for i in sorted(selected) if parents.get(i) not in selected]
        new=dict(asset=copy.deepcopy(old['asset']),scene=0,scenes=[dict(nodes=scene_roots)],
                 nodes=[],meshes=[],skins=[],materials=[],textures=[],images=[],samplers=[],
                 accessors=[],bufferViews=[],animations=[])
        for key in ('extensionsUsed','extensionsRequired'):
            if key in old:new[key]=copy.deepcopy(old[key])
        maps={k:{} for k in ('meshes','skins','materials','textures','images','samplers','accessors','bufferViews')}
        def copy_item(kind,index):
            if index in maps[kind]:return maps[kind][index]
            item=copy.deepcopy(old[kind][index]);out=len(new[kind]);maps[kind][index]=out;new[kind].append(item)
            if kind=='meshes':
                for p in item['primitives']:
                    if p.get('extensions'):raise ValueError('TARGET_COMPRESSED_PRIMITIVE_UNASSESSED')
                    p['attributes']={k:copy_item('accessors',v) for k,v in p['attributes'].items()}
                    if 'indices' in p:p['indices']=copy_item('accessors',p['indices'])
                    if 'material' in p:p['material']=copy_item('materials',p['material'])
                    for target in p.get('targets',[]):
                        for k,v in list(target.items()):target[k]=copy_item('accessors',v)
            elif kind=='skins':
                if any(j not in node_map for j in item['joints']):raise ValueError('TARGET_EXTERNAL_JOINT')
                item['joints']=[node_map[j] for j in item['joints']]
                if 'skeleton' in item:item['skeleton']=node_map[item['skeleton']]
                if 'inverseBindMatrices' in item:item['inverseBindMatrices']=copy_item('accessors',item['inverseBindMatrices'])
            elif kind=='materials':
                def textures(value):
                    if isinstance(value,dict):
                        for k,v in value.items():
                            if k.endswith('Texture') and isinstance(v,dict) and 'index' in v:
                                v['index']=copy_item('textures',v['index'])
                            else:textures(v)
                    elif isinstance(value,list):
                        for v in value:textures(v)
                textures(item)
            elif kind=='textures':
                if item.get('extensions'):raise ValueError('TARGET_TEXTURE_EXTENSION_UNASSESSED')
                item['source']=copy_item('images',item['source'])
                if 'sampler' in item:item['sampler']=copy_item('samplers',item['sampler'])
            elif kind=='images':
                if 'uri' in item:raise ValueError('TARGET_EXTERNAL_IMAGE_NOT_EMBEDDED')
                item['bufferView']=copy_item('bufferViews',item['bufferView'])
            elif kind=='accessors':
                if item.get('sparse'):raise ValueError('TARGET_SPARSE_ACCESSOR_UNASSESSED')
                item['bufferView']=copy_item('bufferViews',item['bufferView'])
            elif kind=='bufferViews':
                if item.get('buffer',0)!=0 or item.get('extensions'):raise ValueError('TARGET_VIEW_LAYOUT_UNASSESSED')
            return out
        for i in sorted(selected):
            n=copy.deepcopy(nodes[i]);n.pop('children',None)
            children=[node_map[c] for c in nodes[i].get('children',[]) if c in selected]
            if children:n['children']=children
            if 'mesh' in n:n['mesh']=copy_item('meshes',n['mesh'])
            if 'skin' in n:n['skin']=copy_item('skins',n['skin'])
            new['nodes'].append(n)
        animations=old.get('animations',[])
        if animation_index is not None:
            if not 0<=animation_index<len(animations):raise ValueError('TARGET_ANIMATION_INDEX_INVALID')
            animations=[animations[animation_index]]
        for animation in animations:
            channels=[c for c in animation['channels'] if c['target'].get('node') in node_map]
            if not channels:continue
            anim=dict(name=animation.get('name',''),channels=[],samplers=[]);sampler_map={}
            for c in channels:
                s=c['sampler']
                if s not in sampler_map:
                    item=copy.deepcopy(animation['samplers'][s]);item['input']=copy_item('accessors',item['input']);item['output']=copy_item('accessors',item['output'])
                    sampler_map[s]=len(anim['samplers']);anim['samplers'].append(item)
                item=copy.deepcopy(c);item['sampler']=sampler_map[s];item['target']['node']=node_map[item['target']['node']];anim['channels'].append(item)
            new['animations'].append(anim)
        length=0;slices=[]
        for original,index in maps['bufferViews'].items():
            view=old['bufferViews'][original];offset=view.get('byteOffset',0);size=view['byteLength']
            if offset<0 or size<0 or offset+size>bin_size:raise ValueError('TARGET_VIEW_BOUNDS')
            length=(length+3)//4*4;slices.append((length,offset,size));new['bufferViews'][index]['byteOffset']=length;new['bufferViews'][index]['buffer']=0;length+=size
        length=(length+3)//4*4
        if length>64*1024*1024:raise ValueError('TARGET_EXTRACTED_BIN_BUDGET')
        new['buffers']=[dict(byteLength=length)]
        encoded=json.dumps(new,separators=(',',':')).encode();encoded+=b' '*((-len(encoded))%4)
        output.parent.mkdir(parents=True,exist_ok=True)
        with output.open('wb') as dst:
            dst.write(struct.pack('<III',magic,2,28+len(encoded)+length));dst.write(struct.pack('<II',len(encoded),0x4e4f534a));dst.write(encoded);dst.write(struct.pack('<II',length,bin_kind))
            written=0
            for target_offset,offset,size in sorted(slices):
                dst.write(b'\0'*(target_offset-written));src.seek(bin_offset+offset)
                remaining=size
                while remaining:
                    data=src.read(min(65536,remaining))
                    if not data:raise ValueError('TARGET_BIN_TRUNCATED')
                    dst.write(data);remaining-=len(data)
                written=target_offset+size
            dst.write(b'\0'*(length-written))
    result=dict(source=str(source),target=target_name,output=str(output),bytes=output.stat().st_size,
                nodes=len(new['nodes']),skins=len(new['skins']),meshes=len(new['meshes']),
                animations=len(new['animations']),geometry='SOURCE_BYTES_UNCHANGED',transforms='SOURCE_UNCHANGED')
    print(json.dumps(result));return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source');p.add_argument('target');p.add_argument('output');p.add_argument('--animation-index',type=int);a=p.parse_args();extract(a.source,a.target,a.output,a.animation_index)
