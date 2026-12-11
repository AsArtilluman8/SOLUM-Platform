package com.solum.engine.vfx;

import com.google.android.filament.Engine;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.Texture;
import com.google.android.filament.TextureSampler;
import com.google.android.filament.gltfio.MaterialProvider;
import com.google.android.filament.gltfio.UbershaderProvider;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** gltfio MaterialProvider for Lugh interior light (docs/research/LUGH_INTERIOR_LIGHT_PLAN.md).
 *
 * Lit opaque/masked metallic-roughness materials get solum_lugh_lit_{opaque,masked} (the gltfio base ubershader plus
 * the Lugh hooks, tools/lugh/make_lugh_material.py); every other material keeps the standard gltfio ubershader. The
 * rule is generic, read from the glTF itself: blend, unlit, spec-gloss, transmission, sheen, ior, volume, clear coat
 * and any material extension other than KHR_materials_emissive_strength stay standard. Setup mirrors
 * UbershaderProvider::createMaterialInstance (Filament 1.71.4) so the ResourceLoader binds textures and factors the
 * same way. The probe atlases come from the Lugh modules (SolumLughProbeVolume.h / SolumLughReflectionProbes.h),
 * exported as half floats into SOLUM_LUGH_DIR: irr.f16, dep.f16, refl.f16, meta.txt.
 * SOLUM_LUGH_MODE=off keeps the Lugh material bound with lughEnabled = 0 (same shader path, standard IBL): the A/B. */
public final class LughProvider implements MaterialProvider {
    private static final int MAX_REFL = 64;   // == LUGH_MAX_REFL in the material
    private final Engine engine;
    private final UbershaderProvider source;
    private final Material opaque, masked;
    private final Texture irradiance, depth, reflection, dummy;
    private final TextureSampler linear = new TextureSampler(TextureSampler.MinFilter.LINEAR,
            TextureSampler.MagFilter.LINEAR, TextureSampler.WrapMode.CLAMP_TO_EDGE);
    private final TextureSampler plain = new TextureSampler();
    private final float[] volumeLo = new float[4], volumeDims = new float[4], atlasInv = new float[4], reflInfo = new float[4];
    private final float[] reflAtlasInv = new float[2];
    private final float[] centre, bmin, bmax;
    private final int reflCount;
    private final boolean enabled;
    private final Set<String> standardLabels = new HashSet<>();
    private final List<MaterialInstance> lughInstances = new ArrayList<>();
    private int standardCount;
    private boolean extensionsRead, destroyed;
    private static final float[] IDENTITY = {1, 0, 0, 0, 1, 0, 0, 0, 1};

