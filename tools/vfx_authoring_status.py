#!/usr/bin/env python3
"""Read-only progress from the bounded authoring ledger, never test-count credit."""
import argparse
import json
from pathlib import Path


def status(document):
    studio = document.get('schema') == 'solum.vfx-studio-work/v2'
    if not studio and document.get('schema') != 'solum.vfx-authoring-work/v1':
        raise ValueError('AUTHORING_LEDGER_SCHEMA_UNSUPPORTED')
    rows = document['packages']
    if not rows or document['total_packages'] != len(rows):
        raise ValueError('AUTHORING_BASELINE_COUNT_MISMATCH')
    ids = [r['id'] for r in rows]
    if studio and (document.get('baseline_version') != 1 or ids != ['V01','V02','V03','V04','V05','V06']):
        raise ValueError('STUDIO_V2_FIXED_BASELINE_MISMATCH')
    if len(set(ids)) != len(ids):
        raise ValueError('AUTHORING_DUPLICATE_PACKAGE_ID')
    for row in rows:
        if row['state'] not in ('OPEN', 'IN_PROGRESS', 'BLOCKED', 'CLOSED'):
            raise ValueError('AUTHORING_PACKAGE_STATE_INVALID')
        if row['state'] == 'CLOSED' and not row.get('evidence'):
            raise ValueError('AUTHORING_CLOSED_WITHOUT_EVIDENCE')
    closed = sum(r['state'] == 'CLOSED' for r in rows)
    percent = round(100 * closed / len(rows), 2)
    if document['closed_packages'] != closed or document['progress_percent'] != percent:
        raise ValueError('AUTHORING_STORED_PROGRESS_MISMATCH')
    current = document.get('current')
    if current is not None and current not in ids:
        raise ValueError('AUTHORING_CURRENT_PACKAGE_NOT_FOUND')
    return dict(baseline_version=document['baseline_version'], closed=closed,
                total=len(rows), percent=percent, remaining=len(rows)-closed,
                current=current, open_packages=[r['id'] for r in rows if r['state'] != 'CLOSED'],
                scope='VFX_STUDIO_V2_NOT_FULL_NIAGARA' if studio else 'VFX_AUTHORING_V1_NOT_FULL_NIAGARA',
                runtime_visual_status=document.get('visual_status') if studio else document['runtime_visual_status'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ledger', type=Path)
    args = parser.parse_args()
    print(json.dumps(status(json.loads(args.ledger.read_text())), ensure_ascii=False, indent=2))
