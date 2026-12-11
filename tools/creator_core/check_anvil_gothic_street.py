#!/usr/bin/env python3
"""Street authoring client: recipes in Python, all mesh cooking in existing C++ MCP."""
from copy import deepcopy
import hashlib
import json
import math
import uuid

from check_anvil_architecture import ROOT, Design, call, need, pack, save, verify

OUT = ROOT / '_work/anvil_3d_20261121/gothic_street_01'
NAMESPACE = uuid.UUID('9d435e0a-f9af-425d-a069-ed2ba4328642')
DOC = 'scene:' + str(uuid.uuid5(NAMESPACE, 'street/blocking/01'))


class Street:
    """Semantic names persist if later details are inserted or reordered."""
    def __init__(self):
        self.design = Design()
        self.names = {}
        self.palette = {}

    def tag(self, name, prism, tone=(.44, .43, .40, 0., .87)):
        assert name not in self.names
        prism['id'] = 'entity:' + str(uuid.uuid5(NAMESPACE, name))
        self.names[name] = prism['id']
        self.palette[prism['id']] = tone
        return prism

    def box(self, name, x, y, z, width, height, depth, **kwargs):
        return self.tag(name, self.design.rect(x, y, z, width, height, depth), **kwargs)

    def profile(self, name, x, y, z, depth, ring, **kwargs):
        return self.tag(name, self.design.profile(x, y, z, depth, ring), **kwargs)

    def upright(self, name, x, y, z, radius, height, taper=1.):
        ring = [(radius*math.cos(i*math.tau/8), radius*math.sin(i*math.tau/8)) for i in range(8)]
        part = self.profile(name, x, y, z, 1., ring)
        part['finish'] = dict(mode='spine', steps=2, guide=[0, 0, 1], knots=[
            [0, 0, 0, 1, 1, 0], [0, height, 0, taper, taper, 0]])
        return part