    public LughProvider(Engine engine, String dir) throws IOException {
        this.engine = engine;
        String mode = System.getenv("SOLUM_LUGH_MODE");
        if (mode != null && !mode.equals("on") && !mode.equals("off")) throw new IllegalArgumentException("LUGH_MODE");
        enabled = mode == null || mode.equals("on");
        source = new UbershaderProvider(engine);
        System.out.println("LUGH_STEP materials"); System.out.flush();
        opaque = material(dir + "/solum_lugh_lit_opaque.filamat");
        masked = material(dir + "/solum_lugh_lit_masked.filamat");
        System.out.println("LUGH_STEP textures"); System.out.flush();
        irradiance = halfTexture(dir + "/irr.f16", 4, Texture.InternalFormat.RGBA16F, Texture.Format.RGBA);
        depth = halfTexture(dir + "/dep.f16", 2, Texture.InternalFormat.RG16F, Texture.Format.RG);
        reflection = halfTexture(dir + "/refl.f16", 4, Texture.InternalFormat.RGBA16F, Texture.Format.RGBA);
        System.out.println("LUGH_STEP atlases_ok"); System.out.flush();
        dummy = new Texture.Builder().width(1).height(1).levels(1).sampler(Texture.Sampler.SAMPLER_2D)
            .format(Texture.InternalFormat.RGBA8).build(engine);
        ByteBuffer white = ByteBuffer.allocateDirect(4); white.putInt(-1).flip();
        dummy.setImage(engine, 0, new Texture.PixelBufferDescriptor(white, Texture.Format.RGBA, Texture.Type.UBYTE));

        List<String> lines = Files.readAllLines(Paths.get(dir + "/meta.txt"));
        float[] l0 = row(lines.get(0), 4), l1 = row(lines.get(1), 4), l2 = row(lines.get(2), 4), l3 = row(lines.get(3), 5);
        System.arraycopy(l0, 0, volumeLo, 0, 4);
        System.arraycopy(l1, 0, volumeDims, 0, 4);
        atlasInv[0] = 1 / l2[0]; atlasInv[1] = 1 / l2[1]; atlasInv[2] = 1 / l2[2]; atlasInv[3] = 1 / l2[3];
        if (l2[0] != irradiance.getWidth(0) || l2[1] != irradiance.getHeight(0)
                || l2[2] != depth.getWidth(0) || l2[3] != depth.getHeight(0)
                || l3[3] != reflection.getWidth(0) || l3[4] != reflection.getHeight(0))
            throw new IllegalStateException("LUGH_META_ATLAS_MISMATCH");
        reflCount = (int) l3[0];
        if (reflCount < 1 || reflCount > MAX_REFL || lines.size() != 4 + reflCount)
            throw new IllegalStateException("LUGH_REFLECTION_PROBE_COUNT " + reflCount);
        reflInfo[0] = reflCount; reflInfo[1] = l3[1]; reflInfo[2] = l3[2];
        reflAtlasInv[0] = 1 / l3[3]; reflAtlasInv[1] = 1 / l3[4];
        centre = new float[4 * reflCount]; bmin = new float[4 * reflCount]; bmax = new float[4 * reflCount];
        for (int i = 0; i < reflCount; i++) {
            float[] p = row(lines.get(4 + i), 9);
            for (int a = 0; a < 3; a++) { centre[4*i+a] = p[a]; bmin[4*i+a] = p[3+a]; bmax[4*i+a] = p[6+a]; }
        }
    }

    private static float[] row(String line, int n) {
        String[] v = line.trim().split("\\s+");
        if (v.length != n) throw new IllegalStateException("LUGH_META_SHAPE");
        float[] r = new float[n];
        for (int i = 0; i < n; i++) {
            r[i] = Float.parseFloat(v[i]);
            if (!Float.isFinite(r[i])) throw new IllegalStateException("LUGH_META_NONFINITE");
        }
        return r;
    }

    private static ByteBuffer read(String path) throws IOException {
        try (FileChannel in = FileChannel.open(Paths.get(path), StandardOpenOption.READ)) {
            ByteBuffer b = ByteBuffer.allocateDirect((int) in.size()).order(ByteOrder.LITTLE_ENDIAN);
            while (b.hasRemaining()) if (in.read(b) <= 0) throw new IOException("LUGH_TRUNCATED " + path);
            b.flip();
            return b;
        }
    }

    private Material material(String path) throws IOException {
        ByteBuffer b = read(path);
        return new Material.Builder().payload(b, b.remaining()).build(engine);
    }

    private Texture halfTexture(String path, int channels, Texture.InternalFormat internal, Texture.Format format)
            throws IOException {
        ByteBuffer b = read(path);
        int w = b.getInt(0), h = b.getInt(4), c = b.getInt(8);
        if (c != channels || w < 1 || h < 1 || w > 8192 || h > 8192 || b.remaining() != 12 + w * h * c * 2)
            throw new IllegalStateException("LUGH_ATLAS_SHAPE " + path);
        b.position(12);
        ByteBuffer pixels = b.slice();
        Texture t = new Texture.Builder().width(w).height(h).levels(1).sampler(Texture.Sampler.SAMPLER_2D)
            .format(internal).build(engine);
        t.setImage(engine, 0, new Texture.PixelBufferDescriptor(pixels, format, Texture.Type.HALF));
        return t;
    }

