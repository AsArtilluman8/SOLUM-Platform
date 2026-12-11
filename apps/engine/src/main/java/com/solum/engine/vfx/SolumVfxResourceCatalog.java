package com.solum.engine.vfx;

/**
 * Immutable capability descriptors consumed by the single Filament VFX backend.
 * IDs select data only; compiler/runtime admission is based on the declared contract.
 */
public final class SolumVfxResourceCatalog {
    public enum Type { TEXTURE, FLIPBOOK, MASK, MESH, RIBBON, MATERIAL }
    public enum MaterialPath { NONE, EMISSIVE_ADDITIVE, SOFT_DENSITY_ALPHA, PREPARED_SOURCE, AUTHORED_FUNCTION }
    public enum ColorSpace { LINEAR_DATA, SRGB_COLOR }
    public enum AlphaSemantic { NONE, STRAIGHT_OPACITY, PREMULTIPLIED_COLOR, DATA_MASK, RED_OPACITY }
    public enum Wrap { CLAMP, REPEAT }
    /** Logical sample channels are independent of storage precision/format. */
    public enum SampleChannels { IDENTITY, GRAY_RGB_ONE }
    /** Source intent, separate from pixel precision and effective device profile. */
    public enum MipRequest { UNKNOWN, NONE, FROM_GROUP, AVERAGE }
    /** Coordinate contract carried by imported mesh data; never inferred from an asset name. */
    public enum MeshCoordinateBasis { SOLUM_Y_UP, UE_Z_UP }

    public static final class Resource {
        public final String id;
        public final Type type;
        public final String packagedPath;
        public final boolean executable;
        public final long revision;
        public final MaterialPath materialPath;
        public final ColorSpace colorSpace;
        public final AlphaSemantic alphaSemantic;
        public final Wrap wrap;
        public final int width;
        public final int height;
        public final int byteLength;
        public final String sha256;
        public final int vertexCount;
        public final int indexCount;
        public final MeshCoordinateBasis meshCoordinateBasis;
        public final SampleChannels sampleChannels;
        public final MipRequest mipRequest;
        // Cold project-authoring location. Null keeps the existing packaged AssetManager path.
        final java.nio.file.Path projectFile;

        Resource(
                String id, Type type, String packagedPath, boolean executable, long revision,
                MaterialPath materialPath, ColorSpace colorSpace, AlphaSemantic alphaSemantic,
                Wrap wrap, int width, int height, int byteLength, String sha256,
                int vertexCount, int indexCount) {
            this(id, type, packagedPath, executable, revision, materialPath, colorSpace,
                alphaSemantic, wrap, width, height, byteLength, sha256, vertexCount,
                indexCount, MeshCoordinateBasis.SOLUM_Y_UP);
        }

        Resource(
                String id, Type type, String packagedPath, boolean executable, long revision,
                MaterialPath materialPath, ColorSpace colorSpace, AlphaSemantic alphaSemantic,
                Wrap wrap, int width, int height, int byteLength, String sha256,
                int vertexCount, int indexCount, MeshCoordinateBasis meshCoordinateBasis) {
            this(id,type,packagedPath,executable,revision,materialPath,colorSpace,alphaSemantic,
                wrap,width,height,byteLength,sha256,vertexCount,indexCount,meshCoordinateBasis,SampleChannels.IDENTITY);
        }

        Resource(
                String id, Type type, String packagedPath, boolean executable, long revision,
                MaterialPath materialPath, ColorSpace colorSpace, AlphaSemantic alphaSemantic,
                Wrap wrap, int width, int height, int byteLength, String sha256,
                int vertexCount, int indexCount, MeshCoordinateBasis meshCoordinateBasis,
                SampleChannels sampleChannels) {
            this(id,type,packagedPath,executable,revision,materialPath,colorSpace,alphaSemantic,
                wrap,width,height,byteLength,sha256,vertexCount,indexCount,meshCoordinateBasis,
                sampleChannels,MipRequest.UNKNOWN);
        }

