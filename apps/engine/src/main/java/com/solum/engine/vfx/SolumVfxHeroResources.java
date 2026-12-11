package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.security.MessageDigest;

/** Hash-gated packaged resources for the SOLUM-original Hero effect. */
final class SolumVfxHeroResources {
    static final String MANIFEST = "env/p63/vfx/hero/hero_resource_manifest.json";

    /** Texture channels are shader data, not Android Canvas compositing data.
     * In particular an opacity/noise PNG may have useful RGB with A=0.
     * Keep straight channels; the material owns any blending premultiplication.
     * This is a cold resource load, shared by both existing presenters. */
    static Bitmap decodeTextureBitmap(byte[] encoded, String resourceId) {
        boolean trace="1".equals(System.getenv("SOLUM_VFX_TEXTURE_DECODE_RECEIPTS"));
        String previous=null;
        if(trace) {
            Bitmap old=BitmapFactory.decodeByteArray(encoded,0,encoded.length);
            if(old!=null) {
                try {previous=texturePixelSignature(old);}
                finally {old.recycle();}
            }
        }
        BitmapFactory.Options options=new BitmapFactory.Options();
        options.inPremultiplied=false;
        Bitmap bitmap=BitmapFactory.decodeByteArray(encoded,0,encoded.length,options);
        if(trace && bitmap!=null) {
            System.out.println("VFX_TEXTURE_DECODE OWNER=SolumVfxHeroResources.decodeTextureBitmap"
                +" RESOURCE="+resourceId+" DEFAULT="+previous+" STRAIGHT="+texturePixelSignature(bitmap)
                +" PREMULTIPLIED="+bitmap.isPremultiplied()+" BOUNDARY=ANDROID_DECODE_BEFORE_GPU_UPLOAD");
        }
        return bitmap;
    }

    private static String texturePixelSignature(Bitmap bitmap) {
        StringBuilder result=new StringBuilder();
        for(int y=0;y<3;y++)for(int x=0;x<3;x++) {
            if(result.length()!=0)result.append(',');
            result.append(Integer.toHexString(bitmap.getPixel(
                x==0?0:x==1?bitmap.getWidth()/2:bitmap.getWidth()-1,
                y==0?0:y==1?bitmap.getHeight()/2:bitmap.getHeight()-1)));
        }
        return result.toString();
    }

    final byte[] material;
    final byte[] atlas;
    final byte[] smokeMaterial;
    final byte[] litSmokeMaterial;
    final byte[] decalMaterial;
    final byte[] smokeAtlas;
    final String proof;

