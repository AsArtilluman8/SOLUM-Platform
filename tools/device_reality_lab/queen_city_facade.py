"""Assemble licensed CC0 facade modules; preserve source mesh/material data."""
import copy,hashlib,json,struct
from pathlib import Path
import numpy as np

SOURCE=Path('_work/queen_promo_20261015/city/facade_source')

def compact_geometry(doc,binary):
    """Keep the exact referenced geometry/image bytes, not showroom meshes.

    Only for this static source closure. Unsupported extra dependency forms
    reject rather than silently dropping data. No decimation or quality loss.
    """
    if doc.get('skins') or doc.get('animations'):raise ValueError('STATIC_FACADE_COMPACTION_SCOPE')
    used=sorted({n['mesh'] for n in doc['nodes'] if 'mesh' in n})
    remap={old:new for new,old in enumerate(used)}
    meshes=[doc['meshes'][i] for i in used];accessors=set()
    for mesh in meshes:
        for p in mesh['primitives']:
            if p.get('targets') or p.get('extensions'):raise ValueError('FACADE_EXTRA_PRIMITIVE_DEPENDENCY')
            accessors.update(p['attributes'].values())
            if 'indices' in p:accessors.add(p['indices'])
    ai=sorted(accessors);amap={old:new for new,old in enumerate(ai)}
    actual=[doc['accessors'][i] for i in ai]
    if any(a.get('sparse') for a in actual):raise ValueError('FACADE_SPARSE_DEPENDENCY')
    vi=sorted({a['bufferView'] for a in actual}|{im['bufferView'] for im in doc['images']})
    vmap={old:new for new,old in enumerate(vi)};packed=bytearray();views=[]
    for i in vi:
        view=dict(doc['bufferViews'][i]);old=view.get('byteOffset',0)
        payload=binary[old:old+view['byteLength']]
        if len(payload)!=view['byteLength'] or view.get('buffer',0)!=0:raise ValueError('FACADE_BUFFER_SLICE')
        packed.extend(b'\0'*((-len(packed))%4));view['byteOffset']=len(packed);packed.extend(payload)
        if packed[view['byteOffset']:view['byteOffset']+view['byteLength']]!=payload:raise ValueError('FACADE_BYTE_PARITY')
        views.append(view)
    for n in doc['nodes']:
        if 'mesh' in n:n['mesh']=remap[n['mesh']]
    for mesh in meshes:
        for p in mesh['primitives']:
            p['attributes']={key:amap[value] for key,value in p['attributes'].items()}
            if 'indices'in p:p['indices']=amap[p['indices']]
    for a in actual:a['bufferView']=vmap[a['bufferView']]
    for im in doc['images']:im['bufferView']=vmap[im['bufferView']]
    doc.update(meshes=meshes,accessors=actual,bufferViews=views)
    return packed

def transform(x,y,z,yaw):
    c,s=np.cos(yaw),np.sin(yaw);m=np.array([[c,0,s,x],[0,1,0,y],[-s,0,c,z],[0,0,0,1.]])
    return m.flatten(order='F').tolist()

def build(out,compact=False):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    doc=json.loads((SOURCE/'modular_urban_apartments_facade_1k.gltf').read_text())
    manifest=json.loads((SOURCE/'source_manifest.json').read_text())
    for row in manifest['members']:
        if hashlib.sha256((SOURCE/row['file']).read_bytes()).hexdigest()!=row['sha256']:raise ValueError('FACADE_SOURCE_CLOSURE_CHANGED')
    binary=bytearray((SOURCE/doc['buffers'][0]['uri']).read_bytes());source_bin_hash=hashlib.sha256(binary).hexdigest()
    for im in doc['images']:
        path=SOURCE/im.pop('uri');data=path.read_bytes();binary.extend(b'\0'*((-len(binary))%4))
        im['bufferView']=len(doc['bufferViews']);im['mimeType']='image/jpeg' if path.suffix=='.jpg' else 'image/png'
        doc['bufferViews'].append(dict(buffer=0,byteOffset=len(binary),byteLength=len(data)));binary.extend(data)
    originals={n['name']:n for n in doc['nodes']};nodes=[];placements=[]
    def module(x,y,z,yaw):
        parent=len(nodes);nodes.append(dict(name='Facade_module',matrix=transform(x,y,z,yaw),children=[]))
        # glTF source module uses local X[-3,0], Y[0,3]. Remove its showroom
        # placement, NOT its mesh-local geometry or UV/normal/tangent data.
        for name in ['wall_window_centered_double_01','window_centered_double_01','cornice_standard_standard_01']:
            node=copy.deepcopy(originals[name]);node.pop('translation',None)
            node['translation']=[0,3.0 if name.startswith('cornice') else 0,0]
            nodes[parent]['children'].append(len(nodes));nodes.append(node)
        placements.append(parent)
    for y in [0,3,6,9]:
        for z in range(-35,11,3):
            module(3.5,y,z,-np.pi/2)
            module(-11.5,y,z,np.pi/2)
        if y>0:
            for x in [-12,-9,-6,-3,0,3]:module(x+1.5,y,-34.05,0)
    # Reverse-shot background has actual architecture, not an empty wall.
    for y in [0,3,6,9]:
        for x in range(-12,13,3):module(x+1.5,y,10,np.pi)
    doc['nodes']=nodes;doc['scenes']=[dict(nodes=placements)];doc['scene']=0
    if compact:binary=compact_geometry(doc,binary)
    binary.extend(b'\0'*((-len(binary))%4));doc['buffers']=[dict(byteLength=len(binary))]
    encoded=json.dumps(doc,separators=(',',':')).encode();encoded+=b' '*((-len(encoded))%4)
    data=struct.pack('<III',0x46546c67,2,28+len(encoded)+len(binary))+struct.pack('<II',len(encoded),0x4e4f534a)+encoded+struct.pack('<II',len(binary),0x004e4942)+binary
    if len(data)>32*1024**2:raise ValueError('FACADE_PACK_BUDGET')
    out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data)
    receipt=dict(source_manifest=str((SOURCE/'source_manifest.json').resolve()),geometry='Referenced bufferView bytes retained exactly; unused showroom meshes removed' if compact else 'Source binary retained byte-exact; showroom node placements replaced by authored city arrangement',source_geometry_binary_sha256=source_bin_hash,module_count=len(placements),meshes=len(doc['meshes']),nodes=len(nodes),bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),license='CC0',source=manifest['source'])
    out.with_suffix('.receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--compact',action='store_true');a=p.parse_args();build(a.output,a.compact)
