#!/usr/bin/env python3
"""Build the SOLUM character base 'adventurer_v30' from the one-time donor import (import_adventurer_base_blender.py).

Joints: origins of the Human Base Meshes 'primitive_female_realistic' mannequin parts (each part pivots at its joint),
translated onto the mannequin's own body (GEO-body_female_realistic, same 10582-vertex topology as the V30 skin):
  1. x offset: the mannequin stands beside the body; shift by body-centre-x minus pelvis-x (all other axes unchanged).
  2. similarity transform (Umeyama) original body -> V30 body over all vertices, then
  3. + mean residual displacement of the 16 nearest original vertices (local sculpt changes).
Finger/toe tips are measured: the base vertex farthest along the last bone direction within 2.5 cm of its line.
Output: base.solum.json  {schema, id, joints, chains, guide (level 0 mesh), render (level 1 + eyes + corneas)}
"""
import json, sys
from pathlib import Path
import numpy as np

D = Path(sys.argv[1])
J = json.load(open(D / 'bundle_primitive_joints.json')); B0 = np.array(J.pop('__body_vertices__'))
L0 = json.load(open(D / 'adventurer_base_l0.json')); L1 = json.load(open(D / 'adventurer_base_l1.json'))
P = np.array(L0['objects'][0]['points'])
assert B0.shape == P.shape
shift = np.array([(B0[:, 0].min() + B0[:, 0].max()) / 2 - J['GEO-pelvis_female_primitive_realistic']['origin'][0], 0, 0])
# Umeyama similarity B0 -> P
mb, mp = B0.mean(0), P.mean(0); X, Y = B0 - mb, P - mp
U, S, Vt = np.linalg.svd(Y.T @ X / len(B0)); d = np.sign(np.linalg.det(U @ Vt)); E = np.diag([1, 1, d])
R = U @ E @ Vt; s = np.trace(np.diag(S) @ E) / (X ** 2).sum(1).mean(); t = mp - s * R @ mb
sim = lambda q: s * (R @ q) + t
resid = P - (s * (R @ B0.T)).T - t
print('similarity scale %.4f, residual rms %.4f m, max %.4f m' % (s, np.sqrt((resid ** 2).sum(1).mean()), np.abs(resid).max()))

def joint(name):
    q = np.array(J[name]['origin']) + shift
    near = np.argsort(((B0 - q) ** 2).sum(1))[:16]
    return sim(q) + resid[near].mean(0)

def tip(a, b):   # farthest V30 vertex beyond b along a->b, within 2.5 cm of the line
    d = (b - a) / np.linalg.norm(b - a); rel = P - b; along = rel @ d
    off = np.linalg.norm(rel - np.outer(along, d), axis=1); ok = (along > 0) & (off < .025)
    assert ok.any(), 'TIP_NOT_FOUND'
    return b + d * along[ok].max()

g = lambda n: 'GEO-%s_primitive_female_realistic' % n
joints = {'pelvis': joint('GEO-pelvis_female_primitive_realistic'), 'spine-4': joint(g('belly')),
          'spine-2': joint(g('chest')), 'neck': joint(g('neck')), 'head': joint(g('head'))}
headtop = P[np.argmax(P[:, 1])]; joints['head-2'] = np.array([joints['head'][0], headtop[1], joints['head'][2]])
for side, S_ in (('l', 'L'), ('r', 'R')):
    p = side + '-'
    joints[p + 'clavicle'] = joint(g('shoulder') + '.' + S_); joints[p + 'shoulder'] = joint(g('arm_upper') + '.' + S_)
    joints[p + 'elbow'] = joint(g('arm_lower') + '.' + S_); joints[p + 'hand'] = joint(g('hand') + '.' + S_)
    joints[p + 'hand-2'] = joint(g('finger_middle') + '.' + S_)
    joints[p + 'finger-3-4'] = tip(joints[p + 'hand'], joints[p + 'hand-2'])
    joints[p + 'upper-leg'] = joint(g('leg_upper') + '.' + S_); joints[p + 'knee'] = joint(g('leg_lower') + '.' + S_)
    joints[p + 'ankle'] = joint(g('foot') + '.' + S_); joints[p + 'foot-1'] = joint(g('toe_middle') + '.' + S_)
    joints[p + 'foot-2'] = tip(joints[p + 'ankle'], joints[p + 'foot-1'])
