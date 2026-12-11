import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from ueassettool.errors import FormatError, UnsupportedError
from ueassettool.media import _encode_source_png
from ueassettool.resource_plan import (
    prepare_resources, resources_cache_fresh, source_content_root, normal_source_encoding,
)


class ResourcePlanTests(unittest.TestCase):
    def test_raw_normal_encoding_is_source_transport_not_asset_name_or_cooked_dxt(self):
        snapshot={'engine':'5.1.1','class':'Texture2D','source_format':'TSF_RGBA16',
                  'compression':'TC_Normalmap','srgb':False,'flip_green':False,
                  'pixel_transport':'RAW_TEXTURE_SOURCE_RGBA'}
        self.assertEqual(normal_source_encoding(snapshot), 'RG')
        for key,value in (('engine','5.0.0'),('source_format','PF_DXT5'),
                          ('compression','TC_Default'),('srgb',True),
                          ('flip_green',True),('flip_green',None),
                          ('pixel_transport','COOKED_PLATFORM_DATA')):
            with self.subTest(key=key):
                self.assertIsNone(normal_source_encoding(dict(snapshot,**{key:value})))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        content = self.root / "Content"
        effect = content / "Fx" / "Effect.uasset"
        texture = content / "Fx" / "Textures" / "Noise.uasset"
        texture.parent.mkdir(parents=True)
        effect.write_bytes(b"effect")
        texture.write_bytes(b"source texture")
        self.document = {"source": {"path": str(effect), "package": "/Game/Fx/Effect"}}
        self.kernels = [{"kernel": {"resources": [{"object": "/Game/Fx/Textures/Noise.Noise"}]}}]
        self.output = self.root / "import"

    def _export(self, source, output, *, kind):
        self.assertEqual(kind, "texture")
        self.assertEqual(source.name, "Noise.uasset")
        output.write_bytes(b"verified png bytes")
        return {"status": "VERIFIED",
                "texture": {"object": "/Game/Fx/Textures/Noise.Noise", "source_format": "TSF_G8",
                            "sampling": {"color_space": "SRGB_COLOR", "address_u": "REPEAT",
                                         "address_v": "REPEAT", "color_space_basis": "TAGGED_PROPERTY"}},
                "output": {"sha256": hashlib.sha256(output.read_bytes()).hexdigest()},
                "validation": {"format": "PNG", "width": 16, "height": 16}}

    def test_exact_source_resource_and_incremental_cache(self):
        self.assertEqual(source_content_root(self.document), self.root / "Content")
        with patch("ueassettool.resource_plan.export_media", side_effect=self._export) as export:
            first = prepare_resources(self.document, self.kernels, self.output)
            self.assertEqual(first["texture_verified_count"], 1)
            self.assertEqual(first["textures"][0]["sampling"]["color_space"], "SRGB_COLOR")
            self.assertFalse(first["ready_for_capture"])
            self.assertTrue(resources_cache_fresh(self.document, first))
            second = prepare_resources(self.document, self.kernels, self.output, first)
            self.assertTrue(second["textures"][0]["cache_hit"])
            self.assertEqual(export.call_count, 1)
            source = self.root / "Content/Fx/Textures/Noise.uasset"
            source.write_bytes(b"revised texture")
            self.assertFalse(resources_cache_fresh(self.document, second))
            third = prepare_resources(self.document, self.kernels, self.output, second)
            self.assertEqual(export.call_count, 2)
            self.assertFalse(third["textures"][0]["cache_hit"])

    def test_old_bgra_png_cache_cannot_bypass_pixel_normalization(self):
        with patch('ueassettool.resource_plan.export_media', side_effect=self._export):
            first=prepare_resources(self.document,self.kernels,self.output)
        row=first['textures'][0]
        row['source_format']='TSF_BGRA8'
        self.assertFalse(resources_cache_fresh(self.document,first))
        row['pixel_contract_revision']=2
        self.assertTrue(resources_cache_fresh(self.document,first))
        row.pop('pixel_contract_revision')
        with patch('ueassettool.resource_plan.export_media', side_effect=self._export) as export:
            again=prepare_resources(self.document,self.kernels,self.output,first)
        self.assertEqual(export.call_count,1)
        self.assertFalse(again['textures'][0]['cache_hit'])

    def test_resource_failure_preserves_bounded_decoder_cause_without_promotion(self):
        with patch('ueassettool.resource_plan.export_media',side_effect=UnsupportedError('decoder missing '+('x'*900))):
            result=prepare_resources(self.document,self.kernels,self.output)
        row=result['textures'][0]
        self.assertEqual(row['state'],'BLOCKED')
        self.assertEqual(row['error_type'],'UnsupportedError')
        self.assertTrue(row['error_message'].startswith('decoder missing'))
        self.assertLessEqual(len(row['error_message']),600)
        self.assertEqual(result['texture_verified_count'],0)

    def test_g16_resource_prepares_precision_transport_and_reuses_verified_cache(self):
        def export(source,target,*,kind):
            target.write_bytes(_encode_source_png(struct.pack('<2H',32767,32768),2,1,'TSF_G16'))
            return {'status':'VERIFIED','texture':{'object':'/Game/Fx/Textures/Noise.Noise',
                'source_format':'TSF_G16','sampling':{'color_space':'LINEAR_DATA','address_u':'REPEAT','address_v':'REPEAT'}},
                'output':{'sha256':hashlib.sha256(target.read_bytes()).hexdigest()},
                'validation':{'format':'PNG','width':2,'height':1}}
        with patch('ueassettool.resource_plan.export_media',side_effect=export) as exporter:
            first=prepare_resources(self.document,self.kernels,self.output)
            row=first['textures'][0]
            self.assertEqual(row['runtime_upload_state'],'FLOAT32_RED_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED')
            self.assertTrue(Path(row['runtime_float_path']).is_file())
            second=prepare_resources(self.document,self.kernels,self.output,first)
            self.assertTrue(second['textures'][0]['cache_hit'])
            self.assertEqual(exporter.call_count,1)

    def test_explicit_mount_texture_accepts_only_exact_source_and_none_identity(self):
        mounted = self.root / "NiagaraContent"
        source = mounted / "Textures/Noise.uasset"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"mounted texture")
        identity = "/Niagara/Textures/Noise.Noise"
        kernels = [{"kernel": {"resources": [{"object": identity}]}}]

        def export(asset, target, *, kind):
            self.assertEqual((asset, kind), (source, "texture"))
            target.write_bytes(b"png")
            return {"status": "VERIFIED", "source": {"path": str(asset),
                "sha256": hashlib.sha256(asset.read_bytes()).hexdigest()},
                "texture": {"object": "None.Noise", "class": "Texture2D",
                            "source_format": "TSF_G8", "sampling": {
                                "color_space": "SRGB_COLOR", "address_u": "REPEAT",
                                "address_v": "REPEAT"}},
                "output": {"sha256": hashlib.sha256(target.read_bytes()).hexdigest()},
                "validation": {"format": "PNG", "width": 1, "height": 1}}

        mounts = {"Niagara": mounted}
        with patch("ueassettool.resource_plan.export_media", side_effect=export):
            result = prepare_resources(self.document, kernels, self.output,
                                       mount_roots=mounts)
        self.assertEqual(result["texture_verified_count"], 1)
        self.assertTrue(resources_cache_fresh(self.document, result, mount_roots=mounts))
        self.assertFalse(resources_cache_fresh(self.document, result))

    def test_legacy_cache_without_sampling_contract_is_reexported(self):
        with patch("ueassettool.resource_plan.export_media", side_effect=self._export) as export:
            first = prepare_resources(self.document, self.kernels, self.output)
            first["textures"][0].pop("sampling")
            self.assertFalse(resources_cache_fresh(self.document, first))
            second = prepare_resources(self.document, self.kernels, self.output, first)
            self.assertEqual(export.call_count, 2)
            self.assertFalse(second["textures"][0]["cache_hit"])

    def test_wrong_source_identity_is_not_promoted(self):
        def wrong(source, output, *, kind):
            result = self._export(source, output, kind=kind)
            result["texture"]["object"] = "/Game/Fx/Textures/Other.Other"
            return result
        with patch("ueassettool.resource_plan.export_media", side_effect=wrong):
            result = prepare_resources(self.document, self.kernels, self.output)
        self.assertEqual(result["texture_verified_count"], 0)
        self.assertEqual(result["blocker_counts"], {"SOURCE_TEXTURE_IDENTITY_OR_BYTES_MISMATCH": 1})
        self.assertFalse((self.output / "resources/Fx/Textures/Noise.png").exists())

    def test_none_game_texture_requires_exact_path_class_and_source_hash(self):
        def unknown_package(source,output,*,kind):
            result=self._export(source,output,kind=kind)
            result['source']={'path':str(source),'sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
            result['texture'].update(object='None.Noise',**{'class':'Texture2D'})
            return result
        with patch('ueassettool.resource_plan.export_media',side_effect=unknown_package):
            self.assertEqual(prepare_resources(self.document,self.kernels,self.output)['texture_verified_count'],1)
        def wrong_hash(source,output,*,kind):
            result=unknown_package(source,output,kind=kind);result['source']['sha256']='0'*64;return result
        with patch('ueassettool.resource_plan.export_media',side_effect=wrong_hash):
            self.assertEqual(prepare_resources(self.document,self.kernels,self.output)['texture_verified_count'],0)

    def test_float_atlas_uses_decoder_verified_npy_without_png_conversion(self):
        calls = []

        def float_atlas(source, output, *, kind):
            calls.append(output.suffix)
            if output.suffix == ".png":
                raise FormatError("requested suffix .png does not match TextureSource .npy")
            self.assertEqual(output.suffix, ".npy")
            output.write_bytes(b"verified half float transport")
            return {"status": "VERIFIED",
                    "texture": {"object": "/Game/Fx/Textures/Noise.Noise",
                                "class": "CurveLinearColorAtlas", "source_format": "TSF_RGBA16F",
                                "width": 16, "height": 16,
                                "sampling": {"color_space": None, "address_u": None,
                                             "address_v": None}},
                    "output": {"sha256": hashlib.sha256(output.read_bytes()).hexdigest()},
                    "validation": {"format": "NPY", "shape": [1, 16, 16, 4]}}

        with patch("ueassettool.resource_plan.export_media", side_effect=float_atlas):
            first = prepare_resources(self.document, self.kernels, self.output)
            first["textures"][0]["runtime_upload_state"] = "NOT_PHYSICALLY_VERIFIED"
            second = prepare_resources(self.document, self.kernels, self.output, first)
        self.assertEqual(calls, [".png", ".npy"])
        self.assertEqual(first["texture_verified_count"], 1)
        self.assertEqual(first["runtime_upload_obligations"],
                         {"FLOAT_ARRAY_RUNTIME_BINDING_NOT_PROVEN": 1})
        self.assertEqual(first["textures"][0]["kind"], "CurveLinearColorAtlas")
        self.assertEqual(first["textures"][0]["width"], 16)
        self.assertTrue(first["textures"][0]["output_path"].endswith(".npy"))
        self.assertTrue(second["textures"][0]["cache_hit"])
        self.assertEqual(second["textures"][0]["runtime_upload_state"],
                         "FLOAT_ARRAY_RUNTIME_BINDING_NOT_PROVEN")
        self.assertTrue(resources_cache_fresh(self.document, second))

    def test_unknown_decoder_suffix_is_not_silently_converted(self):
        def unknown(source, output, *, kind):
            raise FormatError("requested suffix .png does not match TextureSource .ktx")

        with patch("ueassettool.resource_plan.export_media", side_effect=unknown) as export:
            result = prepare_resources(self.document, self.kernels, self.output)
        self.assertEqual(export.call_count, 1)
        self.assertEqual(result["texture_verified_count"], 0)
        self.assertEqual(result["blocker_counts"], {"SOURCE_TEXTURE_EXTRACTION_FAILED": 1})
        self.assertFalse((self.output / "resources/Fx/Textures/Noise.ktx").exists())

    def test_verified_png16_prepares_half_but_does_not_claim_runtime_binding(self):
        def sixteen(source, output, *, kind):
            output.write_bytes(_encode_source_png(
                struct.pack("<4H", 0, 65535, 32768, 1000), 1, 1, "TSF_RGBA16"))
            return {"status": "VERIFIED",
                    "texture": {"object": "/Game/Fx/Textures/Noise.Noise",
                                "source_format": "TSF_RGBA16",
                                "sampling": {"color_space": "LINEAR_DATA", "address_u": "REPEAT",
                                             "address_v": "REPEAT"}},
                    "output": {"sha256": hashlib.sha256(output.read_bytes()).hexdigest()},
                    "validation": {"format": "PNG", "width": 1, "height": 1}}
        with patch("ueassettool.resource_plan.export_media", side_effect=sixteen) as export:
            result = prepare_resources(self.document, self.kernels, self.output)
        self.assertEqual(result["texture_verified_count"], 1)
        self.assertEqual(result["runtime_upload_obligations"],
                         {"HALF_TRANSPORT_RUNTIME_BINDING_NOT_PROVEN": 1})
        self.assertEqual(result["textures"][0]["runtime_upload_state"],
                         "HALF_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED")
        half = Path(result["textures"][0]["runtime_half_path"])
        self.assertTrue(half.is_file())
        self.assertTrue(resources_cache_fresh(self.document, result))
        with patch("ueassettool.resource_plan.export_media", side_effect=sixteen):
            cached = prepare_resources(self.document, self.kernels, self.output, result)
        self.assertTrue(cached["textures"][0]["cache_hit"])
        self.assertEqual(export.call_count, 1)
        half.write_bytes(b"corrupted")
        self.assertFalse(resources_cache_fresh(self.document, cached))
        with patch("ueassettool.resource_plan.export_media", side_effect=sixteen) as repeated:
            repaired = prepare_resources(self.document, self.kernels, self.output, cached)
        self.assertEqual(repeated.call_count, 0)
        self.assertTrue(repaired["textures"][0]["cache_hit"])
        self.assertTrue(resources_cache_fresh(self.document, repaired))

    def test_missing_source_and_untrusted_reference_fail_closed(self):
        kernels = [{"kernel": {"resources": [
            {"object": "/Game/Fx/Textures/Missing.Missing"},
            {"object": "/Engine/Default.Default"}]}}]
        result = prepare_resources(self.document, kernels, self.output)
        self.assertEqual(result["texture_verified_count"], 0)
        self.assertEqual(result["blocker_counts"], {
            "RESOURCE_SOURCE_MOUNT_REQUIRED": 1, "SOURCE_TEXTURE_PACKAGE_MISSING": 1})
        self.assertTrue(resources_cache_fresh(self.document, result))

    def test_source_root_must_match_package_provenance(self):
        changed = {"source": {"path": self.document["source"]["path"],
                              "package": "/Game/Other/Effect"}}
        self.assertIsNone(source_content_root(changed))
        result = prepare_resources(changed, self.kernels, self.output)
        self.assertEqual(result["blocker_counts"], {"SOURCE_CONTENT_ROOT_UNAVAILABLE": 1})

    def test_legacy_unknown_package_requires_two_independent_mount_witnesses(self):
        effect = self.root / "PortalVFX/NS/Effect.uasset"
        a = self.root / "PortalVFX/Material/A.uasset"
        b = self.root / "PortalVFX/Material/B.uasset"
        effect.parent.mkdir(parents=True)
        a.parent.mkdir(parents=True)
        for path in (effect, a, b):
            path.write_bytes(b"source")
        legacy = {"source": {"path": str(effect), "package": "None"},
                  "game_dependencies": [
                      {"object": "/Game/PortalVFX/Material/A.A"},
                      {"object": "/Game/PortalVFX/Material/B.B"}]}
        self.assertEqual(source_content_root(legacy), self.root)
        legacy["game_dependencies"].pop()
        self.assertIsNone(source_content_root(legacy))


if __name__ == "__main__":
    unittest.main()
