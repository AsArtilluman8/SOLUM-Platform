package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import org.json.JSONObject;

/** Real Android loader/bitmap/mesh proof. No Engine, renderer, animation or GPU run. */
public final class SolumVfxAuthoringResourceProof {
    private static void require(boolean value,String reason) {
        if(!value)throw new IllegalStateException(reason);
    }

    public static void main(String[] args) throws Exception {
        if(args.length!=1)throw new IllegalArgumentException("PROJECT_ROOT_REQUIRED");
        Path root=Paths.get(args[0]);
        JSONObject receipt=new JSONObject().put("owner","SolumVfxAuthoringResourceProof")
            .put("status","STARTED").put("gpu_executed",false).put("visual_verdict","NOT_RUN");
        Path output=root.resolve("android_resource_receipt.json");
        try {
            AssetManager assets=AssetManager.class.getDeclaredConstructor().newInstance();
            SolumVfxResourceCatalog.Resource texture=SolumVfxProjectResources.texture(root,"fixture.png","android.fixture",
                SolumVfxResourceCatalog.MaterialPath.EMISSIVE_ADDITIVE,
                SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA,
                SolumVfxResourceCatalog.AlphaSemantic.STRAIGHT_OPACITY,SolumVfxResourceCatalog.Wrap.CLAMP);
            SolumVfxResourceCatalog.Resource mask=SolumVfxProjectResources.maskView(texture);
            SolumVfxResourceCatalog.Resource mesh=SolumVfxProjectResources.mesh(root,"fixture.svxm","android.mesh",3,3,
                SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP);
            Path manifest=root.resolve("resources.svfxpack");
            SolumVfxResourceManifest.save(root,manifest,new SolumVfxResourceCatalog.Resource[]{texture,mask,mesh},
                "SOLUM original bounded Android loader fixture; PNG8 and SVXMESH2; no donor/parity claim");
            SolumVfxResourceManifest.Pack pack=SolumVfxResourceManifest.load(root,manifest);
            try(AutoCloseable scope=pack.activate()) {
                byte[] payload=SolumVfxHeroResources.readVerified(assets,texture);
                Bitmap bitmap=SolumVfxHeroResources.decodeTextureBitmap(payload,texture.id);
                require(bitmap!=null,"ANDROID_PNG_DECODE_FAILED");
                try {
                    require(bitmap.getWidth()==32&&bitmap.getHeight()==16,"ANDROID_PNG_DIMENSIONS");
                    int pixel=bitmap.getPixel(16,8);
                    require(pixel==0xc8ff8040,"ANDROID_STRAIGHT_CHANNELS_CHANGED:"+Integer.toHexString(pixel));
                    receipt.put("decoded_pixel_argb",Integer.toHexString(pixel));
                } finally {bitmap.recycle();}
                SolumVfxMeshTemplate template=SolumVfxMeshTemplate.load(assets,mesh);
                require(template.vertexCount==3&&template.indexCount==3&&template.indexed,"ANDROID_MESH_TEMPLATE_FAILED");
                SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
                SolumVfxSystem system=new SolumVfxSystem("android.fixture",1,
                    new SolumVfxSystem.Layer[]{SolumVfxSystem.authoringLayer("fixture.layer")},"capability");
                require(api.apply(SolumVfxRecipe.heroProjectile().withSystem(system)),api.status());
                require(api.setLayerTexture("fixture.layer",texture.id,4,2),api.status());
                String document=api.exportDocument();
                Path file=root.resolve("effect.svfx");
                require(api.saveToFile(file,api.documentRevision()),api.status());
                SolumVfxAuthoringApi reopened=new SolumVfxAuthoringApi();
                require(reopened.loadFromFile(file,reopened.documentRevision()),reopened.status());
                require(document.equals(reopened.exportDocument()),"ANDROID_DOCUMENT_ROUNDTRIP");
                receipt.put("texture_id",texture.id).put("texture_sha256",texture.sha256)
                    .put("mesh_id",mesh.id).put("mesh_sha256",mesh.sha256)
                    .put("source_document_roundtrip",true).put("mesh_template_decoded",true);
            }
            require(SolumVfxResourceCatalog.find(texture.id)==null,"ANDROID_CATALOG_SCOPE_LEAK");
            receipt.put("status","ANDROID_RESOURCE_AND_DOCUMENT_MECHANICS_PASS").put("catalog_restored",true);
        } catch(Throwable failure) {
            receipt.put("status","FAIL").put("OWNER","SolumVfxAuthoringResourceProof")
                .put("REASON_CODE",failure.getClass().getName()).put("INPUT_STATE","PNG8_MESH2_MANIFEST_DOCUMENT")
                .put("EXPECTED","EXACT_DECODE_AND_REOPEN").put("ACTUAL",String.valueOf(failure.getMessage()))
                .put("ACTION_TAKEN","NO_GPU_RUN_PRESERVE_CAUSE");
            failure.printStackTrace(System.err);
        } finally {
            Files.write(output,receipt.toString(2).getBytes(java.nio.charset.StandardCharsets.UTF_8));
        }
        System.out.println(receipt.toString());
        System.exit("FAIL".equals(receipt.getString("status"))?1:0);
    }
}
