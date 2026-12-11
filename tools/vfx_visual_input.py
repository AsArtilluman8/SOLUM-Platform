"""Cold immutable visual-input package for model/manual/MCP consumers.
An ROI/support weight is NOT optical alpha. Original pixels are never cropped
away by a model suggestion; uncertain candidates cannot become geometry.
"""
import argparse,hashlib,io,json,math,tempfile
from pathlib import Path
from PIL import Image,ImageChops
from vfx_visual_observation import admit_response,ObservationError
from vfx_public_bundle import publish_noreplace
SCHEMA='solum.vfx.visual-input/v1'
MAX_PIXELS=1024*1024
MAX_BYTES=16*1024*1024
def fail(reason):raise ObservationError('VISUAL_INPUT_'+reason)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def _png(raw,size=None,gray=False):
    if len(raw)>MAX_BYTES:fail('IMAGE_BYTE_BUDGET')
    with Image.open(io.BytesIO(raw)) as im:
        if im.format!='PNG' or im.width*im.height>MAX_PIXELS or im.width<1 or im.height<1:fail('PNG_PIXEL_BUDGET')
        if im.mode not in (('L',) if gray else ('RGB','RGBA')):fail('PNG_CHANNEL_CONTRACT')
        if size is not None and im.size!=size:fail('MASK_SIZE_MISMATCH')
        if gray and (im.info.get('icc_profile') or im.info.get('gamma',1)!=1):fail('MASK_LINEAR_PROFILE_REQUIRED')
        im.verify()
    with Image.open(io.BytesIO(raw)) as im:im.load();return im.copy()
def png(raw,size=None,gray=False):
    try:return _png(raw,size,gray)
    except ObservationError:raise
    except (OSError,ValueError,Image.DecompressionBombError):fail('PNG_DECODE_REJECTED')
def file_bytes(path):
    path=Path(path)
    if not path.is_file() or path.stat().st_size>MAX_BYTES:fail('SOURCE_FILE_BUDGET')
    with path.open('rb') as f:raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:fail('SOURCE_FILE_BUDGET')
    return raw
def box(value):
    if not isinstance(value,(tuple,list)) or len(value)!=4 or any(type(x)not in (int,float) or not math.isfinite(x) or not 0<=x<=1 for x in value):fail('REGION_NORMALIZED_BOUNDS')
    if value[0]>=value[2] or value[1]>=value[3]:fail('REGION_EMPTY_OR_REVERSED')
    return list(value)
def rectangle(size,bounds):
    left,top,right,bottom=box(bounds);w,h=size;im=Image.new('L',size)
    im.paste(255,(math.floor(left*w),math.floor(top*h),math.ceil(right*w),math.ceil(bottom*h)));return im
