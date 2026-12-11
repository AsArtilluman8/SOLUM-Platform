import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ueassettool.editor_material import parse_export_text, reflected_material_contract
from ueassettool.errors import UEAssetError
from ueassettool.material_plan import plan_material
from ueassettool.material_kernel import compile_kernel


class EditorMaterialTests(unittest.TestCase):
    def test_nested_arrays_references_guids_and_strings(self):
        data=parse_export_text('((ExpressionInputId=A123,Input=(OutputIndex=-1,InputName="UVs")),(ExpressionInputId=B234,Input=()))')
        self.assertEqual(data[0]['Input']['OutputIndex'],-1)
        self.assertEqual(data[1]['Input'],{})
        ref=parse_export_text("/Script/Engine.MaterialExpressionAdd\\'\"/Game/M.M:Add_0\"\\'")
        self.assertEqual(ref,{'object':'/Game/M.M:Add_0'})
        self.assertEqual(parse_export_text('(R=0.1,G=1,B=0,A=1)')['G'],1)
        self.assertEqual(parse_export_text('(Value=True)')['Value'],True)

    def test_malformed_duplicate_and_depth_are_rejected(self):
        for value in ['(A=1,A=2)','(A=(B=1)','(A=1,(B=2))','('*40+'1'+')'*40]:
            with self.subTest(value=value):
                with self.assertRaises(UEAssetError):parse_export_text(value)

    def fixture(self, root):
        def prop(name, typ, value, owner='MaterialExpressionConstant'):
            return dict(name=name,type=typ,value_ue_text=value,owner_type='/Script/Engine.'+owner,array_index=0)
        doc=dict(schema='SOLUM_UE_EDITOR_PACKAGE_V1',package='/Game/M',status='EXPORTED',
            package_saved=False,package_dirty_after_load=False,objects=[
            dict(path='/Game/M.M',**{'class':'/Script/Engine.Material'},properties=[prop('ShadingModel','TEnumAsByte<EMaterialShadingModel>','MSM_Unlit','Material')]),
            dict(path='/Game/M.M:C',**{'class':'/Script/Engine.MaterialExpressionConstant'},properties=[prop('R','float','0.25')]),
            dict(path='/Game/M.M:Editor',**{'class':'/Script/Engine.MaterialEditorOnlyData'},properties=[prop('EmissiveColor','FColorMaterialInput',"(Expression=/Script/Engine.MaterialExpressionConstant'/Game/M.M:C')",'MaterialEditorOnlyData')])])
        ep=root/'resources/M.editor.json';ep.parent.mkdir();ep.write_text(json.dumps(doc))
        archive=dict(bytes=123,sha256='a'*64)
        receipt=dict(schema='SOLUM_STAGE2_EXECUTION_RECEIPT_V1',editor_version='5.1.1-23901901+++UE5+Release-5.1',editor_exit=0,input_files_unchanged=True,original_assets_resaved=False,output_files={'runtime_capture_all50.tar.gz':archive})
        rp=root/'receipt.json';rp.write_text(json.dumps(receipt))
        digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        collection=dict(schema='solum.recorded-capture-resource-collection/v1',engine_version=receipt['editor_version'],execution_receipt=str(rp),execution_receipt_sha256=digest(rp),particles_recaptured=True,old_capture_context_certified=False,archive=archive,files={'resources/M.editor.json':dict(bytes=ep.stat().st_size,sha256=digest(ep))})
        cp=root/'collection.json';cp.write_text(json.dumps(collection))
        return ep,cp,rp

    def test_execution_graph_is_separate_and_hash_bound(self):
        with TemporaryDirectory() as tmp:
            ep,cp,rp=self.fixture(Path(tmp))
            contract=reflected_material_contract(ep,cp)
            self.assertEqual(contract['source']['authority'],'LOADED_EDITOR_GRAPH_NOT_ORIGINAL_PACKAGE_BYTES')
            self.assertEqual(compile_kernel(plan_material(contract))['status'],'LOWERED_HOST_ONLY')
            ep.write_text(ep.read_text()+' ')
            with self.assertRaisesRegex(UEAssetError,'HASH_MISMATCH'):reflected_material_contract(ep,cp)

    def test_mutated_execution_receipt_is_rejected(self):
        with TemporaryDirectory() as tmp:
            ep,cp,rp=self.fixture(Path(tmp))
            receipt=json.loads(rp.read_text());receipt['original_assets_resaved']=True;rp.write_text(json.dumps(receipt))
            collection=json.loads(cp.read_text());collection['execution_receipt_sha256']=hashlib.sha256(rp.read_bytes()).hexdigest();cp.write_text(json.dumps(collection))
            with self.assertRaisesRegex(UEAssetError,'CONTEXT_NOT_CERTIFIED'):reflected_material_contract(ep,cp)

    def test_present_empty_typed_array_is_not_an_unknown_string(self):
        with TemporaryDirectory() as tmp:
            ep,cp,_=self.fixture(Path(tmp))
            doc=json.loads(ep.read_text())
            doc['objects'].append(dict(path='/Game/M.M:Call',
                **{'class':'/Script/Engine.MaterialExpressionMaterialFunctionCall'},
                properties=[dict(name='FunctionInputs',type='TArray',
                    value_ue_text='',owner_type='/Script/Engine.MaterialExpressionMaterialFunctionCall',array_index=0)]))
            ep.write_text(json.dumps(doc))
            collection=json.loads(cp.read_text())
            collection['files']['resources/M.editor.json']=dict(bytes=ep.stat().st_size,
                sha256=hashlib.sha256(ep.read_bytes()).hexdigest())
            cp.write_text(json.dumps(collection))
            contract=reflected_material_contract(ep,cp)
            call=next(n for n in contract['graph']['nodes'] if n['object'].endswith(':Call'))
            self.assertEqual(call['attributes']['FunctionInputs'],{'items':[]})

    def test_partial_job_independent_resource_has_no_whole_job_credit(self):
        with TemporaryDirectory() as tmp:
            ep,cp,_=self.fixture(Path(tmp))
            sha=hashlib.sha256(ep.read_bytes()).hexdigest()
            index=dict(schema='SOLUM_SHARED_RESOURCE_CLOSURE_V1',complete=True,
                engine_version='5.1.1-23901901+++UE5+Release-5.1',original_assets_resaved=False,
                input_archive_sha256='b'*64,rows=[dict(file=ep.name,package='/Game/M',
                    status='EXPORTED',sha256=sha,bytes=ep.stat().st_size)])
            rp=ep.parent/'selected_resource_index.json';rp.write_text(json.dumps(index))
            collection=dict(schema='solum.partial-shared-editor-resource-collection/v1',
                source_index=str(rp),source_index_sha256=hashlib.sha256(rp.read_bytes()).hexdigest(),
                engine_version=index['engine_version'],input_archive_sha256=index['input_archive_sha256'],
                full_job_success=False,old_capture_context_certified=False,
                files={'resources/M.editor.json':dict(sha256=sha,bytes=ep.stat().st_size)})
            cp.write_text(json.dumps(collection))
            contract=reflected_material_contract(ep,cp)
            self.assertEqual(contract['source']['execution_scope'],'PARTIAL_JOB_RESOURCE_ONLY')
            self.assertEqual(compile_kernel(plan_material(contract))['status'],'LOWERED_HOST_ONLY')
            for field,value in [('complete',False),('input_archive_sha256','c'*64),('original_assets_resaved',True)]:
                broken=dict(index,**{field:value});rp.write_text(json.dumps(broken))
                collection['source_index_sha256']=hashlib.sha256(rp.read_bytes()).hexdigest()
                cp.write_text(json.dumps(collection))
                with self.assertRaisesRegex(UEAssetError,'PARTIAL_RESOURCE_CONTEXT_NOT_CERTIFIED'):
                    reflected_material_contract(ep,cp)

    def test_partial_job_cannot_substitute_another_package(self):
        # The full-job authority cannot accidentally admit a partial receipt.
        with TemporaryDirectory() as tmp:
            ep,cp,rp=self.fixture(Path(tmp))
            d=json.loads(cp.read_text());d['schema']='solum.partial-shared-editor-resource-collection/v1'
            d['source_index']=str(rp);d['source_index_sha256']=d['execution_receipt_sha256']
            cp.write_text(json.dumps(d))
            with self.assertRaisesRegex(UEAssetError,'PARTIAL_RESOURCE_CONTEXT_NOT_CERTIFIED'):
                reflected_material_contract(ep,cp)


if __name__=='__main__':unittest.main()
