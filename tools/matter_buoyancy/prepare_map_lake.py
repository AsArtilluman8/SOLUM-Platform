#!/usr/bin/env python3
"""Cold assets for the Water Preview lake shot: reuse maps and pin CC0 models."""
import argparse
import io
import json
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path
import numpy as np
from PIL import Image

from prepare_terrace import Mesh, glb, h, reuse_maps

DONORS = {
    'speedboat.glb': ('speedboat/v1/lod0', 'd18c22d24c73d31a3324ab1d37bebd8712fe2d4dd43e7ea935c11118603b0e61'),
    'spruce.glb': ('norway-spruce/v1/lod1', '1a99b9b1d8c5307337c204e4db26cecaf6493e4c2e11f51f6254d822dd1e6d07'),
    'pine.glb': ('scots-pine/v1/lod2', '56a64a57948d13d22ed859bcee0ce5e284159a069942d2ea0e3f0d2169a41a8b'),
}
CINEMATIC_DONORS = {
    'birch.glb': ('silver-birch/v1/lod2','a6ae6b4384feeb955fdd5e23d21fa5d1feb821ddda1dd1d95892b82a1728bb92'),
    'beech.glb': ('european-beech/v1/lod2','f52e44fc1de7bcd31c1eb6a2cdcd509e5fae18d7ab2162f89d1bdbe17eac5f00'),
    'alder.glb': ('grey-alder/v1/lod2','22410fa40b92158cb49cc7558e4114211626c02141ca3d4f58980093e0159422'),
    'grass.glb': ('grazed-grass-tussock/v1/lod1','b0e9c43dadae6bd709e8c08a6ccfacb73bf1b81afbc26c5c789b263a7b999fd1'),
    'lupine.glb': ('lupine-clump/v1/lod1','37be056623f7599244a1dde83f3e92e9c002b5aa628455761fe49262db57a42a'),
    'stone.glb': ('granite-pond-edge-stone-2/v1/lod1','58abcb8feb7a36cc6fd3319b70ff3b969aa95dec0b5916ab08cff6fdf4a98027'),
    'landing.glb': ('wooden-jetty/v1/lod0','c29f8df1ad7739fdcfb25a380e8f3e935766560d4a19f234ff9889e51e47e5d8'),
}
MASKED_CANOPIES={'spruce.glb','pine.glb','birch.glb','beech.glb','alder.glb'}
SHORE_DONORS={
    'hazel.glb':('hazel-shrub/v1/lod1','f99a1c396f82d554b88dc51cc05856f3abeb27c0f07664e4e0f31896bb225c91'),
    'lantern.glb':('https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/'
        'f0920f5b32d172a30efe3f9257e965918831e6ea/Models/Lantern/glTF-Binary/Lantern.glb',
        'a79458c4b02d695187a952f23a63b8bf278e7bc3d316a3c2a314f2d6974181f1'),
}

def compact_lantern(document, binary):
    """Khronos Lantern CC0: keep the pole, chain, whole mesh and node pivot.
    Compact embedded textures offline for the 540p mobile shoreline shot."""
    if document.get('extensionsRequired') or len(document['buffers'])!=1:
        raise ValueError('LAKE_LANTERN_COLD_PROFILE_UNSUPPORTED')
    views=document['bufferViews']
    images={im['bufferView'] for im in document['images'] if im.get('mimeType')=='image/png' and 'uri' not in im}
    if len(images)!=len(document['images']) or images&{a.get('bufferView') for a in document['accessors']}:
        raise ValueError('LAKE_LANTERN_IMAGE_LAYOUT')
    buf=bytearray()
    for index,v in enumerate(views):
        base=v.get('byteOffset',0)
        data=binary[base:base+v['byteLength']]
        if len(data)!=v['byteLength'] or v.get('buffer',0)!=0:
            raise ValueError('LAKE_LANTERN_BUFFER_RANGE')
        if index in images:
            with Image.open(io.BytesIO(data)) as bitmap:
                if max(bitmap.size)>4096:raise ValueError('LAKE_LANTERN_IMAGE_SIZE')
                bitmap.thumbnail((768,768),Image.Resampling.LANCZOS)
                output=io.BytesIO();bitmap.save(output,'PNG',compress_level=3);data=output.getvalue()
        buf.extend(b'\0'*(-len(buf)%4))
        v.update(byteOffset=len(buf),byteLength=len(data));buf.extend(data)
    if [m.get('emissiveFactor') for m in document['materials']]!=[[1,1,1]]:
        raise ValueError('LAKE_LANTERN_EMISSION_SOURCE_DRIFT')
    # Physical Filament POINT lights belong to scene authoring, not the glTF.
    # Use the fixture's authored emissive mask without an HDR white globe.
    document['materials'][0]['emissiveFactor']=[.26,.22,.17]
    buf.extend(b'\0'*(-len(buf)%4));document['buffers'][0]['byteLength']=len(buf)
    js=json.dumps(document,separators=(',',':')).encode();js+=b' '*(-len(js)%4)
    return struct.pack('<4sIIII',b'glTF',2,28+len(js)+len(buf),len(js),0x4e4f534a)+js+struct.pack('<II',len(buf),0x004e4942)+buf

