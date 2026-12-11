package com.solum.engine.environment.p63;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;

import com.google.android.filament.Engine;
import com.google.android.filament.Texture;
import com.google.android.filament.TextureSampler;
import com.google.android.filament.android.TextureHelper;

import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.List;

/** Loads immutable Moon and exact/verified UDS sky resources once. */
public final class SolumAnalyticSkyResources {
    private static final String[] MOON_ALBEDO_PATHS = {
        "private_premium/p63_3/sky/moon_color.png",
        "private_premium/p63_2a/celestial/Moon_Color.png"
    };
    private static final String[] MOON_NORMAL_PATHS = {
        "private_premium/p63_3/sky/moon_normal.png",
        "private_premium/p63_2a/celestial/Moon_PhaseNormal.png"
    };
    private static final String[] TILING_STAR_PATHS = {
        "private_premium/p63_3/sky/tiling_stars.png",
        "private_premium/uds_sky/Tiling_Stars.png"
    };
    private static final String[] STAR_NOISE_PATHS = {
        "private_premium/p63_3/sky/stars_noise.png",
        "private_premium/uds_sky/Stars_Noise.png"
    };
    private static final String[] CLOUD_FORMATION_VOLUME_PATHS = {
        "private_premium/p63_3/sky/cloud_formation_volume.npy"
    };
    private static final String[] CLOUD_EROSION_VOLUME_PATHS = {
        "private_premium/p63_3/sky/cloud_erosion_volume_32.npy",
        "private_premium/p63_3/sky/cloud_volume_32.npy"
    };
    private static final String[] CLOUD_PROFILE_PATHS = {
        "private_premium/p63_3/sky/cloud_profile.png"
    };
    // Exact live Blueprint override for the Volumetric_Clouds '2D Turbulence' parameter
    // (Texture2D 1024x1024 TSF_G8, SRGB=false). ParticleClouds is only the serialized
    // material fallback and must never be substituted here.
    private static final String[] CLOUD_TURBULENCE_PATHS = {
        "private_premium/p63_3/sky/cloud_turbulence_2d.png"
    };
    // Live 2D Dynamic Clouds override (2048x2048 BGRA8): '2D Dynamic Cloud Formation
    // Texture' -> SetTextureParameterValue('clouds_basetex') on the Sky Sphere MID.
    private static final String[] CLOUD_DIVERSE_PATHS = {
        "private_premium/p63_3/sky/cloud_diverse_2d.png"
    };
    // Exact Blueprint-default Aurora texture first (Ultra_Dynamic_Sky::Aurora Texture ->
    // Static Properties - Aurora::SetTextureParameterValue('Aurora Tex')); the serialized
    // ParticleClouds preview remains only the verified fallback.
    private static final String[] AURORA_SHAPE_PATHS = {
        "private_premium/p63_3/sky/aurora_clouds.png",
        "private_premium/p63_3/sky/ParticleClouds.png"
    };

