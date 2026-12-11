"""Derived source navigation only: never engine state, authority or proof of runtime support."""
import base64
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JAVA_ROOT = 'apps/engine/src/main/java/com/solum/engine'
CPP_ROOT = 'apps/engine/src/main/cpp'
EXPLICIT_NATIVE = ('tools/physics_p2/solum_jolt_physics_jni.cpp',)
EXPLICIT_AUTHORING = ('tools/java/com/solum/engine/vfx/SolumVfxAuthoringCli.java',
                      'tools/creator_core/gameplay_preview.cpp')
LANGUAGE = {'.java': 'JAVA', '.h': 'CPP', '.hpp': 'CPP', '.cpp': 'CPP', '.cc': 'CPP', '.cxx': 'CPP'}
EXTRACTORS = {name: 'tools/api_inventory/' + name for name in ('JavaApiScan.java', 'CppApiScan.cpp', 'build.py')}
EXTRACTORS['engine_source_inventory.py'] = 'tools/mcp_server/engine_source_inventory.py'


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(65536), b''):
            digest.update(block)
    return digest.hexdigest()


def source_paths(root=None):
    root = ROOT if root is None else root
    paths = set()
    for relative in (JAVA_ROOT, CPP_ROOT):
        for path in (root / relative).rglob('*'):
            if path.is_file() and path.suffix in LANGUAGE:
                if not path.resolve().is_relative_to(root.resolve()):
                    raise ValueError('API_SOURCE_SYMLINK_OUTSIDE_ROOT')
                paths.add(path.relative_to(root).as_posix())
    paths.update(path for path in EXPLICIT_NATIVE + EXPLICIT_AUTHORING if (root / path).is_file())
    return sorted(paths)


def domain(path):
    for marker, value in (('/creator/', 'creator'), ('/creator_core/', 'creator'),
            ('/environment/', 'environment_uds'), ('/vfx/', 'vfx'),
            ('/physics/', 'physics'), ('/physics_p2/', 'physics'), ('/matter/', 'matter'),
            ('/render/', 'render'), ('/tessera/', 'render'), ('/editor/', 'editor'),
            ('/coliseum/', 'editor'), ('/assets/', 'assets_packages'),
            ('Package', 'assets_packages'), ('GlbRoute', 'assets_packages'),
            ('/animation/', 'character_animation'), ('/character/', 'character_animation'),
            ('/locomotion/', 'character_animation'), ('/runtime/', 'runtime')):
        if marker in path:
            return value
    return 'application'


def role(path):
    lower = path.lower()
    if lower.endswith('test.cpp') or '/test/' in lower:
        return 'TEST_BY_PATH'
    if 'experiment' in lower or '/renderexperiments/' in lower or 'probe' in lower:
        return 'EXPERIMENT_HINT_REVIEW_USAGE'
    return 'USAGE_NOT_CLASSIFIED'


