"""Cold pose search for a cuff-constrained hand gripping a round prop.

The cooked rings seed a distance proxy. Only the native scene/measurement
operators decide geometry and admission; a low search score is not a pass.
"""

import numpy as np


RELATIVE = np.array([0., .16, .48, 1.])
FRACTIONS = np.array([0., .25, .5, .75, 1.])


def normalized(v):
    return v/np.linalg.norm(v,axis=-1,keepdims=True)


class RoundEnvelope:
    def __init__(self, rings):
        rings=np.asarray(rings,dtype=float)
        if rings.ndim!=3 or rings.shape[0]<2 or rings.shape[1]<8 or rings.shape[2]!=3:
            raise ValueError('ANVIL_GRASP_ROUND_RING_LAYOUT')
        centers=rings.mean(axis=1)
        self.origin=centers[0]
        self.axis=normalized(centers[-1]-centers[0])
        self.stations=(centers-self.origin)@self.axis
        self.radii=np.linalg.norm(rings-centers[:,None,:],axis=-1).max(axis=-1)
        errors=np.linalg.norm(centers-self.origin-self.stations[:,None]*self.axis,axis=-1)
        roundness=np.linalg.norm(rings-centers[:,None,:],axis=-1).min(axis=-1)/self.radii
        if (not np.all(np.diff(self.stations)>0.) or np.max(errors)>.001 or np.min(roundness)<.90):
            raise ValueError('ANVIL_GRASP_ROUND_PROXY_NOT_COAXIAL')

    def clearance(self,p):
        q=p-self.origin
        t=q@self.axis
        radial=np.linalg.norm(q-t[...,None]*self.axis,axis=-1)
        r=np.interp(t,self.stations,self.radii)
        return np.maximum.reduce((radial-r,-t,t-self.stations[-1]))


def rotation(state):
    # Local axes x/across, y/forward, z/normal, matching the rigid wrist tool.
    a,b,c=np.radians(state).T
    ca,sa=np.cos(a),np.sin(a); cb,sb=np.cos(b),np.sin(b); cc,sc=np.cos(c),np.sin(c)
    return np.stack((cc*cb,cc*sb*sa-sc*ca,cc*sb*ca+sc*sa,
                     sc*cb,sc*sb*sa+cc*ca,sc*sb*ca-cc*sa,
                     -sb,cb*sa,cb*ca),axis=1).reshape(-1,3,3)


def sample_spines(path, widths):
    t=FRACTIONS[None,None,None,:,None]
    p=path[:,:,:-1,None,:]*(1.-t)+path[:,:,1:,None,:]*t
    t=FRACTIONS[None,None,:]
    r=widths[:,:-1,None]*(1.-t)+widths[:,1:,None]*t
    return p,r