def plain_donor(data, binary, decoder, parent, canopy_mips=None):
    """Static GLB compatibility: lossless geometry, preserve mask alpha."""
    if data.get('skins') or data.get('animations') or any(p.get('targets') for m in data['meshes'] for p in m['primitives']):
        raise ValueError('LAKE_STATIC_DONOR_SCOPE')
    blob=bytearray()
    old_views=data['bufferViews']
    old_accessors=data['accessors']
    new_views=[]
    new_accessors=[]
    converted={}
    base_maps={m.get('pbrMetallicRoughness',{}).get('baseColorTexture',{}).get('index') for m in data['materials']}
    alpha_maps={m.get('pbrMetallicRoughness',{}).get('baseColorTexture',{}).get('index') for m in data['materials'] if m.get('alphaMode')=='MASK'}

    def store(payload, target=None):
        blob.extend(b'\0'*(-len(blob)%4))
        item=dict(buffer=0,byteOffset=len(blob),byteLength=len(payload))
        if target:item['target']=target
        blob.extend(payload)
        new_views.append(item)
        return len(new_views)-1

    with tempfile.TemporaryDirectory(prefix='decode-',dir=parent) as tmp:
        src,dst=[Path(tmp)/name for name in ('source.bin','decoded.bin')]
        def decode(payload,*args):
            src.write_bytes(payload)
            subprocess.run([str(decoder),args[0],str(src),str(dst),*map(str,args[1:])],check=True,timeout=8)
            raw=dst.read_bytes()
            dst.unlink()
            return raw

        def view(index):
            v=old_views[index]
            ext=v.get('extensions',{}).get('EXT_meshopt_compression')
            if ext:
                if ext.get('filter','NONE')!='NONE' or ext['buffer']!=0:
                    raise ValueError('LAKE_MESHOPT_LAYOUT')
                start=ext.get('byteOffset',0)
                raw=decode(binary[start:start+ext['byteLength']],ext['mode'],ext['count'],ext['byteStride'])
                if len(raw)!=v['byteLength']:raise ValueError('LAKE_MESHOPT_BYTE_COUNT')
            else:
                if v['buffer']!=0:raise ValueError('LAKE_GLTF_BUFFER')
                start=v.get('byteOffset',0)
                raw=binary[start:start+v['byteLength']]
            return raw

        def accessor(index, semantic):
            if (index,semantic) in converted:return converted[index,semantic]
            a=dict(old_accessors[index])
            if a.get('sparse'):raise ValueError('LAKE_GLTF_SPARSE_FOR_STATIC')
            vi=a['bufferView']
            components={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]
            dtype=np.dtype({5120:'<i1',5121:'<u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']])
            values=np.ndarray((a['count'],components),dtype,view(vi),a.get('byteOffset',0),
                (old_views[vi].get('byteStride',dtype.itemsize*components),dtype.itemsize))
            if semantic!='INDEX':
                geometry=values.astype('<f4')
                if a.get('normalized'):
                    geometry/=np.iinfo(dtype).max
                    if dtype.kind=='i':geometry=np.maximum(geometry,-1)
                if not np.isfinite(geometry).all():raise ValueError('LAKE_NONFINITE_MESH')
                a['componentType']=5126
                a.pop('normalized',None)
                if semantic=='POSITION':
                    a['min']=geometry.min(axis=0).tolist()
                    a['max']=geometry.max(axis=0).tolist()
                else:
                    a.pop('min',None);a.pop('max',None)
                values=geometry
            a.pop('byteOffset',None)
            a['bufferView']=store(values.tobytes(),34963 if semantic=='INDEX' else 34962)
            converted[index,semantic]=len(new_accessors)
            new_accessors.append(a)
            return converted[index,semantic]

        for mesh in data['meshes']:
            for primitive in mesh['primitives']:
                primitive['indices']=accessor(primitive['indices'],'INDEX')
                primitive['attributes']={semantic:accessor(idx,semantic)
                    for semantic,idx in primitive['attributes'].items() if semantic!='_WIND'}
        texture_uses={}
        for i,texture in enumerate(data['textures']):
            extensions=texture.get('extensions',{})
            if canopy_mips is not None and i in alpha_maps:
                source=extensions['KHR_texture_basisu']['source']
                if 'source' in texture:raise ValueError('LAKE_CANOPY_AMBIGUOUS_IMAGE')
                texture_uses.setdefault(source,set()).add(i)
                continue
            basis=extensions.pop('KHR_texture_basisu')
            if not extensions:texture.pop('extensions',None)
            texture['source']=basis['source']
            texture_uses.setdefault(basis['source'],set()).add(i)
        for i,image in enumerate(data['images']):
            raw=view(image['bufferView'])
            w,height=struct.unpack_from('<2I',raw,20)
            uses=texture_uses.get(i,set())
            if canopy_mips is not None and uses&alpha_maps:
                if not uses<=alpha_maps:raise ValueError('LAKE_CANOPY_SHARED_IMAGE')
                levels=struct.unpack_from('<I',raw,40)[0]
                if (raw[:12]!=b'\xabKTX 20\xbb\r\n\x1a\n' or not 0<w<=2048 or not 0<height<=2048
                        or levels!=max(w,height).bit_length() or image['mimeType']!='image/ktx2'):
                    raise ValueError('LAKE_CANOPY_MIP_CHAIN_INVALID')
                image['bufferView']=store(raw)
                canopy_mips[str(i)]={'sha256':h(raw),'levels':levels}
                continue
            rgba=decode(raw,'KTX2')
            if not 0<w<=2048 or not 0<height<=2048 or len(rgba)!=w*height*4:
                raise ValueError('LAKE_KTX2_PIXEL_COUNT')
            raster=Image.frombytes('RGBA',(w,height),rgba)
            out=io.BytesIO()
            if uses and uses <= base_maps and not uses & alpha_maps and raster.getextrema()[3]==(255,255):
                raster.convert('RGB').save(out,'JPEG',quality=94,subsampling=0)
                image['mimeType']='image/jpeg'
            else:
                if raster.getextrema()[3]==(255,255):raster=raster.convert('RGB')
                raster.save(out,'PNG',compress_level=3)
                image['mimeType']='image/png'
            image['bufferView']=store(out.getvalue())
    if canopy_mips is not None and not canopy_mips:raise ValueError('LAKE_CANOPY_MIP_CHAIN_MISSING')
    dropped={'EXT_meshopt_compression','KHR_mesh_quantization'}
    if not canopy_mips:dropped.add('KHR_texture_basisu')
    for key in ('extensionsUsed','extensionsRequired'):
        if key in data:
            data[key]=[x for x in data[key] if x not in dropped]
            if not data[key]:data.pop(key)
    if canopy_mips:
        for key in ('extensionsUsed','extensionsRequired'):
            items=data.setdefault(key,[])
            if 'KHR_texture_basisu' not in items:items.append('KHR_texture_basisu')
    blob.extend(b'\0'*(-len(blob)%4))
    data.update(buffers=[dict(byteLength=len(blob))],bufferViews=new_views,accessors=new_accessors)
    encoded=json.dumps(data,separators=(',',':'),ensure_ascii=True).encode()
    encoded+=b' '*(-len(encoded)%4)
    return struct.pack('<4sIIII',b'glTF',2,28+len(encoded)+len(blob),len(encoded),0x4e4f534a)+encoded+struct.pack('<II',len(blob),0x004e4942)+blob


