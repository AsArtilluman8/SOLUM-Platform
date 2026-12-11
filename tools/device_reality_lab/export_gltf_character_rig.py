#!/usr/bin/env python3
"""Read-only bounded rig extraction: JSON chunk + inverse binds, not mesh BIN.

No scene launch, pose mutation, animation generation or whole GLB allocation.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

IDENTITY=[1.,0.,0.,0.,0.,1.,0.,0.,0.,0.,1.,0.,0.,0.,0.,1.]


def multiply(a,b):
    return [sum(a[k*4+r]*b[c*4+k] for k in range(4)) for c in range(4) for r in range(4)]


def compose(t,q,s):
    x,y,z,w=q
    rows=[[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
          [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
          [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]]
    result=IDENTITY.copy()
    for c in range(3):
        for r in range(3):result[c*4+r]=rows[r][c]*s[c]
    result[12:15]=t
    return result


def decompose(m):
    scales=[math.sqrt(sum(m[c*4+r]**2 for r in range(3))) for c in range(3)]
    if min(scales)<1e-12:raise ValueError('RIG_SINGULAR_LOCAL_MATRIX')
    r=[[m[c*4+i]/scales[c] for c in range(3)] for i in range(3)]
    determinant=(r[0][0]*(r[1][1]*r[2][2]-r[1][2]*r[2][1])-
                 r[0][1]*(r[1][0]*r[2][2]-r[1][2]*r[2][0])+
                 r[0][2]*(r[1][0]*r[2][1]-r[1][1]*r[2][0]))
    if determinant<0:
        scales[0]*=-1
        for row in r:row[0]*=-1
    trace=r[0][0]+r[1][1]+r[2][2]
    if trace>0:
        v=math.sqrt(trace+1)*2;q=[(r[2][1]-r[1][2])/v,(r[0][2]-r[2][0])/v,(r[1][0]-r[0][1])/v,v/4]
    else:
        i=max(range(3),key=lambda j:r[j][j]);j=(i+1)%3;k=(i+2)%3
        v=math.sqrt(max(0,1+r[i][i]-r[j][j]-r[k][k]))*2
        q=[0.,0.,0.,0.];q[i]=v/4;q[j]=(r[i][j]+r[j][i])/v;q[k]=(r[i][k]+r[k][i])/v;q[3]=(r[k][j]-r[j][k])/v
    norm=math.sqrt(sum(v*v for v in q));q=[v/norm for v in q]
    t=m[12:15];restored=compose(t,q,scales);error=max(abs(a-b) for a,b in zip(m,restored))
    if error>1e-5:raise ValueError('RIG_LOCAL_MATRIX_HAS_UNREPRESENTABLE_SHEAR:'+str(error))
    return dict(translation_m=t,rotation_xyzw=q,scale=scales,recomposition_max_abs_error=error)


def export(source,output):
    source=Path(source);output=Path(output)
    with source.open('rb') as stream:
        magic,version,length=struct.unpack('<III',stream.read(12))
        if magic!=0x46546c67 or version!=2 or length!=source.stat().st_size:raise ValueError('GLB_HEADER')
        size,kind=struct.unpack('<II',stream.read(8))
        if kind!=0x4e4f534a or size>8*1024*1024:raise ValueError('GLB_JSON_BOUND')
        document=json.loads(stream.read(size));bin_size,bin_kind=struct.unpack('<II',stream.read(8));bin_offset=stream.tell()
        if bin_kind!=0x004e4942:raise ValueError('GLB_BIN_CHUNK_REQUIRED')
        nodes=document['nodes'];candidates=[i for i,n in enumerate(nodes) if n.get('name')=='SOLUM_QUINN_SKINNED']
        if len(candidates)!=1:raise ValueError('QUINN_SKIN_TARGET_NOT_UNIQUE')
        mesh_node=candidates[0];skin_index=nodes[mesh_node]['skin'];skin=document['skins'][skin_index]
        joints=skin['joints'];joint_ids={node:i for i,node in enumerate(joints)};parents={}
        for parent,node in enumerate(nodes):
            for child in node.get('children',[]):
                if child in parents:raise ValueError('RIG_MULTIPLE_PARENTS')
                parents[child]=parent
        character=[i for i,n in enumerate(nodes) if n.get('name')=='SOLUM_QUINN_CHARACTER_ROOT']
        if len(character)!=1:raise ValueError('CHARACTER_ROOT_NOT_UNIQUE')
        character=character[0];local=[]
        for node in nodes:
            matrix=node.get('matrix')
            if matrix is None:matrix=compose(node.get('translation',[0,0,0]),node.get('rotation',[0,0,0,1]),node.get('scale',[1,1,1]))
            if len(matrix)!=16 or not all(math.isfinite(v) for v in matrix):raise ValueError('RIG_NONFINITE_MATRIX')
            local.append(matrix)
        def ancestry(node,stop=None):
            path=[];visited=set()
            while node!=stop:
                if node in visited:raise ValueError('RIG_PARENT_CYCLE')
                visited.add(node);path.append(node)
                if node not in parents:
                    if stop is not None:raise ValueError('RIG_NOT_UNDER_CHARACTER_ROOT')
                    break
                node=parents[node]
            matrix=IDENTITY.copy()
            for node in reversed(path):matrix=multiply(matrix,local[node])
            return matrix
        accessor=document['accessors'][skin['inverseBindMatrices']]
        view=document['bufferViews'][accessor['bufferView']]
        if accessor['componentType']!=5126 or accessor['type']!='MAT4' or accessor['count']!=len(joints) or accessor.get('sparse'):
            raise ValueError('RIG_INVERSE_BIND_LAYOUT')
        stride=view.get('byteStride',64);start=view.get('byteOffset',0)+accessor.get('byteOffset',0)
        if stride<64 or start+(len(joints)-1)*stride+64>bin_size:raise ValueError('RIG_INVERSE_BIND_BOUND')
        inverse=[]
        for i in range(len(joints)):
            stream.seek(bin_offset+start+i*stride);inverse.append(list(struct.unpack('<16f',stream.read(64))))
        bones=[];max_error=0
        for index,node_index in enumerate(joints):
            node=nodes[node_index];world=ancestry(node_index);relative=ancestry(node_index,character)
            trs=decompose(local[node_index]);max_error=max(max_error,trs['recomposition_max_abs_error'])
            parent=parents.get(node_index)
            bones.append(dict(joint_index=index,gltf_node_index=node_index,name=node.get('name'),
                parent_joint_index=joint_ids.get(parent),parent_gltf_node_index=parent,
                parent_name=nodes[parent].get('name') if parent is not None else None,
                local_bind_trs=trs,local_bind_matrix_column_major=local[node_index],
                character_relative_bind_matrix_column_major=relative,character_relative_bind_position_m=relative[12:15],
                asset_scene_bind_matrix_column_major=world,asset_scene_bind_position_m=world[12:15],
                inverse_bind_matrix_column_major=inverse[index]))
    digest=hashlib.sha256()
    with source.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
    parent_nodes=[];node=mesh_node
    while node in parents:
        node=parents[node];parent_nodes.append(dict(node_index=node,name=nodes[node].get('name'),
            local_matrix_column_major=local[node],local_trs=decompose(local[node])))
    result=dict(schema='solum.character-rig-animation-reference/v1',character='Quinn',user_alias='Queen',
        source=dict(path=str(source.resolve()),bytes=source.stat().st_size,sha256=digest.hexdigest(),glb_version=2,
                    extraction='STREAMED_JSON_CHUNK_AND_161_INVERSE_BINDS_NOT_WHOLE_MESH'),
        coordinate_contract=dict(units='meters',space='EXISTING_GLTF_FILAMENT_ASSET_SPACE',up_axis='+Y',
            handedness='RIGHT_HANDED_GLTF',quaternion_order='xyzw',matrix_order='column_major',vectors='column',
            composition='parent_world * local; TRS=T*R*S',do_not_reapply='UE centimetre/axis conversion or embedded mesh component offset'),
        skin=dict(index=skin_index,name=skin.get('name'),skeleton_root_node=skin.get('skeleton'),mesh_node_index=mesh_node,
            character_root_node_index=character,joint_count=len(joints),joint_palette_order='bones[].joint_index',mesh_node_ancestors=parent_nodes),
        runtime_scene_transform=dict(status='UNKNOWN',reason='No live current engine pose/world snapshot read; extracted bind values are not gameplay pose.',
            owner='FilamentGlbPreviewActivity.applyP63CharacterTransform',formula='T(characterX,characterY,characterZ)*Ry(-characterYawDegrees)',
            authored_character_root_trs=decompose(local[character]),authored_root_is_not_live_spawn=True),
        animation_authoring=dict(target='gltf_node_index and exact bone name',rotation_space='bone-parent LOCAL',
            preserve_bind_translations_and_scales=True,zero_root_motion_unless_intended=True,
            animate_from='local_bind_trs; do not treat asset_scene bind positions as local animation keys',
            existing_animation_names=[a.get('name') for a in document.get('animations',[])],
            note='Bind pose only; no new motion clips or automatic retargeting were generated.'),
        checks=dict(unique_joint_nodes=len(joint_ids)==len(joints),unique_bone_names=len({b['name'] for b in bones})==len(bones),
            all_joint_nodes_under_character_root=True,local_trs_recomposition_max_abs_error=max_error,
            inverse_bind_count=len(inverse)),bones=bones)
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(output=str(output),bones=len(bones),bytes=output.stat().st_size,checks=result['checks'])))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('source');parser.add_argument('output')
    args=parser.parse_args();export(args.source,args.output)