def prepare(image,raw_response,*,model,revision,output,region=None,support_mask=None,
            support_origin='USER_SUPPORT',exclusions=(),alpha_matte=None,source_alpha='UNASSESSED'):
    output=Path(output).absolute()
    if output.exists() or output.is_symlink():fail('OUTPUT_EXISTS')
    raw=file_bytes(image);original=png(raw);size=original.size
    observed=admit_response(raw_response,input_sha256=sha(raw),model=model,revision=revision)
    if source_alpha not in ('UNASSESSED','EFFECT_STRAIGHT_OPACITY'):fail('SOURCE_ALPHA_SEMANTIC')
    if alpha_matte is not None and source_alpha!='UNASSESSED':fail('MULTIPLE_OPACITY_OWNERS')
    if support_origin not in ('USER_SUPPORT','MODEL_REGION_PROPOSAL'):fail('SUPPORT_ORIGIN')
    if not isinstance(exclusions,(tuple,list)) or len(exclusions)>8:fail('EXCLUSION_BUDGET')
    exclusions=[box(b) for b in exclusions]
    region=box(region) if region is not None else None
    support=rectangle(size,region) if region is not None else Image.new('L',size,255)
    inputs=[(Path(image),sha(raw))];support_provenance=None
    if support_mask is not None:
        data=file_bytes(support_mask);mask=png(data,size,gray=True)
        inputs.append((Path(support_mask),sha(data)));support=ImageChops.multiply(support,mask)
        support_provenance=dict(sha256=sha(data),origin=support_origin,semantic='REGION_WEIGHT_NOT_OPACITY')
    for bounds in exclusions:support=ImageChops.multiply(support,ImageChops.invert(rectangle(size,bounds)))
    opacity=None;alpha=dict(state='UNAVAILABLE',reason='REFERENCE_PIXELS_OR_REGION_DO_NOT_PROVE_EFFECT_OPACITY')
    if alpha_matte is not None:
        data=file_bytes(alpha_matte);opacity=png(data,size,gray=True);inputs.append((Path(alpha_matte),sha(data)))
        alpha=dict(state='EXPLICIT_USER_MATTE',source_sha256=sha(data),semantic='LINEAR_OPACITY_ASSERTED_BY_CALLER_NOT_RECOVERED_TRUTH')
    elif source_alpha=='EFFECT_STRAIGHT_OPACITY':
        if original.mode!='RGBA':fail('SOURCE_ALPHA_CHANNEL_MISSING')
        opacity=original.getchannel('A');alpha=dict(state='EXPLICIT_SOURCE_ALPHA',semantic='LINEAR_OPACITY_ASSERTED_BY_CALLER_NOT_RECOVERED_TRUTH')
    if opacity is not None:alpha['pixel_sha256']=sha(opacity.tobytes())
    selected=region is not None or support_mask is not None
    state='READY_FOR_ANALYSIS' if observed['decision']=='ACCEPT' else ('READY_FOR_REOBSERVATION' if selected else observed['state'])
    if not support.getbbox():state='EMPTY_SELECTION'
    manifest=dict(schema=SCHEMA,input_sha256=sha(raw),width=size[0],height=size[1],observation=observed,
        state=state,roi=dict(coordinates='NORMALIZED_TOP_LEFT_U_RIGHT_V_DOWN',
            suggested=observed['effect_bbox'],confirmed=region,exclusions=exclusions,support=support_provenance,
            original_preserved=True,model_bbox_applied_to_pixels=False),alpha=alpha,
        unresolved_context=observed['context_objects'],
        construction_authorized=False,limits=['Visual input admission only; semantic programme/resources/executor still required',
            'Model support is not calibrated confidence or optical alpha','Context names are not automatic pixel masks'],files={})
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.visual-input-',dir=output.parent) as temp:
        temp=Path(temp);(temp/'reference.png').write_bytes(raw)
        (temp/'model_response.json').write_text(raw_response,encoding='utf-8');support.save(temp/'support.png')
        if opacity is not None:opacity.save(temp/'opacity.png')
        for p in sorted(temp.iterdir()):manifest['files'][p.name]=sha(p.read_bytes())
        (temp/'input.json').write_text(json.dumps(manifest,indent=2,allow_nan=False)+'\n')
        for path,digest in inputs:
            if sha(file_bytes(path))!=digest:fail('SOURCE_CHANGED_BEFORE_PUBLICATION')
        publish_noreplace(temp,output)
    return manifest
