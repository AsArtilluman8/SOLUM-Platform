"""Bounded rights/path policy tests; actual canonical pack export has a separate fixture."""
import unittest,tempfile,json,copy
from pathlib import Path
from vfx_public_bundle import policy_entries,relative,read,PublicBundleError,publish_noreplace

def grant():return dict(path='texture.png',sha256='a'*64,permission='REDISTRIBUTABLE',basis='OWN_PROCEDURAL',
    license='OWN_OUTPUT',evidence='Explicit fixture source recipe and producer',attribution='Own procedural test output',notices=[])
def policy(row):return dict(schema='solum.vfx.public-rights/v1',assets=[row])
class PublicBundleTests(unittest.TestCase):
    def test_notice_cannot_shadow_a_later_resource(self):
        from unittest.mock import patch
        from vfx_public_bundle import export_bundle,digest
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);(root/'effect.svfx').write_bytes(b'doc');(root/'resources.svfxpack').write_bytes(b'pack')
            (root/'texture.png').write_bytes(b'a');(root/'later.png').write_bytes(b'b')
            a=grant();a['sha256']=digest(b'a');a['notices']=[dict(path='later.png',sha256=digest(b'b'))]
            b=grant();b.update(path='later.png',sha256=digest(b'b'))
            (root/'rights.json').write_text(json.dumps(dict(schema='solum.vfx.public-rights/v1',assets=[a,b])))
            rows=[dict(status='PASS',resources=[dict(path='texture.png',sha256=digest(b'a'),bytes=1),dict(path='later.png',sha256=digest(b'b'),bytes=1)]),
                dict(status='PASS'),dict(status='PASS'),dict(status='PASS',document='doc'),dict(status='PASS')]
            with patch('vfx_author.run',return_value=dict(results=rows)),self.assertRaisesRegex(PublicBundleError,'NOTICE_PATH_COLLISION'):
                export_bundle(root,root/'out.zip',rights='rights.json')
            self.assertFalse((root/'out.zip').exists())
    def test_canonical_failure_retains_bounded_cause(self):
        from unittest.mock import patch
        from vfx_public_bundle import export_bundle
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'effect.svfx').write_bytes(b'bad');(root/'resources.svfxpack').write_bytes(b'bad')
            (root/'rights.json').write_text(json.dumps(policy(grant())))
            rows=[dict(status='PASS',op='pack.inventory')]*4+[dict(status='REJECTED',op='load',REASON_CODE='VFX_DOCUMENT_SCHEMA_UNSUPPORTED')]
            with patch('vfx_author.run',return_value=dict(results=rows)):
                with self.assertRaises(PublicBundleError) as ctx:export_bundle(root,root/'out.zip',rights='rights.json')
            self.assertEqual(ctx.exception.receipt['ACTUAL']['rejected'][0]['reason'],'VFX_DOCUMENT_SCHEMA_UNSUPPORTED')
            self.assertFalse((root/'out.zip').exists())
    def test_atomic_publish_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source';target=root/'target'
            source.write_bytes(b'new');target.write_bytes(b'keep')
            with self.assertRaisesRegex(PublicBundleError,'OUTPUT_EXISTS'):publish_noreplace(source,target)
            self.assertEqual(source.read_bytes(),b'new');self.assertEqual(target.read_bytes(),b'keep')
            publish_noreplace(source,root/'new')
            self.assertEqual((root/'new').read_bytes(),b'new');self.assertFalse(source.exists())
    def test_explicit_own_grant_and_license_notice(self):
        self.assertEqual(set(policy_entries(policy(grant()))),{'texture.png'})
        r=grant();r.update(basis='LICENSE_GRANT',license='MIT',notices=[dict(path='NOTICE.txt',sha256='b'*64)])
        self.assertEqual(policy_entries(policy(r))['texture.png']['license'],'MIT')
    def test_unknown_private_reference_permissions_deny(self):
        for permission in ('PRIVATE_ONLY','REFERENCE_ONLY','UNASSESSED','',None):
            r=grant();r['permission']=permission
            with self.assertRaisesRegex(PublicBundleError,'PUBLIC_PERMISSION_DENIED'):policy_entries(policy(r))
    def test_missing_evidence_license_notice_and_bad_hash_deny(self):
        for change,reason in ((dict(evidence=''),'RIGHTS_DECLARATION_MISSING'),(dict(license='UNKNOWN'),'LICENSE_UNASSESSED'),
                (dict(sha256='X'*64),'POLICY_HASH_FORMAT'),(dict(basis='LICENSE_GRANT'),'LICENSE_NOTICE_REQUIRED')):
            r=grant();r.update(change)
            with self.assertRaisesRegex(PublicBundleError,reason):policy_entries(policy(r))
    def test_duplicate_or_oversized_policy_deny(self):
        p=policy(grant());p['assets']*=2
        with self.assertRaisesRegex(PublicBundleError,'POLICY_DUPLICATE_PATH'):policy_entries(p)
        p['assets']*=100
        with self.assertRaisesRegex(PublicBundleError,'POLICY_BUDGET'):policy_entries(p)
    def test_path_scope_symlinks_and_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'file').write_bytes(b'abc');(root/'link').symlink_to(root/'file')
            for name in ('../outside','/outside','link','a/../file','./file','a\\file'):
                with self.assertRaises(PublicBundleError):relative(root,name)
            self.assertEqual(read(root,'file'),b'abc')
            with self.assertRaisesRegex(PublicBundleError,'FILE_BUDGET'):read(root,'file',2)
    def test_reject_has_durable_causal_fields(self):
        e=PublicBundleError('TEST','input')
        for key in ('OWNER','REASON_CODE','INPUT_STATE','EXPECTED','ACTUAL','ACTION_TAKEN'):self.assertIn(key,e.receipt)
if __name__=='__main__':unittest.main()