class RoundHandSearch:
    def __init__(self, wrist, axes, roots, lengths, widths, palm, palm_widths, anchors, required, envelopes,
                 cuff_center,cuff_axis):
        self.wrist=np.asarray(wrist); self.axes=np.asarray(axes)
        self.roots=np.asarray(roots); self.lengths=np.asarray(lengths); self.widths=np.asarray(widths)
        self.palm=np.asarray(palm); self.palm_widths=np.asarray(palm_widths)
        self.anchors=np.asarray(anchors); self.required=np.asarray(required)
        self.env=envelopes
        self.cuff_center=np.asarray(cuff_center); self.cuff_axis=np.asarray(cuff_axis)
        # Shift bound is the cuff search region, not proof of correct attachment.
        self.lower=np.array([-.021,-.019,-.024,*(-33.,-35.,-28.),*([-25.,1.,-28.]*4),-35.,1.,-52.])
        self.upper=np.array([.021,.024,.028,*(33.,35.,28.),*([58.,124.,28.]*4),63.,124.,52.])

    def path(self, states):
        s=np.asarray(states); m=rotation(s[:,3:6]); r=self.axes@m
        wrist=self.wrist+s[:,:3]
        q=np.radians(s[:,6:].reshape(-1,len(self.roots),3))
        base,curl,yaw=q.transpose(2,0,1)
        yaw=yaw+np.array([0.,0.,0.,0.,.64])
        tangent=np.stack((np.sin(yaw),np.cos(yaw),np.zeros_like(yaw)),axis=-1)
        angles=base[:,:,None]+curl[:,:,None]*RELATIVE[None,None,:]
        links=np.cos(angles)[...,None]*tangent[:,:,None,:]
        links[...,2]=np.sin(angles)
        knots=np.concatenate((np.zeros_like(links[:,:,:1]),np.cumsum(links*self.lengths[None,:,:,None],axis=2)),axis=2)
        local=knots+self.roots[None,:,None,:]
        points=np.einsum('bij,bdkj->bdki',r,local)+wrist[:,None,None,:]
        palm=np.einsum('bij,kj->bki',r,self.palm)+wrist[:,None,:]
        return points,palm,wrist,r

    def score(self,states):
        points,palm,wrist,frame=self.path(states)
        sampled,radii=sample_spines(points,self.widths)
        shell=np.minimum.reduce([p.clearance(sampled) for p in self.env])-radii[None,...]
        palm_points,_=sample_spines(palm[:,None,:,:],self.palm_widths[None,:])
        # Palm is a wide thin shape, so use centerline thickness and lateral samples.
        across=frame[:,:,0]; rail=.70*self.palm_widths[None,None,:,None,None]*across[:,None,None,None,:]
        rails=rail[:,:,:-1]
        shell_p=np.minimum.reduce([p.clearance(palm_points) for p in self.env])-.014
        shell_l=np.minimum.reduce([p.clearance(palm_points+rails) for p in self.env])-.010
        shell_r=np.minimum.reduce([p.clearance(palm_points-rails) for p in self.env])-.010
        # A circumscribed swept-sphere pad proxy overestimates radial thickness.
        # Compensate only on the distal segment; native spans still veto overlaps.
        shell[:,:,-1,:]+=.0025
        penetration=np.maximum(0.,.0003-shell)
        palm_pen=np.maximum(0.,.0003-np.stack((shell_p,shell_l,shell_r),axis=1))
        # A tapered pad must approach the prop with a side, not a cap stabbed in.
        gap=np.maximum(0.,shell[:,:,-1,1:4].min(axis=-1)-.0004)
        guides=points[:,:4,-1,:2]-self.anchors[None,:,:]
        visible=np.sum(guides**2,axis=-1)
        link_cost=0.
        for digit in range(3):
            # Only adjacent digits; knuckles are expected to join the palm.
            a=sampled[:,digit,1:].reshape(len(points),-1,3)
            b=sampled[:,digit+1,1:].reshape(len(points),-1,3)
            ra=radii[digit,1:].reshape(-1)
            rb=radii[digit+1,1:].reshape(-1)
            d=np.linalg.norm(a[:,:,None,:]-b[:,None,:,:],axis=-1)
            penalty=np.maximum(0.,.85*(ra[:,None]+rb[None,:])-d)
            link_cost+=np.max(penalty,axis=(1,2))**2
        cuff=palm[:,0]-self.cuff_center
        advance=cuff@self.cuff_axis
        edge=np.linalg.norm(cuff-advance[:,None]*self.cuff_axis,axis=-1)
        cuff_cost=np.maximum(0.,advance+.003)**2+np.maximum(0.,edge-.039)**2
        tube=self.env[0]
        t=sampled[:,:,-1,2]-tube.origin
        radial=normalized(t-(t@tube.axis)[...,None]*tube.axis)
        opposition=np.sum(radial[:,:3]*radial[:,4,None],axis=-1).mean(axis=1)
        opposed_cost=np.maximum(0.,opposition-.55)**2
        model=(np.max(penetration,axis=(1,2,3))**2*95.+np.mean(penetration**2,axis=(1,2,3))*30.
               +np.max(palm_pen,axis=(1,2,3,4))**2*110.+(gap**2*self.required).sum(axis=-1)*32.
               +cuff_cost*30.+.006*opposed_cost
               +link_cost*12.+(visible*np.array([1.2,1.15,.9,.55])).sum(axis=1)
               +np.sum(states[:,:3]**2,axis=1)*.7+np.sum(states[:,3:6]**2,axis=1)*.00000013)
        data=dict(proxy_contact_gap_m=gap,proxy_penetration_m=np.max(penetration,axis=(1,2,3)),
                  proxy_palm_penetration_m=np.max(palm_pen,axis=(1,2,3,4)),nail_xy_error_m=np.sqrt(visible),
                  proxy_opposition_normal_dot=opposition,cuff_plane_m=advance,cuff_axis_offset_m=edge)
        return model,data

    def solve(self,count=12):
        rng=np.random.default_rng(2031412)
        scale=(self.upper-self.lower)
        choices=rng.uniform(self.lower,self.upper,size=(900,len(scale)))
        origin=np.zeros(len(scale)); origin[6:]=[6.,53.,0.]*5
        choices[0]=origin
        for i in range(42):
            ranking=np.argsort(self.score(choices)[0]); elite=choices[ranking[:30]]
            noise=rng.normal(size=(360,len(scale)))
            factor=.31*(.915**i)+.014
            choices=np.concatenate((elite,np.clip(elite[np.arange(len(noise))%len(elite)]
                                        +noise*scale*factor,self.lower,self.upper)))
        ranking=np.argsort(self.score(choices)[0]); elite=choices[ranking[:count]]
        merit,stats=self.score(elite)
        return elite,merit,stats