        Resource(String id, Type type, String packagedPath, boolean executable, long revision,
                MaterialPath materialPath, ColorSpace colorSpace, AlphaSemantic alphaSemantic,
                Wrap wrap, int width, int height, int byteLength, String sha256,
                int vertexCount, int indexCount, MeshCoordinateBasis meshCoordinateBasis,
                SampleChannels sampleChannels, MipRequest mipRequest) {
            this(id,type,packagedPath,executable,revision,materialPath,colorSpace,alphaSemantic,
                wrap,width,height,byteLength,sha256,vertexCount,indexCount,meshCoordinateBasis,
                sampleChannels,mipRequest,null);
        }

        Resource(String id, Type type, String packagedPath, boolean executable, long revision,
                MaterialPath materialPath, ColorSpace colorSpace, AlphaSemantic alphaSemantic,
                Wrap wrap, int width, int height, int byteLength, String sha256,
                int vertexCount, int indexCount, MeshCoordinateBasis meshCoordinateBasis,
                SampleChannels sampleChannels, MipRequest mipRequest, java.nio.file.Path projectFile) {
            this.id = id;
            this.type = type;
            this.packagedPath = packagedPath;
            this.executable = executable;
            this.revision = Math.max(1L, revision);
            this.materialPath = materialPath == null ? MaterialPath.NONE : materialPath;
            this.colorSpace = colorSpace == null ? ColorSpace.LINEAR_DATA : colorSpace;
            this.alphaSemantic = alphaSemantic == null ? AlphaSemantic.NONE : alphaSemantic;
            this.wrap = wrap == null ? Wrap.CLAMP : wrap;
            this.width = Math.max(0, width);
            this.height = Math.max(0, height);
            this.byteLength = Math.max(0, byteLength);
            this.sha256 = sha256 == null ? "" : sha256;
            this.vertexCount = Math.max(0, vertexCount);
            this.indexCount = Math.max(0, indexCount);
            this.meshCoordinateBasis = meshCoordinateBasis == null
                ? MeshCoordinateBasis.SOLUM_Y_UP : meshCoordinateBasis;
            this.sampleChannels = sampleChannels == null ? SampleChannels.IDENTITY : sampleChannels;
            this.mipRequest = mipRequest == null ? MipRequest.UNKNOWN : mipRequest;
            this.projectFile = projectFile;
            if (this.sampleChannels != SampleChannels.IDENTITY
                    && (!isTexturePayload() || this.colorSpace != ColorSpace.LINEAR_DATA))
                throw new IllegalArgumentException("vfx_texture_sample_channels_incompatible_"+id);
        }

        public boolean isTexturePayload() {
            return type == Type.TEXTURE || type == Type.FLIPBOOK || type == Type.MASK;
        }

        public boolean supports(SolumVfxSystem.BlendMode blendMode) {
            if (materialPath == MaterialPath.EMISSIVE_ADDITIVE) {
                return (blendMode == SolumVfxSystem.BlendMode.ADDITIVE
                    || (alphaSemantic == AlphaSemantic.STRAIGHT_OPACITY
                        && (blendMode == SolumVfxSystem.BlendMode.ALPHA
                            || blendMode == SolumVfxSystem.BlendMode.PREMULTIPLIED)))
                    && (alphaSemantic == AlphaSemantic.DATA_MASK
                        || alphaSemantic == AlphaSemantic.STRAIGHT_OPACITY
                        || alphaSemantic == AlphaSemantic.RED_OPACITY);
            }
            if (materialPath == MaterialPath.SOFT_DENSITY_ALPHA) {
                // Either packed optical density or an authored straight-alpha smoke card.
                // Both still use the one premultiplied soft-density Filament material path.
                return (blendMode == SolumVfxSystem.BlendMode.ALPHA
                    || blendMode == SolumVfxSystem.BlendMode.PREMULTIPLIED)
                    && (alphaSemantic == AlphaSemantic.DATA_MASK
                        || alphaSemantic == AlphaSemantic.STRAIGHT_OPACITY);
            }
            return false;
        }

        public boolean samePayload(Resource other) {
            return other != null && packagedPath.equals(other.packagedPath)
                && width == other.width && height == other.height
                && sha256.equals(other.sha256)
                && colorSpace == other.colorSpace && sampleChannels == other.sampleChannels
                && mipRequest == other.mipRequest;
        }
    }

    private static Resource texture(
            String id, String path, MaterialPath materialPath, ColorSpace colorSpace,
            AlphaSemantic alpha, int width, int height, int bytes, String sha256) {
        return new Resource(id, Type.TEXTURE, path, true, 1L, materialPath,
            colorSpace, alpha, Wrap.CLAMP, width, height, bytes, sha256, 0, 0);
    }