    private final Engine engine;
    public final TextureSampler moonSampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.CLAMP_TO_EDGE);
    public final TextureSampler starSampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.REPEAT);
    public final TextureSampler cloudSampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.REPEAT);
    // Trilinear-with-mips: UDS's own volume sampling is explicitly mip-aware
    // (TMVM_MipLevel driven by the MPC 'Clouds Mip Level'); the mip chain is generated
    // CPU-side below because Filament cannot auto-generate 3D mips.
    public final TextureSampler cloudVolumeSampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.REPEAT);
    public final TextureSampler cloudProfileSampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.CLAMP_TO_EDGE);
    /** Exact Formation-R occupancy projection with the same filtering/mip contract as SOURCE. */
    public final TextureSampler cloudWorldOccupancySampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.REPEAT);

    public Texture moonAlbedo;
    public Texture moonNormal;
    public Texture tilingStars;
    public Texture starsNoise;
    public Texture cloudFormationVolume;
    public Texture cloudWorldOccupancyR;
    public Texture cloudErosionVolume;
    public Texture cloudProfile;
    public Texture cloudTurbulence2d;
    public Texture cloudDiverse2d;
    public Texture auroraShape;
    public String moonSource = "SOLUM_NATIVE_FLAT_FALLBACK";
    public String starSource = "UNAVAILABLE";
    public String cloudSource = "DISABLED_MISSING_EXACT_UDS_CLOUD_PAYLOAD";
    public String auroraSource = "UNAVAILABLE";
    public String resourceWarning = "none";
    public float starTextureAvailable;
    public float cloudTextureAvailable;
    public float cloudTurbulenceAvailable;
    public float cloudDiverseAvailable;
    public boolean cloudWorldOccupancyAvailable;
    public long cloudWorldOccupancyBytes;
    public long cloudWorldOccupancyBuildNanos;
    public String cloudWorldOccupancySource = "UNAVAILABLE";
    public boolean cloudWorldOccupancyFormatSupported;
    public boolean cloudWorldOccupancyFormatMipmappable;
    public String cloudWorldOccupancyFailureStage = "NONE";
    public String cloudWorldOccupancyFailureApiCall = "NONE";
    public String cloudWorldOccupancyFailureClass = "NONE";
    public String cloudWorldOccupancyFailureMessage = "NONE";
    public String cloudWorldOccupancyFailureCauseChain = "NONE";
    public String cloudWorldOccupancyFailureAsset = "NONE";
    public String cloudWorldOccupancyFailureClassification = "NONE";
    public int cloudWorldOccupancyDecodedBytes;
    public float auroraTextureAvailable;

    public SolumAnalyticSkyResources(AssetManager assets, Engine engine) {
        if (assets == null || engine == null) throw new IllegalArgumentException("analytic_sky_resource_dependency_missing");
        this.engine = engine;
        LoadedTexture moonColorLoaded = loadFirst(assets, MOON_ALBEDO_PATHS, true, true, 186, 186, 186, 255);
        LoadedTexture moonNormalLoaded = loadFirst(assets, MOON_NORMAL_PATHS, false, true, 128, 128, 255, 255);
        LoadedTexture tilingStarsLoaded = loadFirst(assets, TILING_STAR_PATHS, true, true, 0, 0, 0, 255);
        LoadedTexture starsNoiseLoaded = loadFirst(assets, STAR_NOISE_PATHS, false, true, 128, 128, 128, 255);
        LoadedVolumeTexture cloudFormationLoaded = loadVolumeFirst(assets,
            CLOUD_FORMATION_VOLUME_PATHS, VolumeSpec.FORMATION);
        LoadedWorldOccupancy cloudWorldOccupancyLoaded = loadFormationOccupancyFirst(
            assets, CLOUD_FORMATION_VOLUME_PATHS);
        LoadedVolumeTexture cloudErosionLoaded = loadVolumeFirst(assets,
            CLOUD_EROSION_VOLUME_PATHS, VolumeSpec.EROSION);
        LoadedTexture cloudProfileLoaded = loadFirst(assets, CLOUD_PROFILE_PATHS, false, false, 0, 0, 0, 255);
        LoadedTexture cloudTurbulenceLoaded = loadFirst(assets, CLOUD_TURBULENCE_PATHS, false, true, 128, 128, 128, 255);
        LoadedTexture cloudDiverseLoaded = loadFirst(assets, CLOUD_DIVERSE_PATHS, false, true, 0, 0, 0, 255);
        LoadedTexture auroraShapeLoaded = loadFirst(assets, AURORA_SHAPE_PATHS, false, true, 0, 0, 0, 255);
        moonAlbedo = moonColorLoaded.texture;
        moonNormal = moonNormalLoaded.texture;
        tilingStars = tilingStarsLoaded.texture;
        starsNoise = starsNoiseLoaded.texture;
        cloudFormationVolume = cloudFormationLoaded.texture;
        cloudWorldOccupancyR = cloudWorldOccupancyLoaded.texture;
        cloudWorldOccupancyAvailable = cloudWorldOccupancyLoaded.available;
        cloudWorldOccupancyBytes = cloudWorldOccupancyLoaded.bytes;
        cloudWorldOccupancyBuildNanos = cloudWorldOccupancyLoaded.buildNanos;
        cloudWorldOccupancySource = cloudWorldOccupancyLoaded.source;
        cloudErosionVolume = cloudErosionLoaded.texture;
        cloudProfile = cloudProfileLoaded.texture;
        cloudTurbulence2d = cloudTurbulenceLoaded.texture;
        cloudDiverse2d = cloudDiverseLoaded.texture;
        auroraShape = auroraShapeLoaded.texture;
        if (moonColorLoaded.path != null && moonNormalLoaded.path != null) {
            moonSource = "UDS_EXACT_TEXTURESOURCE_MOON_COLOR_1024+MOON_PHASENORMAL_1024_RBG";
        }
        if (tilingStarsLoaded.path != null && starsNoiseLoaded.path != null) {
            starSource =
                "UDS_EXACT_TEXTURE_PAYLOADS+VERIFIED_DEFAULT_TILING_UVS"
                + "+EXACT_NIGHT_FILTER_PARTIAL_CLOUD_QUALITY_MAPPING";
            starTextureAvailable = 1.0f;
        } else {
            starSource = "DISABLED_MISSING_EXACT_UDS_STAR_PAYLOAD";
            starTextureAvailable = 0.0f;
        }
        if (cloudFormationLoaded.path != null && cloudErosionLoaded.path != null
                && cloudProfileLoaded.path != null) {
            cloudSource = "UDS_EXACT_VOLUME_PAYLOADS+PARTIAL_DENSITY_AND_EXTINCTION_MAPPING";
            cloudTextureAvailable = 1.0f;
        } else {
            cloudSource = "DISABLED_MISSING_EXACT_UDS_CLOUD_PAYLOAD";
            cloudTextureAvailable = 0.0f;
        }
        // Fail closed: a missing exact payload disables the turbulence luminance term instead
        // of silently modulating with the neutral fallback texel.
        if (cloudTurbulenceLoaded.path != null) {
            cloudTurbulenceAvailable = 1.0f;
            cloudSource += "+EXACT_2D_OVERCAST_TURBULENCE_1024_G8";
        } else {
            cloudTurbulenceAvailable = 0.0f;
            cloudSource += "+TURBULENCE_DISABLED_MISSING_EXACT_PAYLOAD";
        }
        if (cloudDiverseLoaded.path != null) {
            cloudDiverseAvailable = 1.0f;
            cloudSource += "+EXACT_2D_DYNAMIC_DIVERSE_2048";
        } else {
            cloudDiverseAvailable = 0.0f;
            cloudSource += "+2D_DIVERSE_DISABLED_MISSING_EXACT_PAYLOAD";
        }
        if (auroraShapeLoaded.path != null) {
            auroraTextureAvailable = 1.0f;
            auroraSource = auroraShapeLoaded.path.endsWith("aurora_clouds.png")
                ? "PARTIAL_UDS_MOBILE_DAG+EXACT_BLUEPRINT_DEFAULT_AURORA_CLOUDS_1024"
                    + "+APPROX_SKY_DIRECTION_FOR_VERTEX_COLOR"
                : "PARTIAL_UDS_MOBILE_DAG+CURRENT_SOURCE_PARTICLECLOUDS_PREVIEW_FALLBACK"
                    + "+APPROX_SKY_DIRECTION_FOR_VERTEX_COLOR";
        }
        String warnings = moonColorLoaded.warning + moonNormalLoaded.warning
            + tilingStarsLoaded.warning + starsNoiseLoaded.warning
            + cloudFormationLoaded.warning + cloudErosionLoaded.warning
            + cloudWorldOccupancyLoaded.warning
            + cloudProfileLoaded.warning + cloudTurbulenceLoaded.warning
            + cloudDiverseLoaded.warning + auroraShapeLoaded.warning;
        if (!warnings.isEmpty()) resourceWarning = warnings;
    }

    public void release() {
        destroy(moonAlbedo); moonAlbedo = null;
        destroy(moonNormal); moonNormal = null;
        destroy(tilingStars); tilingStars = null;
        destroy(starsNoise); starsNoise = null;
        destroy(cloudFormationVolume); cloudFormationVolume = null;
        destroy(cloudWorldOccupancyR); cloudWorldOccupancyR = null;
        destroy(cloudErosionVolume); cloudErosionVolume = null;
        destroy(cloudProfile); cloudProfile = null;
        destroy(cloudTurbulence2d); cloudTurbulence2d = null;
        destroy(cloudDiverse2d); cloudDiverse2d = null;
        destroy(auroraShape); auroraShape = null;
    }

    private LoadedTexture loadFirst(AssetManager assets, String[] paths, boolean srgb, boolean mipmapped,
                                    int fallbackR, int fallbackG, int fallbackB, int fallbackA) {
        for (String path : paths) {
            try (InputStream stream = assets.open(path, AssetManager.ACCESS_STREAMING)) {
                Bitmap bitmap = BitmapFactory.decodeStream(stream);
                if (bitmap == null) continue;
                try {
                    return new LoadedTexture(upload(bitmap, srgb, mipmapped), path);
                } catch (Throwable error) {
                    bitmap.recycle();
                    throw error;
                }
            } catch (Throwable ignored) {
                // Optional payload failures are isolated; one bad texture must not disable the sky.
            }
        }
        ByteBuffer pixel = ByteBuffer.allocateDirect(4).order(ByteOrder.nativeOrder());
        pixel.put((byte)fallbackR).put((byte)fallbackG).put((byte)fallbackB).put((byte)fallbackA).flip();
        Texture texture = new Texture.Builder().width(1).height(1).levels(1)
            .sampler(Texture.Sampler.SAMPLER_2D)
            .format(srgb ? Texture.InternalFormat.SRGB8_A8 : Texture.InternalFormat.RGBA8)
            .build(engine);
        texture.setImage(engine, 0, new Texture.PixelBufferDescriptor(pixel, Texture.Format.RGBA, Texture.Type.UBYTE, 1));
        return new LoadedTexture(texture, null, "");
    }

    private LoadedVolumeTexture loadVolumeFirst(AssetManager assets, String[] paths, VolumeSpec spec) {
        for (String path : paths) {
            try (InputStream stream = assets.open(path, AssetManager.ACCESS_STREAMING)) {
                return new LoadedVolumeTexture(uploadExactUdsCloudVolume(stream, spec), path, "");
            } catch (Throwable ignored) {
                // Fail closed below. A malformed or substituted payload must never drive clouds.
            }
        }
        ByteBuffer pixel = ByteBuffer.allocateDirect(spec.gpuChannels)
            .order(ByteOrder.nativeOrder());
        for (int channel = 0; channel < spec.gpuChannels; ++channel) {
            pixel.put((byte)0);
        }
        pixel.flip();
        Texture texture = new Texture.Builder().width(1).height(1).depth(1).levels(1)
            .sampler(Texture.Sampler.SAMPLER_3D)
            .format(spec.internalFormat())
            .build(engine);
        texture.setImage(engine, 0, 0, 0, 0, 1, 1, 1,
            new Texture.PixelBufferDescriptor(
                pixel, spec.uploadFormat(), Texture.Type.UBYTE, 1));
        return new LoadedVolumeTexture(
            texture, null, "missing_or_invalid_exact_uds_cloud_" + spec.label + "_volume;");
    }

    /**
     * Builds an exact camera-independent R-channel projection of the authoritative Formation
     * volume. Its mip levels use the same byte-average rule as SOURCE RGB8, so the shader can
     * prove that a sample cannot pass coverage before fetching Profile/Erosion/lighting inputs.
     * A missing payload uploads 255 and disables the candidate: failure can cost work but cannot
     * remove a cloud.
     */
    private LoadedWorldOccupancy loadFormationOccupancyFirst(
            AssetManager assets, String[] paths) {
        for (String path : paths) {
            long startNanos = System.nanoTime();
            markWorldOccupancyAttempt("ASSET_OPEN",
                "AssetManager.open(ACCESS_STREAMING)");
            try (InputStream stream = assets.open(path, AssetManager.ACCESS_STREAMING)) {
                cloudWorldOccupancyFailureAsset = path;
                markWorldOccupancyAttempt("FORMAT_CAPABILITY_QUERY",
                    "Texture.isTextureFormatSupported(R8)");
                cloudWorldOccupancyFormatSupported = Texture.isTextureFormatSupported(
                    engine, Texture.InternalFormat.R8);
                markWorldOccupancyAttempt("MIP_CAPABILITY_QUERY",
                    "Texture.isTextureFormatMipmappable(R8)");
                cloudWorldOccupancyFormatMipmappable =
                    Texture.isTextureFormatMipmappable(engine, Texture.InternalFormat.R8);
                ByteBuffer occupancy = buildFormationOccupancy(stream);
                cloudWorldOccupancyDecodedBytes = occupancy.remaining();
                Texture texture = uploadWorldOccupancyLevels(
                    occupancy, VolumeSpec.FORMATION.mipLevels);
                markWorldOccupancyAttempt("READY", "NONE");
                cloudWorldOccupancyFailureClass = "NONE";
                cloudWorldOccupancyFailureMessage = "NONE";
                cloudWorldOccupancyFailureCauseChain = "NONE";
                cloudWorldOccupancyFailureClassification = "NONE";
                return new LoadedWorldOccupancy(texture, true,
                    WORLD_OCCUPANCY_MIP_BYTES, System.nanoTime() - startNanos,
                    "UDS_FORMATION_R_EXACT_256X256X128_MIP6_V1:" + path, "");
            } catch (Throwable error) {
                recordWorldOccupancyFailure(path, error);
                // Try the next canonical path. Exact failure remains in authoritative readback.
            }
        }
        ByteBuffer fallback = ByteBuffer.allocateDirect(1)
            .order(ByteOrder.nativeOrder());
        fallback.put((byte)255).flip();
        return new LoadedWorldOccupancy(
            uploadWorldOccupancyFallback(fallback), false, 1L, 0L,
            "UNAVAILABLE_SOURCE_FALLBACK",
            "missing_or_invalid_cloud_world_occupancy;");
    }

    private static final long WORLD_OCCUPANCY_MIP_BYTES = 9_586_944L;

    private ByteBuffer buildFormationOccupancy(InputStream stream) throws IOException {
        markWorldOccupancyAttempt("NPY_PREFIX_READ", "InputStream.read(NPY_prefix)");
        byte[] prefix = readExactly(stream, 10);
        markWorldOccupancyAttempt("NPY_PREFIX_VALIDATE", "NPY_v1_contract");
        if ((prefix[0] & 0xff) != 0x93
                || prefix[1] != 'N' || prefix[2] != 'U' || prefix[3] != 'M'
                || prefix[4] != 'P' || prefix[5] != 'Y'
                || prefix[6] != 1 || prefix[7] != 0) {
            throw new IOException("caelion_formation_npy_v1_header_invalid");
        }
        int headerLength = (prefix[8] & 0xff) | ((prefix[9] & 0xff) << 8);
        if (headerLength <= 0 || headerLength > 256) {
            throw new IOException("caelion_formation_npy_header_bounds_invalid");
        }
        markWorldOccupancyAttempt("NPY_HEADER_READ", "InputStream.read(NPY_header)");
        String header = new String(
            readExactly(stream, headerLength), StandardCharsets.US_ASCII).trim();
        markWorldOccupancyAttempt("NPY_HEADER_VALIDATE", "Formation_NPY_header_contract");
        if (!VolumeSpec.FORMATION.npyHeader.equals(header)) {
            throw new IOException("caelion_formation_npy_contract_mismatch");
        }
        markWorldOccupancyAttempt("LEVEL0_ALLOCATE",
            "ByteBuffer.allocateDirect(8388608)");
        ByteBuffer occupancy = ByteBuffer.allocateDirect(256 * 256 * 128)
            .order(ByteOrder.nativeOrder());
        byte[] block = new byte[64 * 1024];
        int remaining = VolumeSpec.FORMATION.sourcePayloadSize;
        int carry = 0;
        int voxelCount = 0;
        markWorldOccupancyAttempt("FORMATION_R_DECODE",
            "InputStream.read+exact_R_channel_extract");
        while (remaining > 0) {
            int read = stream.read(block, carry,
                Math.min(block.length - carry, remaining));
            if (read < 0) throw new IOException("caelion_formation_payload_truncated");
            if (read == 0) continue;
            remaining -= read;
            int available = carry + read;
            int completeBytes = available - (available % 4);
            for (int offset = 0; offset < completeBytes; offset += 4) {
                occupancy.put(block[offset]);
                voxelCount++;
            }
            carry = available - completeBytes;
            if (carry > 0) System.arraycopy(block, completeBytes, block, 0, carry);
        }
        markWorldOccupancyAttempt("FORMATION_R_VALIDATE",
            "decoded_byte_count_and_stream_end_contract");
        if (carry != 0 || voxelCount != 256 * 256 * 128 || stream.read() != -1) {
            throw new IOException("caelion_formation_payload_size_invalid");
        }
        occupancy.flip();
        return occupancy;
    }

    private Texture uploadWorldOccupancyLevels(ByteBuffer level0, int mipLevels) {
        Texture texture = null;
        try {
            markWorldOccupancyAttempt("MIP_CHAIN_BUILD",
                "SolumCloudOccupancyMipChain.build(256x256x128,R8,levels=6)");
            List<SolumCloudOccupancyMipChain.Level> levels =
                SolumCloudOccupancyMipChain.build(level0, 256, 256, 128, mipLevels);
            markWorldOccupancyAttempt("TEXTURE_BUILD",
                "Texture.Builder(256x256x128,R8,SAMPLER_3D,levels=6).build");
            texture = new Texture.Builder().width(256).height(256).depth(128)
                .levels(mipLevels).sampler(Texture.Sampler.SAMPLER_3D)
                .format(Texture.InternalFormat.R8).build(engine);
            for (SolumCloudOccupancyMipChain.Level level : levels) {
                int expectedBytes = level.expectedBytes();
                int actualBytes = level.remainingBytes();
                markWorldOccupancyAttempt("MIP_" + level.index + "_VALIDATE",
                    "payloadBytes==" + level.width + "*" + level.height + "*"
                        + level.depth + "*1 expected=" + expectedBytes
                        + " actual=" + actualBytes);
                SolumCloudOccupancyMipChain.validatePayloadSize(
                    level.index, level.width, level.height, level.depth,
                    level.uploadPayload());
                markWorldOccupancyAttempt("MIP_" + level.index + "_UPLOAD",
                    "Texture.setImage(level=" + level.index
                        + ",dimensions=" + level.width + "x" + level.height + "x"
                        + level.depth + ",bytes=" + expectedBytes
                        + ",format=R,type=UBYTE,alignment=1)");
                texture.setImage(engine, level.index, 0, 0, 0,
                    level.width, level.height, level.depth,
                    new Texture.PixelBufferDescriptor(
                        level.uploadPayload(), Texture.Format.R,
                        Texture.Type.UBYTE, 1));
            }
            return texture;
        } catch (Throwable error) {
            destroy(texture);
            throw new IllegalStateException(
                "caelion_world_occupancy_upload_failed_at_"
                    + cloudWorldOccupancyFailureStage, error);
        }
    }

    private void markWorldOccupancyAttempt(String stage, String apiCall) {
        cloudWorldOccupancyFailureStage = stage == null ? "UNKNOWN" : stage;
        cloudWorldOccupancyFailureApiCall = apiCall == null ? "UNKNOWN" : apiCall;
    }

    private void recordWorldOccupancyFailure(String path, Throwable error) {
        cloudWorldOccupancyFailureAsset = path == null ? "UNKNOWN" : path;
        cloudWorldOccupancyFailureClass = error == null
            ? "UNKNOWN" : error.getClass().getName();
        cloudWorldOccupancyFailureMessage = compactThrowableMessage(error);
        StringBuilder chain = new StringBuilder();
        Throwable cursor = error;
        int depth = 0;
        while (cursor != null && depth < 6) {
            if (depth > 0) chain.append(" <- ");
            chain.append(cursor.getClass().getName()).append(':')
                .append(compactThrowableMessage(cursor));
            cursor = cursor.getCause();
            depth++;
        }
        cloudWorldOccupancyFailureCauseChain = chain.length() == 0
            ? "UNKNOWN" : chain.toString();
        cloudWorldOccupancyFailureClassification = "UNCLASSIFIED_PENDING_DEVICE_EXCEPTION";
    }

    private static String compactThrowableMessage(Throwable error) {
        if (error == null || error.getMessage() == null
                || error.getMessage().trim().isEmpty()) return "NO_MESSAGE";
        String value = error.getMessage().replace('\n', ' ').replace('\r', ' ').trim();
        return value.length() <= 512 ? value : value.substring(0, 512);
    }

    private Texture uploadWorldOccupancyFallback(ByteBuffer pixel) {
        Texture texture = new Texture.Builder().width(1).height(1).depth(1)
            .levels(1).sampler(Texture.Sampler.SAMPLER_3D)
            .format(Texture.InternalFormat.R8).build(engine);
        texture.setImage(engine, 0, 0, 0, 0, 1, 1, 1,
            new Texture.PixelBufferDescriptor(
                pixel, Texture.Format.R, Texture.Type.UBYTE, 1));
        return texture;
    }

    private Texture uploadExactUdsCloudVolume(InputStream stream, VolumeSpec spec) throws IOException {
        byte[] prefix = readExactly(stream, 10);
        if ((prefix[0] & 0xff) != 0x93
            || prefix[1] != 'N' || prefix[2] != 'U' || prefix[3] != 'M'
            || prefix[4] != 'P' || prefix[5] != 'Y'
            || prefix[6] != 1 || prefix[7] != 0) {
            throw new IOException("uds_cloud_volume_npy_v1_header_invalid");
        }
        int headerLength = (prefix[8] & 0xff) | ((prefix[9] & 0xff) << 8);
        if (headerLength <= 0 || headerLength > 256) {
            throw new IOException("uds_cloud_volume_npy_header_bounds_invalid");
        }
        String header = new String(readExactly(stream, headerLength), StandardCharsets.US_ASCII).trim();
        if (!spec.npyHeader.equals(header)) {
            throw new IOException("uds_cloud_volume_npy_contract_mismatch");
        }
        // Stream straight into the level-0 direct buffer: the exact payload is stored once and
        // the mip pass reads it in place, so peak memory stays close to the pre-mip loader.
        ByteBuffer level0 = ByteBuffer.allocateDirect(spec.gpuPayloadSize)
            .order(ByteOrder.nativeOrder());
        byte[] block = new byte[64 * 1024];
        int remaining = spec.sourcePayloadSize;
        int carry = 0;
        while (remaining > 0) {
            int read = stream.read(
                block, carry, Math.min(block.length - carry, remaining));
            if (read < 0) throw new IOException("uds_cloud_volume_payload_truncated");
            if (read == 0) continue;
            remaining -= read;
            int available = carry + read;
            int completeBytes = available - (available % spec.sourceChannels);
            for (int sourceOffset = 0; sourceOffset < completeBytes;
                    sourceOffset += spec.sourceChannels) {
                for (int gpuChannel = 0; gpuChannel < spec.gpuChannels; ++gpuChannel) {
                    level0.put(block[sourceOffset + spec.gpuChannelMap[gpuChannel]]);
                }
            }
            carry = available - completeBytes;
            if (carry > 0) {
                System.arraycopy(block, completeBytes, block, 0, carry);
            }
        }
        if (carry != 0 || level0.position() != spec.gpuPayloadSize) {
            throw new IOException("uds_cloud_volume_channel_pack_size_mismatch");
        }
        if (stream.read() != -1) throw new IOException("uds_cloud_volume_payload_exceeds_contract");
        level0.flip();
        // Try the mip-aware upload first (UDS's own volume sampling is TMVM_MipLevel-based).
        // If the device rejects it (memory or driver), fall back to the same exact payload at a
        // single level and record the warning: clouds must not disappear because of a mip chain.
        try {
            return uploadVolumeLevels(level0, spec, spec.mipLevels);
        } catch (Throwable mipError) {
            level0.rewind();
            Texture single = uploadVolumeLevels(level0, spec, 1);
            resourceWarning = (("none".equals(resourceWarning)) ? "" : resourceWarning)
                + "cloud_" + spec.label + "_mip_chain_unavailable_single_level_exact_payload;";
            return single;
        }
    }

    private Texture uploadVolumeLevels(ByteBuffer level0, VolumeSpec spec, int mipLevels) {
        Texture texture = null;
        try {
            texture = new Texture.Builder().width(spec.width).height(spec.height)
                .depth(spec.depth).levels(mipLevels)
                .sampler(Texture.Sampler.SAMPLER_3D)
                .format(spec.internalFormat())
                .build(engine);
            texture.setImage(engine, 0, 0, 0, 0, spec.width, spec.height, spec.depth,
                new Texture.PixelBufferDescriptor(level0, spec.uploadFormat(),
                    Texture.Type.UBYTE, 1));
            ByteBuffer previous = level0;
            int width = spec.width;
            int height = spec.height;
            int depth = spec.depth;
            for (int mip = 1; mip < mipLevels; ++mip) {
                // 2x2x2 box average preserves the payload's mean density per footprint. This is
                // the CPU equivalent of the mip pyramid UE serves to the UDS TMVM_MipLevel
                // volume sample; no new data is invented.
                int nextWidth = Math.max(1, width / 2);
                int nextHeight = Math.max(1, height / 2);
                int nextDepth = Math.max(1, depth / 2);
                ByteBuffer next = ByteBuffer.allocateDirect(
                    nextWidth * nextHeight * nextDepth * spec.gpuChannels)
                    .order(ByteOrder.nativeOrder());
                for (int z = 0; z < nextDepth; ++z) {
                    int z0 = Math.min(z * 2, depth - 1);
                    int z1 = Math.min(z0 + 1, depth - 1);
                    for (int y = 0; y < nextHeight; ++y) {
                        int y0 = Math.min(y * 2, height - 1);
                        int y1 = Math.min(y0 + 1, height - 1);
                        for (int x = 0; x < nextWidth; ++x) {
                            int x0 = Math.min(x * 2, width - 1);
                            int x1 = Math.min(x0 + 1, width - 1);
                            for (int channel = 0; channel < spec.gpuChannels; ++channel) {
                                int sum = 0;
                                sum += previous.get((((z0 * height) + y0) * width + x0) * spec.gpuChannels + channel) & 0xff;
                                sum += previous.get((((z0 * height) + y0) * width + x1) * spec.gpuChannels + channel) & 0xff;
                                sum += previous.get((((z0 * height) + y1) * width + x0) * spec.gpuChannels + channel) & 0xff;
                                sum += previous.get((((z0 * height) + y1) * width + x1) * spec.gpuChannels + channel) & 0xff;
                                sum += previous.get((((z1 * height) + y0) * width + x0) * spec.gpuChannels + channel) & 0xff;
                                sum += previous.get((((z1 * height) + y0) * width + x1) * spec.gpuChannels + channel) & 0xff;
                                sum += previous.get((((z1 * height) + y1) * width + x0) * spec.gpuChannels + channel) & 0xff;
                                sum += previous.get((((z1 * height) + y1) * width + x1) * spec.gpuChannels + channel) & 0xff;
                                next.put((byte)((sum + 4) / 8));
                            }
                        }
                    }
                }
                next.flip();
                texture.setImage(engine, mip, 0, 0, 0, nextWidth, nextHeight, nextDepth,
                    new Texture.PixelBufferDescriptor(next, spec.uploadFormat(),
                        Texture.Type.UBYTE, 1));
                previous = next;
                width = nextWidth;
                height = nextHeight;
                depth = nextDepth;
            }
            return texture;
        } catch (Throwable error) {
            destroy(texture);
            throw new IllegalStateException("uds_cloud_volume_3d_upload_failed", error);
        }
    }

    private static byte[] readExactly(InputStream stream, int length) throws IOException {
        byte[] bytes = new byte[length];
        int offset = 0;
        while (offset < length) {
            int read = stream.read(bytes, offset, length - offset);
            if (read < 0) throw new IOException("uds_cloud_volume_header_truncated");
            if (read == 0) continue;
            offset += read;
        }
        return bytes;
    }

    private Texture upload(Bitmap bitmap, boolean srgb, boolean mipmapped) {
        int width = bitmap.getWidth();
        int height = bitmap.getHeight();
        if (width <= 0 || height <= 0 || width > 4096 || height > 4096) {
            throw new IllegalArgumentException("analytic_sky_texture_dimensions_invalid_" + width + "x" + height);
        }
        Texture.InternalFormat internalFormat = srgb ? Texture.InternalFormat.SRGB8_A8 : Texture.InternalFormat.RGBA8;
        boolean canGenerateMips = mipmapped && Texture.isTextureFormatMipmappable(engine, internalFormat);
        int levels = canGenerateMips
            ? 32 - Integer.numberOfLeadingZeros(Math.max(width, height))
            : 1;
        Texture texture = null;
        Bitmap uploadBitmap = bitmap;
        boolean convertedForRgba8Upload = false;
        boolean uploadQueued = false;
        try {
            // BitmapFactory may decode wide-gamut PNG payloads as RGBA_F16. TextureHelper maps
            // that config to RGBA/HALF, which Filament correctly rejects for our unchanged
            // 8-bit RGBA8/SRGB8_A8 texture contract. Normalize the CPU upload view to the same
            // 8-bit channel representation used by the previous getPixels/UBYTE path. This does
            // not change dimensions, GPU internal format, mip levels, sampler state, or assets.
            if (bitmap.getConfig() != Bitmap.Config.ARGB_8888) {
                uploadBitmap = bitmap.copy(Bitmap.Config.ARGB_8888, false);
                if (uploadBitmap == null) {
                    throw new IllegalStateException(
                        "analytic_sky_bitmap_rgba8_normalization_failed_"
                            + String.valueOf(bitmap.getConfig()));
                }
                convertedForRgba8Upload = true;
            }
            Texture.Builder builder = new Texture.Builder().width(width).height(height).levels(levels)
                .sampler(Texture.Sampler.SAMPLER_2D)
                .format(internalFormat);
            if (canGenerateMips) {
                builder.usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE | Texture.Usage.GEN_MIPMAPPABLE);
            }
            texture = builder.build(engine);
            // Use Filament's Android bitmap upload owner. The previous Java getPixels +
            // per-channel DirectByteBuffer loop retained the UI thread for tens of seconds on
            // the 2048x2048 UDS payloads and prevented the first SOURCE/Vulkan frame. This is
            // the same public path used by Filament's TextureLoader and keeps the Bitmap alive
            // until the driver has consumed it.
            TextureHelper.setBitmap(engine, texture, 0, uploadBitmap);
            uploadQueued = true;
            if (convertedForRgba8Upload) {
                // Only uploadBitmap is retained by TextureHelper. The original F16/other decode
                // is no longer referenced and would otherwise double peak startup residency.
                bitmap.recycle();
            }
            if (canGenerateMips) texture.generateMipmaps(engine);
            return texture;
        } catch (Throwable error) {
            if (!uploadQueued && convertedForRgba8Upload && uploadBitmap != null
                    && !uploadBitmap.isRecycled()) {
                uploadBitmap.recycle();
            }
            destroy(texture);
            throw new IllegalStateException("analytic_sky_mipmap_upload_failed", error);
        }
    }

    private void destroy(Texture texture) {
        if (texture == null) return;
        try { engine.destroyTexture(texture); } catch (Throwable ignored) { }
    }

    private static final class LoadedTexture {
        final Texture texture;
        final String path;
        final String warning;
        LoadedTexture(Texture texture, String path) { this(texture, path, ""); }
        LoadedTexture(Texture texture, String path, String warning) {
            this.texture = texture;
            this.path = path;
            this.warning = warning;
        }
    }

    private static final class LoadedVolumeTexture {
        final Texture texture;
        final String path;
        final String warning;
        LoadedVolumeTexture(Texture texture, String path, String warning) {
            this.texture = texture;
            this.path = path;
            this.warning = warning;
        }
    }

    private static final class LoadedWorldOccupancy {
        final Texture texture;
        final boolean available;
        final long bytes;
        final long buildNanos;
        final String source;
        final String warning;

        LoadedWorldOccupancy(Texture texture, boolean available, long bytes,
                long buildNanos, String source, String warning) {
            this.texture = texture;
            this.available = available;
            this.bytes = bytes;
            this.buildNanos = buildNanos;
            this.source = source;
            this.warning = warning;
        }
    }

    private static final class VolumeSpec {
        static final VolumeSpec FORMATION = new VolumeSpec(
            "formation", 256, 256, 128, 6, new int[] {0, 1, 2},
            "{'descr': '|u1', 'fortran_order': False, 'shape': (128, 256, 256, 4)}");
        static final VolumeSpec EROSION = new VolumeSpec(
            "erosion", 32, 32, 32, 4, new int[] {0, 1, 2, 3},
            "{'descr': '|u1', 'fortran_order': False, 'shape': (32, 32, 32, 4)}");

        final String label;
        final int width;
        final int height;
        final int depth;
        final int mipLevels;
        final int sourceChannels = 4;
        final int sourcePayloadSize;
        final int gpuChannels;
        final int gpuPayloadSize;
        final int[] gpuChannelMap;
        final String npyHeader;

        VolumeSpec(String label, int width, int height, int depth, int mipLevels,
                   int[] gpuChannelMap, String npyHeader) {
            this.label = label;
            this.width = width;
            this.height = height;
            this.depth = depth;
            this.mipLevels = mipLevels;
            this.gpuChannelMap = gpuChannelMap;
            this.gpuChannels = gpuChannelMap.length;
            this.sourcePayloadSize = width * height * depth * sourceChannels;
            this.gpuPayloadSize = width * height * depth * gpuChannels;
            this.npyHeader = npyHeader;
            if (gpuChannels != 3 && gpuChannels != 4) {
                throw new IllegalArgumentException("uds_cloud_volume_gpu_channel_count_invalid");
            }
            for (int sourceChannel : gpuChannelMap) {
                if (sourceChannel < 0 || sourceChannel >= sourceChannels) {
                    throw new IllegalArgumentException("uds_cloud_volume_channel_map_invalid");
                }
            }
        }

        Texture.InternalFormat internalFormat() {
            return gpuChannels == 3
                ? Texture.InternalFormat.RGB8 : Texture.InternalFormat.RGBA8;
        }

        Texture.Format uploadFormat() {
            return gpuChannels == 3 ? Texture.Format.RGB : Texture.Format.RGBA;
        }
    }
}