    SolumVfxHeroResources(AssetManager assets) throws Exception {
        if (assets == null) throw new IllegalArgumentException("hero_assets_missing");
        JSONObject root = new JSONObject(new String(read(assets, MANIFEST), "UTF-8"));
        if (!"solum.vfx.hero.resources/v1".equals(root.optString("schema"))) {
            throw new IllegalArgumentException("hero_manifest_schema_mismatch");
        }
        if (!SolumVfxRecipe.HERO_ID.equals(root.optString("systemId"))) {
            throw new IllegalArgumentException("hero_manifest_system_mismatch");
        }
        if (!SolumFilamentVfxBackend.BACKEND_ID.equals(root.optString("backend"))) {
            throw new IllegalArgumentException("hero_manifest_backend_mismatch");
        }
        JSONArray artifacts = root.getJSONArray("artifacts");
        byte[] materialBytes = null;
        byte[] atlasBytes = null;
        byte[] smokeMaterialBytes = null;
        byte[] litSmokeMaterialBytes = null;
        byte[] smokeAtlasBytes = null;
        byte[] decalMaterialBytes = null;
        StringBuilder combined = new StringBuilder();
        for (int index = 0; index < artifacts.length(); index++) {
            JSONObject artifact = artifacts.getJSONObject(index);
            String path = artifact.getString("path");
            String role = artifact.getString("role");
            byte[] payload = read(assets, path);
            String actual = sha256(payload);
            if (payload.length != artifact.getInt("bytes")
                    || !actual.equals(artifact.getString("sha256"))) {
                throw new IllegalArgumentException("hero_artifact_hash_mismatch_" + role);
            }
            combined.append(role).append(':').append(actual).append(';');
            if ("FILAMENT_MATERIAL".equals(role)) materialBytes = payload;
            if ("TEXTURE_ATLAS".equals(role)) atlasBytes = payload;
            if ("SMOKE_FILAMENT_MATERIAL".equals(role)) smokeMaterialBytes = payload;
            if ("LIT_SMOKE_FILAMENT_MATERIAL".equals(role)) litSmokeMaterialBytes = payload;
            if ("SMOKE_TEXTURE_ATLAS".equals(role)) smokeAtlasBytes = payload;
            if ("DECAL_FILAMENT_MATERIAL".equals(role)) decalMaterialBytes = payload;
        }
        if (materialBytes == null || atlasBytes == null
                || smokeMaterialBytes == null || litSmokeMaterialBytes == null
                || smokeAtlasBytes == null) {
            throw new IllegalArgumentException("hero_artifacts_incomplete");
        }
        material = materialBytes;
        atlas = atlasBytes;
        smokeMaterial = smokeMaterialBytes;
        litSmokeMaterial = litSmokeMaterialBytes;
        smokeAtlas = smokeAtlasBytes;
        decalMaterial = decalMaterialBytes;
        proof = sha256(combined.toString().getBytes("UTF-8"));
    }

    static byte[] readVerified(
            AssetManager assets, SolumVfxResourceCatalog.Resource descriptor) throws Exception {
        boolean texture = descriptor != null && descriptor.isTexturePayload()
            && descriptor.width > 0 && descriptor.height > 0;
        boolean mesh = descriptor != null && descriptor.type == SolumVfxResourceCatalog.Type.MESH
            && descriptor.vertexCount > 0 && descriptor.indexCount > 0;
        boolean material = descriptor != null
            && descriptor.type == SolumVfxResourceCatalog.Type.MATERIAL
            && descriptor.materialPath == SolumVfxResourceCatalog.MaterialPath.PREPARED_SOURCE;
        if (assets == null || descriptor == null || (!texture && !mesh && !material)
                || !descriptor.executable
                || descriptor.byteLength <= 0 || descriptor.sha256.length() != 64) {
            throw new IllegalArgumentException("vfx_resource_descriptor_invalid");
        }
        byte[] payload;
        // Imported payload size is already part of the signed resource
        // contract. Avoid growing and then duplicating a large atlas buffer.
        if (descriptor.projectFile != null) return SolumVfxProjectResources.readVerified(descriptor);
        try (InputStream input=assets.open(descriptor.packagedPath)) {
            payload=new byte[descriptor.byteLength];
            int at=0;
            while(at<payload.length) {
                int count=input.read(payload,at,payload.length-at);
                if(count<=0)throw new IllegalArgumentException("vfx_resource_length_short_"+descriptor.id);
                at+=count;
            }
            if(input.read()!=-1)
                throw new IllegalArgumentException("vfx_resource_length_long_"+descriptor.id);
        }
        String actual = sha256(payload);
        if (payload.length != descriptor.byteLength || !actual.equals(descriptor.sha256)) {
            throw new IllegalArgumentException(
                "vfx_resource_identity_mismatch_" + descriptor.id);
        }
        return payload;
    }

    private static byte[] read(AssetManager assets, String path) throws Exception {
        InputStream input = assets.open(path);
        try {
            ByteArrayOutputStream output = new ByteArrayOutputStream();
            byte[] buffer = new byte[16 * 1024];
            int count;
            while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
            return output.toByteArray();
        } finally {
            input.close();
        }
    }

    private static String sha256(byte[] bytes) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(bytes);
        StringBuilder value = new StringBuilder(64);
        for (byte item : digest) value.append(String.format("%02x", item & 0xff));
        return value.toString();
    }
}