def load(root):
    root=Path(root).resolve(strict=True)
    manifest=root/'input.json'
    if manifest.is_symlink() or not manifest.is_file():fail('PACKAGE_MANIFEST_PATH')
    with manifest.open('rb') as stream:raw=stream.read(65537)
    if len(raw)>65536:fail('PACKAGE_MANIFEST_BUDGET')
    from vfx_visual_observation import unique
    try:d=json.loads(raw,object_pairs_hook=unique)
    except (ValueError,UnicodeError,RecursionError):fail('PACKAGE_MANIFEST_JSON')
    if not isinstance(d,dict) or d.get('schema')!=SCHEMA or not isinstance(d.get('files'),dict):fail('PACKAGE_SCHEMA')
    files=d['files'];required={'reference.png','model_response.json','support.png'}
    if not required<=set(files) or set(files)-required-{'opacity.png'}:fail('PACKAGE_FILES')
    for name,digest in files.items():
        p=root/name
        if p.is_symlink() or sha(file_bytes(p))!=digest:fail('PACKAGE_HASH_MISMATCH')
    image=png(file_bytes(root/'reference.png'));size=image.size
    if size!=(d.get('width'),d.get('height')) or sha(file_bytes(root/'reference.png'))!=d.get('input_sha256'):fail('PACKAGE_SOURCE_IDENTITY')
    observation=d.get('observation',{});provider=observation.get('provider',{})
    actual=admit_response((root/'model_response.json').read_text(),input_sha256=d['input_sha256'],model=provider.get('model'),revision=provider.get('revision'))
    if actual!=observation or d.get('construction_authorized')is not False:fail('PACKAGE_OBSERVATION_OR_AUTHORITY_CHANGED')
    support=png(file_bytes(root/'support.png'),size,gray=True)
    roi=d.get('roi',{})
    if not isinstance(roi,dict) or set(roi)!={'coordinates','suggested','confirmed','exclusions','support','original_preserved','model_bbox_applied_to_pixels'}:fail('PACKAGE_ROI_SCHEMA')
    if roi['coordinates']!='NORMALIZED_TOP_LEFT_U_RIGHT_V_DOWN' or roi['suggested']!=actual['effect_bbox'] or roi['original_preserved']is not True or roi['model_bbox_applied_to_pixels']is not False:fail('PACKAGE_ROI_CONTRACT')
    if roi['confirmed']is not None:box(roi['confirmed'])
    if not isinstance(roi['exclusions'],list) or len(roi['exclusions'])>8:fail('PACKAGE_EXCLUSIONS')
    for bounds in roi['exclusions']:box(bounds)
    selected=roi['confirmed']is not None or roi['support']is not None
    if roi['support']is not None:
        s=roi['support']
        if not isinstance(s,dict) or set(s)!={'sha256','origin','semantic'} or s['origin']not in ('USER_SUPPORT','MODEL_REGION_PROPOSAL') or s['semantic']!='REGION_WEIGHT_NOT_OPACITY':fail('PACKAGE_SUPPORT_SEMANTIC')
    expected_state='READY_FOR_ANALYSIS' if actual['decision']=='ACCEPT' else ('READY_FOR_REOBSERVATION' if selected else actual['state'])
    if not support.getbbox():expected_state='EMPTY_SELECTION'
    if d.get('state')!=expected_state or d.get('unresolved_context')!=actual['context_objects']:fail('PACKAGE_STATE_OR_CONTEXT')
    alpha=d.get('alpha');has_alpha='opacity.png'in files
    if not isinstance(alpha,dict) or alpha.get('state')not in ('UNAVAILABLE','EXPLICIT_USER_MATTE','EXPLICIT_SOURCE_ALPHA'):fail('PACKAGE_OPACITY_CONTRACT')
    if has_alpha!=(alpha['state']!='UNAVAILABLE'):fail('PACKAGE_OPACITY_CONTRACT')
    if has_alpha:
        opacity=png(file_bytes(root/'opacity.png'),size,gray=True)
        if alpha.get('semantic')!='LINEAR_OPACITY_ASSERTED_BY_CALLER_NOT_RECOVERED_TRUTH':fail('PACKAGE_OPACITY_SEMANTIC')
        if alpha['state']=='EXPLICIT_SOURCE_ALPHA' and (image.mode!='RGBA' or image.getchannel('A').tobytes()!=opacity.tobytes()):fail('PACKAGE_SOURCE_ALPHA_MISMATCH')
        if alpha.get('pixel_sha256')!=sha(opacity.tobytes()):fail('PACKAGE_MATTE_IDENTITY')
    return d
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--image',type=Path,required=True);p.add_argument('--response',type=Path,required=True)
    p.add_argument('--model',required=True);p.add_argument('--revision',required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--region',type=float,nargs=4);p.add_argument('--support-mask',type=Path);p.add_argument('--alpha-matte',type=Path)
    p.add_argument('--source-alpha',choices=['UNASSESSED','EFFECT_STRAIGHT_OPACITY'],default='UNASSESSED');a=p.parse_args()
    r=prepare(a.image,a.response.read_text(),model=a.model,revision=a.revision,output=a.output,region=a.region,
        support_mask=a.support_mask,alpha_matte=a.alpha_matte,source_alpha=a.source_alpha)
    load(a.output);print(json.dumps(dict(status='VISUAL_INPUT_PREPARED_NOT_EFFECT',state=r['state'],alpha=r['alpha']['state'])))
if __name__=='__main__':
    try:main()
    except ObservationError as e:print(json.dumps(e.receipt));raise SystemExit(1)
