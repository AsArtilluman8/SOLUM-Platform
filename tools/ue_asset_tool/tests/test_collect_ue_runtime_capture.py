import gzip
import hashlib
import json
from pathlib import Path
import sys
import unittest
import tempfile
import io
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import collect_ue_runtime_capture as collector
from collect_ue_runtime_capture import output_relative_path,validate_trace


class TraceCollectionContracts(unittest.TestCase):
    def test_catalog_trace_batch_checks_source_hash_and_continues_with_verified_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);token=root/'token';token.write_text('synthetic')
            rows=[];files=[];payloads=[]
            for i in range(2):
                folder=str(i+1)*32;asset='/Game/Test'+str(i)+'.Test'+str(i)
                raw=gzip.compress(b'{"step":0}\n{"step":1}\n')
                rows.append(dict(folder=folder,asset_path=asset,status='STATE_CAPTURED_NOT_VISUAL_PARITY'))
                header=root/'headers'/folder/'capture.json';header.parent.mkdir(parents=True)
                header.write_text(json.dumps(dict(system=asset,canonical_state_sha256=
                    hashlib.sha256(b'{"step":0}\n{"step":1}\n').hexdigest() if i else '0'*64)))
                files.append(dict(fileName='runtime_capture/'+folder+'/frames.jsonl.gz',url='mock'))
                payloads.append(io.BytesIO(raw))
            index=root/'index.json';index.write_text(json.dumps(dict(roots=rows)))
            with patch.object(collector.prior,'TOKEN',token),patch.object(collector,'list_outputs',return_value=dict(files=files)),\
                 patch.object(collector.urllib.request,'urlopen',side_effect=payloads):
                result=collector.collect_catalog_traces('solum-test',index,root/'headers',root/'output')
            self.assertEqual(len(result['errors']),1)
            self.assertEqual(result['errors'][0]['REASON_CODE'],'CATALOG_TRACE_SOURCE_HASH_MISMATCH')
            self.assertEqual(len(result['downloaded']),1)
            index.write_text(json.dumps(dict(roots=rows[1:])))
            with patch.object(collector.prior,'TOKEN',token),patch.object(collector,'list_outputs',return_value=dict(files=files)),\
                 patch.object(collector.urllib.request,'urlopen') as network:
                resumed=collector.collect_catalog_traces('solum-test',index,root/'headers',root/'output')
                network.assert_not_called()
            self.assertEqual(len(resumed['reused']),1);self.assertEqual(resumed['status'],'COLLECTED')

    def test_batch_retains_success_continues_failures_and_resumes_without_redownload(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);token=root/'token';token.write_text('synthetic')
            remote=dict(files=[dict(fileName='a.json',url='mock-a'),dict(fileName='b.json',url='mock-b')])
            with patch.object(collector.prior,'TOKEN',token),patch.object(collector,'list_outputs',return_value=remote),\
                 patch.object(collector.urllib.request,'urlopen',side_effect=[io.BytesIO(b'{bad'),io.BytesIO(b'{"ok":true}')]):
                result=collector.collect('solum-test',['missing.json','a.json','b.json'],root/'output',True)
            self.assertEqual(result['status'],'PARTIAL');self.assertEqual(len(result['errors']),2)
            self.assertEqual(list(result['downloaded']),['b.json'])
            self.assertTrue((root/'output'/'collection_receipt.json').is_file())
            with patch.object(collector.prior,'TOKEN',token),patch.object(collector,'list_outputs',return_value=remote),\
                 patch.object(collector.urllib.request,'urlopen') as download:
                resumed=collector.collect('solum-test',['b.json'],root/'output',True)
                download.assert_not_called()
            self.assertEqual(resumed['reused'],['b.json']);self.assertEqual(resumed['status'],'COLLECTED')

    def fixture(self):
        source=b'{"step":0}\n{"step":1}\n';raw=gzip.compress(source)
        audit=dict(bytes=len(raw),steps=2,first_step=0,canonical_state_sha256=hashlib.sha256(source).hexdigest())
        return raw,audit

    def test_gzip_is_only_explicit_trace_mode_not_arbitrary_archive(self):
        self.assertEqual(str(output_relative_path('components/component_0000/frames.jsonl.gz',trace=True)),
                         'components/component_0000/frames.jsonl.gz')
        for name in ('../frames.jsonl.gz','/frames.jsonl.gz','owner.tar.gz','x/../frames.jsonl.gz'):
            with self.assertRaises(ValueError):output_relative_path(name,trace=True)
        with self.assertRaises(ValueError):output_relative_path('frames.jsonl.gz')

    def test_saved_source_hash_and_shared_steps_verified(self):
        raw,audit=self.fixture();self.assertEqual(validate_trace(raw,audit)['steps'],2)
        audit['canonical_state_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'SOURCE_RECEIPT'):validate_trace(raw,audit)

    def test_wrong_size_steps_and_non_json_rejected(self):
        raw,audit=self.fixture();audit['bytes']+=1
        with self.assertRaisesRegex(ValueError,'SIZE'):validate_trace(raw,audit)
        raw,audit=self.fixture();audit['first_step']=1
        with self.assertRaisesRegex(ValueError,'SHARED_STEP'):validate_trace(raw,audit)
        raw=gzip.compress(b'not-json');audit['bytes']=len(raw)
        with self.assertRaises(ValueError):validate_trace(raw,audit)


if __name__=='__main__':unittest.main()
