#!/usr/bin/env python3
"""Reuse saved source inventory with a new hash-bound capture; shared join/stage only."""
import argparse, copy, json
from pathlib import Path
from stage_recorded_vfx_materials import (catalog_resource_inventory, recorded_catalog_bundles,
    stage_catalog_render_assets, digest_file)
from ueassettool.resource_plan import prepare_resources

def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,indent=2)+'\n')

def main():
    p=argparse.ArgumentParser();p.add_argument('--readiness',type=Path,required=True)
    p.add_argument('--collection',type=Path,required=True);p.add_argument('--packets',type=Path,required=True)
    p.add_argument('--folder',required=True);p.add_argument('--reconciliation',type=Path,required=True)
    p.add_argument('--resources',type=Path,required=True);p.add_argument('--kernels',type=Path,required=True)
    p.add_argument('--programs',type=Path,required=True);p.add_argument('--sprite-settings',type=Path,required=True)
    p.add_argument('--resource-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--matc',type=Path,required=True)
    p.add_argument('--current-resource-inputs',type=Path)
    a=p.parse_args();old=json.loads(a.readiness.read_text());collection=json.loads(a.collection.read_text())
    packet_path=a.packets/(a.folder+'.svrp.json');packet=json.loads(packet_path.read_text())
    capture=Path(packet['source_metadata']);meta=json.loads(capture.read_text())
    member=capture.resolve().relative_to(a.collection.parent.resolve()).as_posix()
    header_hashes=[r['source_header_sha256'] for r in collection.get('downloaded',{}).values()
                   if r.get('source_header')==str(capture)]
    if (header_hashes != [digest_file(capture)]
            or digest_file(capture)!=packet['catalog_inputs']['metadata']):raise ValueError('FRESH_CAPTURE_HASH_REQUIRED')
    rows=[copy.deepcopy(r) for r in old['rows'] if r['asset']==packet['system']]
    if len(rows)!=1:raise ValueError('SOURCE_INVENTORY_ROOT_NOT_UNIQUE')
    row=rows[0];row.pop('resource_source_header',None)
    row['local_capture_metadata']=[str(capture)]
    row['local_trace_candidates']=[packet['source_trace']]
    row['packet_receipts']=[str(packet_path)]
    row['source_status']=meta['status'];row['capture_scope']='FRESH_ISOLATED_FIXTURE_NOT_OLD_CONTEXT'
    readiness=dict(old,rows=rows);readiness_path=a.output/'readiness.json';save(readiness_path,readiness)
    # Only compact metadata is copied beside the existing kernel index because
    # the established staging owner resolves resources relative to that index.
    resources=json.loads(a.resources.read_text())
    selection=a.resources.parent/'source_catalog_material_selection.json'
    if selection.exists():
        resources=prepare_resources(json.loads(selection.read_text()),
            json.loads(a.kernels.read_text())['kernels'],a.kernels.parent,previous=resources)
    resources['source_receipt']=str(a.resources)
    resources['source_receipt_sha256']=digest_file(a.resources)
    save(a.kernels.parent/'resources.json',resources)
    ledger_path=a.output/'resources.json'
    ledger=catalog_resource_inventory(readiness_path,a.reconciliation,a.resource_root,ledger_path,
        prepared_material_paths=[a.programs],additional_kernel_paths=[a.kernels])
    joined=recorded_catalog_bundles(ledger_path,a.packets,a.output/'bundles',a.sprite_settings)
    staged=stage_catalog_render_assets(a.output/'bundles/catalog_bundle_join.json',a.packets,
        a.output/'staged',a.matc,a.current_resource_inputs)
    print(json.dumps(dict(shared_gaps=ledger['shared_join_actions'],join=joined['roots'],stage=staged['rows'])))

if __name__=='__main__':main()