    private static Resource alias(
            String id, Type type, String path, ColorSpace colorSpace,
            AlphaSemantic alpha, int width, int height, int bytes, String sha256) {
        return new Resource(id, type, path, true, 1L, MaterialPath.NONE,
            colorSpace, alpha, Wrap.CLAMP, width, height, bytes, sha256, 0, 0);
    }

    private static Resource channel(
            String id, String path, ColorSpace colorSpace, AlphaSemantic alpha, Wrap wrap,
            int width, int height, int bytes, String sha256) {
        return new Resource(id, Type.TEXTURE, path, true, 1L, MaterialPath.NONE,
            colorSpace, alpha, wrap, width, height, bytes, sha256, 0, 0);
    }

    private static Resource procedural(String id, Type type, String path) {
        return new Resource(id, type, path, true, 1L, MaterialPath.NONE,
            ColorSpace.LINEAR_DATA, AlphaSemantic.NONE, Wrap.CLAMP,
            0, 0, 0, "procedural", 0, 0);
    }

    private static Resource importedMesh(
            String id, String path, int bytes, String sha256,
            int vertexCount, int indexCount) {
        return importedMesh(id, path, bytes, sha256, vertexCount, indexCount,
            MeshCoordinateBasis.SOLUM_Y_UP);
    }

    private static Resource importedMesh(
            String id, String path, int bytes, String sha256,
            int vertexCount, int indexCount, MeshCoordinateBasis meshCoordinateBasis) {
        return new Resource(id, Type.MESH, path, true, 1L, MaterialPath.NONE,
            ColorSpace.LINEAR_DATA, AlphaSemantic.NONE, Wrap.CLAMP,
            0, 0, bytes, sha256, vertexCount, indexCount, meshCoordinateBasis);
    }

    private static final String HERO_PATH =
        "env/p63/vfx/hero/solum_vfx_hero_atlas_v1.png";
    private static final String HERO_SHA =
        "671b3a187c7d64ab133d8ec5eb9fe309fe06d32e315ae7a2b39584e69fd5dba8";
    private static final String SMOKE_PATH =
        "env/p63/vfx/hero/solum_vfx_smoke_atlas_v1.png";
    private static final String SMOKE_SHA =
        "dfe60bd01b6b39a4d039fc465f48e7b60462589c4d3bcfd042965cebb79a9e3b";
    private static final String RAIN_SHEET_PATH = "env/p63/vfx/rain/RainSnow_Sheet.png";
    private static final String RAIN_SHEET_SHA =
        "fbc82ce33c451a694983c80d6b899b98dcd7e76829d1cf93802b1105f9f53dd7";
    private static final String EFFEKSEER_CC0_ROOT = "env/p63/vfx/hero/";

