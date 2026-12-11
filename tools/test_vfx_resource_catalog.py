import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from PIL import Image
from vfx_resource_catalog import load_catalog, CatalogError
from vfx_semantic_plan import admit, cook, PlanError
from test_vfx_semantic_plan import fixture, scope


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def write_fixture(root):
    image = root / 'sample.png'
    Image.new('RGBA', (12, 8), (41, 84, 197, 126)).save(image)
    row = dict(id='softSprite', file='sample.png', sha256=digest(image.read_bytes()),
               color_space='srgb', alpha_mode='straight', license='OWN_TEST_FIXTURE',
               source='unit test, not donor art', usage='LOCAL_ONLY')
    return dict(schema='solum.vfx.resource-catalog/v1', images=[row])


def save_catalog(root, document):
    raw = json.dumps(document).encode()
    manifest = root / 'catalog.json'
    manifest.write_bytes(raw)
    return manifest, digest(raw)


def plan_for(row):
    proposal = fixture()
    proposal['resource_jobs'] = [dict(id='selected', kind='CATALOG_RGBA', material='body',
                                     resource_id=row['id'], sha256=row['sha256'])]
    return admit(json.dumps(proposal), analysis_sha256='a' * 64)


class ResourceCatalogTests(unittest.TestCase):
    def test_v2_numeric_texture_rejects_embedded_srgb_profile(self):
        from PIL.PngImagePlugin import PngInfo
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);document=write_fixture(root)
            info=PngInfo();info.add(b'sRGB',b'\x00')
            Image.new('RGBA',(12,8),(128,128,255,255)).save(root/'sample.png',pnginfo=info)
            row=document['images'][0];row['sha256']=digest((root/'sample.png').read_bytes())
            row['color_space']='linear';document['schema']='solum.vfx.resource-catalog/v2'
            with self.assertRaisesRegex(CatalogError,'CATALOG_DATA_COLOR_PROFILE_CONFLICT'):
                load_catalog(*save_catalog(root,document))

    def test_v2_explicit_data_role_preserves_bytes_and_v1_does_not_reinterpret(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);document=write_fixture(root);document['images'][0]['color_space']='linear'
            with self.assertRaises(CatalogError):load_catalog(*save_catalog(root,document))
            document['schema']='solum.vfx.resource-catalog/v2'
            catalog=load_catalog(*save_catalog(root,document));image=catalog.resolve('softSprite',document['images'][0]['sha256'])
            self.assertEqual(image.color_space,'linear');self.assertEqual(image.raw,(root/'sample.png').read_bytes())
            # Primary sprites still require color;data must not silently decode
            # as sRGB just because the bytes are valid PNG.
            with self.assertRaisesRegex(PlanError,'CATALOG_JOB_COLOR_ROLE_MISMATCH'):
                cook(plan_for(document['images'][0]),root/'bad',catalog=catalog,lowerer=lambda _:({},{}),resource_scope=scope)
            self.assertFalse((root/'bad').exists())

    def test_v2_data_catalog_cooks_only_into_matching_declared_graph_slot(self):
        from test_vfx_design_intent import fixture as intent_fixture,make
        from test_vfx_material_program import construction_fixture
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);document=write_fixture(root);document['schema']='solum.vfx.resource-catalog/v2'
            row=document['images'][0];row['color_space']='linear'
            catalog=load_catalog(*save_catalog(root,document))
            intent=intent_fixture();intent['layers']=intent['layers'][:1]
            graph=construction_fixture();graph['nodes'] += [
                dict(id='data',function='Sample',params=dict(resource='mask',color_space='LINEAR_DATA'),inputs={'uv':{'node':'uv'}}),
                dict(id='masked',function='Multiply',params={},inputs={'a':{'node':'opacity'},'b':{'node':'data','channels':'r'}})]
            graph['outputs']['opacity']={'node':'masked'}
            intent['layers'][0].update(material_functions=graph,material_inputs=dict(mask=dict(
                color_space='LINEAR_DATA',resource=dict(kind='catalog_rgba',resource_id=row['id'],sha256=row['sha256']))))
            result=cook(make(intent),root/'out',catalog=catalog,lowerer=lambda _:({},{}),resource_scope=scope)
            resource=result['program']['scene']['materials']['m0']['material_inputs']['mask']['resource']
            self.assertEqual(resource['color_space'],'linear')
            self.assertEqual((root/'out'/resource['path']).read_bytes(),(root/'sample.png').read_bytes())
            self.assertEqual(result['program']['provenance']['catalog_resources'][0]['preparation']['color_space'],'linear')

    def test_copy_exact_rgba_no_recolor_and_preserve_source_restrictions(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); document = write_fixture(root)
            catalog = load_catalog(*save_catalog(root, document))
            output = root / 'out'
            result = cook(plan_for(document['images'][0]), output, catalog=catalog,
                          lowerer=lambda _: ({}, {}), resource_scope=scope)
            resource = result['program']['scene']['materials']['body']['sprite']['resource']
            self.assertEqual((output / resource['path']).read_bytes(), (root / 'sample.png').read_bytes())
            metadata = result['program']['provenance']['catalog_resources'][0]['preparation']
            self.assertEqual(metadata['usage'], 'LOCAL_ONLY')
            self.assertEqual(metadata['catalog_sha256'], catalog.sha256)
            self.assertEqual(resource['alpha_mode'], 'straight')
            with Image.open(output / resource['path']) as image:
                self.assertEqual(image.getpixel((0, 0)), (41, 84, 197, 126))

    def test_snapshot_is_immutable_and_later_source_change_does_not_rebind(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); document = write_fixture(root)
            catalog = load_catalog(*save_catalog(root, document))
            row = document['images'][0]
            original = catalog.resolve(row['id'], row['sha256']).raw
            (root / 'sample.png').write_bytes(b'new source')
            self.assertEqual(catalog.resolve(row['id'], row['sha256']).raw, original)
            with self.assertRaises(TypeError): catalog.images['new'] = None

    def test_wrong_manifest_or_image_hash_reject(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); document = write_fixture(root)
            path, sha = save_catalog(root, document)
            with self.assertRaisesRegex(CatalogError, 'MANIFEST_HASH'): load_catalog(path, '0' * 64)
            (root / 'sample.png').write_bytes(b'corrupted')
            with self.assertRaisesRegex(CatalogError, 'IMAGE_HASH'): load_catalog(path, sha)

    def test_parent_escape_absolute_and_symlink_leaf_or_directory_reject(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); base = write_fixture(root)
            (root / 'alias.png').symlink_to(root / 'sample.png')
            (root / 'aliasdir').symlink_to(root, target_is_directory=True)
            for name in ('../sample.png', str(root / 'sample.png'), 'alias.png',
                         'aliasdir/sample.png', './sample.png', 'a//sample.png', 'a\\sample.png'):
                document = copy.deepcopy(base); document['images'][0]['file'] = name
                with self.subTest(path=name), self.assertRaises(CatalogError):
                    load_catalog(*save_catalog(root, document))

    def test_manifest_symlink_and_nonregular_file_reject_without_blocking(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); document = write_fixture(root)
            path, sha = save_catalog(root, document)
            alias = root / 'alias.json'; alias.symlink_to(path)
            with self.assertRaises(CatalogError): load_catalog(alias, sha)
            import os
            os.mkfifo(root / 'fifo')
            document['images'][0]['file'] = 'fifo'
            with self.assertRaises(CatalogError): load_catalog(*save_catalog(root, document))

    def test_rights_color_alpha_and_duplicate_ids_fail_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); base = write_fixture(root)
            for key, value in [('usage', 'UNKNOWN'), ('license', ''), ('license', 'UNKNOWN'), ('source', ''),
                               ('alpha_mode', 'premultiplied'), ('color_space', 'linear')]:
                document = copy.deepcopy(base); document['images'][0][key] = value
                with self.subTest(field=key), self.assertRaises(CatalogError):
                    load_catalog(*save_catalog(root, document))
            base['images'] *= 2
            with self.assertRaises(CatalogError): load_catalog(*save_catalog(root, base))

    def test_rgb_and_pixel_budget_reject(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); document = write_fixture(root)
            for mode, size in [('RGB', (12, 8)), ('RGBA', (1025, 1024))]:
                Image.new(mode, size).save(root / 'sample.png')
                document['images'][0]['sha256'] = digest((root / 'sample.png').read_bytes())
                with self.assertRaises(CatalogError):
                    load_catalog(*save_catalog(root, document))

    def test_byte_budget_and_duplicate_json_keys_reject(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); document = write_fixture(root)
            (root / 'sample.png').write_bytes(b'x' * (4 * 1024 * 1024 + 1))
            with self.assertRaisesRegex(CatalogError, 'BUDGET'):
                load_catalog(*save_catalog(root, document))
            raw = b'{"schema":"solum.vfx.resource-catalog/v1","images":[],"images":[]}'
            path = root / 'duplicate.json'; path.write_bytes(raw)
            with self.assertRaises(CatalogError): load_catalog(path, digest(raw))

    def test_repeated_resource_respects_total_cook_pixel_budget(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); document = write_fixture(root)
            Image.new('RGBA', (768, 768), (255, 0, 0, 128)).save(root / 'sample.png')
            document['images'][0]['sha256'] = digest((root / 'sample.png').read_bytes())
            catalog = load_catalog(*save_catalog(root, document))
            plan = plan_for(document['images'][0]); proposal = plan['proposal']
            proposal['program']['scene']['materials']['second'] = copy.deepcopy(proposal['program']['scene']['materials']['body'])
            job = copy.deepcopy(proposal['resource_jobs'][0]); job.update(id='second', material='second')
            proposal['resource_jobs'].append(job)
            with self.assertRaisesRegex(PlanError, 'PIXEL_BUDGET'):
                cook(plan, root / 'out', catalog=catalog, lowerer=lambda _: self.fail(), resource_scope=scope)
            self.assertFalse((root / 'out').exists())

    def test_cold_intent_uses_same_catalog_job_without_file_authority(self):
        from vfx_design_intent import build, guided_schema
        command = dict(layers=[dict(role='artist layer', kind='particles', start_s=0, duration_s=1,
                                   resource=dict(kind='catalog_rgba', resource_id='softSprite', sha256='a' * 64))],
                       assumptions=[], unknowns=['depth'])
        result = build(json.dumps(command), analysis_sha256='b' * 64)
        job = result['proposal']['resource_jobs'][0]
        self.assertEqual(job['kind'], 'CATALOG_RGBA')
        self.assertEqual(job['resource_id'], 'softSprite')
        self.assertIn('catalog_rgba', json.dumps(guided_schema()))
        command['layers'][0]['resource']['file'] = '/private'
        with self.assertRaises(PlanError): build(json.dumps(command), analysis_sha256='b' * 64)

    def test_missing_catalog_wrong_reference_and_unknown_ids_never_publish(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); document = write_fixture(root)
            catalog = load_catalog(*save_catalog(root, document))
            for variant in ('missing', 'hash', 'id'):
                plan = plan_for(document['images'][0])
                if variant == 'hash': plan['proposal']['resource_jobs'][0]['sha256'] = '0' * 64
                if variant == 'id': plan['proposal']['resource_jobs'][0]['resource_id'] = 'unknown'
                out = root / variant
                with self.subTest(variant=variant), self.assertRaises(PlanError) as caught:
                    cook(plan, out, catalog=None if variant == 'missing' else catalog,
                         lowerer=lambda _: self.fail('unsafe lowering'), resource_scope=scope)
                self.assertFalse(out.exists())
                self.assertIn('ACTION_TAKEN', caught.exception.receipt)

    def test_model_paths_urls_and_catalog_overrides_not_admitted(self):
        for field, value in [('file', '/private'), ('url', 'https://example.org/a.png'),
                             ('catalog', 'my-table'), ('license', 'claimed')]:
            proposal = fixture(); row = dict(id='sprite', sha256='a' * 64)
            proposal = plan_for(row)['proposal']; proposal['resource_jobs'][0][field] = value
            with self.subTest(field=field), self.assertRaises(PlanError):
                admit(json.dumps(proposal), analysis_sha256='a' * 64)


if __name__ == '__main__':
    unittest.main()
