"""Local probe build artifact reuse. All source/classpath contents enter the key."""
import argparse
import hashlib
from pathlib import Path
import os
import re
import shutil

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def key_for(paths):
    h=hashlib.sha256(b'solum.reel.dex-cache.v1\0')
    for path in sorted(map(Path,paths)):
        if not path.exists():raise FileNotFoundError(path)
        files=sorted(p for p in path.rglob('*') if p.is_file()) if path.is_dir() else [path]
        for file in files:
            h.update(str(file.resolve()).encode()+b'\0'+digest(file).encode()+b'\0')
    return h.hexdigest()

def load(root,key):
    if not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('CACHE_KEY_INVALID')
    target=root/(key+'.zip');seal=root/(key+'.sha256')
    if not target.exists():return None
    if not seal.is_file() or seal.read_text().strip()!=digest(target):
        raise ValueError('CACHE_PAYLOAD_CORRUPT_STOP_BEFORE_NATIVE')
    return target

def store(root,key,payload):
    root.mkdir(parents=True,exist_ok=True)
    if load(root,key) is not None:return
    temporary=root/(key+'.partial.'+str(os.getpid()))
    seal=root/(key+'.sha256')
    try:
        shutil.copyfile(payload,temporary)
        seal.write_text(digest(temporary)+'\n')
        temporary.replace(root/(key+'.zip'))
    finally:
        temporary.unlink(missing_ok=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('operation',choices=['key','load','store'])
    parser.add_argument('values',nargs='+')
    args=parser.parse_args()
    if args.operation=='key':print(key_for(args.values));return
    root=Path(args.values[0]);key=args.values[1];payload=Path(args.values[2])
    if args.operation=='store':store(root,key,payload)
    else:
        found=load(root,key)
        if found is None:print('MISS')
        else:shutil.copyfile(found,payload);print('HIT')

if __name__=='__main__':main()