def main():
    p = argparse.ArgumentParser()
    p.add_argument('donors', type=Path)
    p.add_argument('surfaces', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('layout', type=Path)
    p.add_argument('--decoder', type=Path, required=True)
    p.add_argument('--cinematic-donors', type=Path)
    p.add_argument('--normalized-baseline', type=Path)
    p.add_argument('--preserve-canopy-mips',action='store_true')
    p.add_argument('--shore-donors',type=Path)
    args = p.parse_args()
    if args.preserve_canopy_mips and not args.cinematic_donors:
        p.error('--preserve-canopy-mips requires the cinematic donors')
    if args.shore_donors and not args.preserve_canopy_mips:
        p.error('--shore-donors requires cinematic canopy mips')
    layout_hash = h(args.layout.read_bytes())
    if layout_hash != '692276f078cc9066927e877bf5ac8222bafa6aed0cfd94091794a27baff4c882':
        raise ValueError('WATER_PREVIEW_LAYOUT_IDENTITY')
    maps, _ = reuse_maps(args.surfaces)
    out = args.output
    out.mkdir(exist_ok=False)
    entries = {}
    all_models={**DONORS,**CINEMATIC_DONORS} if args.cinematic_donors else DONORS
    if args.shore_donors:all_models={**all_models,**SHORE_DONORS}
    retained=json.loads((args.normalized_baseline/'PROVENANCE.json').read_text())['assets'] if args.normalized_baseline else {}
    for name, (source, digest) in all_models.items():
        src = (args.shore_donors if name in SHORE_DONORS else
            args.cinematic_donors if name in CINEMATIC_DONORS else args.donors) / name
        raw = src.read_bytes()
        if len(raw) > (11 if name=='lantern.glb' else 4)*1024**2 or h(raw) != digest:
            raise ValueError('LAKE_DONOR_SHA:' + name)
        magic, version, length, js, chunk = struct.unpack_from('<4sIIII', raw)
        if (magic,version,length,chunk) != (b'glTF',2,len(raw),0x4e4f534a):
            raise ValueError('LAKE_DONOR_FORMAT:' + name)
        data = json.loads(raw[20:20+js])
        buffers=data['buffers']
        fallback_ok=all(b.get('extensions',{}).get('EXT_meshopt_compression',{}).get('fallback') is True for b in buffers[1:])
        views_ok=all(v.get('buffer',0)==0 or v.get('extensions',{}).get('EXT_meshopt_compression',{}).get('buffer')==0
                     for v in data['bufferViews'])
        if not fallback_ok or not views_ok or any('uri' in b for b in buffers) or any('uri' in im for im in data['images']):
            raise ValueError('LAKE_DONOR_NOT_SELF_CONTAINED:' + name)
        keep_mips=args.preserve_canopy_mips and (name in MASKED_CANOPIES or name=='hazel.glb')
        if name in retained and retained[name].get('original_sha256')==digest and bool(retained[name].get('canopy_mips'))==keep_mips:
            ready=(args.normalized_baseline/name).resolve(strict=True)
            if h(ready.read_bytes())!=retained[name]['sha256']:raise ValueError('LAKE_RETAINED_GLB_DRIFT:'+name)
            (out/name).symlink_to(ready)
            entries[name]=retained[name]
        else:
            canopy={} if keep_mips else None
            raw=compact_lantern(data,raw[28+js:]) if name=='lantern.glb' else plain_donor(data,raw[28+js:],args.decoder.resolve(strict=True),out,canopy)
            if len(raw)>4*1024**2:raise ValueError('LAKE_PLAIN_GLB_SIZE:'+name+':'+str(len(raw)))
            (out/name).write_bytes(raw)
            entries[name] = dict(sha256=h(raw), bytes=len(raw), original_sha256=digest,
                                 transforms=['STATIC_SKIP_WIND','MESHOPT_TO_PLAIN_FLOAT','KTX2_TO_PNG_OR_RGB_JPEG94'],
                                 source=f'https://tevy.dev/models/{source}.glb', license='CC0-1.0')
            if name=='lantern.glb':entries[name].update(source=source,transforms=['PBR_TEXTURES_MAX768','EMISSION_ATTENUATED','ORIGINAL_POLE_AND_PIVOT'])
            if keep_mips:
                entries[name]['canopy_mips']=canopy
                entries[name]['transforms'].append('MASK_BASE_COLOUR_ORIGINAL_KTX2_MIPS')

    # Keep the opaque/underwater reads on one material family; no permanent
    # fake whitewater or kinematic wake geometry in this asset set.
    for role, data in {
        'diff': maps['Concrete034']['Color'], 'nor_gl': maps['Concrete034']['NormalGL'],
        'rough': (args.surfaces/'pool_rough.jpg').read_bytes(),
    }.items():
        name = f'bed_{role}.jpg'
        (out/name).write_bytes(data)
        key = 'Tiles074' if role == 'rough' else 'Concrete034'
        entries[name] = dict(sha256=h(data),bytes=len(data),source=f'https://ambientcg.com/a/{key}',license='CC0-1.0')
    if args.cinematic_donors:
        gravel=args.cinematic_donors/'Ground032_1K-JPG.zip'
        if h(gravel.read_bytes())!='fe2a915f01fe0b555aa8d60fa428b0a083cb12143facf13ed182739ded174f20':
            raise ValueError('LAKE_GRAVEL_DONOR_SHA')
        with zipfile.ZipFile(gravel) as z:
            for name,raw,key in (
                ('grass_diff.jpg',maps['Grass001']['Color'],'Grass001'),
                ('grass_nor_gl.jpg',maps['Grass001']['NormalGL'],'Grass001'),
                ('gravel_diff.jpg',z.read('Ground032_1K-JPG_Color.jpg'),'Ground032'),
                ('gravel_nor_gl.jpg',z.read('Ground032_1K-JPG_NormalGL.jpg'),'Ground032'),
            ):
                if len(raw)>3*1024**2:raise ValueError('LAKE_SURFACE_MAP_BUDGET:'+name)
                (out/name).write_bytes(raw)
                entries[name]=dict(sha256=h(raw),bytes=len(raw),source=f'https://ambientcg.com/a/{key}',license='CC0-1.0')
        (out/'PROVENANCE.json').write_text(json.dumps(dict(
            schema='solum.preview-map-lake/v2',zone='lake_wake',layout_sha256=layout_hash,assets=entries),indent=2)+'\n')
        print('MAP_LAKE_CINEMATIC_ASSETS_PREPARED',len(entries))
        return
    mesh = Mesh()
    for i in range(36):
        x=14.4+i*.246
        mesh.box('silverwood' if i%5==1 else 'wood',(x,3.65,-.60),(.234,.082,1.93),0,1.4)
    for z in (-1.55,.35):
        mesh.box('fascia',(18.75,3.53,z),(8.95,.22,.12),.017,1.8)
    for x in (14.58,16.85,19.12,21.4,23.05):
        for z in (-1.39,.19):
            mesh.box('fascia',(x,2.42,z),(.16,2.51,.16),.02,1.3)
    for x in (14.74,17.68):
        mesh.box('cleats',(x,3.716,-1.42),(.29,.075,.08),.015)
        for dx in (-.046,.046):
            mesh.box('cleats',(x+dx,3.688,-1.42),(.024,.075,.045),.009)
    # Low stone apron between the dry approach and the pier.
    for i in range(7):
        mesh.box('stone',(23.37+i*.28,3.61+i*.025,-.58),(.275,.13,1.86),.034,1.8)
    wood='WoodFloor051'
    material={
        'wood':((.55,.47,.36),.73,0,wood,False),
        'silverwood':((.47,.44,.38),.76,0,wood,False),
        'fascia':((.32,.27,.20),.74,0,wood,False),
        'cleats':((.21,.24,.23),.37,.62,None,False),
        'stone':((.51,.50,.45),.86,0,'Concrete034',False),
    }
    triangles=glb(out/'landing.glb',mesh,material,maps)
    raw=(out/'landing.glb').read_bytes()
    entries['landing.glb']=dict(bytes=len(raw),sha256=h(raw),source='SOLUM; ambientCG WoodFloor051 + Concrete034 CC0',triangles=triangles)
    (out/'PROVENANCE.json').write_text(json.dumps(dict(
        schema='solum.preview-map-lake/v1',zone='lake_wake',layout_sha256=layout_hash,assets=entries),indent=2)+'\n')
    print('MAP_LAKE_ASSETS_PREPARED',len(entries),'LANDING_TRIANGLES',triangles)


if __name__ == '__main__':
    main()