    /** Lists materials that must keep the standard ubershader: any material extension Lugh's base template does not
     * implement (KHR_materials_specular, clearcoat, sheen, ...). Reads the GLB JSON chunk; the buffer is unchanged. */
    public void readGltfExtensions(ByteBuffer glb) throws org.json.JSONException {
        ByteBuffer b = glb.duplicate().order(ByteOrder.LITTLE_ENDIAN);
        if (b.getInt(0) != 0x46546C67 || b.getInt(16) != 0x4E4F534A) throw new IllegalStateException("LUGH_GLB_HEADER");
        int n = b.getInt(12);
        byte[] json = new byte[n];
        b.position(20); b.get(json);
        org.json.JSONArray mats = new org.json.JSONObject(new String(json, StandardCharsets.UTF_8)).optJSONArray("materials");
        for (int i = 0; mats != null && i < mats.length(); i++) {
            org.json.JSONObject m = mats.getJSONObject(i);
            org.json.JSONObject ext = m.optJSONObject("extensions");
            if (ext == null) continue;
            java.util.Iterator<String> keys = ext.keys();
            while (keys.hasNext()) {
                String k = keys.next();
                if (k.equals("KHR_materials_emissive_strength")) continue;
                if (k.equals("KHR_materials_specular")) {
                    // gltfio's Java MaterialKey has no hasSpecular: through ANY Java provider the native loader still
                    // sets specularStrength/specularColorFactor, so the Lugh material carries those factors. Specular
                    // textures would need 2 more samplers (8-sampler limit): refuse visibly instead of dropping them.
                    org.json.JSONObject sp = ext.getJSONObject(k);
                    if (sp.has("specularTexture") || sp.has("specularColorTexture"))
                        throw new IllegalStateException("LUGH_KHR_SPECULAR_TEXTURE_UNSUPPORTED " + m.optString("name", ""));
                    continue;
                }
                standardLabels.add(m.optString("name", "")); break;
            }
        }
        extensionsRead = true;
    }

    private Material select(MaterialKey key, String label) {
        if (destroyed) throw new IllegalStateException("LUGH_PROVIDER_DESTROYED");
        if (!extensionsRead) throw new IllegalStateException("LUGH_GLTF_EXTENSIONS_NOT_READ");
        if (key.unlit || key.useSpecularGlossiness || key.alphaMode == 2 || key.hasTransmission || key.hasSheen
                || key.hasIOR || key.hasVolumeThicknessTexture || key.hasClearCoat || key.hasClearCoatTexture
                || key.hasClearCoatRoughnessTexture || key.hasClearCoatNormalTexture || standardLabels.contains(label))
            return null;
        return key.alphaMode == 1 ? masked : opaque;
    }

    private static int uv(int[] map, int index, boolean present) {
        if (!present) return -1;
        if (index < 0 || index >= map.length || map[index] < 1 || map[index] > 2)
            throw new IllegalArgumentException("LUGH_UV_MAPPING");
        return map[index] - 1;
    }