def content_digest(data):
    return hashlib.sha256(json.dumps({key: value for key, value in data.items() if key != 'inventory_sha256'},
        sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def load(root=None):
    root = ROOT if root is None else root
    path = root / '_work/engine_api_inventory/current/inventory.json'
    if not path.is_file():
        raise ValueError('API_INVENTORY_NOT_BUILT')
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError('API_INVENTORY_SIZE_LIMIT')
    data = json.loads(path.read_text())
    if data.get('schema') != 'solum.engine.source-inventory/v1':
        raise ValueError('API_INVENTORY_SCHEMA')
    if data.get('inventory_sha256') != content_digest(data):
        raise ValueError('API_INVENTORY_HASH_MISMATCH')
    manifest, functions = data.get('manifest'), data.get('functions')
    if not isinstance(manifest, dict) or not isinstance(functions, list) or len(manifest) > 4096 or len(functions) > 50000:
        raise ValueError('API_INVENTORY_ROW_LIMIT')
    if set(manifest) != set(source_paths(root)):
        raise ValueError('API_INVENTORY_FILE_SET_STALE')
    if set(data.get('extractor_sha256', {})) != set(EXTRACTORS):
        raise ValueError('API_INVENTORY_EXTRACTOR_SET_STALE')
    for name, relative in EXTRACTORS.items():
        if sha(root / relative) != data['extractor_sha256'][name]:
            raise ValueError('API_INVENTORY_EXTRACTOR_STALE:' + name)
    for relative, entry in manifest.items():
        if sha(root / relative) != entry['sha256']:
            raise ValueError('API_INVENTORY_SOURCE_STALE:' + relative)
    if data['counts']['files'] != len(manifest) or data['counts']['declarations'] != len(functions):
        raise ValueError('API_INVENTORY_COUNT_MISMATCH')
    if any(row.get('path') not in manifest for row in functions):
        raise ValueError('API_INVENTORY_UNKNOWN_SOURCE_ROW')
    return data


def describe():
    try:
        data = load()
        partial = [path for path, row in data['manifest'].items() if row['status'] != 'AST_PARSED']
        return dict(available=True, generation=data['generation'], counts=data['counts'],
            parse_failures=partial[:20], parse_failure_count=len(partial),
            search_tool='engine.api_search', config=data['config'],
            proof='OWNED_SOURCE_DECLARATIONS_NOT_RUNTIME_OR_BINDING_ACCEPTANCE')
    except (OSError, ValueError, KeyError, TypeError) as error:
        return dict(available=False, reason=str(error)[:200],
            action='python tools/api_inventory/build.py', runtime_fallback='NONE')


def search(arguments):
    query = arguments.get('query', '')
    subsystem = arguments.get('subsystem', 'all')
    language = arguments.get('language', 'all')
    visibility = arguments.get('visibility', 'public')
    include_partial = arguments.get('include_partial', False)
    limit = arguments.get('limit', 12)
    cursor = arguments.get('cursor', 'NONE')
    if not isinstance(query, str) or len(query) > 128 or '\x00' in query:
        raise ValueError('API_QUERY_INVALID')
    if language not in ('all', 'JAVA', 'CPP') or visibility not in ('all', 'public', 'protected', 'private', 'package'):
        raise ValueError('API_FILTER_INVALID')
    if not isinstance(include_partial, bool) or type(limit) is not int or not 1 <= limit <= 30:
        raise ValueError('API_QUERY_LIMIT')
    if not isinstance(cursor, str) or len(cursor) > 1024:
        raise ValueError('API_CURSOR_INVALID')
    if not isinstance(subsystem, str) or len(subsystem) > 64:
        raise ValueError('API_SUBSYSTEM_INVALID')
    data = load()
    domains = {row['subsystem'] for row in data['functions']}
    if subsystem != 'all' and subsystem not in domains:
        raise ValueError('API_SUBSYSTEM_UNKNOWN')
    words = query.casefold().split()
    binding = hashlib.sha256(json.dumps([words,subsystem,language,visibility,include_partial]).encode()).hexdigest()
    offset = 0
    if cursor != 'NONE':
        try:
            generation, fingerprint, offset = json.loads(base64.b64decode(cursor, altchars=b'-_', validate=True))
        except (ValueError, TypeError, UnicodeError):
            raise ValueError('API_CURSOR_INVALID') from None
        if generation != data['generation']:
            raise ValueError('API_CURSOR_GENERATION_CONFLICT')
        if fingerprint != binding:
            raise ValueError('API_CURSOR_FILTER_CONFLICT')
        if type(offset) is not int or offset < 0:
            raise ValueError('API_CURSOR_INVALID')
    matched = []
    for row in data['functions']:
        if subsystem != 'all' and row['subsystem'] != subsystem:
            continue
        if language != 'all' and row['language'] != language:
            continue
        if visibility != 'all' and row['visibility'] != visibility:
            continue
        if not include_partial and row['parse_status'] != 'AST_PARSED':
            continue
        text = ' '.join(str(row.get(key, '')) for key in ('name','owner','signature','path','doc','owner_doc')).casefold()
        if all(word in text for word in words):
            matched.append(row)
    if offset > len(matched):
        raise ValueError('API_CURSOR_OFFSET_INVALID')
    def rank(row):
        name = row['name'].casefold()
        return (0 if name == query.casefold() else 1 if words and all(word in name for word in words)
                else 2, row['path'], row['line'], row['id'])
    matched.sort(key=rank)
    results = []
    for row in matched[offset:offset+limit]:
        item = {key: row[key] for key in ('id','path','line','owner','name','signature','language','subsystem',
            'visibility','owner_public','definition','source_role','parse_status','binding_status','review_status')}
        item['signature_truncated'] = len(item['signature']) > 1200
        item['signature'] = item['signature'][:1200]
        item['doc'] = (row.get('doc') or row.get('owner_doc') or '')[:320]
        item['source_sha256'] = data['manifest'][row['path']]['sha256']
        results.append(item)
    end = offset + len(results)
    next_cursor = base64.urlsafe_b64encode(json.dumps([data['generation'],binding,end]).encode()).decode() if end < len(matched) else 'NONE'
    return dict(schema='solum.engine.api-search/v1', generation=data['generation'],
        total_matches=len(matched), count=len(results), next_cursor=next_cursor, functions=results,
        rule='DECLARATION_NOT_RUNTIME_SUPPORT; use reviewed guide + real engine.catalog/vfx.catalog',
        partial_file_count=sum(row['status'] != 'AST_PARSED' for row in data['manifest'].values()),
        no_match_means='NO_MATCH_IN_THIS_FILTERED_SCOPE_NOT_PROOF_OF_ABSENCE',
        source_freshness='HASH_CHECKED_AT_QUERY_TIME_NOT_A_FILE_LOCK')
