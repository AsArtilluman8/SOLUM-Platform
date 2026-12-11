"""Project-file resource preparation/catalog/compiler proof, not GPU texture proof."""
import pathlib
import struct
import subprocess
import tempfile
import unittest
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def png(width=32, height=16, depth=8):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    header = struct.pack('>IIBBBBB', width, height, depth, 6, 0, 0, 0)
    pixels = b''.join(b'\0' + bytes([255, 128, 64, 200]) * 32 for _ in range(16))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b'')


HARNESS = r'''
package com.solum.engine.vfx;
import static com.solum.engine.vfx.SolumVfxResourceCatalog.*;
import java.nio.file.*;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
public final class ProjectResourcesProof {
    interface Action { void run() throws Exception; }
    static void check(boolean ok,String reason) { if(!ok)throw new AssertionError(reason); }
    static void reject(Action action,String reason) throws Exception {
        try { action.run(); throw new AssertionError("accepted "+reason); }
        catch(IllegalArgumentException error) { check(error.getMessage().contains(reason),error.getMessage()); }
    }
    static Resource texture(Path root,String file,String logical) throws Exception {
        return SolumVfxProjectResources.texture(root,file,logical,MaterialPath.EMISSIVE_ADDITIVE,
            ColorSpace.LINEAR_DATA,AlphaSemantic.STRAIGHT_OPACITY,Wrap.CLAMP);
    }
    public static void main(String[] args) throws Exception {
        Path root=Paths.get(args[0]);
        Resource texture=texture(root,"texture.png","test.texture"), mask=SolumVfxProjectResources.maskView(texture);
        check(texture.width==32&&texture.height==16,"dimensions");
        check(texture.mipRequest==MipRequest.AVERAGE&&mask.mipRequest==MipRequest.AVERAGE,
            "project PNG metadata disagrees with existing generated-mip upload profile");
        check(texture.id.equals(texture(root,"texture.png","test.texture").id),"nonstable ID");
        Resource srgb=SolumVfxProjectResources.texture(root,"texture.png","test.texture",
            MaterialPath.EMISSIVE_ADDITIVE,ColorSpace.SRGB_COLOR,AlphaSemantic.STRAIGHT_OPACITY,Wrap.CLAMP);
        check(!texture.id.equals(srgb.id),"colour interpretation aliases stale cache ID");
        reject(()->SolumVfxProjectResources.texture(root,"texture.png","data",MaterialPath.NONE,
            ColorSpace.SRGB_COLOR,AlphaSemantic.DATA_MASK,Wrap.CLAMP),"SEMANTICS_UNSUPPORTED");
        reject(()->texture(root,"texture.png","bad id"),"LOGICAL_ID_INVALID");
        reject(()->texture(root,root.resolve("texture.png").toString(),"absolute"),"PATH_INVALID");
        reject(()->texture(root,"../outside.png","escape"),"PATH_ESCAPE");
        reject(()->texture(root,"linked.png","symlink"),"PATH_ESCAPE");
        reject(()->texture(root,"corrupt.png","corrupt"),"PNG_CRC");
        reject(()->texture(root,"huge.png","huge"),"PNG_PIXEL_LIMIT");
        reject(()->texture(root,"deep.png","deep"),"PNG_FORMAT_UNSUPPORTED");
        reject(()->texture(root,"truncated.png","truncated"),"PNG_CHUNK");
        Resource full=texture(root,"full_uncompressed.png","full");
        check(full.width==2048&&full.height==2048&&full.byteLength>16*1024*1024,
            "valid full-budget raw PNG container was rejected or changed");
        check(SolumVfxProjectResources.MAX_DECODED_BYTES==16L*1024*1024,
            "decoded pixel budget was accidentally relaxed");
        reject(()->texture(root,"pixel_over.png","pixels"),"PNG_PIXEL_LIMIT");
        reject(()->texture(root,"file_over.png","file"),"FILE_SIZE_LIMIT");
        Resource mesh=SolumVfxProjectResources.mesh(root,"triangle.svxm","triangle",3,3,MeshCoordinateBasis.SOLUM_Y_UP);
        check(mesh.vertexCount==3&&mesh.indexCount==3,"mesh header");
        reject(()->SolumVfxProjectResources.mesh(root,"triangle.svxm","wrong",4,3,MeshCoordinateBasis.SOLUM_Y_UP),"header_contract_mismatch");
        Set<String> fields=new HashSet<>();
        for(Field field:Resource.class.getDeclaredFields())if(!Modifier.isStatic(field.getModifiers()))fields.add(field.getName());
        check(fields.equals(new HashSet<>(Arrays.asList(("id type packagedPath executable revision materialPath colorSpace alphaSemantic wrap width height byteLength sha256 vertexCount indexCount meshCoordinateBasis sampleChannels mipRequest projectFile").split(" ")))),"resource manifest field inventory changed");
        Path manifest=root.resolve("resources.svfxpack");
        String provenance="Authoring fixture: local PNG + SVXMESH2; tool=v1\nNo donor inference.";
        SolumVfxResourceManifest.save(root,manifest,new Resource[]{mask,mesh,texture},provenance);
        String wire=SolumVfxDocumentFile.read(manifest);
        check(!wire.contains(root.toString()),"absolute project path serialized");
        SolumVfxResourceManifest.Pack restored=SolumVfxResourceManifest.load(root,manifest);
        check(restored.provenance.equals(provenance),"provenance lost");
        Resource[] restoredResources=restored.resources();
        check(restoredResources.length==3&&restoredResources[0].id.equals(mask.id)
            &&restoredResources[1].id.equals(mesh.id)&&restoredResources[2].id.equals(texture.id),"manifest resource order/IDs lost");
        restoredResources[0]=null;
        check(restored.resources()[0]!=null,"pack exposes mutable array");
        check(find(texture.id)==null,"opening manifest published catalog");
        reject(()->SolumVfxResourceManifest.decode(root,wire+"extra\t1\n"),"TRAILING_FIELDS");
        reject(()->SolumVfxResourceManifest.decode(root,wire.replace("project-resources/v1","project-resources/v2")),"SCHEMA_UNSUPPORTED");
        reject(()->SolumVfxResourceManifest.decode(root,wire.replaceFirst("resource.2.width\\t32","resource.2.width\t33")),"METADATA_MISMATCH");
        reject(()->SolumVfxResourceManifest.decode(root,wire.replaceFirst("resource.2.sha256\\t[0-9a-f]+","resource.2.sha256\t0000000000000000000000000000000000000000000000000000000000000000")),"METADATA_MISMATCH");
        reject(()->SolumVfxResourceManifest.save(root,manifest,new Resource[]{mask},provenance),"MASK_PARENT_MISSING");
        check(wire.equals(SolumVfxDocumentFile.read(manifest)),"failed manifest save destroyed previous file");
        reject(()->SolumVfxProjectResources.activate(new Resource[0]),"RESOURCE_COUNT");
        reject(()->SolumVfxProjectResources.activate(new Resource[]{texture,texture}),"duplicate_id");
        check(find(texture.id)==null,"rejected activation partially published");
        byte[] original=Files.readAllBytes(root.resolve("texture.png"));
        Files.write(root.resolve("texture.png"),new byte[]{1,2,3});
        reject(()->SolumVfxProjectResources.activate(new Resource[]{texture,mask}),"PAYLOAD_CHANGED");
        check(find(texture.id)==null,"changed activation published");
        Files.write(root.resolve("texture.png"),original);
        AutoCloseable scope=restored.activate();
        try {
            check(find(texture.id)!=null&&find(mesh.id)!=null,"catalog publication");
            check(defaultMaskId(texture.id).equals(mask.id),"project mask view not resolved");
            check(Arrays.equals(original,SolumVfxProjectResources.readVerified(texture)),"verified payload");
            SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
            SolumVfxSystem system=new SolumVfxSystem("project.system",1,
                new SolumVfxSystem.Layer[]{SolumVfxSystem.authoringLayer("project.layer")},"capability");
            check(api.apply(SolumVfxRecipe.heroProjectile().withSystem(system)),"seed "+api.status());
            check(api.setLayerTexture("project.layer",texture.id,4,2),"project texture compiler "+api.status());
            check(api.recipe().system.layers[0].maskResourceId.equals(mask.id),"mask silently omitted");
            check(api.setLayerTexture("project.layer",texture.id,3,2),"normalized fractional cell grid "+api.status());
            long revision=api.documentRevision(); String document=api.exportDocument();
            check(!api.setLayerTexture("project.layer",texture.id,0,2),"clamped invalid grid");
            check(api.documentRevision()==revision&&document.equals(api.exportDocument()),"grid reject mutated state");
            Path saved=root.resolve("effect.svfx");
            check(api.saveToFile(saved,revision),"save project");
            SolumVfxAuthoringApi reopened=new SolumVfxAuthoringApi();
            check(reopened.loadFromFile(saved,reopened.documentRevision()),"reopen active project "+reopened.status());
            check(document.equals(reopened.exportDocument()),"resource references lost");
            Files.write(root.resolve("texture.png"),new byte[]{9,8,7});
            reject(()->SolumVfxProjectResources.readVerified(texture),"PAYLOAD_CHANGED");
            Files.write(root.resolve("texture.png"),original);
        } finally { scope.close(); }
        scope.close();
        check(find(texture.id)==null&&find(mask.id)==null&&find(mesh.id)==null,"scope leak");
        SolumVfxAuthoringApi missing=new SolumVfxAuthoringApi();
        check(!missing.loadFromFile(root.resolve("effect.svfx"),missing.documentRevision()),"missing resource fallback accepted");
        System.out.println("VFX_PROJECT_RESOURCES=PASS PNG_MESH_HASH_PATH_COLOR_GRID_CATALOG_REOPEN=PASS GPU=NOT_RUN");
    }
}
'''


