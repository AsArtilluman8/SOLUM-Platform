#!/usr/bin/env python3
"""Bounded non-destructive PNG preparation, NOT a renderer or resource registry."""
import argparse,fcntl,hashlib,json,math,shutil,tempfile
from pathlib import Path
from PIL import Image,ImageChops,ImageFilter,ImageOps

MAX_BYTES=16*1024*1024
MAX_PIXELS=4*1024*1024

def key_alpha(image,key=None,threshold=0,feather=0):
 if not all(isinstance(x,(float,int)) and math.isfinite(x) and 0<=x<=255 for x in (threshold,feather)):
  raise ValueError('IMAGE_KEY_RANGE_INVALID')
 if key is not None and (len(key)!=3 or any(type(x) is not int or not 0<=x<=255 for x in key)):
  raise ValueError('IMAGE_KEY_COLOR_INVALID')
 if key is None:return image
 delta=ImageChops.difference(image.convert('RGB'),Image.new('RGB',image.size,tuple(key)))
 r,g,b=delta.split();distance=ImageChops.lighter(ImageChops.lighter(r,g),b)
 lut=[round(255*max(0,min(1,(v-threshold)/feather))) if feather else (255 if v>threshold else 0) for v in range(256)]
 image.putalpha(ImageChops.multiply(image.getchannel('A'),distance.point(lut)))
 return image

def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as stream:
  for chunk in iter(lambda:stream.read(1048576),b''):h.update(chunk)
 return h.hexdigest()

