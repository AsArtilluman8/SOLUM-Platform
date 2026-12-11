"""Generate a tiny owned mask-resource fixture, not a final V2 visual effect."""
import argparse
import json
from pathlib import Path
from PIL import Image,ImageDraw
try:
    from .vfx_prepare_image import prepare
except ImportError:
    from vfx_prepare_image import prepare


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path)
    args=parser.parse_args();root=args.output
    if root.exists():raise FileExistsError('FIXTURE_OUTPUT_EXISTS')
    root.mkdir(parents=True)
    Image.new('RGBA',(32,32),(255,0,0,220)).save(root/'color.png')
    shape=Image.new('L',(32,32));ImageDraw.Draw(shape).ellipse((3,3,28,28),fill=255);shape.save(root/'shape.png')
    # Multiplication and feather share the same project mask owner, no artwork
    # injected into the renderer. Generated inputs remain next to provenance.
    Image.new('L',(32,32),220).save(root/'density.png')
    manifest=dict(schema='solum.vfx.mask-stack/v1',layers=[dict(file='shape.png',mode='ADD',feather=.7),
        dict(file='density.png',mode='INTERSECT',opacity=.9)])
    (root/'stack.json').write_text(json.dumps(manifest,indent=2)+'\n')
    receipt=prepare(root/'color.png',root/'prepared',mask_stack=root/'stack.json')
    print(json.dumps(dict(status='MASK_RESOURCE_PREPARED',runtime_status='NOT_RUN',outputs=receipt['outputs'])))


if __name__=='__main__':main()
