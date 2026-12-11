#!/usr/bin/env python3
"""Build the SOLUM Matter substance library (solum.matter.library/v1).

Every physical number carries its source. Values the sources do not give stay null
with a reason; nothing is estimated here. Textures are CC0 ambientCG 1K sets.
Outputs:
  tools/ui_qt_probe/assets/matter/matter_library.json   (UI + MCP data, also packaged)
  tools/ui_qt_probe/assets/matter/swatch/<id>.jpg       (256 px crops of the Color map)
"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEX = ROOT / '_work/matter_library_01/textures'
OUT = ROOT / 'tools/ui_qt_probe/assets/matter'
DENS = 'https://www.engineeringtoolbox.com/density-solids-d_1265.html'
FRIC = 'https://www.engineeringtoolbox.com/friction-coefficients-d_778.html'
ACCESSED = '2026-12-06'

def density(text, lo, hi=None):
    """Source row text plus value(s) in kg/m3 (page lists 10^3 kg/m3)."""
    if hi is None:
        return dict(value=lo, basis='source_value', source_row=text, url=DENS)
    return dict(value=round((lo + hi) / 2), basis='derived_midpoint_of_source_range',
                range=[lo, hi], source_row=text, url=DENS)

def no_density(reason):
    return dict(value=None, basis='UNKNOWN', reason=reason, url=DENS)

def friction(text, kinetic, static=None, pair=''):
    return dict(value=kinetic, basis='source_kinetic_dry', static=static, pair=pair, source_row=text, url=FRIC)

def no_friction(reason, source_row=''):
    return dict(value=None, basis='UNKNOWN', reason=reason, source_row=source_row, url=FRIC)

# id, label, symbol, family, family label, density, friction, texture, engine preset
ROWS = [
    ('wood.oak', 'Дуб', 'Дб', 'wood', 'Дерево', density('Oak 0.72', 720),
     friction('Oak | Oak (parallel grain) 0.62 / 0.48', .48, .62, 'oak on oak'), 'Wood049', 'solum.wood.oak.dry'),
    ('wood.planks', 'Доски', 'Дс', 'wood', 'Дерево', no_density('pine timber not on the solids page; species unknown'),
     no_friction('wood on wood 0.25–0.5: static/kinetic column unlabelled', 'Wood | Clean Wood 0.25 - 0.5'), 'Planks040', None),
    ('stone.granite', 'Гранит', 'Гр', 'stone', 'Камень', density('Granite 2.6 - 2.8', 2600, 2800),
     no_friction('no granite-on-granite row'), 'Granite002A', 'solum.stone'),
    ('stone.marble', 'Мрамор', 'Мр', 'stone', 'Камень', density('Marble 2.6 - 2.8', 2600, 2800),
     no_friction('no marble row'), 'Marble012', None),
    ('stone.brick', 'Кирпич', 'Кр', 'stone', 'Камень', density('Brick 1.4 - 2.4', 1400, 2400),
     no_friction('only brick on wood 0.6, column unlabelled', 'Brick | Wood 0.6'), 'Bricks113A', None),
    ('stone.concrete', 'Бетон', 'Бт', 'stone', 'Камень', density('Concrete, dense 2.0 - 2.4', 2000, 2400),
     no_friction('no concrete-on-concrete row'), 'Concrete034', None),
    ('metal.steel', 'Сталь', 'Ст', 'metal', 'Металл', density('Steel 7.82', 7820),
     friction('Steel | Steel clean and dry 0.5 - 0.8 / 0.42', .42, [.5, .8], 'steel on steel'), 'Metal009', 'solum.metal.steel'),
    ('metal.aluminium', 'Алюминий', 'Ал', 'metal', 'Металл', density('Aluminum 2.7', 2700),
     friction('Aluminum | Aluminum clean and dry 1.05 - 1.35 / 0.4', .4, [1.05, 1.35], 'aluminium on aluminium'), 'Metal051A', 'solum.metal.aluminium'),
    ('metal.copper', 'Медь', 'Мд', 'metal', 'Металл', density('Copper 8.79', 8790),
     no_friction('copper on copper 1.6, column unlabelled', 'Copper | Copper 1.6'), 'Metal035', None),
    ('glass.common', 'Стекло', 'Сл', 'glass', 'Стекло', density('Glass, common 2.4 - 2.8', 2400, 2800),
     friction('Glass | Glass clean and dry 0.9 - 1.0 / 0.4', .4, [.9, 1.0], 'glass on glass'), None, 'solum.glass'),
    ('polymer.rubber', 'Резина', 'Рз', 'polymer', 'Полимер', density('Rubber, soft commercial 1.1', 1100),
     no_friction('only rubber on asphalt/concrete (pair-specific)', 'Rubber | Dry Asphalt 0.9 / 0.5 - 0.8'), 'Rubber004', 'solum.rubber'),
    ('organic.cork', 'Пробка', 'Пб', 'organic', 'Органика', density('Cork 0.2 - 0.25', 200, 250),
     no_friction('no cork row'), 'Cork004', 'solum.cork'),
    ('organic.leather', 'Кожа', 'Кж', 'organic', 'Органика', density('Leather, dry 0.86', 860),
     friction('Leather | Oak (parallel) 0.61 / 0.52', .52, .61, 'leather on oak'), 'Leather037', None),
    ('organic.fabric', 'Ткань', 'Тк', 'organic', 'Органика', no_density('page has bulk cotton 0.08 only, not woven cloth'),
     no_friction('no fabric row'), 'Fabric087', None),
    ('frozen.ice', 'Лёд', 'Лд', 'frozen', 'Лёд', density('Ice 0.917', 917),
     friction('Ice | Ice clean 0 °C 0.1 / 0.02', .02, .1, 'ice on ice at 0 °C'), 'Ice003', None),
    ('ground.sand', 'Песок', 'Пс', 'ground', 'Грунт', density('Sand, dry 1.4 - 1.6', 1400, 1600),
     no_friction('no sand row'), 'Ground054', None),
    ('ground.earth', 'Земля', 'Зм', 'ground', 'Грунт', density('Earth, loose 1.2', 1200),
     no_friction('no earth row'), 'Ground048', None),
]

def maps(asset):
    if asset is None: return None
    folder = TEX / asset
    found = {}
    for kind in ('Color', 'NormalGL', 'Roughness', 'Metalness', 'AmbientOcclusion', 'Opacity'):
        path = folder / f'{asset}_1K-JPG_{kind}.jpg'
        if path.is_file(): found[kind] = str(path.relative_to(ROOT))
    if 'Color' not in found: raise SystemExit(f'MATTER_TEXTURE_MISSING:{asset}')
    return found

def main():
    (OUT / 'swatch').mkdir(parents=True, exist_ok=True)
    entries = []
    for row_id, label, symbol, family, family_label, dens, fric, asset, preset in ROWS:
        tex = maps(asset)
        swatch = None
        if tex:
            swatch = f'assets/matter/swatch/{row_id}.jpg'
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(ROOT / tex['Color']), '-vf',
                            'crop=512:512:0:0,scale=256:256', '-q:v', '4', str(OUT / 'swatch' / f'{row_id}.jpg')], check=True)
        entries.append(dict(
            id=row_id, label=label, symbol=symbol, family=family, familyLabel=family_label,
            physics=dict(density_kg_m3=dens, friction=fric,
                         restitution=dict(value=None, basis='UNKNOWN', reason='no sourced restitution; engine presets keep authored gameplay values')),
            enginePreset=preset,
            visual=None if not tex else dict(textureSet=asset, license='CC0-1.0', source=f'https://ambientcg.com/a/{asset}',
                                             maps=tex, swatch=swatch),
            visualNote=None if tex else 'прозрачный материал: процедурный, без текстуры'))
    library = dict(schema='solum.matter.library', version=1, accessed=ACCESSED,
                   sources=dict(density=DENS, friction=FRIC, textures='https://ambientcg.com (CC0 1.0)'),
                   rules='Values with basis UNKNOWN are not estimated. Engine presets (SolumMatterCore kPresets) are unchanged.',
                   entries=entries)
    (OUT / 'matter_library.json').write_text(json.dumps(library, ensure_ascii=False, indent=1) + '\n')
    # Same data as a QML JS module (qrc on Android, file on host; no XHR file access needed).
    (ROOT / 'tools/ui_qt_probe/MatterLibraryData.js').write_text(
        '// GENERATED by tools/matter_library/build_library.py — do not edit by hand.\n.pragma library\nvar library = '
        + json.dumps(library, ensure_ascii=False) + ';\n')
    known = sum(e['physics']['density_kg_m3']['value'] is not None for e in entries)
    print(json.dumps(dict(status='PASS', entries=len(entries), density_known=known,
                          friction_known=sum(e['physics']['friction']['value'] is not None for e in entries))))

if __name__ == '__main__':
    main()