def prepare(source,output,*,key=None,threshold=0,feather=0,mask_stack=None):
 source=Path(source);output=Path(output)
 if output.exists() or output.is_symlink():raise FileExistsError('IMAGE_OUTPUT_EXISTS')
 if not all(isinstance(x,(float,int)) and math.isfinite(x) and 0<=x<=255 for x in (threshold,feather)):
  raise ValueError('IMAGE_KEY_RANGE_INVALID')
 if key is not None and (len(key)!=3 or any(type(x) is not int or not 0<=x<=255 for x in key)):
  raise ValueError('IMAGE_KEY_COLOR_INVALID')
 if not source.is_file() or source.stat().st_size>MAX_BYTES:raise ValueError('IMAGE_SOURCE_BUDGET')
 source_hash=digest(source)
 with Image.open(source) as original:
  if original.format!='PNG' or original.mode not in ('RGB','RGBA','L','LA','P'):
   raise ValueError('IMAGE_FORMAT_UNSUPPORTED_PNG8_REQUIRED')
  if original.width>4096 or original.height>4096 or original.width*original.height>MAX_PIXELS:
   raise ValueError('IMAGE_PIXEL_BUDGET')
  if original.info.get('icc_profile'):raise ValueError('IMAGE_ICC_PROFILE_UNSUPPORTED')
  if 'gamma' in original.info and abs(original.info['gamma']-.45455)>.0002:
   raise ValueError('IMAGE_GAMMA_PROFILE_UNSUPPORTED')
  original.verify()
 with Image.open(source) as original:
  original.load();image=original.convert('RGBA')
 key_alpha(image,key,threshold,feather)
 stack=None
 if mask_stack is not None:
  try:
   from .vfx_mask_stack import load_stack
  except ImportError:
   from vfx_mask_stack import load_stack
  stack=load_stack(mask_stack,image.size)
  image.putalpha(ImageChops.multiply(image.getchannel('A'),stack.coverage))
 alpha=image.getchannel('A')
 mask=Image.merge('RGBA',(alpha,alpha,alpha,Image.new('L',image.size,255)))
 binary=alpha.point([255 if i>=128 else 0 for i in range(256)])
 padded=ImageOps.expand(binary,border=1,fill=0)
 edge=ImageChops.subtract(padded.filter(ImageFilter.MaxFilter(3)),padded.filter(ImageFilter.MinFilter(3))).crop((1,1,image.width+1,image.height+1))
 contour=Image.merge('RGBA',(edge,edge,edge,Image.new('L',image.size,255)))
 preview=image.copy();preview.thumbnail((256,256),Image.Resampling.BOX)
 sums=[0,0,0];weight=0
 for r,g,b,a in preview.get_flattened_data():
  sums[0]+=r*a;sums[1]+=g*a;sums[2]+=b*a;weight+=a
 mean=[v/weight/255 for v in sums] if weight else None
 output.parent.mkdir(parents=True,exist_ok=True)
 # Cooperating cooks use one writer per parent; publication never replaces an
 # existing output. All files are cooked in a temporary sibling first.
 with (output.parent/'.vfx-image-cook.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  if output.exists() or output.is_symlink():raise FileExistsError('IMAGE_OUTPUT_EXISTS')
  staging=Path(tempfile.mkdtemp(prefix='.vfx-image-',dir=output.parent))
  try:
   rows=[]
   for name,im,space,semantic in [('texture.png',image,'SRGB_COLOR','STRAIGHT_OPACITY'),('mask.png',mask,'LINEAR_DATA','DATA_MASK'),('contour.png',contour,'LINEAR_DATA','DATA_MASK')]:
    dest=staging/name;im.save(dest,format='PNG')
    if dest.stat().st_size>MAX_BYTES:raise ValueError('IMAGE_OUTPUT_BYTE_BUDGET')
    with Image.open(dest) as verify:verify.verify()
    rows.append(dict(file=name,sha256=digest(dest),bytes=dest.stat().st_size,width=im.width,height=im.height,color_space=space,alpha_semantic=semantic))
   if digest(source)!=source_hash:raise ValueError('IMAGE_SOURCE_CHANGED')
   if stack is not None:stack.verify()
   receipt=dict(schema='solum.vfx.image-preparation/v1',tool_sha256=digest(Path(__file__)),source_name=source.name,source_sha256=source_hash,
    source_unchanged=True,source_color_assumption='sRGB PNG8; unknown ICC rejected; alpha linear/straight',
    parameters=dict(key_rgb=list(key) if key is not None else None,key_distance='MAX_RGB_CHANNEL_DIFFERENCE_0_255',threshold=threshold,feather=feather,mask_stack=stack.provenance if stack is not None else None),
    outputs=rows,mean_foreground_srgb=mean,color_summary_method='ALPHA_WEIGHTED_THUMBNAIL_MAX256_APPROXIMATE',
    foreground_empty=alpha.getbbox() is None,contour_semantic='two-sided 3x3 boundary of alpha>=128, zero outside canvas; raster not 3D',
    runtime_status='PREPARED_NOT_EXECUTED',resource_registration='EXISTING_PROJECT_RESOURCES_REQUIRED')
   (staging/'preparation.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
   if output.exists() or output.is_symlink():raise FileExistsError('IMAGE_OUTPUT_EXISTS')
   staging.rename(output)
   return receipt
  finally:
   if staging.exists():shutil.rmtree(staging)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('output',type=Path)
 p.add_argument('--key-color',type=int,nargs=3);p.add_argument('--threshold',type=float,default=0);p.add_argument('--feather',type=float,default=0)
 p.add_argument('--mask-stack',type=Path,help='Bounded linear PNG mask recipe; existing resource preparation path')
 a=p.parse_args()
 try:
  r=prepare(a.source,a.output,key=a.key_color,threshold=a.threshold,feather=a.feather,mask_stack=a.mask_stack)
  print(json.dumps(dict(status='IMAGE_PREPARED',output=str(a.output),foreground_empty=r['foreground_empty'],runtime_status=r['runtime_status'])))
  return 0
 except (OSError,ValueError,SyntaxError,Image.DecompressionBombError) as error:
  reason=str(error) if isinstance(error,ValueError) and str(error).startswith('IMAGE_') else type(error).__name__
  print(json.dumps(dict(status='REJECTED',OWNER='VFX_IMAGE_PREPARATION',REASON_CODE=reason,INPUT_STATE='PNG8_CONTROLLED_IMAGE',EXPECTED='BOUNDED_IMMUTABLE_PREPARED_RESOURCE',ACTUAL='NOT_PREPARED',ACTION_TAKEN='PRESERVE_SOURCE_AND_EXISTING_OUTPUT')))
  return 1
if __name__=='__main__':raise SystemExit(main())
