"""Bounded per-root crash evidence; never publish account/environment fields."""
from pathlib import Path
import json
import xml.etree.ElementTree as ET


def publish_crash_receipt(crash_root, before, destination):
    crash_root, destination = Path(crash_root), Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    rows = []
    allowed = {'CrashType', 'ErrorMessage', 'CallStack', 'PortableCallStack',
               'EngineVersion', 'BuildVersion', 'GameName', 'IsAssert', 'IsEnsure'}
    private = ('http', 'userid', 'loginid', 'accountid', 'machineid', 'username', 'email')
    # CrashContext can contain identifiers, launch args and environment. Export
    # only specific diagnostic fields, never raw XML or unrelated crash files.
    for folder in sorted(crash_root.glob('crashinfo-*')):
        if folder.name in before or folder.is_symlink() or not folder.is_dir():
            continue
        if len(rows) >= 8:
            rows.append(dict(reason='CRASH_DIRECTORY_LIMIT')); break
        source = folder / 'CrashContext.runtime-xml'
        row = dict(reason='CRASH_CONTEXT_UNAVAILABLE', fields={})
        if source.is_file() and not source.is_symlink():
            with source.open('rb') as stream:
                raw = stream.read(262145)
            if len(raw) > 262144:
                row['reason'] = 'CRASH_CONTEXT_SIZE_LIMIT'
            else:
                try:
                    tree = ET.fromstring(raw)
                    for element in tree.iter():
                        name = element.tag.rsplit('}', 1)[-1]
                        if name in allowed and element.text:
                            lines = element.text.splitlines()
                            row['fields'][name] = '\n'.join(
                                line[:2048] for line in lines
                                if not any(p in line.lower() for p in private))[:32768]
                    row['reason'] = 'FILTERED_CRASH_CONTEXT_RETAINED'
                except ET.ParseError:
                    row['reason'] = 'CRASH_CONTEXT_XML_INVALID'
        rows.append(row)
    result = dict(schema='SOLUM_UE_CAPTURE_CRASH_RECEIPT_V1', crashes=rows,
                  status='CRASH_CONTEXT_RETAINED' if rows else 'NO_NEW_CRASH_CONTEXT',
                  coverage='POST_PROCESS_CONTEXT_NOT_EVERY_INTERNAL_OPERATION')
    (destination / 'crash_receipt.json').write_text(json.dumps(result, indent=2))
    return result
