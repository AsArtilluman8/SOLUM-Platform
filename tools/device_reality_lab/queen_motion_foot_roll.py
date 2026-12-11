"""Reusable authored heel/flat/toe support phases; no game-specific effect names."""
import numpy as np


def ease(u):
    u=np.clip(u,0,1);return u*u*u*(10+u*(-15+6*u))


def phase(at,swings,heel_degrees=8.,toe_degrees=-12.,blend=.12):
    landing=None
    for start,end,*_ in swings:
        if at<start:
            heel=heel_degrees*(1-ease((at-landing)/blend)) if landing is not None else 0.
            toe=toe_degrees*ease((at-start+blend)/blend)
            angle=heel+toe
            return np.radians(angle),0. if angle<0 else 1.,True
        if at<end:
            u=ease((at-start)/(end-start))
            return np.radians(toe_degrees*(1-u)+heel_degrees*u),u,False
        landing=end
    angle=heel_degrees*(1-ease((at-landing)/blend)) if landing is not None else 0.
    return np.radians(angle),1.,True


def rotation(angle):
    c,s=np.cos(angle),np.sin(angle)
    return np.array([[1.,0,0],[0,c,-s],[0,s,c]])


def ankle_offset(angle,pivot):
    return pivot-rotation(angle)@pivot


def align_heading(frame,toe_axis,desired_degrees):
    current=np.arctan2(toe_axis[0],-toe_axis[2])
    angle=current-np.radians(desired_degrees)
    c,s=np.cos(angle),np.sin(angle)
    return np.array([[c,0,s],[0,1,0],[-s,0,c]])@frame