def blueprint():
    s = Street()
    s.box('ground', 0, -.35, -23, 32, .30, 49, tone=(.30, .30, .29, 0., .94))
    s.box('lane', 0, -.05, -23, 7.2, .05, 49, tone=(.38, .38, .36, 0., .94))
    buildings = []
    # Metres are authored design choices, not dimensions recovered from ImageGen.
    for side, x, heights in [('west', -7.4, [8.6, 9.7, 8.4]), ('east', 7.4, [7.8, 9.1, 10.0])]:
        for i, (z, h) in enumerate(zip([7., -4., -15.], heights)):
            name = f'{side}_{i+1}'
            width, depth, rise = 7.6, 10., 3.4 if i != 1 else 4.0
            s.box(name+'/body', x, 0, z, width, h, depth)
            s.profile(name+'/roof', x, h-.06, z-.35, depth+.70,
                      [(-width/2-.32, 0), (width/2+.32, 0), (0, rise)],
                      tone=(.30, .32, .33, 0., .86))
            s.box(name+'/walk', x, -.03, z-.3, width+.9, .18, depth+.6)
            # Large chimney only; no detail pass hidden in blocking.
            if i != 2:
                s.box(name+'/chimney', x+(-1 if side=='west' else 1)*2.1,
                      h+1.8, z+2.4, .66, 2.5, .88)
            buildings.append(dict(name=name, origin=[x, 0, z], width=width,
                                  depth=depth, wall_height=h, roof_rise=rise))
    arch = s.tag('bridge/pointed_opening', s.design.opening(
        0, 0, -12., 2.8, 4.85, 3.05, 3.4, 6.35, 9.4))
    s.tag('bridge/archivolt', s.design.opening(
        0, 0, -9.20, .28, 3.72, 3.06, 3.4, 6.37, 6.95))
    s.profile('bridge/roof', 0, 9.35, -12.35, 3.5,
              [(-4.95, 0), (4.95, 0), (0, 1.85)], tone=(.30, .32, .33, 0., .86))
    s.upright('turret/body', 4.25, 0, -10.8, 1.20, 12.5)
    s.upright('turret/spire', 4.25, 12.45, -10.8, 1.43, 4.4, .025)
    # Foreground west shop has a raised oriel and a separate porch roof mass.
    s.box('oriel/support', -3.38, 2.25, 10.6, 1.05, .55, 2.7)
    s.box('oriel/body', -3.31, 2.8, 10.55, 1.25, 3.4, 2.8)
    s.profile('oriel/roof', -3.31, 6.17, 10.28, 3.34,
              [(-.84, 0), (.84, 0), (0, 1.15)], tone=(.30, .32, .33, 0., .86))
    # Recessed corner bay volume, not a painted facade. Roundness is later detail.
    s.box('east_corner/bay', 3.58, .15, 9.6, 1., 6.8, 3.0)
    for x in (-3.95, 3.95):
        for z in (-8.9, -1.5):
            s.box(f'buttress/{x}/{z}', x, 0, z, .50, 5.6, .85)
    return s, buildings, arch


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    s, buildings, arch = blueprint()
    operations = s.design.edits
    assert len(operations) <= 64
    empty = need(call('anvil.create', document_id=DOC, dry_run=False))['document']
    doc = empty
    for start in range(0, len(operations), 24):
        doc = need(call('anvil.apply', document=doc, expected_revision=doc['revision'],
                        operations=operations[start:start+24], dry_run=False))['document']
    source = OUT/'street.anvil.scene.json'
    save(source, doc)
    reopened = json.loads(source.read_bytes())
    mesh = need(call('anvil.inspect', document=reopened, dry_run=False))['geometry']
    solid_count = verify(mesh)
    assert solid_count == len(operations)
    assert {o['id'] for o in mesh['objects']} == set(s.names.values())
    # Both the opening and a region above its crown are interrogated natively.
    measured = need(call('anvil.measure', document=reopened, entity=arch['id'], queries=[
        dict(op='ray', axis='z', at=[0.137, 1.8]),
        dict(op='ray', axis='z', at=[2.55, 1.8]),
        dict(op='ray', axis='z', at=[0.137, 7.3])], dry_run=False))['measure']
    assert [q['status'] for q in measured['queries']] == ['MISS', 'MISS', 'MEASURED']
    # Conservative AABB broad-phase proof of a 4.4m lane corridor at pedestrian
    # height, excluding two arches whose voids receive exact native ray checks.
    # This is neither a NavMesh nor a physics collision/ceiling proof.
    corridor = []
    excluded = {s.names['bridge/pointed_opening'], s.names['bridge/archivolt']}
    for obj in mesh['objects']:
        if obj['id'] in excluded:
            continue
        lo = [min(p[i] for p in obj['points']) for i in range(3)]
        hi = [max(p[i] for p in obj['points']) for i in range(3)]
        overlaps = lo[1] < 2.2 and hi[1] > .25 and lo[2] < 18 and hi[2] > -20
        assert not overlaps or hi[0] <= -2.2 or lo[0] >= 2.2, (obj['id'], lo, hi)
        corridor.append(dict(entity=obj['id'], min=lo, max=hi))
    trim_air = need(call('anvil.measure', document=reopened, entity=s.names['bridge/archivolt'],
        queries=[dict(op='ray', axis='z', at=[x, 1.8]) for x in (-2.55, .137, 2.55)],
        dry_run=False))['measure']
    assert all(q['status']=='MISS' for q in trim_air['queries'])
    # First valid edit plus later invalid edit must reject the entire batch.
    frozen = source.read_bytes()
    rejected = call('anvil.apply', document=reopened, expected_revision=doc['revision'],
        operations=[dict(op='depth', entity=arch['id'], value=3.1),
                    dict(op='depth', entity=arch['id'], value=.001)], dry_run=False)
    assert not rejected['ok'] and 'document' not in (rejected['result'] or {})
    assert rejected['errors'] == ['BLOCKOUT_DEPTH'] and source.read_bytes() == frozen
    stale = call('anvil.apply', document=reopened, expected_revision=1,
        operations=[dict(op='depth', entity=arch['id'], value=3.1)], dry_run=False)
    assert not stale['ok'] and stale['errors'] == ['SCENE_REVISION_STALE']
    save(OUT/'geometry.json', mesh)
    save(OUT/'feature_ledger.json', dict(stage='BLOCKING', buildings=buildings,
        stable_names=s.names, corridor_width_m=4.4, reference='reference/STREET_CONCEPT_01.png',
        authored_scale_not_recovered=True,
        remaining=['facade openings and trim', 'roof construction/dormers', 'modular scene assembly',
                   'editable UV/PBR bindings', 'road joints/gutters', 'props and vegetation'],
        unknown=['visual reference fit', 'material aesthetics', 'whole-model intersections',
                 'NavMesh/physics', 'in-app integration']))
    receipt = dict(OWNER='ANVIL_GOTHIC_STREET', stage='BLOCKING_MCP_HOST_PASS',
        source_sha256=hashlib.sha256(frozen).hexdigest(), solids=solid_count,
        transport='MCP_JSONRPC_STDIO', revision=doc['revision'],
        checks=dict(closed_oriented_solids=solid_count, stable_semantic_ids=True,
            save_reopen=True, native_arch_air=measured, native_trim_air=trim_air,
            corridor_aabb_width_m=4.4, atomic_reject=True, stale_reject=True),
        source_model='NATIVE_CPP_COOKED', aesthetic='NOT_ACCEPTED', device='PENDING', derived={})
    for name, yaw, target, distance, elevation in [
        ('street_hero', .04, (0, 4.7, -8.), 29., -.09),
        ('street_overview', -.60, (0, 4., 0.), 52., .58),
        ('street_reverse', math.pi-.23, (0, 4., 3.), 33., .10)]:
        glb, triangles = pack(mesh, yaw, target, distance, s.palette, elevation=elevation)
        (OUT/(name+'.glb')).write_bytes(glb)
        receipt['derived'][name] = dict(sha256=hashlib.sha256(glb).hexdigest(), triangles=triangles,
            camera=dict(yaw_radians=yaw, target=target, distance_m=distance, elevation_radians=elevation))
    save(OUT/'receipt.json', receipt)
    print(json.dumps(dict(stage=receipt['stage'], solids=solid_count, checks=list(receipt['checks']),
                         source_sha256=receipt['source_sha256'], output=str(OUT))))


if __name__ == '__main__':
    run()
