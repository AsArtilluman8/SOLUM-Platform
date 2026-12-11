#!/usr/bin/env python3
"""Check published Matter data and links without regenerating texture assets."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / 'tools/ui_qt_probe'


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def main():
    library = json.loads((UI / 'assets/matter/matter_library.json').read_text())
    js = (UI / 'MatterLibraryData.js').read_text().split('var library = ', 1)[1]
    require(json.loads(js.strip().removesuffix(';')) == library, 'JSON/QML library mismatch')
    core = (ROOT / 'apps/engine/src/main/cpp/matter/SolumMatterCore.h').read_text()
    rows = core.split('kPresets {{', 1)[1].split('}};', 1)[0]
    presets = re.findall(r'^\s*\{"([^\"]+)"', rows, re.MULTILINE)
    require(presets[:2] == ['solum.stone', 'solum.rubber'], 'Stone/Rubber order changed')
    require(len(presets) == len(set(presets)), 'Duplicate native preset ID')
    seen = set()
    for entry in library['entries']:
        key = entry['id']
        require(key not in seen, f'{key}: duplicate library ID')
        seen.add(key)
        link = entry['enginePreset']
        require(link is None or link in presets, f'{key}: invalid enginePreset: {link}')
        for field in ('density_kg_m3', 'friction', 'restitution'):
            prop = entry['physics'][field]
            label = f'{key}.{field}'
            if prop['basis'] == 'UNKNOWN':
                require(prop['value'] is None and prop.get('reason'), f'{label}: invalid UNKNOWN')
            else:
                require(type(prop['value']) in (int, float) and prop.get('url') and prop.get('source_row'),
                        f'{label}: numeric value requires source URL and row')
    require(seen, 'Empty Matter library')
    print(f'MATTER_CATALOG=PASS entries={len(seen)} native_presets={len(presets)}')


if __name__ == '__main__':
    main()