# floor at y = 0, centred at x = z = 0 (pelvis), like the HM08 base
origin = np.array([joints['pelvis'][0], P[:, 1].min(), joints['pelvis'][2]])
mv = lambda a: (np.asarray(a) - origin).round(6).tolist()
chains = {'torso': [['pelvis', 'spine-4', 'spine-2', 'neck']], 'neck': [['neck', 'head']], 'head': [['head', 'head-2']]}
for side in 'lr':
    p = side + '-'
    for k, v in {'hips': ['pelvis', p + 'upper-leg'], 'shoulder': [p + 'clavicle', p + 'shoulder'],
                 'upper_arm': [p + 'shoulder', p + 'elbow'], 'forearm': [p + 'elbow', p + 'hand'],
                 'hand': [p + 'hand', p + 'hand-2', p + 'finger-3-4'], 'thigh': [p + 'upper-leg', p + 'knee'],
                 'shin': [p + 'knee', p + 'ankle'], 'foot': [p + 'ankle', p + 'foot-1', p + 'foot-2']}.items():
        chains.setdefault(k, []).append(v)
guide = L0['objects'][0]


def clean(o):   # drop zero-area source triangles (with their corner UVs); the count is recorded
    Pt = np.array(o['points']); T = np.array([t[:3] for t in o['triangles']]); x = Pt[T]
    keep = np.linalg.norm(np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]), axis=1) > 1e-9
    uv = np.array(o['uv0Corners']).reshape(-1, 3, 2)
    return dict(o, triangles=[t for t, k in zip(o['triangles'], keep) if k], uv0Corners=uv[keep].reshape(-1, 2).tolist(),
                dropped_zero_area_triangles=int((~keep).sum()))
base = dict(schema='solum.anvil.base', version=1, id='adventurer_v30',
            provenance=dict(mesh='V30_ADVENTURER.blend skin (Human Base Meshes v1.4.1 female realistic topology; CC0 per '
                                 'publisher, licence file not in local zip: UNVERIFIED)',
                            joints='primitive_female_realistic part origins, similarity+local residual transfer'),
            donorOrigin=origin.round(9).tolist(),
            joints={k: mv(v) for k, v in joints.items()}, chains=chains,
            guide=dict(points=[mv(q) for q in guide['points']], triangles=[t[:3] for t in guide['triangles']]),
            render=[clean(dict(o, points=[mv(q) for q in o['points']])) for o in L1['objects']])
# scalp: guide triangles whose three vertices lie within 1.5 cm of a point of a V30 crown hair curve. The V30 crown
# roots sit on the parting strip only (|x| < 1.7 cm), the strands then lie combed over the scalp ~1 cm above the
# level-0 guide; the region they cover is the evidence of where hair grows on this head.
H = json.load(open(D / 'adventurer_hair_import.json'))
pts = np.concatenate([np.array(st) for g in H['groups'] if g['name'].startswith('Crown') for st in g['strands']]) - origin
G = np.array(base['guide']['points']); near = np.zeros(len(G), bool)
cand = np.where(G[:, 1] > pts[:, 1].min() - .02)[0]
for i in range(0, len(pts), 4000):
    d = ((G[cand][:, None, :] - pts[None, i:i + 4000]) ** 2).sum(2).min(1)
    near[cand[d < .015 ** 2]] = True
T = np.array(base['guide']['triangles']); scalp = np.where(near[T].all(1))[0]
base['scalp'] = dict(triangles=scalp.tolist(), source='guide within 1.5 cm of V30 crown hair curve points', points=len(pts))
roots = pts
print('scalp triangles', len(scalp), 'vertices', int(near.sum()), 'roots', len(roots))
json.dump(base, open(D / 'base.solum.json', 'w'), separators=(',', ':'))
for k in ('pelvis', 'neck', 'head-2', 'l-shoulder', 'l-hand', 'l-finger-3-4', 'l-knee', 'l-ankle', 'l-foot-2'):
    print(k, np.round(base['joints'][k], 3))