class ProjectResourcesTest(unittest.TestCase):
    def test_preparation_and_activation(self):
        with tempfile.TemporaryDirectory(prefix='solum-vfx-project-') as temporary:
            base = pathlib.Path(temporary)
            root = base / 'project'
            root.mkdir()
            image = png()
            (root / 'texture.png').write_bytes(image)
            (base / 'outside.png').write_bytes(image)
            (root / 'linked.png').symlink_to(base / 'outside.png')
            corrupt = bytearray(image)
            corrupt[45] ^= 1
            (root / 'corrupt.png').write_bytes(corrupt)
            (root / 'huge.png').write_bytes(png(4096, 4096))
            (root / 'deep.png').write_bytes(png(depth=16))
            (root / 'truncated.png').write_bytes(image[:-3])
            def chunk(kind,data):
                return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
            raw=(b'\0'+bytes([64,128,192,200])*2048)*2048
            large=(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',2048,2048,8,6,0,0,0))
                   +chunk(b'IDAT',zlib.compress(raw,level=0))+chunk(b'IEND',b''))
            self.assertGreater(len(large),16*1024*1024)
            self.assertLessEqual(len(large),16*1024*1024+64*1024)
            (root/'full_uncompressed.png').write_bytes(large)
            del raw,large
            (root/'pixel_over.png').write_bytes(png(4096,1025))
            with (root/'file_over.png').open('wb') as oversized:
                oversized.truncate(16*1024*1024+64*1024+1)
            vertices = (0,0,0, 0,0, 0,1,0, 1,0,0, .9,0, 0,1,0, 0,0,1, 0,.9, 0,1,0)
            mesh = b'SVXMESH2' + struct.pack('<4I', 2, 3, 3, 8) + struct.pack('<24f', *vertices) + struct.pack('<3H', 0,1,2)
            (root / 'triangle.svxm').write_bytes(mesh)
            harness = base / 'ProjectResourcesProof.java'
            harness.write_text(HARNESS)
            subprocess.run(['javac', '-J-Xmx256m', '-sourcepath', str(ROOT / 'apps/engine/src/main/java'),
                            '-d', temporary, str(harness)], check=True)
            subprocess.run(['java', '-Xmx128m', '-cp', temporary,
                            'com.solum.engine.vfx.ProjectResourcesProof', str(root)], check=True)


if __name__ == '__main__':
    unittest.main()
