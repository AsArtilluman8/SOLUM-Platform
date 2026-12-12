#!/usr/bin/env python3
"""SOLUM local MCP-style server/wrapper foundation.

No external packages are required. The wrapper exposes an explicit tool schema,
does not accept arbitrary shell commands, and delegates only to:

    tools/agent_tools/solum_tool_bridge.py --json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


if __package__:
    from . import anvil_mesh_schema as mesh_schema
else:
    import anvil_mesh_schema as mesh_schema

REPO_ROOT = Path(__file__).resolve().parents[2]
BRIDGE = REPO_ROOT / "tools" / "agent_tools" / "solum_tool_bridge.py"
SERVER_NAME = "solum-local-mcp-wrapper"
SERVER_VERSION = "0.1.0"
PROTOCOL_VERSION = "2024-11-05"


class McpWrapperError(RuntimeError):
    pass


class SmokeTestError(RuntimeError):
    pass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    bridge_command: str
    input_schema: dict[str, Any]


COMMON_DRY_RUN_PROPERTY = {
    "type": "boolean",
    "description": "When true, do not perform side effects. Defaults to true for this wrapper.",
    "default": True,
}


# Same server/protocol. These are transport leases of the existing AuthoringApi,
# not a second authoring service,renderer or history implementation.
VFX_TOOLS={}
for _name,_properties,_required in [
    ('vfx.open',{'project':{'type':'string'},'document':{'type':'string'},'pack':{'type':'string'},'preview_profile':{'type':'string'}},['project']),
    ('vfx.inspect',{'session_id':{'type':'string'}},['session_id']),
    ('vfx.edit',{'session_id':{'type':'string'},'expected_revision':{'type':'integer'},'operation':{'type':'object'}},['session_id','expected_revision','operation']),
    ('vfx.preview',{'session_id':{'type':'string'},'expected_revision':{'type':'integer'},'action':{'type':'string','enum':['step','restart']}},['session_id','expected_revision']),
    ('vfx.save',{'session_id':{'type':'string'},'expected_revision':{'type':'integer'},'document':{'type':'string'},'bundle':{'type':'string'},'rights':{'type':'string'},'pack':{'type':'string'}},['session_id','expected_revision','document']),
    ('vfx.resources',{'session_id':{'type':'string'},'expected_revision':{'type':'integer'},'operation':{'type':'object'}},['session_id']),
    ('vfx.close',{'session_id':{'type':'string'}},['session_id'])]:
    VFX_TOOLS[_name]=ToolSpec(_name,('Close authoring lease; unsaved edits are discarded. Save first.'if _name=='vfx.close'else'Canonical VFX '+_name.split('.')[1]+'. Native/portable completion requires actual receipts; dry-run by default.'),
        'canonical-vfx',dict(type='object',properties=dict(_properties,dry_run=COMMON_DRY_RUN_PROPERTY),required=_required,additionalProperties=False))

VFX_TOOLS['vfx.catalog'] = ToolSpec('vfx.catalog',
    'Read parser-derived VFX command shapes and enums. Not semantic/GPU or art validation.',
    'canonical-vfx', dict(type='object', properties={'dry_run': COMMON_DRY_RUN_PROPERTY}, additionalProperties=False))
VFX_TOOLS['vfx.capture'] = ToolSpec('vfx.capture',
    'Restart existing native preview and replay bounded steps; return selected real frames and optional contact sheet. Not arbitrary seek or FPS measurement.',
    'canonical-vfx', dict(type='object', properties={
        'session_id': {'type':'string'}, 'expected_revision': {'type':'integer','minimum':1},
        'steps': {'type':'array','items':{'type':'integer','minimum':0,'maximum':114},
                  'minItems':1,'maxItems':8,'uniqueItems':True},
        'sheet': {'type':'boolean','default':True}, 'dry_run':COMMON_DRY_RUN_PROPERTY},
        required=['session_id','expected_revision','steps'],additionalProperties=False))


TOOLS: dict[str, ToolSpec] = {
    "solum_print_status": ToolSpec(
        name="solum_print_status",
        description="Print repo/tool status through the SOLUM local bridge.",
        bridge_command="print-status",
        input_schema={
            "type": "object",
            "properties": {"dry_run": COMMON_DRY_RUN_PROPERTY},
            "additionalProperties": False,
        },
    ),
    "solum_latest_paths": ToolSpec(
        name="solum_latest_paths",
        description="Return latest report, build log, and diagnostics paths.",
        bridge_command="latest-paths",
        input_schema={
            "type": "object",
            "properties": {"dry_run": COMMON_DRY_RUN_PROPERTY},
            "additionalProperties": False,
        },
    ),
    "solum_generate_report": ToolSpec(
        name="solum_generate_report",
        description="Generate local TXT/HTML agent report via the SOLUM bridge.",
        bridge_command="generate-report",
        input_schema={
            "type": "object",
            "properties": {
                "dry_run": COMMON_DRY_RUN_PROPERTY,
                "stage_patch": {"type": "string"},
                "status": {"type": "string"},
                "changed": {"type": "string", "description": "Semicolon-separated change list."},
                "checks": {"type": "string", "description": "Semicolon-separated check list."},
                "not_touched": {"type": "string", "description": "Semicolon-separated out-of-scope list."},
                "problems": {"type": "string", "description": "Semicolon-separated known issue list."},
                "files": {"type": "string", "description": "Semicolon-separated file list."},
                "context_load": {"type": "string", "enum": ["AUTO", "LOW", "MEDIUM", "HIGH"]},
                "next_step": {"type": "string"},
            },
            "additionalProperties": False,
        },
    ),
    "solum_send_telegram_report": ToolSpec(
        name="solum_send_telegram_report",
        description="Dry-run or explicitly send latest Telegram report and attachments.",
        bridge_command="send-telegram-report",
        input_schema={
            "type": "object",
            "properties": {
                "dry_run": {
                    "type": "boolean",
                    "description": "Defaults to true. Real send requires send=true and dry_run=false.",
                    "default": True,
                },
                "send": {
                    "type": "boolean",
                    "description": "Explicitly request real Telegram send. Token is handled only by send_telegram_report.py.",
                    "default": False,
                },
            },
            "additionalProperties": False,
        },
    ),
    "solum_foundation_readiness": ToolSpec(
        name="solum_foundation_readiness",
        description="Run or dry-run foundation readiness through the SOLUM bridge.",
        bridge_command="foundation-readiness",
        input_schema={
            "type": "object",
            "properties": {
                "dry_run": COMMON_DRY_RUN_PROPERTY,
                "run_runner": {
                    "type": "boolean",
                    "description": "Explicitly run tools/agent_build_runner.sh through the bridge.",
                    "default": False,
                },
            },
            "additionalProperties": False,
        },
    ),
}


TOOLS.update(VFX_TOOLS)
_prism = dict(type='object', properties={
    'id': {'type':'string'}, 'kind': {'type':'string','const':'blockout.prism'},
    'origin': {'type':'array','items':{'type':'number'},'minItems':3,'maxItems':3},
    'depth': {'type':'number','minimum':.02,'maximum':1000},
    'yawDegrees': {'type':'number','minimum':-360,'maximum':360},
    'polar': {'type':'object','properties':{
        'count':{'type':'integer','minimum':2,'maximum':24},
        'pivot':{'type':'array','minItems':2,'maxItems':2,'items':{'type':'number'}},
        'phase':{'type':'number','minimum':-360,'maximum':360}},
        'required':['count','pivot','phase'],'additionalProperties':False},
    'finish': {'oneOf':[{'type':'object','properties':{
        'mode': {'type':'string','enum':['round_caps','arc_vertical','arc_horizontal']},
        'amount':{'type':'number'},'steps':{'type':'integer','minimum':1,'maximum':32}},
        'required':['mode','amount','steps'],'additionalProperties':False},
        {'type':'object','properties':{'mode':{'const':'hollow'},
            'amount':{'type':'number','minimum':.1,'maximum':.94},'steps':{'const':1},
            'rings':{'type':'array','minItems':2,'maxItems':12,'items':{
                'type':'array','minItems':3,'maxItems':3,'items':{'type':'number'}}}},
            'required':['mode','amount','steps'],'additionalProperties':False},
        {'type':'object','properties':{
            'mode':{'const':'loft'},'steps':{'type':'integer','minimum':1,'maximum':8},
            'stations':{'type':'array','minItems':2,'maxItems':16,
                        'items':{'type':'array','minItems':5,'maxItems':5,'items':{'type':'number'}}},
            'frontStamps':{'type':'array','minItems':1,'maxItems':8,'items':{
                'type':'array','minItems':5,'maxItems':5,'items':{'type':'number'}}},
            'radial':{'type':'object','properties':{
                'samples':{'type':'integer','minimum':1,'maximum':6},
                'pivot':{'type':'array','minItems':2,'maxItems':2,'items':{'type':'number'}},
                'weights':{'type':'array','minItems':2,'maxItems':16,'items':{
                    'type':'array','minItems':3,'maxItems':64,
                    'items':{'type':'number','minimum':.16,'maximum':3}}}},
                'required':['samples','pivot','weights'],'additionalProperties':False}},
            'required':['mode','steps','stations'],'additionalProperties':False},
        {'type':'object','properties':{
            'mode':{'const':'warp'},'steps':{'type':'integer','minimum':1,'maximum':3},
            'stamps':{'type':'array','minItems':1,'maxItems':8,'items':{
                'type':'array','minItems':5,'maxItems':5,'items':{'type':'number'}}}},
            'required':['mode','steps','stamps'],'additionalProperties':False},
        {'type':'object','properties':{
            'mode':{'const':'pierced'},'steps':{'type':'integer','minimum':0,'maximum':2},
            'stamps':{'type':'array','maxItems':8,'items':{
                'type':'array','minItems':5,'maxItems':5,'items':{'type':'number'}}},
            'holes':{'type':'array','minItems':1,'maxItems':8,'items':{
                'type':'array','minItems':3,'maxItems':64,'items':{
                    'type':'array','minItems':3,'maxItems':3,'prefixItems':[
                        {'type':'integer','minimum':3},{'type':'number'},{'type':'number'}]}}}},
            'required':['mode','steps','stamps','holes'],'additionalProperties':False},
        {'type':'object','properties':{
            'mode':{'const':'spine'},'steps':{'type':'integer','minimum':2,'maximum':8},
            'guide':{'type':'array','minItems':3,'maxItems':3,'items':{'type':'number','minimum':-1,'maximum':1}},
            'knots':{'type':'array','minItems':2,'maxItems':16,'items':{
                'type':'array','minItems':6,'maxItems':6,'items':{'type':'number'}}}},
            'required':['mode','steps','guide','knots'],'additionalProperties':False},
        # P3: lathe; ring = closed CCW profile in (radius >= 1 mm, height), revolved about local +Y; depth must be 1.
        {'type':'object','properties':{'mode':{'const':'revolve'},'steps':{'type':'integer','minimum':8,'maximum':64}},
            'required':['mode','steps'],'additionalProperties':False},
        # P3: profile swept along a polyline with mitred joints (sweep: open, capped ends; sweep_loop: closed frame).
        # Profile edges may be >= 2 mm (mouldings); knots [x,y,z,1,1,0]; guide = profile +Y.
        {'type':'object','properties':{
            'mode':{'enum':['sweep','sweep_loop']},'steps':{'const':1},
            'guide':{'type':'array','minItems':3,'maxItems':3,'items':{'type':'number','minimum':-1,'maximum':1}},
            'knots':{'type':'array','minItems':2,'maxItems':16,'items':{
                'type':'array','minItems':6,'maxItems':6,'items':{'type':'number'}}}},
            'required':['mode','steps','guide','knots'],'additionalProperties':False}]},
    'ring': {'type':'array','minItems':3,'maxItems':64,'items':{
        'type':'array','minItems':3,'maxItems':3,'prefixItems':[
            {'type':'integer','minimum':3},{'type':'number'},{'type':'number'}]}}},
    required=['id','kind','origin','depth','yawDegrees','ring'], additionalProperties=False)
# Optional authoring role: selection key for role_move and saved instances.
_prism['properties']['role'] = {'type':'string','pattern':'^[a-z0-9_.-]{1,32}$'}
_anvil_ops = [dict(type='object', properties={
    'op':{'const':kind}, 'prism':_prism}, required=['op','prism'],additionalProperties=False)
    for kind in ('insert','replace')]
_anvil_ops.append(dict(type='object', properties={
    'op':{'const':'depth'},'entity':{'type':'string'},'value':{'type':'number','minimum':.02,'maximum':1000}},
    required=['op','entity','value'],additionalProperties=False))
_anvil_ops.append(dict(type='object',properties={
    'op':{'const':'press_loft'},'entity':{'type':'string'},
    'corners':{'type':'array','minItems':1,'maxItems':64,'uniqueItems':True,
               'items':{'type':'integer','minimum':3}},
    'center':{'type':'number','minimum':0,'maximum':1},
    'span':{'type':'number','minimum':.01,'maximum':1},
    'amount':{'type':'number','minimum':-.60,'maximum':.60}},
    required=['op','entity','corners','center','span','amount'],additionalProperties=False))
_anvil_document_ops = [*_anvil_ops, dict(type='object', properties={
    'op':{'const':'erase'}, 'entity':{'type':'string','minLength':43,'maxLength':43}},
    required=['op','entity'], additionalProperties=False)]
_instance_placement = dict(type='object', properties={
    'id':{'type':'string','pattern':'^[a-z0-9_-]{1,32}$'},
    'origin':{'type':'array','minItems':3,'maxItems':3,'items':{'type':'number'}},
    'yaw_degrees':{'type':'number','minimum':-360,'maximum':360}},
    required=['id','origin','yaw_degrees'], additionalProperties=False)
_anvil_document_ops += [
    dict(type='object', properties={'op':{'const':'instance'}, 'instance':dict(type='object', properties={
        'id':{'type':'string','pattern':'^[a-z0-9_-]{1,32}$'},
        'role':{'type':'string','pattern':'^[a-z0-9_.-]{1,32}$'},
        'placements':{'type':'array','minItems':1,'maxItems':256,'items':_instance_placement}},
        required=['id','role','placements'], additionalProperties=False)},
        required=['op','instance'], additionalProperties=False),
    dict(type='object', properties={'op':{'const':'instance_erase'},
        'id':{'type':'string','pattern':'^[a-z0-9_-]{1,32}$'}}, required=['op','id'], additionalProperties=False),
    dict(type='object', properties={'op':{'const':'role_move'},
        'role':{'type':'string','pattern':'^[a-z0-9_.-]{1,32}$'},
        'offset':{'type':'array','minItems':3,'maxItems':3,'items':{'type':'number','minimum':-1000,'maximum':1000}}},
        required=['op','role','offset'], additionalProperties=False),
    dict(type='object', properties={'op':{'const':'model_set'}, 'model':dict(type='object', properties={
        'id':{'type':'string','minLength':43,'maxLength':43},
        'role':{'type':'string','pattern':'^[a-z0-9_.-]{1,32}$'},
        'origin':{'type':'array','minItems':3,'maxItems':3,'items':{'type':'number'}},
        'yaw_degrees':{'type':'number','minimum':-360,'maximum':360},
        'recipe':mesh_schema.recipe},
        required=['id','origin','yaw_degrees','recipe'], additionalProperties=False)},
        required=['op','model'], additionalProperties=False),
    dict(type='object', properties={'op':{'const':'model_erase'},
        'entity':{'type':'string','minLength':43,'maxLength':43}}, required=['op','entity'], additionalProperties=False)]
_unit = dict(type='number',minimum=0,maximum=1)
_linear_rgb = dict(type='array',items=_unit,minItems=3,maxItems=3)
_material_recipe = dict(type='object',properties={
    'schema':{'const':'solum.anvil.material'},'version':{'const':1},
    'pattern':{'enum':['masonry','brushed','weave','fibers','pores']},'size':{'enum':[64,128,256]},
    'seed':{'type':'integer','minimum':0,'maximum':4294967295},
    'cells':{'enum':[2,4,6,8,10,12,14,16]},
    'roughness':_unit,'metallic':_unit,'relief':_unit,'dark':_linear_rgb,'light':_linear_rgb})
_material_recipe.update(required=list(_material_recipe['properties']),additionalProperties=False)
_anvil_head = dict(type='object', properties={
    'neck_offset_m': {'type':'number','minimum':.004,'maximum':.026},
    'height_m': {'type':'number','minimum':.20,'maximum':.34},
    'ear_scale': _unit,
    'stations': {'type':'array','minItems':5,'maxItems':16,
        'items':{'type':'array','minItems':4,'maxItems':4,'items':{'type':'number'}}},
    'front_reliefs': {'type':'array','maxItems':32,
        'items':{'type':'array','minItems':5,'maxItems':5,'items':{'type':'number'}}}},
    required=['neck_offset_m','height_m','ear_scale','stations','front_reliefs'],additionalProperties=False)
for _name,_props in (
    ('anvil.create', {'document_id': {'type':'string'}}),
    ('anvil.apply', {'document':{'type':'object'}, 'expected_revision':{'type':'integer','minimum':1},
                     'operations':{'type':'array','minItems':1,'maxItems':24,'items':{'oneOf':_anvil_document_ops}}}),
    ('anvil.inspect', {'document':{'type':'object'},'uv0':{'type':'boolean'}}),
    ('anvil.measure', {'document':{'type':'object'},'entity':{'type':'string'},
        'queries':{'type':'array','minItems':1,'maxItems':12,'items':{'oneOf':[
            {'type':'object','properties':{'op':{'const':op},'axis':{'enum':['x','y','z']},'at':at},
             'required':['op','axis','at'],'additionalProperties':False}
            for op,at in (('section',{'type':'number'}),('ray',{
                'type':'array','minItems':2,'maxItems':2,'items':{'type':'number'}}))]}}}),
    ('anvil.compare_view', {'document':{'type':'object'},'camera':{'type':'object'},
        'anchors':{'type':'array','minItems':2,'maxItems':2,'items':{'type':'string'}},
        'landmarks':{'type':'array','minItems':3,'maxItems':12,'items':{
            'type':'object','properties':{'id':{'type':'string'},'entity':{'type':'string'},
                'selector':{'enum':['center','x_min','x_max','y_min','y_max','z_min','z_max',
                                    'image_left','image_right','image_top','image_bottom']},
                'pixel':{'type':'array','minItems':2,'maxItems':2,'items':{'type':'number'}}},
            'required':['id','entity','selector','pixel'],'additionalProperties':False}}}),
    ('anvil.character.create', {'model_id':{'type':'string'}}),
    ('anvil.character.shape', {'character':{'type':'object'},
        'expected_revision':{'type':'integer','minimum':1},
        'torso_width':{'type':'number','minimum':0,'maximum':1},
        'height_scale':{'type':'number','minimum':.9,'maximum':1.1},
        'anatomy':{'type':'object','properties':{
            'arms_out':{'type':'number','minimum':0,'maximum':1},
            'head_scale':{'type':'number','minimum':.92,'maximum':1.22},
            'head_depth':{'type':'number','minimum':.88,'maximum':1.18},
            'figure':{'type':'object','properties':{
                k:{'type':'number','minimum':0,'maximum':1.5 if k in ('bust','glute') else 1}
                for k in ('bust','glute','arm_slender','finger_slender','waist_fullness','volume_spread','glute_roundness')},
                'required':['bust','glute','arm_slender','finger_slender'],'additionalProperties':False}},
            'required':['arms_out','head_scale','head_depth'],'additionalProperties':False},
        'finish':{'type':'object','properties':{
            'face':{'type':'number','minimum':0,'maximum':1},
            'contour':{'type':'number','minimum':0,'maximum':1}},
            'required':['face','contour'],'additionalProperties':False},
        'head':{'anyOf':[_anvil_head,{'type':'null'}]}}),
    ('anvil.character.inspect', {'character':{'type':'object'}}),
    ('anvil.base.outfit', {'base':{'enum':['adventurer_v30']},'outfit':{'type':'object'},'shape':{'type':'object'}}),
    ('anvil.base.hair', {'base':{'enum':['adventurer_v30']},'hair':{'type':'object'},'shape':{'type':'object'}}),
    ('anvil.base.body', {'base':{'enum':['adventurer_v30']},'shape':{'type':'object'}}),
    ('anvil.base.skin', {'base':{'enum':['adventurer_v30']},'skin':{'type':'object'}}),
    ('anvil.base.jiggle', {'base':{'enum':['adventurer_v30']},'shape':{'type':'object'},'jiggle':{'type':'object'}}),
    ('anvil.character.outfit', {'character':{'type':'object'},'outfit':{'type':'object','properties':{
        'schema':{'const':'solum.anvil.outfit'},'version':{'const':1},'revision':{'type':'integer','minimum':1},
        'modules':{'type':'array','minItems':1,'maxItems':16,'items':{'type':'object','properties':{
            'slot':{'type':'string','minLength':1,'maxLength':24},'kind':{'enum':['fitted']},
            'cover':{'type':'array','minItems':1,'maxItems':11,'items':{'type':'array','minItems':3,'maxItems':3}},
            'ease_m':{'type':'number','minimum':0,'maximum':0.05},'thickness_m':{'type':'number','minimum':0.0005,'maximum':0.02},
            'material':{'type':'string','minLength':1,'maxLength':64}},
            'required':['slot','kind','cover','ease_m','thickness_m','material'],'additionalProperties':False}}},
        'required':['schema','version','revision','modules'],'additionalProperties':False}}),
    ('anvil.mesh.surface', {'recipe':mesh_schema.recipe, 'group':mesh_schema.integer(0, 63),
        'uv':mesh_schema.obj(scale=mesh_schema.array(mesh_schema.number(0.0001, 10000), 2, 2),
                             offset=mesh_schema.array(mesh_schema.coord, 2, 2)),
        'material':_material_recipe}),
    ('anvil.material.bake', {'recipe':_material_recipe}),
    ('anvil.layout', {'document':{'type':'object'},'expected_revision':{'type':'integer','minimum':1},
        'layout':{'type':'object','properties':{'model_id':{'type':'string'},
            'placements':{'type':'array','minItems':1,'maxItems':4,'items':{
                'type':'object','properties':{'id':{'type':'string','pattern':'^[a-z0-9_-]{1,32}$'},
                    'origin':{'type':'array','minItems':3,'maxItems':3,'items':{'type':'number'}},
                    'yaw_degrees':{'type':'number','minimum':-360,'maximum':360}},
                'required':['id','origin','yaw_degrees'],'additionalProperties':False}}},
            'required':['model_id','placements'],'additionalProperties':False}}),
    ('anvil.mesh.edit', {'recipe':mesh_schema.recipe, 'actions':mesh_schema.actions}),
    ('anvil.mesh.eval', {'recipe':mesh_schema.recipe, 'with_mesh':{'type':'boolean'}}),
    ('anvil.mesh.compose', {'description':{'type':'string','minLength':1,'maxLength':128,
        'description':'box [XxYxZ] | cylinder [radius x height] | panel [XxZ], optional cut H (box/cylinder: keep below H above the bottom, capped), rounded and group N. Metres.'}}),
    ('anvil.mesh.qa', {'recipe':mesh_schema.recipe}),
    ('anvil.mesh.step', {'journal':mesh_schema.journal, 'recipe':mesh_schema.recipe,
        'expected_revision':mesh_schema.integer(0, 64), 'step':mesh_schema.step, 'with_mesh':{'type':'boolean'}}),
    ('anvil.model.build', {'model':{'type':'object','properties':{
        'kind':{'enum':['restaurant_table','restaurant_chair']},
        'params':{'type':'object','additionalProperties':{'type':'number'},
            'description':'restaurant_table: width depth height top leg; restaurant_chair: seat seat_height back thickness leg. Metres, all optional.'}},
        'required':['kind'],'additionalProperties':False}, 'with_mesh':{'type':'boolean'}}),
):
    TOOLS[_name]=ToolSpec(_name,
        {'anvil.create':'Create an editable native blockout document.',
         'anvil.apply':'Atomically apply typed profile edits and return the validated candidate, not a save.',
         'anvil.inspect':'Read C++-cooked geometry/IDs and optionally a native UV chart on spine surfaces.',
         'anvil.measure':'Measure world-space bounds, clipped sections and axis-ray solid spans in metres.',
         'anvil.compare_view':'Compare annotated reference landmarks with projected C++ geometry after two-anchor alignment.',
         'anvil.character.create':'Create a parametric character referencing the pinned licensed base.',
         'anvil.character.shape':'Edit body proportions, finish, or a custom welded head recipe in a revision-checked native transaction.',
         'anvil.character.inspect':'Resolve the native character and garment on the verified donor data.',
         'anvil.base.body':'Body editing on a stored base: bust, glute, waist, hips, height sliders as one space warp (render meshes, guide, joints).',
         'anvil.base.jiggle':'Soft-tissue (bust, glute) damped-spring jiggle for a root motion; samples feed base_shape.dynamic.',
         'anvil.base.skin':'Skin zone colours per body vertex (lips, flush, lids, mottling, freckles) from measured face landmarks + pore-map UV scale.',
         'anvil.base.hair':'Grow hair cards (roots on the base scalp, clumps, wave, half-up gather) with a generated fibre atlas.',
         'anvil.base.outfit':'Fit the same modular outfit modules to a stored character base (its own skeleton joints), e.g. adventurer_v30.',
         'anvil.character.outfit':'Fit modular outfit modules (slot, skeleton-region cover spans, ease, thickness, material) to the posed character body; geometry re-fits to any body sliders.',
         'anvil.mesh.surface':'Bake material maps and transformed per-corner UVs for a triangle group.',
         'anvil.material.bake':'Bake periodic native PBR maps from a typed portable recipe.',
         'anvil.layout':'Resolve a reusable model across linked placement transforms for this revision.',
         'anvil.mesh.compose':'Build an editable recipe and check native topology, volume and UVs.',
         'anvil.mesh.qa':'Evaluate a mesh recipe and gate it: closed, Euler 2, positive volume and area, complete UVs; returns stats, triangles and timing.',
         'anvil.model.build':'One call: typed model recipe (restaurant table or chair, metric params) -> editable mesh recipe built from the same ops as the editor (loop cut, bevel, extrude, group, crease, subdivide), evaluated in C++, QA-gated, with triangles and timing.',
         'anvil.mesh.edit':'Apply a batch of recipe edits and undo/redo in C++; return only the validated candidate recipe.',
         'anvil.mesh.step':'One typed operation (bevel, boolean, array_path, mirror, solidify, uv planar projection, undo, redo, qa) on a revisioned journal replayed through the same C++ RecipeEdits history as the editor panel; stale revision or invalid step rejects with OWNER/REASON and keeps the journal.',
         'anvil.mesh.eval':'Evaluate a replayable direct-edit mesh recipe (base + extrude/inset/bevel/loop cut/bisect/delete faces/fill holes/crease/subdivide ops + non-destructive modifier stack) in C++; returns topology, volume, bounds, faces matched per op and optionally triangles.'}[_name]
        +' Offline C++; no Android project state writes. Dry run by default.',
        'canonical-anvil', dict(type='object', properties=dict(_props,dry_run=COMMON_DRY_RUN_PROPERTY),
        required=[k for k in _props if not (_name=='anvil.character.shape' and k in ('anatomy','finish','head')
                                            or _name=='anvil.inspect' and k=='uv0'
                                            or _name=='anvil.model.build' and k=='with_mesh'
                                            or _name=='anvil.mesh.step' and k in ('journal','recipe','with_mesh')
                                            or _name in ('anvil.base.outfit','anvil.base.hair') and k=='shape')],
        additionalProperties=False))
for _name,_props,_desc in (
    ('anvil.review.silhouette', {'document':{'type':'object'},'camera':{'type':'object'},
        'reference':{'type':'object'}},
     'Compare a declared reference silhouette and regions with actual projected C++ triangles; includes a PNG disagreement map.'),
    ('anvil.review.spine',{'document':{'type':'object'},
        'targets':{'type':'array','minItems':1,'maxItems':12,'items':{'type':'object','properties':{
            'id':{'type':'string'},'entity':{'type':'string'}},'required':['id','entity'],'additionalProperties':False}}},
     'Measure bends and section lengths on named, unpatterned cooked spine bodies for feature review.'),
    ('anvil.solve.grip',{'chains':{'type':'array','minItems':1,'maxItems':5,'items':{
        'type':'object','properties':dict(id={'type':'string'}, **{k:{'type':'array','minItems':n,'maxItems':n,'items':{'type':'number'}}
          for k,n in (('root',3),('target',3),('lengths',4))}),'required':['id','root','target','lengths'],'additionalProperties':False}},
        **{k:{'type':'array','minItems':3,'maxItems':3,'items':{'type':'number'}} for k in
           ('forward','normal','max_wrist_shift_m','wrist_pivot','max_wrist_rotation_deg')},
        'tolerance_m':{'type':'number'}},
     'Propose bounded rigid palm motion and four-link finger paths without stretching or writing a scene.'),
    ('anvil.preview.open',{
        'document':{'type':'object'},'camera':{'type':'object'},'palette':{'type':'object'}},
     'Open one resident Android Filament/Vulkan viewport at a fixed camera and capture its current frame.'),
    ('anvil.preview.apply',{
        'session':{'type':'string'},'expected_revision':{'type':'integer','minimum':1},
        'operations':{'type':'array','minItems':1,'maxItems':24,'items':{'oneOf':_anvil_ops}}},
     'Apply a native edit, replace touched renderables in the same viewport and return its fresh frame.'),
    ('anvil.preview.close',{'session':{'type':'string'}},
     'Close a viewport in this MCP stdio process, releasing transient images and renderer resources.'),
):
    _optional={'wrist_pivot','max_wrist_rotation_deg'} if _name=='anvil.solve.grip' else set()
    TOOLS[_name]=ToolSpec(_name,_desc+' Review only; no APK/project writes.',
        ('anvil-live-preview' if _name.startswith('anvil.preview.') else 'anvil-cold-authoring'),
        dict(type='object',properties=dict(_props,dry_run=COMMON_DRY_RUN_PROPERTY),
        required=[key for key in _props if key not in _optional],additionalProperties=False))
_variant_doc = {'type':'object', 'description':'Returned solum.authoring.variants document'}
_variant_id = {'type':'string', 'minLength':1, 'maxLength':128}
_variant_revision = {'type':'integer', 'minimum':0, 'maximum':9007199254740991}
_variant_edit = dict(document=_variant_doc, id=_variant_id, expected_revision=_variant_revision)
for _op, _fields, _required, _description in (
    ('create', dict(_variant_edit, parent=_variant_id, graph={'type':'object'}, parameters={'type':'object'}),
     ['id', 'expected_revision'], 'Create a base (graph and parameters) or a sparse variant (parent). Omit document for the first base.'),
    ('override', dict(_variant_edit, key=_variant_id, parameter={'type':'object'}),
     ['document', 'id', 'expected_revision', 'key', 'parameter'], 'Pin a value with provenance, or change a base default.'),
    ('reset', dict(_variant_edit, key=_variant_id),
     ['document', 'id', 'expected_revision', 'key'], 'Remove one local override; inherit again from the nearest ancestor.'),
    ('list', dict(document=_variant_doc, id=_variant_id), ['document'],
     'List the canonical document, optionally with resolved values and their originating entries.'),
):
    _name = 'variants.' + _op
    TOOLS[_name] = ToolSpec(_name, _description + ' Offline native candidate; does not write project files.',
        'canonical-variants', dict(type='object', properties=dict(_fields, dry_run=COMMON_DRY_RUN_PROPERTY),
                                   required=_required, additionalProperties=False))

for _name in ('gameplay.validate', 'gameplay.preview'):
    _props = {'document': {'type': 'object'}, 'dry_run': COMMON_DRY_RUN_PROPERTY}
    _required = ['document']
    if _name == 'gameplay.preview':
        for _key, _limit in [('instances', 8), ('actions', 64), ('observe', 8)]:
            _props[_key] = {'type': 'array', 'items': {'type': 'object'}, 'maxItems': _limit}
            _required.append(_key)
    TOOLS[_name] = ToolSpec(_name,
        'Offline authoring check through the portable C++ GAME graph owner. Not VFX or Android world. '
        'May compile one cached isolated CHECK_FAST helper; no APK/native-library build. Dry-run by default.',
        'canonical-gameplay', dict(type='object', properties=_props, required=_required, additionalProperties=False))
TOOLS['engine.api_index'] = ToolSpec('engine.api_index',
    'Read source-linked engine API documentation and owners. Not live execution authority or whole-engine coverage.',
    'canonical-engine', dict(type='object', properties={'dry_run': COMMON_DRY_RUN_PROPERTY},
                             additionalProperties=False))
TOOLS['engine.api_search'] = ToolSpec('engine.api_search',
    'Search hash-verified engine-owned source declarations. Not runtime/Blueprint execution or support proof.',
    'canonical-engine', dict(type='object', properties={
        'query': {'type': 'string', 'maxLength': 128},
        'subsystem': {'type': 'string', 'maxLength': 64},
        'language': {'type': 'string', 'enum': ['all', 'JAVA', 'CPP']},
        'visibility': {'type': 'string', 'enum': ['all','public','protected','private','package']},
        'include_partial': {'type': 'boolean'},
        'limit': {'type': 'integer', 'minimum': 1, 'maximum': 30},
        'cursor': {'type': 'string', 'maxLength': 1024},
        'dry_run': COMMON_DRY_RUN_PROPERTY}, additionalProperties=False))
TOOLS['engine.catalog'] = ToolSpec('engine.catalog',
    'Read available typed operations from the opt-in debug Android owner. No host registry.',
    'canonical-engine', dict(type='object', properties={'dry_run': COMMON_DRY_RUN_PROPERTY},
                             additionalProperties=False))
TOOLS['engine.execute'] = ToolSpec('engine.execute',
    'Execute a typed operation on the live Android owner. Get shapes via engine.catalog. '
    'No automatic retry; expected_revision is a lossless decimal string in the operation owner domain.',
    'canonical-engine', dict(type='object', properties={
        'request_id': {'type': 'string'}, 'operation': {'type': 'string'},
        'expected_revision': {'type': 'string', 'pattern': '^(0|[1-9][0-9]{0,18})$'},
        'arguments': {'type': 'object', 'additionalProperties': {
            'type': 'object', 'properties': {'type': {'type': 'string',
                'enum': ['STRING','FLOAT','FLOAT3','BOOLEAN','ASSET_ID','ENTITY_ID']},
                'value': {}}, 'required': ['type','value'], 'additionalProperties': False}},
        'dry_run': COMMON_DRY_RUN_PROPERTY},
        required=['request_id','operation','expected_revision','arguments'], additionalProperties=False))

def emit_json(payload: dict[str, Any]) -> int:
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def error_payload(tool: str, dry_run: bool, message: str) -> dict[str, Any]:
    return {
        "ok": False,
        "tool": tool,
        "dry_run": dry_run,
        "result": None,
        "errors": [message],
    }


def tool_list_payload() -> dict[str, Any]:
    # Generate metadata from current parser bytes,not a maintained second
    # operation table. Canonical validation still owns values/combinations.
    try:
        from .vfx_tools import EDIT
        from .vfx_catalog import catalogue
    except ImportError:
        from vfx_tools import EDIT
        from vfx_catalog import catalogue
    try:
        operation_schema = {'oneOf':[r['schema'] for r in catalogue(EDIT)['commands']]}
    except (ValueError,OSError) as error:
        # Metadata failure must not kill discovery or substitute stale shapes.
        # Existing canonical command admission remains the authority.
        operation_schema = {'type':'object','description':
            'OWNER=VFX_CATALOG REASON_CODE=METADATA_UNAVAILABLE INPUT_STATE=tools/list '
            'EXPECTED=CURRENT_PARSER_SHAPES ACTUAL='+str(error)[:180]+
            ' ACTION_TAKEN=NO_TYPED_METADATA_CLAIM_CANONICAL_ADMISSION_REQUIRED'}
    return {
        "server": {"name": SERVER_NAME, "version": SERVER_VERSION},
        "tools": [
            {
                "name": spec.name,
                "description": spec.description,
                "inputSchema": (dict(spec.input_schema, properties=dict(spec.input_schema['properties'],
                    operation=operation_schema)) if spec.name=='vfx.edit' else spec.input_schema),
            }
            for spec in TOOLS.values()
        ],
    }


def mcp_config_payload() -> dict[str, Any]:
    return {
        "mcpServers": {
            "solum": {
                "command": "python3",
                "args": [
                    str(REPO_ROOT / "tools" / "mcp_server" / "solum_mcp_server.py"),
                    "serve-stdio",
                ],
            }
        }
    }


def parse_bool(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False
    raise McpWrapperError(f"invalid_boolean={value}")


def coerce_call_args(spec: ToolSpec, raw_args: dict[str, Any]) -> dict[str, Any]:
    schema_props = spec.input_schema.get("properties", {})
    allowed = set(schema_props)
    unknown = sorted(set(raw_args) - allowed)
    if unknown:
        raise McpWrapperError("unknown_arguments=" + ",".join(unknown))
    if not set(spec.input_schema.get('required',[]))<=set(raw_args):raise McpWrapperError('required_arguments_missing')

    args = dict(raw_args)
    args.setdefault("dry_run", True)
    for key, definition in schema_props.items():
        if key not in args:
            continue
        if definition.get("type") == "boolean" and isinstance(args[key], str):
            args[key] = parse_bool(args[key])
        if definition.get("type") == "boolean" and not isinstance(args[key], bool):
            raise McpWrapperError(f"argument_must_be_boolean={key}")
        if definition.get("type") == "string" and not isinstance(args[key], str):
            raise McpWrapperError(f"argument_must_be_string={key}")
        if definition.get('type')=='integer'and type(args[key])is not int:raise McpWrapperError(f'argument_must_be_integer={key}')
        if definition.get('type')=='object'and not isinstance(args[key],dict):raise McpWrapperError(f'argument_must_be_object={key}')
        enum = definition.get("enum")
        if enum and args[key] not in enum:
            raise McpWrapperError(f"argument_invalid_enum={key}")
    return args


def bridge_args_for(spec: ToolSpec, args: dict[str, Any]) -> list[str]:
    bridge_args = [sys.executable, str(BRIDGE), spec.bridge_command, "--json"]
    if args.get("dry_run", True):
        bridge_args.append("--dry-run")

    if spec.name == "solum_generate_report":
        mappings = {
            "stage_patch": "--stage-patch",
            "status": "--status",
            "changed": "--changed",
            "checks": "--checks",
            "not_touched": "--not-touched",
            "problems": "--problems",
            "files": "--files",
            "context_load": "--context-load",
            "next_step": "--next-step",
        }
        for key, flag in mappings.items():
            if key in args:
                bridge_args.extend([flag, str(args[key])])
    elif spec.name == "solum_send_telegram_report":
        if args.get("send", False):
            bridge_args.append("--send")
    elif spec.name == "solum_foundation_readiness":
        if args.get("run_runner", False):
            bridge_args.append("--run-runner")

    return bridge_args


def call_tool(tool: str, raw_args: dict[str, Any] | None = None) -> dict[str, Any]:
    if tool not in TOOLS:
        return error_payload(tool, True, "unknown_tool")
    spec = TOOLS[tool]
    raw_args = raw_args or {}
    try:
        args = coerce_call_args(spec, raw_args)
        dry_run = bool(args.get("dry_run", True))
        if tool.startswith('variants.'):
            try:
                from . import variant_tools
            except ImportError:
                import variant_tools
            return variant_tools.call(tool, args)
        if tool.startswith('gameplay.'):
            try:
                from . import gameplay_tools
            except ImportError:
                import gameplay_tools
            return gameplay_tools.call(tool, args)
        if tool=='anvil.solve.grip':
            if __package__:
                from . import anvil_grip
            else:
                import anvil_grip
            return anvil_grip.call(tool,args)
        if tool.startswith('anvil.review.'):
            if __package__:
                from . import anvil_review
            else:
                import anvil_review
            return anvil_review.call(tool,args)
        if tool.startswith('anvil.preview.'):
            if __package__:
                from . import anvil_preview
            else:
                import anvil_preview
            return anvil_preview.call(tool,args)
        if tool.startswith('anvil.'):
            try:
                from . import anvil_tools
            except ImportError:
                import anvil_tools
            return anvil_tools.call(tool, args)
        if tool.startswith('engine.'):
            try:
                from . import engine_tools
            except ImportError:
                import engine_tools
            return engine_tools.call(tool, args)
        if tool.startswith('vfx.'):
            try:
                from . import vfx_tools
            except ImportError:
                import vfx_tools
            return vfx_tools.call(tool,args)
        if spec.name == "solum_send_telegram_report" and args.get("send", False) and dry_run:
            return error_payload(tool, dry_run, "real_send_requires_dry_run_false")
        command = bridge_args_for(spec, args)
        result = subprocess.run(
            command,
            cwd=REPO_ROOT,
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        errors: list[str] = []
        bridge_payload: Any
        try:
            bridge_payload = json.loads(result.stdout or "{}")
        except json.JSONDecodeError:
            bridge_payload = {"raw_stdout": result.stdout}
            errors.append("bridge_stdout_not_json")
        if result.stderr.strip():
            errors.append("bridge_stderr=" + result.stderr.strip())
        if result.returncode != 0:
            errors.append(f"bridge_exit_code={result.returncode}")
        if isinstance(bridge_payload, dict) and bridge_payload.get("errors"):
            errors.extend(str(item) for item in bridge_payload["errors"])
        return {
            "ok": result.returncode == 0 and not errors,
            "tool": tool,
            "dry_run": dry_run,
            "result": {
                "bridge_command": spec.bridge_command,
                "bridge": bridge_payload,
            },
            "errors": errors,
        }
    except McpWrapperError as exc:
        dry_run = True
        if raw_args and isinstance(raw_args.get("dry_run"), bool):
            dry_run = bool(raw_args["dry_run"])
        return error_payload(tool, dry_run, str(exc))


def parse_key_value_args(values: list[str], spec: ToolSpec | None = None) -> dict[str, Any]:
    parsed: dict[str, Any] = {}
    for value in values:
        if "=" not in value:
            raise McpWrapperError(f"invalid_argument={value}")
        key, raw = value.split("=", 1)
        key = key.strip().replace("-", "_")
        raw = raw.strip()
        declared_type = spec.input_schema.get('properties', {}).get(key, {}).get('type') if spec else None
        if declared_type == 'integer':
            try:
                item = json.loads(raw)
            except (ValueError, TypeError):
                raise McpWrapperError(f"argument_must_be_integer={key}") from None
            if type(item) is not int:
                raise McpWrapperError(f"argument_must_be_integer={key}")
            parsed[key] = item
        elif declared_type == 'string':
            parsed[key] = raw
        elif declared_type in ('object', 'array'):
            # Human CLI path for typed tools (e.g. anvil.apply): JSON inline or @file.json.
            try:
                if raw.startswith('@'):
                    path = Path(raw[1:]).expanduser()
                    if not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
                        raise McpWrapperError(f"argument_file_unavailable={key}")
                    raw = path.read_text(encoding='utf-8')
                item = json.loads(raw)
            except (ValueError, OSError):
                raise McpWrapperError(f"argument_must_be_json_{declared_type}={key}") from None
            if not isinstance(item, dict if declared_type == 'object' else list):
                raise McpWrapperError(f"argument_must_be_json_{declared_type}={key}")
            parsed[key] = item
        elif declared_type == 'boolean' or raw.lower() in {"true", "false"}:
            parsed[key] = parse_bool(raw)
        else:
            parsed[key] = raw
    return parsed


def json_rpc_success(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def json_rpc_error(request_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}


def safe_error_text(message: str, data: Any = None) -> str:
    payload = {"ok": False, "error": message}
    if data is not None:
        payload["data"] = data
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def mcp_tool_result(payload: dict[str, Any]) -> dict[str, Any]:
    is_error = not bool(payload.get("ok"))
    if is_error and not str(payload.get('tool','')).startswith(('vfx.','anvil.')):
        errors = payload.get("errors") or ["tool_error"]
        text = safe_error_text(str(errors[0]), {"tool": payload.get("tool"), "errors": errors})
    else:
        text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def handle_json_rpc(request_obj: dict[str, Any]) -> dict[str, Any]:
    if request_obj.get("jsonrpc") != "2.0":
        return json_rpc_error(request_obj.get("id"), -32600, "invalid_request", {"expected_jsonrpc": "2.0"})
    request_id = request_obj.get("id")
    method = request_obj.get("method")
    params = request_obj.get("params") or {}
    if method == "initialize":
        result = {
            "protocolVersion": PROTOCOL_VERSION,
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "capabilities": {"tools": {}},
        }
    elif method == "tools/list":
        result = {"tools": tool_list_payload()["tools"]}
    elif method == "tools/call":
        name = params.get("name") if isinstance(params, dict) else None
        arguments = params.get("arguments", {}) if isinstance(params, dict) else {}
        if not isinstance(name, str) or not isinstance(arguments, dict):
            result = mcp_tool_result(
                {
                    "ok": False,
                    "tool": name if isinstance(name, str) else "unknown",
                    "dry_run": True,
                    "result": None,
                    "errors": ["invalid_params"],
                }
            )
            return json_rpc_success(request_id, result)
        payload = call_tool(name, arguments)
        result = mcp_tool_result(payload)
    else:
        return json_rpc_error(request_id, -32601, "method_not_found", {"method": method})
    return json_rpc_success(request_id, result)


def serve_stdio() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request_obj = json.loads(line)
            if not isinstance(request_obj, dict):
                raise ValueError("request must be object")
            response = handle_json_rpc(request_obj)
        except (json.JSONDecodeError, ValueError) as exc:
            response = json_rpc_error(None, -32700, "parse_error", {"detail": str(exc)})
        print(json.dumps(response, ensure_ascii=False), flush=True)
    return 0


def assert_condition(condition: bool, message: str, details: Any = None) -> None:
    if not condition:
        if details is None:
            raise SmokeTestError(message)
        raise SmokeTestError(f"{message}: {json.dumps(details, ensure_ascii=False, sort_keys=True)}")


def run_smoke_test() -> int:
    checks = [
        (
            "initialize",
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        ),
        (
            "tools/list",
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        ),
        (
            "tools/call solum_print_status dry_run",
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "solum_print_status", "arguments": {"dry_run": True}},
            },
        ),
        (
            "invalid tool error",
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "solum_missing_tool", "arguments": {"dry_run": True}},
            },
        ),
        (
            "invalid JSON-RPC method error",
            {"jsonrpc": "2.0", "id": 5, "method": "missing/method", "params": {}},
        ),
    ]
    results: list[dict[str, Any]] = []
    for name, request_obj in checks:
        response = handle_json_rpc(request_obj)
        assert_condition(response.get("jsonrpc") == "2.0", f"{name} missing jsonrpc", response)
        assert_condition(response.get("id") == request_obj["id"], f"{name} id mismatch", response)
        if name == "initialize":
            result = response.get("result", {})
            assert_condition(result.get("protocolVersion") == PROTOCOL_VERSION, f"{name} protocolVersion", response)
            assert_condition(result.get("capabilities", {}).get("tools") == {}, f"{name} capabilities", response)
        elif name == "tools/list":
            tools = response.get("result", {}).get("tools", [])
            assert_condition(isinstance(tools, list) and len(tools) >= 5, f"{name} tools missing", response)
            assert_condition(any(tool.get("name") == "solum_print_status" for tool in tools), f"{name} status tool missing", response)
        elif name == "tools/call solum_print_status dry_run":
            result = response.get("result", {})
            assert_condition(result.get("isError") is False, f"{name} isError", response)
            content = result.get("content", [])
            assert_condition(content and content[0].get("type") == "text", f"{name} content", response)
            payload = json.loads(content[0]["text"])
            assert_condition(payload.get("ok") is True and payload.get("tool") == "solum_print_status", f"{name} payload", payload)
        elif name == "invalid tool error":
            result = response.get("result", {})
            assert_condition(result.get("isError") is True, f"{name} should be MCP tool error", response)
            assert_condition("error" in json.loads(result["content"][0]["text"]), f"{name} text", response)
        elif name == "invalid JSON-RPC method error":
            assert_condition(response.get("error", {}).get("code") == -32601, f"{name} code", response)
        results.append({"name": name, "ok": True})
    return emit_json({"ok": True, "checks": results, "errors": []})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SOLUM local MCP-style server/wrapper foundation.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list-tools", help="Print explicit MCP tool schema.")
    subparsers.add_parser("print-config", help="Print example MCP client config JSON.")
    subparsers.add_parser("smoke-test", help="Run local JSON-RPC handler smoke tests.")
    subparsers.add_parser("serve-stdio", help="Run a minimal MCP-style JSON-RPC stdio loop.")

    call = subparsers.add_parser("call", help="Call one explicit SOLUM MCP tool.")
    call.add_argument("tool", choices=sorted(TOOLS), help="Tool name.")
    call.add_argument("--dry-run", action="store_true", help="Disable side effects for this call.")
    call.add_argument("--no-dry-run", action="store_true", help="Allow side effects when the tool supports them.")
    call.add_argument("--send", action="store_true", help="Explicitly request Telegram send for solum_send_telegram_report.")
    call.add_argument(
        "--arg",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Tool argument. Only schema keys are accepted.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.command == "list-tools":
        return emit_json(tool_list_payload())
    if args.command == "print-config":
        return emit_json(mcp_config_payload())
    if args.command == "smoke-test":
        return run_smoke_test()
    if args.command == "serve-stdio":
        return serve_stdio()
    if args.command == "call":
        try:
            if args.tool.startswith('vfx.')and args.tool!='vfx.catalog'and args.no_dry_run:
                raise McpWrapperError('VFX_STATEFUL_TOOLS_REQUIRE_PERSISTENT_SERVE_STDIO_NOT_ONE_SHOT_CALL')
            tool_args = parse_key_value_args(args.arg, TOOLS[args.tool])
            if args.no_dry_run:
                tool_args["dry_run"] = False
            else:
                tool_args["dry_run"] = True if args.dry_run or "dry_run" not in tool_args else tool_args["dry_run"]
            if args.send:
                tool_args["send"] = True
            return emit_json(call_tool(args.tool, tool_args))
        except McpWrapperError as exc:
            return emit_json(error_payload(args.tool, True, str(exc)))
    raise McpWrapperError(f"unknown_command={args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
