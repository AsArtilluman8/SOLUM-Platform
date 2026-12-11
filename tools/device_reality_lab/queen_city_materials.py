"""Small, hashed CC0 material closure for this personal movie, not an importer."""
import argparse,hashlib,json,urllib.request
from pathlib import Path

ROOT=Path('_work/queen_promo_20261015/city/materials')
def fetch(url):
    req=urllib.request.Request(url,headers={'User-Agent':'SOLUMFilmPrep/1.0 (personal noncommercial asset preparation)'})
    with urllib.request.urlopen(req,timeout=60) as r:return r.read()

def facade():
    name='modular_urban_apartments_facade'
    info=json.loads(fetch('https://api.polyhaven.com/files/'+name))
    main=info['gltf']['1k']['gltf'];members={name+'_1k.gltf':main,**main['include']}
    if sum(v['size'] for v in members.values())>32*1024**2:raise ValueError('FACADE_SOURCE_BUDGET')
    root=ROOT.parent/'facade_source';root.mkdir(parents=True,exist_ok=True);rows=[]
    for relative,entry in members.items():
        path=Path(relative)
        if path.is_absolute() or '..' in path.parts or not entry['url'].startswith('https://dl.polyhaven.org/'):raise ValueError('FACADE_MEMBER_UNSAFE')
        target=root/path;data=target.read_bytes() if target.exists() else fetch(entry['url'])
        if hashlib.md5(data).hexdigest()!=entry['md5']:raise ValueError('FACADE_SOURCE_HASH:'+relative)
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():target.write_bytes(data)
        rows.append(dict(file=relative,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),url=entry['url']))
    receipt=dict(source='https://polyhaven.com/a/'+name,license='CC0',license_url='https://polyhaven.com/license',credit='Powered by Poly Haven',members=rows,status='SOURCE_DOWNLOADED_NOT_YET_ADMITTED_IN_FILAMENT')
    (root/'source_manifest.json').write_text(json.dumps(receipt,indent=2));print('FACADE_SOURCE_BYTES='+str(sum(r['bytes'] for r in rows)))

def main():
    ROOT.mkdir(parents=True,exist_ok=True);rows=[]
    for name in ['asphalt_02','brick_pavement_02','brick_wall_001']:
        info=json.loads(fetch('https://api.polyhaven.com/files/'+name))
        selected={}
        for channel in ['diff','nor_gl','rough']:
            key=next((k for k in info if channel==k.lower() or channel=='diff' and k.lower() in ('diffuse','diff')),None)
            if key is None:raise ValueError('MATERIAL_CHANNEL_UNAVAILABLE:'+name+':'+channel)
            entry=info[key]['1k']['jpg'];selected[channel]=entry
        for channel,entry in selected.items():
            if entry['size']>3*1024**2:raise ValueError('MATERIAL_DOWNLOAD_BUDGET')
            path=ROOT/(name+'_'+channel+'.jpg')
            data=path.read_bytes() if path.exists() else fetch(entry['url'])
            if hashlib.md5(data).hexdigest()!=entry['md5']:raise ValueError('MATERIAL_SOURCE_HASH')
            if not path.exists():path.write_bytes(data)
            rows.append(dict(asset=name,channel=channel,path=str(path.resolve()),url=entry['url'],bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),license='CC0',source='https://polyhaven.com/a/'+name))
    (ROOT/'manifest.json').write_text(json.dumps(dict(credit='Powered by Poly Haven',license='https://polyhaven.com/license',maps=rows),indent=2))
    print(json.dumps({'files':len(rows),'bytes':sum(r['bytes'] for r in rows)}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--facade',action='store_true');a=p.parse_args()
    facade() if a.facade else main()
