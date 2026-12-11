#!/usr/bin/env python3
"""Analytic controls for the bounded coast-foam model, not shader parity."""
from math import atan2, cos, exp, pi, sin, sqrt
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[2]
SPECTRUM=(ROOT/'apps/engine/src/main/cpp/matter/SolumWaterSpectrum.inc').read_text()
WEIGHTS=[float(row.split(',')[4]) for row in re.findall(r'^SOLUM_WAVE\(([^)]*)\)',SPECTRUM,re.M)]

def smooth(a,b,p):
    s=max(0.,min(1.,(p-a)/(b-a)))
    return s*s*(3-2*s)

def trail(phase,speed):
    if abs(speed)<.05:return 0.
    half=pi/abs(speed)
    age=-atan2(sin(phase),cos(phase))/speed
    return smooth(-min(.22,.40*half),0,age)*exp(-max(age,0)/1.35)*(1-smooth(.55*half,.95*half,age))

def breaker(depth,energy,mask_depth=2,runup_width=0,film_depth=0):
    effective=max(depth,0)
    if runup_width>0 and -runup_width<depth<runup_width:
        effective=(depth+runup_width)**2/(4*runup_width)
    hs=4*sqrt(energy)*(1-exp(-effective/max(mask_depth*.5,.005)))
    wet=smooth(.004,.045,film_depth) if runup_width>0 else smooth(.014,.085,depth)
    return smooth(.43,.73,hs/max(depth,.03))*wet

def main():
    assert len(WEIGHTS)==8
    energy=sum(.5*(.65*w)**2 for w in WEIGHTS)
    assert 0<energy<1 and breaker(.18,energy)>.9
    assert all(breaker(d,energy)==0 for d in (-1,0,.012,4,20))
    assert breaker(.3,0)==0
    checks=8
    for speed in (.2,.6,1.4,3,6):
        for sign in (-1,1):
            s=sign*speed
            assert trail(0,s)==1
            assert trail(-sign*.10,s)<1
            assert trail(pi-1e-7,s)==trail(-pi+1e-7,s)==0
            for i in range(200):
                phase=2*pi*i/200
                assert 0<=trail(phase,s)<=1
                assert abs(trail(phase,s)-trail(phase+2*pi,s))<1e-12
                checks+=1
            checks+=3
    for depth in (.035,.1,.4,.7,1.2,4):
        assert 0<=breaker(depth,energy)<=1
        assert breaker(depth,energy*.5)<=breaker(depth,energy)
        checks+=2
    for depth in (-.1,-.04,0.,.1,.4):
        for dry in (-.2,0.,.004):
            assert breaker(depth,energy,runup_width=.55,film_depth=dry)==0
            checks+=1
        assert breaker(depth,0,runup_width=.55,film_depth=.05)==0
        checks+=1
    crest=breaker(-.04,energy,runup_width=.55,film_depth=.04)
    assert crest>.9 and breaker(-.04,energy)==0
    assert 0<breaker(-.04,energy,runup_width=.55,film_depth=.02)<crest
    checks+=2
    print(f'SHORE_GROUP_FOAM_ANALYTIC_PASS checks={checks} profile_energy_m2={energy:.8f}; not GPU/visual proof')

if __name__=='__main__':main()