    @Override public MaterialInstance createMaterialInstance(MaterialKey key, int[] uvmap, String label, String extras) {
        key.constrainMaterial(uvmap);
        Material material = select(key, label);
        System.out.println("LUGH_STEP mi " + (lughInstances.size() + standardCount) + " " + (material != null) + " " + key.alphaMode + " " + key.doubleSided + " " + label); System.out.flush();
        if (material == null) { standardCount++; return source.createMaterialInstance(key, uvmap, label, extras); }
        MaterialInstance mi = material.createInstance(label);
        if (lughInstances.isEmpty()) { System.out.println("LUGH_STEP first_instance " + label); System.out.flush(); }
        try {
            mi.setParameter("baseColorIndex", uv(uvmap, key.baseColorUV, key.hasBaseColorTexture));
            mi.setParameter("normalIndex", uv(uvmap, key.normalUV, key.hasNormalTexture));
            mi.setParameter("metallicRoughnessIndex", uv(uvmap, key.metallicRoughnessUV, key.hasMetallicRoughnessTexture));
            mi.setParameter("aoIndex", uv(uvmap, key.aoUV, key.hasOcclusionTexture));
            mi.setParameter("emissiveIndex", uv(uvmap, key.emissiveUV, key.hasEmissiveTexture));
            mi.setDoubleSided(key.doubleSided);
            mi.setCullingMode(key.doubleSided ? Material.CullingMode.NONE : Material.CullingMode.BACK);
            mi.setTransparencyMode(key.doubleSided ? Material.TransparencyMode.TWO_PASSES_TWO_SIDES
                    : Material.TransparencyMode.DEFAULT);
            for (String n : new String[]{"baseColor", "metallicRoughness", "normal", "occlusion", "emissive",
                    "clearCoat", "clearCoatRoughness", "clearCoatNormal"})
                mi.setParameter(n + "UvMatrix", MaterialInstance.FloatElement.MAT3, IDENTITY, 0, 1);
            for (String n : new String[]{"clearCoatIndex", "clearCoatRoughnessIndex", "clearCoatNormalIndex"})
                mi.setParameter(n, -1);
            // the ResourceLoader replaces these with the glTF textures that exist
            for (String n : new String[]{"baseColorMap", "metallicRoughnessMap", "normalMap", "occlusionMap", "emissiveMap"})
                mi.setParameter(n, dummy, plain);
            if (lughInstances.isEmpty()) { System.out.println("LUGH_STEP base_params_ok"); System.out.flush(); }
            mi.setParameter("specularStrength", 1f);            // KHR_materials_specular defaults
            mi.setParameter("specularColorFactor", 1f, 1f, 1f);
            mi.setParameter("lughEnabled", enabled ? 1f : 0f);
            mi.setParameter("lughIrradiance", irradiance, linear);
            mi.setParameter("lughDepth", depth, linear);
            mi.setParameter("lughReflection", reflection, linear);
            mi.setParameter("lughVolumeLo", volumeLo[0], volumeLo[1], volumeLo[2], volumeLo[3]);
            mi.setParameter("lughVolumeDims", volumeDims[0], volumeDims[1], volumeDims[2], volumeDims[3]);
            mi.setParameter("lughAtlasInv", atlasInv[0], atlasInv[1], atlasInv[2], atlasInv[3]);
            mi.setParameter("lughReflInfo", reflInfo[0], reflInfo[1], reflInfo[2], reflInfo[3]);
            mi.setParameter("lughReflAtlasInv", reflAtlasInv[0], reflAtlasInv[1]);
            mi.setParameter("lughReflCentre", MaterialInstance.FloatElement.FLOAT4, centre, 0, reflCount);
            mi.setParameter("lughReflMin", MaterialInstance.FloatElement.FLOAT4, bmin, 0, reflCount);
            mi.setParameter("lughReflMax", MaterialInstance.FloatElement.FLOAT4, bmax, 0, reflCount);
            if (lughInstances.isEmpty()) { System.out.println("LUGH_STEP lugh_params_ok"); System.out.flush(); }
            lughInstances.add(mi);
            return mi;
        } catch (RuntimeException e) { engine.destroyMaterialInstance(mi); throw e; }
    }

    @Override public Material getMaterial(MaterialKey key, int[] uvmap, String label) {
        key.constrainMaterial(uvmap);
        Material m = select(key, label);
        return m == null ? source.getMaterial(key, uvmap, label) : m;
    }

    public String receipt() {
        return "LUGH_PROVIDER enabled=" + enabled + " lugh_instances=" + lughInstances.size()
            + " standard_instances=" + standardCount + " standard_labels_by_extension=" + standardLabels.size()
            + " irr=" + irradiance.getWidth(0) + "x" + irradiance.getHeight(0)
            + " depth=" + depth.getWidth(0) + "x" + depth.getHeight(0)
            + " refl=" + reflection.getWidth(0) + "x" + reflection.getHeight(0) + " refl_probes=" + reflCount
            + " volume=" + (int) volumeDims[0] + "x" + (int) volumeDims[1] + "x" + (int) volumeDims[2]
            + " spacing=" + volumeLo[3];
    }

    @Override public Material[] getMaterials() {
        Material[] s = source.getMaterials();
        Material[] r = new Material[s.length + 2];
        System.arraycopy(s, 0, r, 0, s.length);
        r[s.length] = opaque; r[s.length + 1] = masked;
        return r;
    }
    @Override public boolean needsDummyData(int attribute) { return source.needsDummyData(attribute); }
    @Override public void destroyMaterials() {
        source.destroyMaterials();
        if (!destroyed) { engine.destroyMaterial(opaque); engine.destroyMaterial(masked); }
        lughInstances.clear();
    }
    @Override public void destroy() {
        if (destroyed) return;
        destroyed = true;
        source.destroy();
        engine.destroyTexture(irradiance); engine.destroyTexture(depth); engine.destroyTexture(reflection);
        engine.destroyTexture(dummy);
    }
}