    private static final Resource[] RESOURCES = {
        texture("solum.plasma_core", EFFEKSEER_CC0_ROOT + "solum_plasma_core_v2.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.RED_OPACITY, 512,512,354044,"4f20c3f12eebd544a3502e418baffda43e70889eac0a2d1bb1ea3cd886186683"),
        alias("solum.plasma_core.alpha", Type.MASK, EFFEKSEER_CC0_ROOT + "solum_plasma_core_v2.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,512,512,354044,"4f20c3f12eebd544a3502e418baffda43e70889eac0a2d1bb1ea3cd886186683"),
        texture("solum.plasma_wake", EFFEKSEER_CC0_ROOT + "solum_plasma_wake_v2.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.RED_OPACITY, 512,512,253613,"4eee272e3d7347ceddf37934c5682f2033fc86b8dab7c985b2b6339ce9bfe2d0"),
        alias("solum.plasma_wake.alpha", Type.MASK, EFFEKSEER_CC0_ROOT + "solum_plasma_wake_v2.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,512,512,253613,"4eee272e3d7347ceddf37934c5682f2033fc86b8dab7c985b2b6339ce9bfe2d0"),
        texture("solum.plasma_hit", EFFEKSEER_CC0_ROOT + "solum_plasma_hit_v2.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.RED_OPACITY, 512,512,402730,"6a00644cdae1846291e884bfed519a7c9beaa5a5509f0903587f681532fbfa42"),
        alias("solum.plasma_hit.alpha", Type.MASK, EFFEKSEER_CC0_ROOT + "solum_plasma_hit_v2.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,512,512,402730,"6a00644cdae1846291e884bfed519a7c9beaa5a5509f0903587f681532fbfa42"),
        texture("solum.plasma_dust", EFFEKSEER_CC0_ROOT + "solum_plasma_dust_v2.png",
            MaterialPath.SOFT_DENSITY_ALPHA, ColorSpace.LINEAR_DATA,
            AlphaSemantic.DATA_MASK, 512,512,337422,"ec6671f88cb4b61826fea3c3f5e5a28432d66b69c13616bb144864eba1a69db9"),
        alias("solum.plasma_dust.alpha", Type.MASK, EFFEKSEER_CC0_ROOT + "solum_plasma_dust_v2.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,512,512,337422,"ec6671f88cb4b61826fea3c3f5e5a28432d66b69c13616bb144864eba1a69db9"),
        // Original image-generated art; renderer consumes the ordinary RGBA contract.
        // Provenance: solum_ignition_rgba_4x4.provenance.txt beside the texture.
        texture("solum.ignition_rgba", EFFEKSEER_CC0_ROOT + "solum_ignition_rgba_4x4.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.SRGB_COLOR,
            AlphaSemantic.STRAIGHT_OPACITY, 1024, 1024, 1324637,
            "3edcad867d8d4d027c056c72ed2aec420cafb71f0dfecaeabf5461e0669c5393"),
        alias("solum.ignition_rgba.alpha", Type.MASK, EFFEKSEER_CC0_ROOT + "solum_ignition_rgba_4x4.png",
            ColorSpace.SRGB_COLOR, AlphaSemantic.DATA_MASK, 1024, 1024, 1324637,
            "3edcad867d8d4d027c056c72ed2aec420cafb71f0dfecaeabf5461e0669c5393"),
        texture("hero_atlas", HERO_PATH, MaterialPath.EMISSIVE_ADDITIVE,
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,
            256, 256, 43766, HERO_SHA),
        alias("hero_atlas.energy", Type.FLIPBOOK, HERO_PATH,
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,
            256, 256, 43766, HERO_SHA),
        alias("hero_atlas.alpha", Type.MASK, HERO_PATH,
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,
            256, 256, 43766, HERO_SHA),
        alias("atlas_alpha", Type.MASK, HERO_PATH,
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,
            256, 256, 43766, HERO_SHA),
        texture("smoke_atlas", SMOKE_PATH, MaterialPath.SOFT_DENSITY_ALPHA,
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,
            256, 256, 83593, SMOKE_SHA),
        alias("smoke_atlas.alpha", Type.MASK, SMOKE_PATH,
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,
            256, 256, 83593, SMOKE_SHA),
        alias("smoke_density", Type.MASK, SMOKE_PATH,
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,
            256, 256, 83593, SMOKE_SHA),

        // Selected source textures from effekseer/EffectMaterials commit
        // 8bf8edfedb51ac09af3d4cf788cb81746ea75a82. The upstream repository states
        // that all data is CC0. SOLUM executes these resources through its existing
        // typed compiler/runtime/Filament path; no Effekseer runtime is introduced.
        texture("effekseer_cc0.fire_flipbook", EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_fire_flipbook_4x4.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.STRAIGHT_OPACITY, 1024, 1024, 251883,
            "ffb0d03ee3e2efa97c164c0b7283e323effc877ccc6277ee15fec6f424cc8a12"),
        alias("effekseer_cc0.fire_flipbook.alpha", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_fire_flipbook_4x4.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 1024, 1024, 251883,
            "ffb0d03ee3e2efa97c164c0b7283e323effc877ccc6277ee15fec6f424cc8a12"),
        texture("effekseer_cc0.fire_sparks", EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_fire_sparks_4x4.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.STRAIGHT_OPACITY, 1024, 1024, 336854,
            "25da8b0ed7f3def21a0d4e6593b77e2af2e47d344dbff777b76b99c44b147d9c"),
        alias("effekseer_cc0.fire_sparks.alpha", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_fire_sparks_4x4.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 1024, 1024, 336854,
            "25da8b0ed7f3def21a0d4e6593b77e2af2e47d344dbff777b76b99c44b147d9c"),
        texture("effekseer_cc0.smoke01", EFFEKSEER_CC0_ROOT + "effekseer_cc0_smoke01.png",
            MaterialPath.SOFT_DENSITY_ALPHA, ColorSpace.LINEAR_DATA,
            AlphaSemantic.STRAIGHT_OPACITY, 256, 256, 25318,
            "64a51c25792abd6f2082a29319beb87cc0ab0e67d20b8c5b5595c58359ddc442"),
        alias("effekseer_cc0.smoke01.alpha", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_smoke01.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 256, 256, 25318,
            "64a51c25792abd6f2082a29319beb87cc0ab0e67d20b8c5b5595c58359ddc442"),
        texture("effekseer_cc0.smoke02", EFFEKSEER_CC0_ROOT + "effekseer_cc0_smoke02.png",
            MaterialPath.SOFT_DENSITY_ALPHA, ColorSpace.LINEAR_DATA,
            AlphaSemantic.STRAIGHT_OPACITY, 256, 256, 20304,
            "ece4ad282185dc37e996e2ee2a06e9aa9762a30c87997d7ab77c2bee53d78780"),
        alias("effekseer_cc0.smoke02.alpha", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_smoke02.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 256, 256, 20304,
            "ece4ad282185dc37e996e2ee2a06e9aa9762a30c87997d7ab77c2bee53d78780"),
        texture("effekseer_cc0.hit", EFFEKSEER_CC0_ROOT + "effekseer_cc0_hit.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.STRAIGHT_OPACITY, 2048, 2048, 689574,
            "ba4b90ba6965184f877677f8644e8998bab82727b76eae64b1dfaa5532c72347"),
        alias("effekseer_cc0.hit.alpha", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_hit.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 2048, 2048, 689574,
            "ba4b90ba6965184f877677f8644e8998bab82727b76eae64b1dfaa5532c72347"),
        texture("effekseer_cc0.shockring", EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_shockring.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.STRAIGHT_OPACITY, 1024, 1024, 143599,
            "50b644d1941002e6fe75d8903e14e64b288f02a2d84280e6fed24c29061c3c7c"),
        alias("effekseer_cc0.shockring.alpha", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_shockring.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 1024, 1024, 143599,
            "50b644d1941002e6fe75d8903e14e64b288f02a2d84280e6fed24c29061c3c7c"),
        texture("effekseer_cc0.shockring02", EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_shockring02.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.STRAIGHT_OPACITY, 256, 256, 26836,
            "0956d43d95a3a5036ecc90eb00955eda71f7433f5c81d016b83185bef4d7d499"),
        alias("effekseer_cc0.shockring02.alpha", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_shockring02.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 256, 256, 26836,
            "0956d43d95a3a5036ecc90eb00955eda71f7433f5c81d016b83185bef4d7d499"),
        texture("effekseer_cc0.magiccircle", EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_magiccircle.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.STRAIGHT_OPACITY, 512, 512, 119740,
            "a396b8b1d6159067bc7677b1b88c89d6c1cef1e3ac06eab2bb84168e3c9154b9"),
        alias("effekseer_cc0.magiccircle.alpha", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_magiccircle.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 512, 512, 119740,
            "a396b8b1d6159067bc7677b1b88c89d6c1cef1e3ac06eab2bb84168e3c9154b9"),
        texture("effekseer_cc0.debris", EFFEKSEER_CC0_ROOT + "effekseer_cc0_debris.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.STRAIGHT_OPACITY, 128, 128, 8874,
            "1b1724be9d5d0da4b5c9fd795883d196a51d008ca6716a3f3dd3145f1cd4106d"),
        alias("effekseer_cc0.debris.alpha", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_debris.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 128, 128, 8874,
            "1b1724be9d5d0da4b5c9fd795883d196a51d008ca6716a3f3dd3145f1cd4106d"),
        texture("effekseer_cc0.trail03", EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_trail03.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.STRAIGHT_OPACITY, 256, 256, 28522,
            "0288679eadf6ce398a8703c5848e0f8a17714cd3a2f5ccc16152d116434aa0ba"),
        alias("effekseer_cc0.trail03.alpha", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_trail03.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 256, 256, 28522,
            "0288679eadf6ce398a8703c5848e0f8a17714cd3a2f5ccc16152d116434aa0ba"),
        alias("effekseer_cc0.noise03", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_noise03.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 256, 256, 38231,
            "8bbcb00898adb46cb5cd21a6a6a7dc5c46ece7d2b9108c74b3c516ef7d0eb90b"),
        // Independent material feature channels.  These were already packaged from the same
        // CC0 donor commit, but were intentionally non-executable until a typed consumer,
        // validation and physical Filament binding existed.
        channel("effekseer_cc0.gradient01", EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_gradient01.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, Wrap.CLAMP,
            16, 256, 1925,
            "5c5b7e57fe8dbf691f039b14141824d3e391dfac31aa1435473a06b637e55712"),
        alias("effekseer_cc0.alpha_remap01", Type.MASK, EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_gradient01.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 16, 256, 1925,
            "5c5b7e57fe8dbf691f039b14141824d3e391dfac31aa1435473a06b637e55712"),
        channel("effekseer_cc0.flow03", EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_noise03_rgba.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, Wrap.REPEAT,
            256, 256, 63189,
            "a38c26d38fe391227a2747dc7118f2b94a6fa74b646901e209f25b1f91ca157a"),
        channel("effekseer_cc0.normal03", EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_normal03.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.NONE, Wrap.REPEAT,
            256, 256, 48847,
            "72300f56fedcff1a0c409cbfa1dbc3ab83a6c337dcc5330603aece02183e508c"),
        channel("effekseer_cc0.trail03_90", EFFEKSEER_CC0_ROOT
                + "effekseer_cc0_trail03_90.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.STRAIGHT_OPACITY, Wrap.CLAMP,
            256, 256, 29725,
            "770678c9f1491a78d4275311cc700b385f4d06b9bc3860d5307590f0639a2b3a"),

        // Existing external UDS sheet admitted through the same descriptor path. It is a
        // second authored texture proof, not a hard-coded renderer branch.
        texture("uds_rainsnow_external", RAIN_SHEET_PATH,
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.RED_OPACITY, 64, 128, 19049, RAIN_SHEET_SHA),
        alias("uds_rainsnow_external.alpha", Type.MASK, RAIN_SHEET_PATH,
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK,
            64, 128, 19049, RAIN_SHEET_SHA),

        procedural("procedural.mesh.shard", Type.MESH, "procedural:shard"),
        procedural("procedural.mesh.ring", Type.MESH, "procedural:ring"),
        procedural("procedural.mesh.core", Type.MESH, "procedural:core"),
        importedMesh("imported.mesh.shard_v1",
            "env/p63/vfx/hero/solum_vfx_shard_template_v1.svxm", 273,
            "bfa8046323ce4e1ace7323c9d6fbaa473fa214ebfea177cadae642803edf942b",
            4, 6),
        importedMesh("imported.mesh.slash_v1",
            "env/p63/vfx/hero/solum_vfx_slash_template_v1.svxm", 261,
            "0d21b686db5c000a0c14c80f26aef8df5417b64ea7c19311bb88642b47bd2c55",
            4, 6),
        // Local physical proof only. Donor package contained no redistributable license file;
        // the runner supplies this hash-gated payload from external storage, never the APK.
        importedMesh("reference_only.donor.whirlwind_mesh_v2",
            "env/p63/vfx/hero/reference_only/SM_Slash_whirlwind_D.svxm2", 275424,
            "60e69d028684a5e00dced510f73ee4a6804707a25af57f984ede9c50cc744488",
            8100, 8100, MeshCoordinateBasis.UE_Z_UP),
        importedMesh("reference_only.donor.whirlwind_mesh_v3",
            "env/p63/vfx/hero/reference_only/SM_Slash_whirlwind_D.svxm3", 405028,
            "676a64f1a07e2f4867063d44044635d0af9753acc45ca5f8b5d2edccc5e8d56b",
            8100, 8100, MeshCoordinateBasis.UE_Z_UP),
        importedMesh("reference_only.donor.slash_plane_mesh_v2",
            "env/p63/vfx/hero/reference_only/SM_slash_plane_01.svxm2", 30624,
            "5b8040c7e039b1f94574738a1034abd0d14123f0df68e37435f2b9ad41540f0b",
            900, 900, MeshCoordinateBasis.UE_Z_UP),
        texture("reference_only.donor.slash002",
            "env/p63/vfx/hero/reference_only/T_word_slash_002.png",
            MaterialPath.SOFT_DENSITY_ALPHA, ColorSpace.LINEAR_DATA,
            AlphaSemantic.DATA_MASK, 1024, 1024, 1051364,
            "b7b5105b7d1942959cd8547ef07dd45b379b3766648d357a16cea86768800081"),
        alias("reference_only.donor.slash002.alpha", Type.MASK,
            "env/p63/vfx/hero/reference_only/T_word_slash_002.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 1024, 1024, 1051364,
            "b7b5105b7d1942959cd8547ef07dd45b379b3766648d357a16cea86768800081"),
        channel("reference_only.donor.noise001",
            "env/p63/vfx/hero/reference_only/T_tiling_noise_001.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, Wrap.REPEAT,
            1024, 1024, 1051364,
            "d528f3477163705d6a2ecc17724d7db9b5f6733103a96f8c9db2cc8e28dd6717"),
        alias("reference_only.donor.noise001.mask", Type.MASK,
            "env/p63/vfx/hero/reference_only/T_tiling_noise_001.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 1024, 1024, 1051364,
            "d528f3477163705d6a2ecc17724d7db9b5f6733103a96f8c9db2cc8e28dd6717"),
        texture("reference_only.donor.noise008",
            "env/p63/vfx/hero/reference_only/T_tiling_noise_008.png",
            MaterialPath.EMISSIVE_ADDITIVE, ColorSpace.LINEAR_DATA,
            AlphaSemantic.RED_OPACITY, 2048, 2048, 8404292,
            "fb58629c527c4518d97383bf821f0d1cdc625a8edce9d01b490a75e7a14b0d01"),
        alias("reference_only.donor.noise008.mask", Type.MASK,
            "env/p63/vfx/hero/reference_only/T_tiling_noise_008.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 2048, 2048, 8404292,
            "fb58629c527c4518d97383bf821f0d1cdc625a8edce9d01b490a75e7a14b0d01"),
        alias("reference_only.donor.curve_dirt", Type.MASK,
            "env/p63/vfx/hero/reference_only/T_curve_dirt.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 1024, 1024, 2101636,
            "2babf63be0d7d82feb533cbdefbedcd25f4c8e110719d10f7d9c3b2a0bdb5719"),
        texture("reference_only.donor.dot_soft",
            "env/p63/vfx/hero/reference_only/T_dot_soft.png",
            MaterialPath.SOFT_DENSITY_ALPHA, ColorSpace.LINEAR_DATA,
            AlphaSemantic.STRAIGHT_OPACITY, 512, 512, 2101124,
            "2df3afcb81e86e9802c0f1d213a22e78403313d9e0f84bc288a4c7e5c0cdfd25"),
        alias("reference_only.donor.dot_soft.alpha", Type.MASK,
            "env/p63/vfx/hero/reference_only/T_dot_soft.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.STRAIGHT_OPACITY, 512, 512, 2101124,
            "2df3afcb81e86e9802c0f1d213a22e78403313d9e0f84bc288a4c7e5c0cdfd25"),
        alias("reference_only.donor.dot_soft.mask", Type.MASK,
            "env/p63/vfx/hero/reference_only/T_dot_soft.png",
            ColorSpace.LINEAR_DATA, AlphaSemantic.DATA_MASK, 512, 512, 2101124,
            "2df3afcb81e86e9802c0f1d213a22e78403313d9e0f84bc288a4c7e5c0cdfd25"),
        procedural("procedural.ribbon.energy", Type.RIBBON, "procedural:ribbon"),
        procedural("none", Type.MESH, "none")
    };

    private SolumVfxResourceCatalog() { }

    // Import bundles are immutable for one VFX activation.  An explicit scope prevents a
    // previous donor's resource IDs or GPU payloads from leaking into the next activation.
    private static volatile Resource[] importedResources = new Resource[0];

    static final class ImportedScope implements AutoCloseable {
        private final Resource[] installed;
        private boolean closed;

        private ImportedScope(Resource[] installed) { this.installed = installed; }

        @Override public void close() {
            synchronized (SolumVfxResourceCatalog.class) {
                if (closed) return;
                if (importedResources != installed) {
                    throw new IllegalStateException("vfx_imported_resource_scope_not_current");
                }
                importedResources = new Resource[0];
                closed = true;
            }
        }
    }

    static synchronized ImportedScope installImported(Resource[] resources) {
        if (importedResources.length != 0 || resources == null || resources.length == 0) {
            throw new IllegalStateException("vfx_imported_resource_scope_busy_or_empty");
        }
        Resource[] next = resources.clone();
        for (int index = 0; index < next.length; index++) {
            Resource resource = next[index];
            if (resource == null || resource.id == null || resource.id.isEmpty()
                    || resource.packagedPath == null || resource.packagedPath.isEmpty()
                    || resource.sha256 == null || resource.sha256.length() != 64) {
                throw new IllegalArgumentException("vfx_imported_resource_invalid_" + index);
            }
            for (Resource builtin : RESOURCES) {
                if (builtin.id.equals(resource.id)) {
                    throw new IllegalArgumentException("vfx_imported_resource_overrides_builtin");
                }
            }
            for (int earlier = 0; earlier < index; earlier++) {
                if (next[earlier].id.equals(resource.id)) {
                    throw new IllegalArgumentException("vfx_imported_resource_duplicate_id");
                }
            }
        }
        importedResources = next;
        return new ImportedScope(next);
    }

    public static Resource find(String id) {
        if (id == null) return null;
        for (Resource resource : importedResources) if (resource.id.equals(id)) return resource;
        for (Resource resource : RESOURCES) if (resource.id.equals(id)) return resource;
        return null;
    }

    public static Resource texture(String id) {
        Resource resource = find(id);
        return resource != null && resource.type == Type.TEXTURE ? resource : null;
    }

    public static boolean executable(String id, Type expected) {
        Resource resource = find(id);
        return resource != null && resource.executable
            && ("none".equals(id) || resource.type == expected
                || expected == Type.MASK && resource.type == Type.TEXTURE);
    }

    public static boolean materialExecutable(SolumVfxSystem.MaterialDefinition material) {
        if (material == null) return false;
        // Typed authored identity must never fall through to a legacy texture
        // shader when a pack is missing. Identity survives Save/Reopen/Undo.
        if(material.id.startsWith(SolumVfxMaterialProgram.ID_PREFIX)) {
            Resource program=authoredMaterial(material);
            if(program==null)return false;
            try {
                SolumVfxMaterialProgram binding=SolumVfxMaterialProgram.decode(SolumVfxProjectResources.readVerified(program));
                return binding.matchesMaterial(material);
            }catch(java.io.IOException|IllegalArgumentException failure) {return false;}
        }
        if(preparedSourceMaterial(material)!=null)return true;
        Resource texture = texture(material.textureId);
        return texture != null && texture.executable && texture.supports(material.blendMode);
    }

    /** Cold compiled-resource admission only. Presenter still requires the exact
     * provider, verifies packaged bytes and refuses a legacy fallback. */
    static Resource preparedSourceMaterial(SolumVfxSystem.MaterialDefinition material) {
        Resource resource=material==null?null:find(material.id);
        return resource!=null && resource.type==Type.MATERIAL && resource.materialPath==MaterialPath.PREPARED_SOURCE
            && resource.executable && resource.byteLength>0 && resource.sha256.matches("[0-9a-f]{64}")?resource:null;
    }

    static Resource authoredMaterial(SolumVfxSystem.MaterialDefinition material) {
        Resource r=material==null?null:find(material.id);
        return r!=null && r.type==Type.MATERIAL && r.materialPath==MaterialPath.AUTHORED_FUNCTION
            && r.projectFile!=null && r.executable?r:null;
    }

    public static boolean maskMatchesTexture(String maskId, String textureId) {
        Resource mask = find(maskId);
        Resource texture = texture(textureId);
        return mask != null && mask.executable
            && (mask.type == Type.MASK || mask.type == Type.TEXTURE)
            && mask.alphaSemantic == AlphaSemantic.DATA_MASK
            && texture != null && mask.samePayload(texture);
    }

    public static String defaultMaskId(String textureId) {
        Resource texture = texture(textureId);
        if (texture == null) return "none";
        for (Resource resource : importedResources) {
            if (resource.type == Type.MASK && resource.samePayload(texture)) return resource.id;
        }
        for (Resource resource : RESOURCES) {
            if (resource.type == Type.MASK && resource.samePayload(texture)) return resource.id;
        }
        return "none";
    }
}
