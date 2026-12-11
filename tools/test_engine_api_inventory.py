"""Parser fixtures + offline discovery contracts. No renderer/engine/APK execution."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/mcp_server'))
import engine_source_inventory as inventory
import engine_tools
import engine_api_index as navigation
import solum_mcp_server as server

_builder_spec = importlib.util.spec_from_file_location('solum_api_builder', ROOT / 'tools/api_inventory/build.py')
_builder = importlib.util.module_from_spec(_builder_spec)
_builder_spec.loader.exec_module(_builder)


class CuratedPresenceGuards(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='solum-api-presence-')
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.source = self.root / 'Owner.h'
        (self.root / 'check.py').write_text('# fixture check\n')
        for target, value in [('ROOT', self.root), ('FACADES', ()), ('ENTRIES', (
                ('project.fixture', 'Owner.h', 'listProjects', 'fixture', 'HOST', 'check.py'),))]:
            guard = patch.object(navigation, target, value);guard.start();self.addCleanup(guard.stop)
        guard=patch.object(inventory, 'describe', return_value={'available': False})
        guard.start();self.addCleanup(guard.stop)

    def test_cpp_empty_braced_default_is_a_real_definition(self):
        self.source.write_text('#include <string>\nstruct Owner { int listProjects(int limit=32, const std::string& generation={}) const { return limit; } };\n')
        rows=navigation.catalogue()['functions']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['symbol'],'listProjects')
        self.assertEqual(rows[0]['blueprint_binding'],'NOT_EXPOSED_BY_THIS_INDEX')

    def test_missing_or_declaration_only_is_not_claimed_implemented(self):
        for source in ['struct Owner { int other() { return 0; } }; // int listProjects() {}\n',
                       '#include <string>\nstruct Owner { int listProjects(int limit=32, const std::string& generation={}) const; };\n']:
            self.source.write_text(source)
            with self.assertRaisesRegex(ValueError,'API_INDEX_SYMBOL_STALE:project.fixture'):
                navigation.catalogue()


class CppCacheGuards(unittest.TestCase):
    def setUp(self):
        self.manifest = {p: dict(language='CPP', sha256=p, status='AST_PARSED') for p in ('a.h', 'b.cpp')}
        self.per_file = {'a.h': [], 'b.cpp': []}
        self.previous = dict(manifest=copy.deepcopy(self.manifest), config=dict(cpp=['c++17'],
            cpp_per_file=copy.deepcopy(self.per_file)), extractor_sha256={'CppApiScan.cpp': 'scanner'})

    def reuse(self):
        return _builder.cpp_reuse_candidates(self.previous, self.manifest, ['c++17'],
                                             self.per_file, True, 'scanner')

    def test_only_failed_or_reprofiled_file_reparsed(self):
        self.assertEqual(self.reuse(), {'a.h', 'b.cpp'})
        self.previous['manifest']['b.cpp']['status'] = 'PARTIAL_AST'
        self.assertEqual(self.reuse(), {'a.h'})
        self.previous['manifest']['b.cpp']['status'] = 'AST_PARSED'
        self.per_file['b.cpp'] = ['-Icreator']
        self.assertEqual(self.reuse(), {'a.h'})

    def test_any_source_or_set_change_invalidates_all(self):
        self.manifest['a.h']['sha256'] = 'changed'
        self.assertEqual(self.reuse(), set())
        self.manifest = copy.deepcopy(self.previous['manifest'])
        self.manifest['c.h'] = dict(language='CPP', sha256='c')
        self.assertEqual(self.reuse(), set())
        self.manifest = copy.deepcopy(self.previous['manifest']); del self.manifest['b.cpp']
        self.assertEqual(self.reuse(), set())

    def test_compiler_profile_and_scanner_identity_required(self):
        for compiler, scanner, profile in [(False, 'scanner', ['c++17']),
                                            (True, 'changed', ['c++17']), (True, 'scanner', ['c++20'])]:
            self.assertEqual(_builder.cpp_reuse_candidates(self.previous, self.manifest,
                profile, self.per_file, compiler, scanner), set())


class InventoryQueries(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='solum-api-query-')
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)
        self.patch = patch.object(inventory, 'ROOT', self.root)
        self.patch.start(); self.addCleanup(self.patch.stop)
        source = inventory.JAVA_ROOT + '/Example.java'
        file = self.root / source; file.parent.mkdir(parents=True)
        file.write_text('public class Example { public void setBloom() {} }')
        for relative in inventory.EXTRACTORS.values():
            helper = self.root / relative; helper.parent.mkdir(parents=True, exist_ok=True)
            helper.write_text('fixture extractor')
        self.source = source
        self.data = dict(schema='solum.engine.source-inventory/v1', generation='a'*64,
            manifest={source: dict(sha256=inventory.sha(file),status='AST_PARSED',language='JAVA')},
            extractor_sha256={name:inventory.sha(self.root/path) for name,path in inventory.EXTRACTORS.items()},
            config={}, counts=dict(files=1, parsed_files=1, declarations=4), functions=[])
        for index,name in enumerate(('setBloom','getBloom','setFog','helper')):
            self.data['functions'].append(dict(id=str(index),path=source,line=index+1,
                owner='Example',name=name,signature='void '+name+'()',symbol_key=name,
                visibility='private' if index==3 else 'public',owner_public=index!=3,
                definition=True,language='JAVA',subsystem='render',source_role='USAGE_NOT_CLASSIFIED',
                parse_status='AST_PARSED',binding_status='NOT_INFERRED',review_status='UNREVIEWED',doc=''))
        self.path = self.root / '_work/engine_api_inventory/current/inventory.json'
        self.path.parent.mkdir(parents=True)
        self.write()

    def write(self):
        self.data['inventory_sha256'] = inventory.content_digest(self.data)
        self.path.write_text(json.dumps(self.data))

    def test_paging_complete_bound_and_filter(self):
        first=inventory.search(dict(query='bloom',limit=1))
        second=inventory.search(dict(query='bloom',limit=1,cursor=first['next_cursor']))
        self.assertEqual(first['total_matches'],2)
        self.assertEqual(second['next_cursor'],'NONE')
        self.assertNotEqual(first['functions'][0]['id'],second['functions'][0]['id'])
        self.assertEqual(inventory.search({})['count'],3)
        self.assertEqual(inventory.search(dict(visibility='all'))['count'],4)

    def test_cursor_filter_binding(self):
        cursor=inventory.search(dict(query='bloom',limit=1))['next_cursor']
        with self.assertRaisesRegex(ValueError,'FILTER_CONFLICT'):
            inventory.search(dict(query='fog',cursor=cursor))

    def test_cursor_generation_binding(self):
        cursor=inventory.search(dict(limit=1))['next_cursor']
        self.data['generation']='b'*64;self.write()
        with self.assertRaisesRegex(ValueError,'GENERATION_CONFLICT'):
            inventory.search(dict(cursor=cursor))

    def test_source_edit_stale(self):
        (self.root/self.source).write_text('changed')
        with self.assertRaisesRegex(ValueError,'SOURCE_STALE'):
            inventory.search({})

    def test_source_added_stale(self):
        (self.root/self.source).with_name('Added.java').write_text('class Added {}')
        with self.assertRaisesRegex(ValueError,'FILE_SET_STALE'):
            inventory.search({})

    def test_source_removed_stale(self):
        (self.root/self.source).unlink()
        with self.assertRaisesRegex(ValueError,'FILE_SET_STALE'):
            inventory.search({})

    def test_extractor_changed_stale(self):
        (self.root/inventory.EXTRACTORS['JavaApiScan.java']).write_text('changed')
        with self.assertRaisesRegex(ValueError,'EXTRACTOR_STALE'):
            inventory.search({})

    def test_tampered_artifact_rejected(self):
        data=copy.deepcopy(self.data);data['functions'][0]['name']='fake'
        self.path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'HASH_MISMATCH'):
            inventory.search({})

    def test_partial_requires_explicit_opt_in(self):
        self.data['manifest'][self.source]['status']='PARTIAL_AST'
        for row in self.data['functions']:row['parse_status']='PARTIAL_AST'
        self.write()
        empty=inventory.search({})
        self.assertEqual(empty['count'],0)
        self.assertEqual(empty['partial_file_count'],1)
        self.assertEqual(inventory.search(dict(include_partial=True))['count'],3)

    def test_invalid_query_rejected(self):
        for args in (dict(limit=True),dict(limit=31),dict(limit=1.5),dict(cursor='bad'),
                dict(language='HLSL'),dict(visibility='root'),dict(query='x'*129)):
            with self.assertRaises(ValueError):inventory.search(args)

    def test_truncated_signature_is_explicit(self):
        self.data['functions'][0]['signature']='x'*1400
        self.write()
        row=inventory.search(dict(query='setBloom'))['functions'][0]
        self.assertTrue(row['signature_truncated'])
        self.assertEqual(len(row['signature']),1200)

    def test_mcp_offline_no_execution(self):
        with patch.object(engine_tools,'exchange',side_effect=AssertionError('socket forbidden')):
            result=server.call_tool('engine.api_search',dict(query='bloom'))
        self.assertTrue(result['ok'],result)
        self.assertEqual(result['result']['count'],2)
        self.assertFalse(server.call_tool('engine.api_search',dict(endpoint='injected'))['ok'])

    def test_mcp_stale_is_causal_not_fake_empty(self):
        (self.root/self.source).write_text('changed')
        result=server.call_tool('engine.api_search',{})
        self.assertFalse(result['ok'])
        self.assertEqual(result['result']['OWNER'],'ENGINE_SOURCE_INVENTORY')
        self.assertIn('STALE',result['result']['REASON_CODE'])

    def test_cli_types_follow_schema_not_string_guessing(self):
        args=server.parse_key_value_args(['query=true','limit=2','include_partial=false'],
            server.TOOLS['engine.api_search'])
        self.assertEqual(args,dict(query='true',limit=2,include_partial=False))
        revision=server.parse_key_value_args(['expected_revision=9223372036854775807'],
            server.TOOLS['engine.execute'])
        self.assertEqual(revision['expected_revision'],'9223372036854775807')

    def test_cli_invalid_integer_not_accepted_as_boolean_or_fraction(self):
        for value in ('true','false','1.5','01','not-a-number'):
            with self.assertRaises(server.McpWrapperError):
                server.parse_key_value_args(['limit='+value],server.TOOLS['engine.api_search'])


class CompilerFixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory=tempfile.TemporaryDirectory(prefix='solum-api-parsers-')
        cls.work=Path(cls.directory.name)
        cls.addClassCleanup(cls.directory.cleanup)
        subprocess.run(['javac','-J-Xmx128m','-d',str(cls.work),
            str(ROOT/'tools/api_inventory/JavaApiScan.java')],check=True,capture_output=True,timeout=45)
        subprocess.run(['clang++','-std=c++17','-O1','-Wall','-Wextra','-Werror',
            str(ROOT/'tools/api_inventory/CppApiScan.cpp'),'-lclang','-o',str(cls.work/'cpp_scan')],
            check=True,capture_output=True,timeout=45)

    def test_real_java_ast_overloads_interfaces_comments(self):
        source=self.work/'Sample.java'
        source.write_text('''package demo;
/** Class documentation */ public class Sample {
  public Sample() {}
  /** Original method documentation */ public void overloaded(int[] values) {}
  public void overloaded(String value) {}
  private int hidden(){return 1;}
  public native long nativeCall();
  String decoy="public void fake() {}";
  public interface Api { void implicitPublic(int[] values); }
  public Runnable make(){return new Runnable(){ public void run(){} };}
}''')
        broken=self.work/'Broken.java';broken.write_text('public class Broken { public void bad( { }')
        files=self.work/'files.txt';files.write_text('Sample.java\nBroken.java\n')
        output=self.work/'java.jsonl'
        subprocess.run(['java','-Xmx128m','-cp',str(self.work),'JavaApiScan',str(self.work),
            str(files),str(output)],check=True,capture_output=True,timeout=20)
        rows=[json.loads(line) for line in output.read_text().splitlines()]
        methods=[row for row in rows if row['kind']=='function' and row['path']=='Sample.java']
        self.assertEqual(sum(row['name']=='overloaded' for row in methods),2)
        self.assertFalse(any(row['name']=='fake' for row in methods))
        self.assertTrue(next(row for row in methods if row['name']=='nativeCall')['native'])
        self.assertEqual(next(row for row in methods if row['name']=='implicitPublic')['visibility'],'public')
        self.assertIn('Original method',next(row for row in methods if row['doc'])['doc'])
        self.assertTrue(any(row['kind']=='file' and row['path']=='Broken.java'
            and row['status']=='PARTIAL_AST' for row in rows))

    def test_real_clang_ast_templates_macros_visibility(self):
        source=self.work/'sample.h'
        source.write_text('''namespace demo {
struct Public { static int method(int value); };
class Box { public: Box(); void f(int); void f(float); private: int hidden(); };
template<class T> T identity(T value){return value;}
#if FEATURE
int enabled();
#else
int disabled();
#endif
const char *decoy="void fake()";
static void internal();
}''')
        result=subprocess.run([str(self.work/'cpp_scan'),str(source),'sample.h','-x','c++',
            '-std=c++17','-DFEATURE=1'],check=True,capture_output=True,text=True,timeout=20)
        rows=[json.loads(line) for line in result.stdout.splitlines()]
        methods=[row for row in rows if row['kind']=='function']
        self.assertEqual(sum(row['name']=='f' for row in methods),2)
        self.assertEqual(sum(row['name']=='identity' for row in methods),1)
        self.assertTrue(any(row['name']=='enabled' for row in methods))
        self.assertFalse(any(row['name'] in ('disabled','fake') for row in methods))
        self.assertEqual(next(row for row in methods if row['name']=='hidden')['visibility'],'private')
        self.assertFalse(next(row for row in methods if row['name']=='internal')['owner_public'])
        self.assertTrue(all(row['definition'] is None for row in methods))
        self.assertEqual(rows[-1]['status'],'AST_PARSED')

    def test_clang_missing_dependency_remains_partial(self):
        source=self.work/'missing.h'
        source.write_text('#include "this_header_is_unavailable.h"\nint visible_after_missing_include();\n')
        result=subprocess.run([str(self.work/'cpp_scan'),str(source),'missing.h','-x','c++',
            '-std=c++17'],check=True,capture_output=True,text=True,timeout=20)
        rows=[json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(rows[-1]['status'],'PARTIAL_AST')
        self.assertIn('unavailable',rows[-1]['errors'])


if __name__=='__main__':unittest.main()
