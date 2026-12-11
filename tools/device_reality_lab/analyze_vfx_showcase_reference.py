#!/usr/bin/env python3
"""Bounded reference measurements. No GPU, frame folders, downloads or ASR.

Screen-space motion is not a recovered author camera XYZ/lens. Audio matches
only compare already local files; no title/clean speech claim from a filename.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np


def sha(path):
    value=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):value.update(block)
    return value.hexdigest()


def pcm(path,start=0,duration=180):
    result=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-threads','1',
        '-ss',str(start),'-i',str(path),'-t',str(duration),'-vn','-ac','1','-ar','8000',
        '-f','f32le','pipe:1'],capture_output=True,check=True,timeout=45)
    if len(result.stdout)>8*1024*1024:raise ValueError('AUDIO_WINDOW_SIZE_LIMIT')
    return np.frombuffer(result.stdout,dtype='<f4')


def features(samples):
    # Frequency-band dynamics survive moderate AAC/gain differences; no model.
    n=512;hop=160;window=np.hanning(n)
    boundaries=np.unique(np.round(np.geomspace(3,250,49)).astype(int))
    rows=[]
    for offset in range(0,len(samples)-n,hop):
        power=np.abs(np.fft.rfft(samples[offset:offset+n]*window))
        rows.append([np.log1p(power[a:b].mean()) for a,b in zip(boundaries,boundaries[1:])])
    data=np.asarray(rows,dtype=np.float32)
    if len(data)<10:raise ValueError('AUDIO_FEATURE_WINDOW_TOO_SHORT')
    data-=data.mean(axis=0,keepdims=True)
    norm=np.sqrt(np.sum(data*data,axis=1,keepdims=True));data/=np.maximum(norm,1e-6)
    return data


def audio_match(reference,candidate):
    template=features(reference);data=features(candidate)
    if len(data)<len(template):return dict(status='CANDIDATE_TOO_SHORT')
    count=1<<(len(data)+len(template)-1).bit_length()
    spectrum=np.fft.rfft(data,n=count,axis=0)*np.fft.rfft(template[::-1],n=count,axis=0)
    correlation=np.fft.irfft(spectrum.sum(axis=1),n=count)[len(template)-1:len(data)]/len(template)
    index=int(np.argmax(correlation))
    return dict(status='SPECTRAL_MATCH_CANDIDATE_NOT_AUDIO_VERDICT',score=float(correlation[index]),
                candidate_start_seconds=index*.02,source_window_seconds=len(template)*.02)


def frame_similarity(previous,current,window,mappings,scale_values):
    """Phase locates translation; spatial NCC chooses scale (not FFT peak).

    The phase-only peak favors sharpened/resampled edges and is NOT a valid
    scale score. Compare registered pixels and prefer unity on near-ties.
    """
    height,width=previous.shape
    a=np.fft.rfft2((previous-previous.mean())*window);candidates=[]
    for scale,(sy,sx) in zip(scale_values,mappings):
        sampled=current[sy[:,None],sx[None,:]]
        b=np.fft.rfft2((sampled-sampled.mean())*window)
        cross=a*np.conj(b);cross/=np.maximum(np.abs(cross),1e-9)
        corr=np.fft.irfft2(cross,s=(height,width));dy,dx=np.unravel_index(np.argmax(corr),corr.shape)
        if dy>height//2:dy-=height
        if dx>width//2:dx-=width
        # Translation wrap is not corresponding content; exclude it and the
        # resampling boundary from the spatial registration comparison.
        y0=max(6,dy);y1=min(height-6,height+dy);x0=max(6,dx);x1=min(width-6,width+dx)
        if y1-y0<height//2 or x1-x0<width//2:score=-1.0
        else:
            p=previous[y0:y1,x0:x1];q=sampled[y0-dy:y1-dy,x0-dx:x1-dx]
            p=p-p.mean();q=q-q.mean()
            denominator=np.sqrt(float(np.sum(p*p))*float(np.sum(q*q)))
            score=float(np.sum(p*q))/max(denominator,1e-9)
        candidates.append((score,float(scale),int(dx),int(dy)))
    best=max(candidates)
    unity=next(c for c in candidates if c[1]==1)
    return unity if best[0]-unity[0]<.012 else best


def motion(path,start,end):
    width=96;height=170;fps=30
    result=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-threads','1','-filter_threads','1',
        '-ss',str(start),'-i',str(path),'-t',str(end-start),'-an','-vf',
        'fps=30,scale=96:170:flags=area,format=gray','-f','rawvideo','pipe:1'],
        capture_output=True,check=True,timeout=45)
    raw=result.stdout
    if len(raw)>24*1024*1024 or len(raw)%(width*height):raise ValueError('REFERENCE_FRAME_BOUND_OR_LAYOUT')
    frames=np.frombuffer(raw,dtype=np.uint8).reshape((-1,height,width))
    window=np.hanning(height)[:,None]*np.hanning(width)[None,:]
    xx=np.arange(width)-(width-1)/2;yy=np.arange(height)-(height-1)/2
    scale_values=np.array([.86,.90,.94,.97,1,1.03,1.06,1.10,1.14])
    mappings=[(np.clip(np.round(yy*s+(height-1)/2).astype(int),0,height-1),
               np.clip(np.round(xx*s+(width-1)/2).astype(int),0,width-1)) for s in scale_values]
    def edge(frame):
        a=frame.astype(np.float32)/255
        gx=np.diff(a,axis=1,append=a[:,-1:]);gy=np.diff(a,axis=0,append=a[-1:])
        return np.sqrt(gx*gx+gy*gy)
    rows=[];previous=edge(frames[0]);hist_previous=np.histogram(frames[0],bins=32,range=(0,256))[0]/frames[0].size
    for index,frame in enumerate(frames[1:],1):
        current=edge(frame)
        best=frame_similarity(previous,current,window,mappings,scale_values)
        hist=np.histogram(frame,bins=32,range=(0,256))[0]/frame.size
        hist_change=float(np.abs(hist-hist_previous).sum())
        difference=float(np.abs(frame.astype(float)-frames[index-1].astype(float)).mean()/255)
        confidence,scale,dx,dy=best
        # Candidate cuts need visual review, especially intentional whip/blur.
        cut=(confidence<.35 and difference>.11) or (hist_change>.6 and difference>.17)
        rows.append(dict(time=round(start+index/fps,6),confidence=round(confidence,5),
            screen_scale_ratio=scale,translation_px=[dx,dy],histogram_change=round(hist_change,5),
            image_difference=round(difference,5),cut_candidate=bool(cut)))
        previous=current;hist_previous=hist
    return dict(sample_fps=fps,measurement_raster=[width,height],rows=rows,
        authority='OBSERVED_2D_SIMILARITY_NOT_AUTHOR_CAMERA_XYZ_OR_LENS',
        cut_candidates=[row['time'] for row in rows if row['cut_candidate']])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference',required=True)
    parser.add_argument('--start',type=float,default=24)
    parser.add_argument('--end',type=float,default=39.8)
    parser.add_argument('--candidate',action='append',default=[])
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    if not 0<=args.start<args.end<=args.start+30:parser.error('bounded reference window required')
    result=dict(schema='solum.showcase-reference-analysis/v1',reference=args.reference,
        reference_sha256=sha(args.reference),window=[args.start,args.end],audio_matches=[],
        author_camera_xyz='UNKNOWN_FROM_2D_REFERENCE',speech_purity='NOT_CERTIFIED_NO_ASR_OR_LISTENING_VERDICT')
    # Independent local candidates continue after one unreadable/short file.
    reference=pcm(args.reference,args.start,args.end-args.start)
    for candidate in args.candidate:
        try:result['audio_matches'].append(dict(path=candidate,sha256=sha(candidate),**audio_match(reference,pcm(candidate))))
        except (OSError,ValueError,subprocess.SubprocessError) as failure:
            result['audio_matches'].append(dict(path=candidate,status='REJECTED',reason=str(failure)))
    result['motion']=motion(args.reference,args.start,args.end)
    output=Path(args.output);output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(audio_matches=result['audio_matches'],
        cut_candidates=result['motion']['cut_candidates'],samples=len(result['motion']['rows']),
        output=str(output))))


if __name__=='__main__':main()
