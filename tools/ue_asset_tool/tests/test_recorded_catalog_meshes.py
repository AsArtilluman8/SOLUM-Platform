import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'tools'))
sys.path.insert(0,str(ROOT/'tools/device_reality_lab'))
import convert_solum_vfx_indexed_mesh as converter
from stage_imported_vfx_layer import mesh_identity,verify_mesh
import stage_recorded_vfx_materials as stage


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


class RecordedCatalogueMeshTests(unittest.TestCase):
    def capture_fixture(self,root,object_path='/Engine/BasicShapes/Test.Test'):
        source,payload,asset,collection,manifest=self.fixture(root)
        document=json.loads(source.read_text());document.update(object=object_path,original_saved=False)
        source.write_text(json.dumps(document))
        execution=collection.parent/'execution.json'
        execution.write_text(json.dumps(dict(editor_exit=0,input_files_unchanged=True,original_assets_resaved=False,
            editor_version='5.1.1-test')))
        collection.write_text(json.dumps(dict(schema='solum.recorded-capture-resource-collection/v1',
            execution_receipt=str(execution),execution_receipt_sha256=sha(execution),engine_version='5.1.1-test',
            particles_recaptured=True,old_capture_context_certified=False,files={'meshes/mesh.json':dict(sha256=sha(source))})))
        return source,payload,collection,execution

    def test_fresh_engine_built_resource_does_not_invent_package_byte_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            source,payload,collection,execution=self.capture_fixture(Path(tmp))
            metadata=converter.convert_built_lod(source,payload,None,collection)
            self.assertEqual(mesh_identity(metadata),'/Engine/BasicShapes/Test.Test')
            self.assertIsNone(metadata['source']['captured_resource_identity']['runtime_package_bytes_sha256'])
            self.assertEqual(metadata['source']['path'],str(source))
            execution.write_text(execution.read_text()+' ')
            with self.assertRaisesRegex(ValueError,'IDENTITY_STALE'):mesh_identity(metadata)

    def test_game_resource_cannot_bypass_original_package_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            source,payload,collection,_=self.capture_fixture(Path(tmp),'/Game/Test.Test')
            with self.assertRaisesRegex(ValueError,'capture_only_engine_resource_required'):
                converter.convert_built_lod(source,payload,None,collection)

    def test_mutated_capture_authority_cannot_publish_geometry(self):
        with tempfile.TemporaryDirectory() as tmp:
            source,payload,collection,execution=self.capture_fixture(Path(tmp))
            d=json.loads(execution.read_text());d['original_assets_resaved']=True;execution.write_text(json.dumps(d))
            r=json.loads(collection.read_text());r['execution_receipt_sha256']=sha(execution);collection.write_text(json.dumps(r))
            with self.assertRaisesRegex(ValueError,'fresh_capture_authority_required'):
                converter.convert_built_lod(source,payload,None,collection)
            self.assertFalse(payload.exists())

    def fixture(self,root):
        asset=root/'original/Content/__GenericSource/FBX/Mesh.uasset'
        asset.parent.mkdir(parents=True);asset.write_bytes(b'original UE asset')
        identity='/Game/MountedPack/__GenericSource/FBX/Mesh.Mesh'
        source=root/'received/meshes/mesh.json';source.parent.mkdir(parents=True)
        vertices=[[x,y,z,0,0,1,.2,.7,1,0,0,1,1,.5,.2,1] for x,y,z in [(0,0,0),(100,0,0),(0,100,0)]]
        source.write_text(json.dumps(dict(schema='SOLUM_UE51_BUILT_LOD0_V1',
            status='BUILT_RENDER_DATA_EXPORTED_NOT_SOLUM_EXECUTED',lod=0,object=identity,
            vertices_ue_cm_normal_uv_tangent_sign_color=vertices,indices=[0,1,2],
            sections=[dict(material_index=0,first_index=0,triangles=1)],source_static_material_slots=['/Game/Mat.Mat'])))
        manifest=root/'input_manifest.json'
        manifest.write_text(json.dumps(dict(schema='SOLUM_UE_EDITOR_BATCH_INPUT_V1',files=[dict(
            path='MountedPack/__GenericSource/FBX/Mesh.uasset',bytes=asset.stat().st_size,
            sha256=sha(asset),saved_engine='5.0 source original')])))
        collection=source.parent.parent/'catalog_resource_collection_receipt.json'
        collection.write_text(json.dumps(dict(schema='solum.recorded-catalog-resource-collection/v1',
            submitted_source_sha256='submission',authority_sha256='authority',
            particles_recaptured=False,old_capture_context_certified=False,
            files={'meshes/mesh.json':dict(sha256=sha(source))})))
        payload=root/'converted/mesh.svxm3'
        return source,payload,asset,collection,manifest

    def test_relocated_source_is_exactly_bound_without_copy_or_fake_path(self):
        with tempfile.TemporaryDirectory() as directory:
            source,payload,asset,collection,manifest=self.fixture(Path(directory))
            metadata=converter.convert_built_lod(source,payload,asset,collection,input_manifest=manifest)
            self.assertEqual(mesh_identity(metadata),'/Game/MountedPack/__GenericSource/FBX/Mesh.Mesh')
            self.assertEqual(metadata['source']['path'],str(asset))
            self.assertEqual(metadata['source']['source_static_material_slots'],['/Game/Mat.Mat'])
            self.assertEqual(verify_mesh(payload.read_bytes(),metadata),(3,3))
            magic,version,vertices,indices,width,uv=struct.unpack_from('<8sIIIII',payload.read_bytes())
            self.assertEqual((magic,version,vertices,indices,width,uv),(b'SVXMESH5',5,3,3,16,2))
            second=struct.unpack_from('<16f',payload.read_bytes(),28+64)
            self.assertEqual(second[:3],(0.,0.,-1.))
            self.assertAlmostEqual(second[4],.3,places=6)
            self.assertTrue(metadata['geometry']['source_winding_preserved'])

    def test_unbound_relocation_and_changed_manifest_or_original_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            source,payload,asset,collection,manifest=self.fixture(Path(directory))
            with self.assertRaisesRegex(ValueError,'source_identity_mismatch'):
                converter.convert_built_lod(source,payload,asset,collection)
            metadata=converter.convert_built_lod(source,payload,asset,collection,input_manifest=manifest)
            original=manifest.read_bytes();manifest.write_bytes(original+b' ')
            with self.assertRaisesRegex(ValueError,'IDENTITY_STALE'):mesh_identity(metadata)
            manifest.write_bytes(original);asset.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'IDENTITY_STALE'):mesh_identity(metadata)
            with self.assertRaisesRegex(ValueError,'source_bytes_mismatch'):
                converter.mounted_source_identity(asset,'/Game/MountedPack/__GenericSource/FBX/Mesh.Mesh',manifest)

    def test_manifest_mount_does_not_require_original_extraction_content_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source,payload,asset,collection,manifest=self.fixture(root)
            original=root/'flat_donor_extraction/Mesh.uasset';original.parent.mkdir();original.write_bytes(asset.read_bytes())
            metadata=converter.convert_built_lod(source,payload,original,collection,input_manifest=manifest)
            self.assertEqual(mesh_identity(metadata),'/Game/MountedPack/__GenericSource/FBX/Mesh.Mesh')
            self.assertEqual(metadata['source']['path'],str(original))

    def test_single_active_section_retains_nonzero_source_material_slot(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source,payload,asset,collection,manifest=self.fixture(root)
            document=json.loads(source.read_text());document['sections'][0]['material_index']=1
            document['source_static_material_slots']=['/Game/First.First','/Game/Second.Second']
            source.write_text(json.dumps(document));receipt=json.loads(collection.read_text())
            receipt['files']['meshes/mesh.json']['sha256']=sha(source);collection.write_text(json.dumps(receipt))
            metadata=converter.convert_built_lod(source,payload,asset,collection,input_manifest=manifest)
            self.assertEqual(metadata['geometry']['source_sections'],[dict(material_index=1,first_index=0,triangles=1)])
            request=dict(source_materials=[],source_meshes=[mesh_identity(metadata)],input_gaps=[],
                         source_properties=dict(bOverrideMaterials='False'))
            stage.apply_prepared_mesh_slots([request],[payload.with_suffix('.mesh.json')],{})
            self.assertEqual(request['source_materials'],['/Game/Second.Second'])
            self.assertEqual(request['source_material_selection_proof']['material_index'],1)
            self.assertEqual(request['source_material_selection_proof']['status'],'VERIFIED_SINGLE_ACTIVE_SECTION')

    def test_uncertified_resource_or_multisection_does_not_get_silently_flattened(self):
        with tempfile.TemporaryDirectory() as directory:
            source,payload,asset,collection,manifest=self.fixture(Path(directory))
            d=json.loads(collection.read_text());d['old_capture_context_certified']=True
            collection.write_text(json.dumps(d))
            with self.assertRaisesRegex(ValueError,'catalog_source_authority_required'):
                converter.convert_built_lod(source,payload,asset,collection,input_manifest=manifest)
            d['old_capture_context_certified']=False
            mesh=json.loads(source.read_text());mesh['sections'][0]['material_index']=1
            source.write_text(json.dumps(mesh));d['files']['meshes/mesh.json']['sha256']=sha(source)
            collection.write_text(json.dumps(d))
            with self.assertRaisesRegex(ValueError,'single_material_section_required'):
                converter.convert_built_lod(source,payload,asset,collection,input_manifest=manifest)
            self.assertFalse(payload.exists())

    def test_batch_continues_after_bad_mesh_and_keeps_valid_original(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source,payload,asset,collection,manifest=self.fixture(root)
            identity='/Game/MountedPack/__GenericSource/FBX/Mesh.Mesh'
            index=source.parent.parent/'catalog_resource_index.json'
            index.write_text(json.dumps(dict(meshes=[dict(object='/Game/Missing.Missing',file='meshes/absent.json'),
                dict(object=identity,file='meshes/mesh.json')])) )
            receipt=json.loads(collection.read_text());receipt['files']['catalog_resource_index.json']=dict(sha256=sha(index))
            collection.write_text(json.dumps(receipt))
            package_index=root/'PACKAGE_INDEX.json';package_index.write_text(json.dumps(dict(packages=[dict(
                sha256=sha(asset),absolute_path=str(asset))])))
            result=converter.convert_catalog_built_lods(collection,root/'batch',manifest,package_index)
            self.assertEqual(len(result['errors']),1);self.assertEqual(len(result['rows']),1)
            self.assertEqual(result['status'],'PARTIAL_MESH_REJECTS')
            metadata=json.loads(Path(result['rows'][0]['metadata']).read_text())
            self.assertEqual(mesh_identity(metadata),identity)

    def test_catalogue_index_uses_verified_meshes_and_only_explicit_non_override_slot(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source,payload,asset,collection,manifest=self.fixture(root)
            converter.convert_built_lod(source,payload,asset,collection,input_manifest=manifest)
            preparation=payload.parent/'mesh_preparation.json'
            good=dict(object='/Game/MountedPack/__GenericSource/FBX/Mesh.Mesh',payload=str(payload),sha256=sha(payload),
                      metadata=str(payload.with_suffix('.mesh.json')),metadata_sha256=sha(payload.with_suffix('.mesh.json')))
            preparation.write_text(json.dumps(dict(schema='solum.recorded-catalog-built-mesh-preparation/v1',
                collection=str(collection),source_collection_sha256=sha(collection),
                rows=[dict(good,object='bad',sha256='0'*64),good])))
            provenance={};errors=[]
            paths=stage.prepared_catalog_mesh_paths([preparation],provenance,errors)
            self.assertEqual(len(paths),1);self.assertEqual(len(errors),1)
            def request(flag):return dict(source_materials=[],source_meshes=[good['object']],input_gaps=[],
                                          source_properties=dict(bOverrideMaterials=flag))
            requests=[request('False'),request('True'),request('UNKNOWN')]
            stage.apply_prepared_mesh_slots(requests,paths,provenance)
            self.assertEqual(requests[0]['source_materials'],['/Game/Mat.Mat'])
            self.assertEqual(requests[1]['source_materials'],[]);self.assertEqual(requests[2]['source_materials'],[])
            self.assertEqual(requests[0]['source_material_selection_proof']['source_path'],str(asset))
            resource_root=root/'translated';resource_root.mkdir()
            kernels,programs,meshes,index_errors=stage.recorded_resource_candidates(requests,resource_root,provenance,
                collect_errors=True,prepared_mesh_paths=paths)
            self.assertEqual(list(meshes),[good['object']]);self.assertFalse(index_errors)
            collection.write_text('changed')
            another=request('False');stage.apply_prepared_mesh_slots([another],paths,provenance)
            self.assertEqual(another['source_materials'],[])
            self.assertEqual(another['input_gaps'],['SOURCE_BUILT_MESH_SLOT_PROOF_STALE'])

    def test_source_metadata_only_never_becomes_recorded_context_admission(self):
        row=dict(renderer_class='NiagaraMeshRendererProperties',source_renderer='renderer',
                 source_materials=['material'],source_meshes=['mesh'],input_gaps=[],source_properties=dict(FacingMode='Default'),
                 source_header_scope='SOURCE_METADATA_ONLY_NOT_OLD_CAPTURE_CONTEXT')
        stage.join_recorded_resource_requests([row],{'renderer':dict(source_renderer_material={'bound':True})},
            {'material':[dict(status='LOWERED_HOST_ONLY',blockers=[])]},{'material':[{'program':True}]},{'mesh':[{'source':True}]},catalog=True)
        self.assertEqual(row['remaining_join_actions'],['ORIGINAL_RECORDED_CONTEXT_CERTIFICATE_REQUIRED'])
        self.assertEqual(row['input_gaps'],[]) # Offline material/resource proof remains possible.


if __name__=='__main__':unittest.main()
