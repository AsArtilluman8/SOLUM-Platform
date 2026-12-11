"""Cold command metadata derived from the existing trusted Java parser.

No simulation/history/default-value owner. Ambiguous source-dependent fields
are advertised as shape metadata only; canonical admission remains mandatory.
"""
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / 'tools/java/com/solum/engine/vfx/SolumVfxAuthoringCli.java'
MODEL = ROOT / 'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSystem.java'


def enum_values(text, name):
    match = re.search(r'public enum ' + re.escape(name) + r'\s*\{(.*?)\}', text, re.S)
    if not match:
        raise ValueError('VFX_CATALOG_ENUM_UNAVAILABLE:' + name)
    body = re.sub(r'/\*.*?\*/|//[^\n]*', '', match[1], flags=re.S)
    values = re.findall(r'\b[A-Z][A-Z_0-9]*\b', body)
    if not values or len(set(values)) != len(values):
        raise ValueError('VFX_CATALOG_ENUM_AMBIGUOUS:' + name)
    return values


def catalogue(allowed):
    raw = CLI.read_bytes()
    java = raw.decode()
    model_raw = MODEL.read_bytes()
    model = model_raw.decode()
    execute = java[java.index('private String execute('):java.index('private String inspection(')]
    blocks = re.findall(r'((?:case "[A-Za-z_.]+":\s*)+)(.*?)(?=case "[A-Za-z_.]+":|default:throw)', execute, re.S)
    enums = {key: enum_values(model, key) for key in ('Space', 'SpawnShape', 'RendererType',
        'ModuleType', 'BlendMode', 'LightingMode', 'EventTrigger', 'EventActionType', 'EmissionRampMode')}
    enum_slots = {'space': 'Space', 'shape': 'SpawnShape', 'renderer': 'RendererType',
        'type': 'ModuleType', 'blend': 'BlendMode', 'lighting': 'LightingMode',
        'trigger': 'EventTrigger', 'action': 'EventActionType', 'mode': 'EmissionRampMode'}
    rows = {}
    for labels, body in blocks:
        names = re.findall(r'case "([^"]+)"', labels)
        for name in names:
            if name not in allowed:
                continue
            fields = re.search(r'fields\(c((?:,"[^"]+")*)\)', body)
            source = re.search(r'parameterSource\(c((?:,"[^"]+")*)\)', body)
            if not fields and not source:
                raise ValueError('VFX_CATALOG_PARSER_SHAPE_UNAVAILABLE:' + name)
            keys = re.findall(r'"([^"]+)"', (fields or source)[1])
            props = {'op': {'type': 'string', 'const': name}}
            required = ['op']
            for key in keys:
                pattern = r'\(c,"' + re.escape(key) + r'"\)'
                prop = {'type': 'string'}
                if re.search(r'(?:number|integer)' + pattern, body):
                    prop = {'type': 'integer' if re.search(r'integer' + pattern, body) else 'number'}
                elif re.search(r'bool' + pattern, body):
                    prop = {'type': 'boolean'}
                elif re.search(r'points' + pattern, body) or key == 'ids':
                    prop = {'oneOf': [{'type': 'string'}, {'type': 'array', 'items':
                        {'type': 'string' if key == 'ids' else 'number'}}]}
                if key in enum_slots:
                    prop = {'type': 'string', 'enum': enums[enum_slots[key]]}
                props[key] = prop
                # create uses optional defaults. Other direct EDIT commands
                # call their getters unconditionally. Sources have base keys.
                if name != 'create':
                    required.append(key)
            if source:
                # The parser owns kind-specific required fields/ranges. Keep
                # this explicit instead of fabricating a full semantic schema.
                props['kind'] = {'type': 'string', 'enum': ['CONSTANT', 'RANDOM_RANGE',
                    'NOISE', 'SIMPLE_FORMULA', 'CURVE_OVER_LIFETIME']}
                required.append('kind')
                for key in ('value', 'min', 'max', 'frequency', 'scale', 'bias'):
                    props[key] = {'type': 'number'}
                props['formula'] = {'type': 'string'}
                props['interpolation'] = {'type': 'string', 'enum': ['CONSTANT', 'LINEAR', 'CUBIC']}
                for key in ('times', 'values', 'arrive', 'leave'):
                    props[key] = {'oneOf': [{'type': 'string'}, {'type': 'array',
                        'items': {'type': 'number'}, 'minItems': 2, 'maxItems': 256}]}
            rows[name] = dict(op=name, schema=dict(type='object', properties=props,
                required=required, additionalProperties=False),
                semantic_validation='CANONICAL_OWNER_REQUIRED',
                kind_specific_required_fields='CANONICAL_PARSER' if source else 'NOT_APPLICABLE')
    if set(rows) != set(allowed):
        raise ValueError('VFX_CATALOG_ALLOWLIST_PARSER_MISMATCH:' + ','.join(sorted(set(allowed) - set(rows))))
    return dict(schema='solum.vfx.command-catalogue/v1',
        source_files={str(CLI.relative_to(ROOT)): hashlib.sha256(raw).hexdigest(),
            str(MODEL.relative_to(ROOT)): hashlib.sha256(model_raw).hexdigest()},
        commands=[rows[key] for key in sorted(rows)], enums=enums,
        evidence='PARSER_METADATA_NOT_GPU_OR_ART_ACCEPTANCE',
        limitations=['Kind-dependent source requirements still belong to canonical parser.',
            'Enum membership does not prove executable renderer/module combinations.'])
