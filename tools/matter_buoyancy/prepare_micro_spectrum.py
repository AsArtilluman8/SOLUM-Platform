#!/usr/bin/env python3
"""Cold periodic gravity-wave slope/moment DATA,not painted water or a new solver.

Own implementation: Phillips-shaped spectrum,real Hermitian travelling waves,
quantized dispersion for an exact8s loop. Runtime only samples the immutable array
using the existing simulation clock. These sub-metre waves do NOT drive buoyancy.
"""
import hashlib,json,math,shutil
from pathlib import Path
import numpy as np

OUT=Path(__file__).resolve().parents[2]/'_work/water_system_20261119'

def main():
    if shutil.disk_usage(OUT).free<1024**3+32*1024**2:raise ValueError('DISK_RESERVE_1GIB')
    size,frames,period,tile=128,64,8.0,8.0
    rng=np.random.default_rng(57319)
    axis=np.fft.fftfreq(size,d=tile/size)*math.tau
    kx,kz=np.meshgrid(axis,axis);k=np.hypot(kx,kz)
    safe=np.maximum(k,1e-12);wind=6.0;length=wind*wind/9.80665
    directional=(kx/safe)**4*np.where(kx>=0,1.0,.12)
    power=np.exp(-1/(safe*length)**2)*directional/safe**4
    # Separate micro band: .25..2m wavelengths,at least4spatial samples/cycle.
    low=np.clip((k-math.tau/2)/(math.tau/1.4-math.tau/2),0,1)
    high=np.clip((math.tau/.25-k)/(math.tau/.25-math.tau/.35),0,1)
    power*=low*low*(3-2*low)*high*high*(3-2*high);power[k==0]=0
    h0=(rng.standard_normal(k.shape)+1j*rng.standard_normal(k.shape))*np.sqrt(power*.5)
    negative=(-np.arange(size))%size;mirror=np.conj(h0[np.ix_(negative,negative)])
    omega=np.rint(np.sqrt(9.80665*k)*period/math.tau)*math.tau/period
    def slopes(t):
        phase=np.exp(-1j*omega*t);height=h0*phase+mirror/phase
        sx=np.fft.ifft2(1j*kx*height);sz=np.fft.ifft2(1j*kz*height)
        assert max(np.max(np.abs(sx.imag)),np.max(np.abs(sz.imag)))<1e-10
        return np.stack((sx.real,sz.real),axis=-1)
    first=slopes(0);assert np.max(np.abs(first-slopes(period)))<1e-10
    energy=sum(float(np.mean(np.sum(slopes(i*period/frames)**2,axis=-1))) for i in range(frames))/frames
    scale=.10/math.sqrt(energy);data=np.empty((frames,size,size,4),dtype='<f2')
    for i in range(frames):
        s=slopes(i*period/frames)*scale
        data[i,:,:,:2]=s;data[i,:,:,2:]=s*s
    assert np.all(np.isfinite(data))
    rms=float(np.sqrt(np.mean(np.sum(data[:,:,:,:2].astype(np.float32)**2,axis=-1))))
    assert abs(rms-.10)<.0001
    # Filtering moments must retain unresolved slope energy,not silently smooth
    # highlights away. The GPU mip chain uses the same componentwise average.
    means=data[0,:,:,:2].astype(np.float64);seconds=data[0,:,:,2:].astype(np.float64)
    variance=0
    while means.shape[0]>1:
        n=means.shape[0]//2
        means=means.reshape(n,2,n,2,2).mean(axis=(1,3))
        seconds=seconds.reshape(n,2,n,2,2).mean(axis=(1,3))
        var=np.sum(seconds-means*means,axis=-1)
        assert float(np.min(var))>-.00002
        variance=max(variance,float(np.mean(var)))
    assert variance>.001
    path=OUT/'micro_wave_moments.bin';path.write_bytes(data.tobytes())
    info=dict(source='SOLUM_OWN_GRAVITY_MICRO_SPECTRUM_DATA',seed=57319,size=size,frames=frames,period_seconds=period,tile_metres=tile,
        format='RGBA16F_LE_ARRAY_LAYERS',channels=['slope_x','slope_z','slope_x_squared','slope_z_squared'],rms_slope=rms,
        runtime_physics='UNCHANGED_NATIVE_LONG_WAVE_FIELD',runtime_uploads='ONCE_AT_SETUP_NO_PER_FRAME_UPLOAD_OR_FFT',
        filtering='DIAGONAL_SLOPE_MOMENTS_NOT_FULL_ANISOTROPIC_LEAN',bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        checks=dict(exact_loop=True,real_field=True,finite=True,spatial_bandlimit=True,positive_mip_variance=True),
        limits='Periodic8m micro tile,8s loop;not full ocean FFT,breaking surf or fluid dynamics')
    (OUT/'micro_wave_provenance.json').write_text(json.dumps(info,indent=2)+'\n')
    print(json.dumps(info))

if __name__=='__main__':main()
