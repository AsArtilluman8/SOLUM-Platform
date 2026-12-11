package com.solum.engine.render.vegetation;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;

import com.google.android.filament.Box;
import com.google.android.filament.CardinalManager;
import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.IndexBuffer;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.Scene;
import com.google.android.filament.SurfaceOrientation;
import com.google.android.filament.Texture;
import com.google.android.filament.TextureSampler;
import com.google.android.filament.VertexBuffer;
import com.solum.engine.render.SolumFilamentInstanceBufferBridge;
import com.solum.engine.render.field.SolumFieldRepresentationPolicyV1;
import com.solum.engine.render.field.SolumCanonicalWorkUnitV1;
import com.solum.engine.render.geometry.SolumStaticPatchGeometryFactory;
import com.solum.engine.runtime.geometry.SolumStaticPatchAsset;
import com.solum.engine.runtime.renderexperiments.SolumMeadowProjectedErrorSelector;
import com.solum.engine.runtime.renderexperiments.SolumMaterionFormaV1;
import com.solum.engine.runtime.renderexperiments.SolumScenexusSensusAdapter;
import com.solum.engine.runtime.renderexperiments.SolumSensusConductor;
import com.solum.engine.runtime.renderexperiments.SolumSensusRenderRepresentation;
import com.solum.engine.runtime.scenexus.SolumScenexusProvider;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.EnumMap;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * One-owner Filament presenter for the verified private Meadow grass contract.
 *
 * <p>The renderer owns one shared blade geometry, material and RGBA32F transform texture.
 * Spatial 4 m grass tiles plus ten authored flower species own only hardware-instanced
 * renderables and static material instances. No per-plant entity, Java transform or frame
 * upload exists. Filament frustum-culls every exact grass tile AABB.</p>
 *
 * <p>The gameplay bridge is one View material-global vec4: actor/capsule position xyz and exact
 * interaction position. Each exact source material supplies its serialized radius and strength.
 * The authored interaction and tangent normal are evaluated in the material. SimpleGrassWind
 * remains disabled until its version-matched source function is available.</p>
 */
public final class SolumPremiumGrassRenderer {
    private static final String ROOT = "private_premium/grass/";
    private static final String MANIFEST = ROOT + "grass_manifest.json";
    private static final String TILES = "grass_tiles.json";
    private static final String GEOMETRY = "grass_blade.sgb";
    private static final String TRANSFORMS = "grass_transforms_rgba32f.bin";
    private static final String VARIETY_MANIFEST = ROOT + "grass_variety_manifest.json";
    private static final String VARIETY_TRANSFORMS = "grass_variety_transforms_rgba32f.bin";
    private static final String PROJECTED_ERROR_MANIFEST =
        "meadow_projected_error_v1_manifest.json";
    private static final String MATERIAL = "solum_premium_grass.filamat";
    private static final String DIAGNOSTIC_ALPHA_MATERIAL =
        "solum_premium_grass_diagnostic_alpha.filamat";
    private static final String DIAGNOSTIC_BASE_LIT_MATERIAL =
        "solum_premium_grass_diagnostic_base_lit.filamat";
    private static final String DIAGNOSTIC_BASE_NORMAL_LIT_MATERIAL =
        "solum_premium_grass_diagnostic_base_normal_lit.filamat";
    private static final String DIAGNOSTIC_BASE_AO_LIT_MATERIAL =
        "solum_premium_grass_diagnostic_base_ao_lit.filamat";
    private static final String MOBILE_V1_MATERIAL =
        "solum_premium_grass_mobile_v1.filamat";
    private static final String OPAQUE_MOBILE_V1_MATERIAL =
        "solum_premium_grass_opaque_mobile_v1.filamat";
    private static final String SOURCE_SEMANTIC_FOLIAGE_V1_MATERIAL =
        "solum_premium_foliage_source_v1.filamat";
    private static final String NATIVE_INSTANCE_BUFFER_V1_MATERIAL =
        "solum_premium_foliage_instance_buffer_v1.filamat";
    private static final String NATIVE_INSTANCE_BUFFER_OPAQUE_V1_MATERIAL =
        "solum_premium_grass_instance_buffer_opaque_v1.filamat";
    private static final String FORMA_PACKED_SOURCE_OPAQUE_V1_MATERIAL =
        "solum_premium_grass_instance_buffer_opaque_packed_spec_v1.filamat";
    private static final String SENSUS_MID_MASKED_INSTANCE_V1_MATERIAL =
        "solum_sensus_mid_masked_instance_v1.filamat";
    private static final String SENSUS_MID_OPAQUE_INSTANCE_V1_MATERIAL =
        "solum_sensus_mid_opaque_instance_v1.filamat";
    private static final String SENSUS_MID_HQ_MASKED_INSTANCE_V1_MATERIAL =
        "solum_sensus_mid_hq_masked_instance_v1.filamat";
    private static final String SENSUS_MID_HQ_OPAQUE_INSTANCE_V1_MATERIAL =
        "solum_sensus_mid_hq_opaque_instance_v1.filamat";
    private static final String FORMA_PACKED_MID_HQ_OPAQUE_V1_MATERIAL =
        "solum_sensus_mid_hq_opaque_instance_packed_spec_v1.filamat";
    private static final String TOURNAMENT_MID_HQ_BASE_V1_MATERIAL =
        "solum_sensus_mid_hq_opaque_diag_base_v1.filamat";
    private static final String TOURNAMENT_MID_HQ_BASE_AO_V1_MATERIAL =
        "solum_sensus_mid_hq_opaque_diag_base_ao_v1.filamat";
    private static final String TOURNAMENT_MID_HQ_BASE_AO_NORMAL_V1_MATERIAL =
        "solum_sensus_mid_hq_opaque_diag_base_ao_normal_v1.filamat";
    private static final String OWNER_CLOSURE_UNLIT_BASE_V1_MATERIAL =
        "solum_sensus_mid_hq_opaque_diag_unlit_base_v1.filamat";
    private static final String AETHER_OPAQUE_VISUAL_FIELD_V1_MATERIAL =
        "solum_aether_opaque_visual_field_v1.filamat";
    private static final String AETHER_MASKED_VISUAL_FIELD_V1_MATERIAL =
        "solum_aether_masked_visual_field_v1.filamat";
    private static final String FIELD_COMPACT_OPAQUE_V1_MATERIAL =
        "solum_field_foliage_compact_opaque_v1.filamat";
    private static final String FIELD_COMPACT_MASKED_V1_MATERIAL =
        "solum_field_foliage_compact_masked_v1.filamat";
    private static final String SENSUS_FAR_MASKED_INSTANCE_V1_MATERIAL =
        "solum_sensus_far_masked_instance_v1.filamat";
    private static final String SENSUS_FAR_OPAQUE_INSTANCE_V1_MATERIAL =
        "solum_sensus_far_opaque_instance_v1.filamat";
    private static final String T3_MASK_AWARE_DEPTH_V1_MATERIAL =
        "solum_premium_foliage_t3_depth_v1.filamat";
    private static final String V3_FAST_RESPONSE_MATERIAL =
        "solum_premium_grass_v3_fast_response.filamat";
    private static final String V3_NO_SPECULAR_MATERIAL =
        "solum_premium_grass_v3_no_specular.filamat";
    private static final String STATIC_PATCH_MANIFEST =
        "grass_static_patch_manifest.json";
    private static final String STATIC_PATCH_POSITIONS =
        "grass_static_patch_positions_f32.bin";
    private static final String STATIC_OPAQUE_MOBILE_V1_MATERIAL =
        "solum_premium_grass_static_opaque_mobile_v1.filamat";
    private static final String STATIC_INTERACTIVE_OPAQUE_MOBILE_V1_MATERIAL =
        "solum_premium_grass_static_interactive_opaque_mobile_v1.filamat";
    private static final String MATERIAL_FAMILIES =
        "grass_runtime_material_families.json";
    private static final String FLOWER_MANIFEST = "meadow_flowers_manifest.json";
    private static final String FLOWER_TRANSFORMS =
        "meadow_flowers_transforms_rgba32f.bin";
    private static final int EXPECTED_SOURCE_INSTANCES = 60_592;
    private static final int EXPECTED_INSTANCES = 21_207;
    private static final int EXPECTED_TILES = 79;
    private static final int EXPECTED_FLOWER_INSTANCES = 5_512;
    private static final int EXPECTED_FLOWER_SPECIES = 10;
    private static final int EXPECTED_FLOWER_RENDER_GROUPS = 53;
    private static final int EXPECTED_VERTEX_COUNT = 48;
    private static final int EXPECTED_INDEX_COUNT = 48;
    private static final int EXPECTED_GRASS_SOURCE_TRIANGLES = 339_312;
    private static final int EXPECTED_FLOWER_SOURCE_TRIANGLES = 154_711;
    private static final int SOURCE_VERTEX_STRIDE = 32;
    private static final int RUNTIME_POSITION_UV_STRIDE = 20;
    private static final int TRANSFORM_TEXTURE_WIDTH = 1024;
    // Filament 1.71.4 EngineEnums.h pins CONFIG_MAX_INSTANCES to 64 for native
    // PerRenderableData. Larger authored groups are split without changing population or bounds.
    private static final int NATIVE_INSTANCE_BUFFER_GROUP_LIMIT = 64;
    private static final int EXPECTED_NATIVE_GRASS_GROUPS = 581;
    private static final int EXPECTED_NATIVE_FLOWER_GROUPS = 117;
    private static final int EXPECTED_NATIVE_GROUPS =
        EXPECTED_NATIVE_GRASS_GROUPS + EXPECTED_NATIVE_FLOWER_GROUPS;
    private static final int EXPECTED_PROJECTED_ERROR_FAMILIES = 2;
    private static final int EXPECTED_PROJECTED_ERROR_INSTANCES = 7_210;
    private static final int EXPECTED_PROJECTED_ERROR_NATIVE_GROUPS = 164;
    private static final long EXPECTED_PROJECTED_ERROR_SOURCE_TRIANGLES = 331_338L;
    private static final int AETHER_GRASS_TRIANGLES_PER_INSTANCE = 8;
    private static final int AETHER_FLOWER_TRIANGLES_PER_INSTANCE = 10;
    private static volatile int deviceTwinAetherGrassTriangles =
        AETHER_GRASS_TRIANGLES_PER_INSTANCE;
    private static volatile int deviceTwinAetherFlowerTriangles =
        AETHER_FLOWER_TRIANGLES_PER_INSTANCE;
    private final int aetherGrassTrianglesPerInstance = diagnosticAetherBudget(
        deviceTwinAetherGrassTriangles, AETHER_GRASS_TRIANGLES_PER_INSTANCE);
    private final int aetherFlowerTrianglesPerInstance = diagnosticAetherBudget(
        deviceTwinAetherFlowerTriangles, AETHER_FLOWER_TRIANGLES_PER_INSTANCE);
    // Identity scale: Field colour is authored albedo under current lighting, never a darkening
    // filter.  The stable AETHER identifier remains only for binary/readback compatibility.
    private static final float AETHER_APPEARANCE_SCALE = 1.0f;
    private static final float FIELD_MAX_COVERAGE_SCALE = 1.18f;
    // One bounded foliage profile for this architecture probe. Source reflectance is spatial
    // (sqrt(0.5 * authoredSpecular)); 0.5 is its representative dielectric adapter, not exact
    // texture parity. B intentionally tests a descriptor instead of another fragment lookup.
    private static final float FIELD_COMPACT_ROUGHNESS = 0.5f;
    private static final float FIELD_COMPACT_REFLECTANCE = 0.5f;
    private static final float FIELD_COMPACT_THICKNESS = 0.5f;
    private static final float FIELD_COMPACT_SUBSURFACE_POWER = 12.234f;
    private static final float FIELD_COMPACT_NORMAL_VARIANCE_SCALE = 1.0f;
    private static final float FIELD_COMPACT_MAX_NORMAL_VARIANCE = 0.2f;
    private static final float INTERACTION_RADIUS_M = 1.1f;
    private static final float INTERACTION_STRENGTH_M = 2.0f;
    private static final float MASK_THRESHOLD = 0.3333f;
    private static final float IMPORTANCE_EXACT_ENTER_METERS = 18.0f;
    private static final float IMPORTANCE_EXACT_EXIT_METERS = 22.0f;
    private static final float IMPORTANCE_FOVEAL_MAX_METERS = 42.0f;
    private static final float IMPORTANCE_FOVEAL_COSINE = 0.8660254f;
    private static final float IMPORTANCE_CAMERA_MOVE_METERS = 0.25f;
    private static final float IMPORTANCE_FORWARD_DOT_UPDATE = 0.9994f;
    private static final String MATERION_TARGET_FAMILY = "SM_BladeGrassVer2";
    private static final String MATERION_TARGET_MATERIAL =
        "MEADOW_BLADE_GRASS_V2_OPAQUE_SENSUS";
    private static final String FORMA_EXACT_PACKED_SPECULAR_CANDIDATE =
        "FORMA_EXACT_OPAQUE_NORMAL_SPECULAR_PACK_V1";
    private static final String MAIN_PASS_FIRST_STRIKE_CANDIDATE =
        "FORMA_EXACT_SOURCE_MATERIAL_STATE_CANONICALIZATION_V1";
    private static final long MATERION_CAP_OPAQUE = 1L << 0;
    private static final long MATERION_CAP_TWO_SIDED = 1L << 1;
    private static final long MATERION_CAP_NORMAL = 1L << 2;
    private static final long MATERION_CAP_AO = 1L << 3;
    private static final long MATERION_CAP_SOURCE_SPECULAR = 1L << 4;
    private static final long MATERION_CAP_INTERACTION = 1L << 5;

    /** Explicit non-persistent material modes for bounded device attribution only. */
    public enum DiagnosticMode {
        CURRENT,
        ALPHA_FLOOR,
        BASE_LIT,
        BASE_NORMAL_LIT,
        BASE_AO_LIT,
        MOBILE_V1,
        MOBILE_COVERAGE_V1,
        SOURCE_SEMANTIC_FOLIAGE_V1,
        NATIVE_INSTANCE_BUFFER_V1,
        T3_MASK_AWARE_DEPTH_V1,
        V3_FAST_RESPONSE,
        V3_NO_SPECULAR
    }

    /** Normal runtime owner. This is independent from temporary diagnostic overrides. */
    public enum RuntimeMaterialTier {
        STATIC_PATCH_V1,
        EXACT,
        MOBILE_V1,
        MOBILE_COVERAGE_V1,
        SOURCE_SEMANTIC_FOLIAGE_V1,
        NATIVE_INSTANCE_BUFFER_V1,
        T3_MASK_AWARE_DEPTH_V1,
        TESSERA_IMPORTANCE_V1,
        V3_FAST_RESPONSE
    }

    /** Fixed source-proportional mobile population adapter; never claims Meadow density parity. */
    public enum GeometryMode {
        LEGACY_ONE_GRASS_FAMILY,
        SOURCE_MEADOW_REFERENCE_MIX_FIXED_BUDGET_V1
    }

    /** Allocation scope only; it never selects a visible representation by itself. */
    public enum CandidateResidencyProfile {
        NONE,
        FIELD_F0_ONLY,
        ALL
    }

    /** Diagnostic-only V3 component isolation; never persisted as a runtime quality tier. */
    public enum V3CostDiscriminator {
        FULL_CURRENT,
        NO_SHADOW_RECEIVE,
        NO_SPECULAR
    }

    /** Session C diagnostic ladder; it is never a production material tier or Forma. */
    public enum MaterionTournamentMode {
        SOURCE,
        T1_ONE_SIDED,
        F1_TARGET_FAMILY_HIDDEN,
        L1_UNLIT_BASE,
        D1_BASE_LIT,
        D2_BASE_AO_LIT,
        D3_BASE_AO_NORMAL_LIT,
        D4_FULL_SOURCE_SHARED
    }

    /** Diagnostic-only decomposition over exact canonical Field WorkUnit membership. */
    public enum UnifiedFieldSourceCostMode {
        SOURCE,
        BASE_LIT_CURRENT,
        COMPACT_CURRENT,
        UNLIT_BASE
    }

    private final AssetManager assets;
    private final Engine engine;
    private final Scene scene;
    private final com.google.android.filament.View view;
    /** Gate 0 lifecycle owner: SOURCE does not allocate an optimization candidate universe. */
    private final boolean optimizationCandidatesEnabled;
    private final boolean fieldCandidatesEnabled;
    private final boolean sensusCandidatesEnabled;
    private final CandidateResidencyProfile candidateResidencyProfile;
    private final List<Integer> entities = new ArrayList<>();
    private final List<Integer> grassEntities = new ArrayList<>();
    private final List<Integer> flowerEntities = new ArrayList<>();
    private final List<Integer> aetherGrassEntities = new ArrayList<>();
    private final List<Integer> aetherFlowerEntities = new ArrayList<>();
    private final List<SolumCanonicalWorkUnitV1> unifiedFieldWorkUnits =
        new ArrayList<>();
    private final Map<String, MaterialInstance> aetherFieldMaterialPool = new HashMap<>();
    private final List<MaterialInstance> aetherFieldMaterialInstances = new ArrayList<>();
    private final Map<String, MaterialInstance> fieldCompactMaterialPool = new HashMap<>();
    private final List<MaterialInstance> fieldCompactMaterialInstances = new ArrayList<>();
    private final List<FieldAppearanceBinding> fieldAppearanceBindings = new ArrayList<>();
    private final List<Box> staticBounds = new ArrayList<>();
    private final List<Box> interactionBounds = new ArrayList<>();
    private final List<MaterialInstance> tileMaterials = new ArrayList<>();
    private final List<Material> sourceMaterialOwners = new ArrayList<>();
    private final List<MaterialInstance> mainPassSharedByEntity = new ArrayList<>();
    private final Map<ExactSourceMaterialStateKey, MaterialInstance>
        mainPassSharedPool = new HashMap<>();
    private final List<MaterialInstance> mainPassSharedMaterials = new ArrayList<>();
    private final List<DiagnosticMaterialBinding> diagnosticBindings = new ArrayList<>();
    private final EnumMap<DiagnosticMode, List<MaterialInstance>> diagnosticMaterialInstances =
        new EnumMap<>(DiagnosticMode.class);
    private final List<Texture> textures = new ArrayList<>();
    private final List<VertexBuffer> vertexBuffers = new ArrayList<>();
    private final List<IndexBuffer> indexBuffers = new ArrayList<>();
    private final SolumFilamentInstanceBufferBridge instanceBufferBridge =
        new SolumFilamentInstanceBufferBridge();
    private final List<Object> nativeInstanceBuffers = new ArrayList<>();
    private final List<Integer> projectedErrorEntities = new ArrayList<>();
    private final List<MaterialInstance> projectedErrorMaterials = new ArrayList<>();
    private final List<Object> projectedErrorInstanceBuffers = new ArrayList<>();
    private final List<ProjectedErrorRenderable> projectedErrorRenderables =
        new ArrayList<>();
    private final Map<MaterionInstanceKey, MaterialInstance> materionSharedPool =
        new HashMap<>();
    private final List<MaterialInstance> materionSharedMaterials = new ArrayList<>();
    private final Map<String, ProjectedErrorFamilyContract> projectedErrorFamilies =
        new HashMap<>();
    private SolumMaterionFormaV1.Analysis materionAnalysis;
    private SolumMaterionFormaV1.RuntimeReadback materionReadback =
        SolumMaterionFormaV1.RuntimeReadback.idle();
    private String materionPreparationFailure = "NONE";
    private boolean mainPassFirstStrikeRequested;
    private boolean mainPassFirstStrikeActual;
    private boolean mainPassFirstStrikeEffective;
    private boolean mainPassFirstStrikeHealthy = true;
    private String mainPassFirstStrikeFallbackReason = "SOURCE_IDLE";
    private int mainPassFirstStrikePreparedRecords;
    private int mainPassFirstStrikeEffectiveRecords;
    private int mainPassFirstStrikeFallbackRecords;

    private VertexBuffer vertexBuffer;
    private IndexBuffer indexBuffer;
    private Material material;
    private Material nativeInstanceBufferMaskedMaterial;
    private Material aetherOpaqueMaterial;
    private Material aetherMaskedMaterial;
    private MaterialInstance aetherOpaqueMaterialInstance;
    private MaterialInstance aetherMaskedMaterialInstance;
    private Material fieldCompactOpaqueMaterial;
    private Material fieldCompactMaskedMaterial;
    private MaterialInstance fieldCompactOpaqueMaterialInstance;
    private MaterialInstance fieldCompactMaskedMaterialInstance;
    private Material sensusMidHqMaskedMaterial;
    private Material sensusMidHqOpaqueMaterial;
    private Material sensusMidMaskedMaterial;
    private Material sensusMidOpaqueMaterial;
    private Material sensusFarMaskedMaterial;
    private Material sensusFarOpaqueMaterial;
    private Material formaPackedSourceOpaqueMaterial;
    private Material formaPackedMidHqOpaqueMaterial;
    private final EnumMap<MaterionTournamentMode, Material>
        materionTournamentMaterialOwners = new EnumMap<>(MaterionTournamentMode.class);
    private final EnumMap<MaterionTournamentMode, MaterialInstance>
        materionTournamentMaterialInstances = new EnumMap<>(MaterionTournamentMode.class);
    /**
     * R27 destructive cost-basis oracle. Entries stay index-aligned with {@link #entities}; a
     * null entry means the source material is required for that renderable. These instances are
     * never selected by production policy.
     */
    private final List<MaterialInstance> mainColorBasisOpaqueGrassMaterials =
        new ArrayList<>();
    private final List<MaterialInstance> unifiedFieldSourceBaseLitMaterials =
        new ArrayList<>();
    private UnifiedFieldSourceCostMode unifiedFieldSourceCostRequested =
        UnifiedFieldSourceCostMode.SOURCE;
    private UnifiedFieldSourceCostMode unifiedFieldSourceCostActual =
        UnifiedFieldSourceCostMode.SOURCE;
    private int unifiedFieldSourceCostSelected;
    private int unifiedFieldSourceCostFallbacks;
    private String unifiedFieldSourceCostStatus = "SOURCE_IDLE";
    private boolean mainColorBasisRequested;
    private boolean mainColorBasisActual;
    private String mainColorBasisFallbackReason = "SOURCE_IDLE";
    private int mainColorBasisEligibleGroups;
    private int mainColorBasisEligiblePopulation;
    private MaterionTournamentMode materionTournamentRequested =
        MaterionTournamentMode.SOURCE;
    private MaterionTournamentMode materionTournamentActual =
        MaterionTournamentMode.SOURCE;
    private int materionTournamentEffectiveRecords;
    private int materionTournamentFallbackRecords;
    private String materionTournamentStatus = "SOURCE_IDLE";
    private boolean materionTournamentDoubleSidedActual = true;
    private String materionTournamentCullingModeActual = "NONE";
    private boolean materionTournamentTargetVisibleActual = true;
    private String materionTournamentApplyStage = "IDLE";
    private String materionTournamentFailureCode = "NONE";
    private String materionTournamentFailureDetail = "NONE";
    private boolean materionTournamentResourcePresent = true;
    private boolean materionTournamentMaterialPresent = true;
    private boolean materionTournamentSourceFallbackAvailable = true;
    private final EnumMap<DiagnosticMode, Material> diagnosticMaterials =
        new EnumMap<>(DiagnosticMode.class);
    private Material mobileCoverageFlowerMaterial;
    private Material staticPatchGrassMaterial;
    private Material staticPatchInteractiveGrassMaterial;
    private Material staticPatchFlowerMaterial;
    private final List<MaterialInstance> staticPatchGrassMaterials = new ArrayList<>();
    private final List<MaterialInstance> staticPatchInteractiveGrassMaterials =
        new ArrayList<>();
    private final List<SolumStaticPatchAsset.Patch> staticPatchContracts = new ArrayList<>();
    private final List<Boolean> staticPatchInteractionActive = new ArrayList<>();
    private Texture transformTexture;
    private Texture flowerTransformTexture;
    private Texture baseColorAoTexture;
    private Texture normalOpacityTexture;
    private Texture sourceSpecularTexture;
    private Texture normalSpecularTexture;
    private JSONObject outputProofs;
    private int requestedSurfaceTextureResolution;
    private int surfaceTextureResolution;
    private String surfaceTextureFallbackReason = "none";
    private boolean ready;
    private String status = "not_initialized";
    private int instanceCount;
    private int tileCount;
    private int flowerInstanceCount;
    private int flowerSpeciesCount;
    private int flowerRenderGroupCount;
    private int grassSourceTriangleCount;
    private int flowerSourceTriangleCount;
    private boolean characterInteractionActive;
    private float characterInteractionX;
    private float characterInteractionY;
    private float characterInteractionZ;
    private long characterInteractionUpdates;
    private final float[] characterInteractionGlobal = new float[4];
    private boolean characterInteractionGlobalUploaded;
    private boolean diagnosticGrassVisible = true;
    private boolean diagnosticFlowersVisible = true;
    private boolean aetherValueProofRequested;
    private boolean aetherValueProofActual;
    private boolean aetherValueProofPrepared;
    private String aetherValueProofStatus = "NOT_PREPARED";
    private long aetherGeometryLogicalBytes;
    private long aetherMaterialPackageBytes;
    private long aetherPrimitiveCount;
    private int aetherGrassSampleGeometryCount;
    private int aetherFlowerSampleGeometryCount;
    private boolean maskedFlowerFieldProbeRequested;
    private boolean maskedFlowerFieldProbeActual;
    private String maskedFlowerFieldProbeStatus = "INACTIVE";
    private double aetherCoverageScaleSum;
    private int aetherCoverageScaleSampleCount;
    private float aetherCoverageScaleMinimum = 1.0f;
    private float aetherCoverageScaleMaximum = 1.0f;
    private boolean fieldCompactResolveRequested;
    private boolean fieldCompactResolveActual;
    private boolean fieldCompactResolvePrepared;
    private String fieldCompactResolveStatus = "NOT_PREPARED";
    private boolean fieldExactOpaqueProbeRequested;
    private boolean fieldExactOpaqueProbeActual;
    private String fieldExactOpaqueProbeStatus = "SOURCE_IDLE";
    private boolean hybridFieldM1Requested;
    private boolean hybridFieldM1Actual;
    private String hybridFieldM1Status = "SOURCE_IDLE";
    private int hybridFieldM1SourceGroups;
    private int hybridFieldM1ClusterGroups;
    private int hybridFieldM1SurfaceElementGroups;
    private int hybridFieldM1AggregateCoverageGroups;
    private int hybridFieldM1SourcePopulation;
    private int hybridFieldM1ClusterPopulation;
    private int hybridFieldM1SurfaceElementPopulation;
    private int hybridFieldM1AggregateCoveragePopulation;
    private long hybridFieldM1SourcePrimitives;
    private long hybridFieldM1ClusterPrimitives;
    private long hybridFieldM1SurfaceElementPrimitives;
    private long hybridFieldM1AggregateCoveragePrimitives;
    private long hybridFieldM1AvoidedPrimitives;
    private float hybridFieldM1MinimumProjectedError = Float.POSITIVE_INFINITY;
    private float hybridFieldM1MaximumProjectedError = Float.NEGATIVE_INFINITY;
    private float hybridFieldM1MinimumClusterProjectedError = Float.POSITIVE_INFINITY;
    private float hybridFieldM1MaximumClusterProjectedError = Float.NEGATIVE_INFINITY;
    private float hybridFieldM1MinimumSelectedClusterProjectedError =
        Float.POSITIVE_INFINITY;
    private float hybridFieldM1MaximumSelectedClusterProjectedError =
        Float.NEGATIVE_INFINITY;
    private int hybridFieldM1AdaptiveGeometryCandidateCount;
    private int hybridFieldM1MinimumSelectedClusterPrimitives = Integer.MAX_VALUE;
    private int hybridFieldM1MaximumSelectedClusterPrimitives;
    private boolean unifiedFieldMaterialBindingRequested;
    private boolean unifiedFieldMaterialBindingActual;
    private int unifiedFieldMaterialBindingsAttempted;
    private int unifiedFieldMaterialBindingsSucceeded;
    private int unifiedFieldMaterialBindingsFailed;
    private String unifiedFieldMaterialBindingStatus = "NOT_REQUESTED";
    // Diagnostic-only physical receipt. The marker is bound to the actual alternate Field entity,
    // never drawn as an overlay and never selected by asset name.
    private MaterialInstance unifiedFieldCanaryMaterial;
    private Texture unifiedFieldCanaryTexture;
    private long unifiedFieldCanaryStableId;
    private int unifiedFieldCanaryEntity;
    private boolean unifiedFieldCanaryRequested;
    private boolean unifiedFieldCanaryActual;
    private String unifiedFieldCanaryStatus = "NOT_REQUESTED";
    private long fieldCompactMaterialPackageBytes;
    private String fieldCompactOpaquePackageSha256 = "UNKNOWN";
    private String fieldCompactMaskedPackageSha256 = "UNKNOWN";
    private final StringBuilder fieldGeometryFingerprintInput = new StringBuilder();
    private float fieldNormalVarianceMinimum = Float.POSITIVE_INFINITY;
    private float fieldNormalVarianceMaximum = Float.NEGATIVE_INFINITY;
    private long fieldAppearanceRevision;
    private long sourceBytesRead;
    private long knownUploadBytes;
    private long activeLogicalPayloadBytes;
    private DiagnosticMode diagnosticMode = DiagnosticMode.CURRENT;
    private String diagnosticModeName = DiagnosticMode.CURRENT.name();
    private long diagnosticModeSwitches;
    private String diagnosticReadbackStatus = "CURRENT_NOT_VERIFIED";
    private RuntimeMaterialTier runtimeMaterialTier = RuntimeMaterialTier.EXACT;
    private String runtimeMaterialReadbackStatus = "EXACT_NOT_VERIFIED";
    private final List<Boolean> tesseraImportanceExact = new ArrayList<>();
    private final List<float[]> tesseraImportanceCenters = new ArrayList<>();
    private final List<float[]> tesseraImportanceHalfExtents = new ArrayList<>();
    private int tesseraImportanceExactGroupCount;
    private int tesseraImportanceMobileGroupCount;
    private int tesseraImportanceMaskedGroupCount;
    private int tesseraImportanceOpaqueGroupCount;
    private long tesseraImportanceRevision;
    private long tesseraImportanceMaterialSwitches;
    private String tesseraImportanceStatus = "INACTIVE";
    private float tesseraImportanceLastCameraX = Float.NaN;
    private float tesseraImportanceLastCameraY = Float.NaN;
    private float tesseraImportanceLastCameraZ = Float.NaN;
    private float tesseraImportanceLastForwardX = Float.NaN;
    private float tesseraImportanceLastForwardY = Float.NaN;
    private float tesseraImportanceLastForwardZ = Float.NaN;
    private float tesseraImportanceLastCharacterX = Float.NaN;
    private float tesseraImportanceLastCharacterY = Float.NaN;
    private float tesseraImportanceLastCharacterZ = Float.NaN;
    private boolean tesseraImportanceLastCharacterActive;
    private V3CostDiscriminator v3CostDiscriminator =
        V3CostDiscriminator.FULL_CURRENT;
    private final List<Boolean> v3ShadowReceiverBaseline = new ArrayList<>();
    private String v3CostDiscriminatorStatus = "inactive";
    private boolean staticPatchBackendActive;
    private boolean nativeInstanceBufferBackendActive;
    private String nativeInstanceBufferStatus = "INACTIVE";
    private final GeometryMode requestedGeometryMode;
    private GeometryMode actualGeometryMode = GeometryMode.LEGACY_ONE_GRASS_FAMILY;
    private String geometryReadbackStatus = "NOT_INITIALIZED";
    private int grassFamilyCount = 1;
    private int initializedFlowerFamilyCount;
    private int grassRenderGroupCount;
    private int staticPatchInteractionGroupCount;
    private long staticPatchLogicalBytes;
    private String staticPatchVisibilityDepthPolicy = "CURRENT_DEPTH_PATH";
    private SolumMeadowProjectedErrorSelector projectedErrorSelector;
    private final SolumSensusConductor sensusConductor = new SolumSensusConductor();
    private SolumScenexusSensusAdapter.Result scenexusAuthority;
    private String scenexusAuthorityStatus = "NOT_BOUND";
    private CardinalManager cardinalManager;
    private long cardinalDecisionRevision = 1L;
    private long cardinalMainPassOrderingRevision = 1L;
    private long[] cardinalDecisionFingerprints = new long[0];
    private ByteBuffer cardinalDecisionPayload;
    private boolean cardinalResidentsPublished;
    private boolean unifiedCardinalExternalOwner;
    // Normal user SENSUS ON owns the full Cardinal V1 stack. This flag is a session-only
    // debug A/B override, never a second required user control.
    private boolean cardinalStructureReuseRequested = true;
    private String cardinalNativeStatus = "NOT_INITIALIZED";
    private long sensusGeometryRevision = 1L;
    private long sensusRepresentationRevision = 1L;
    private long sensusMaterialRevision = 1L;
    private long sensusInteractionRevision = 1L;
    private final SolumCanonicalWorkUnitV1.RevisionAuthority
            unifiedFieldRevisionAuthority =
        new SolumCanonicalWorkUnitV1.RevisionAuthority() {
            @Override public long geometryRevision() {
                return sensusGeometryRevision;
            }
            @Override public long materialRevision() {
                return sensusMaterialRevision;
            }
            @Override public long resourceRevision() {
                return sensusRepresentationRevision;
            }
        };
    private SolumMeadowProjectedErrorSelector.Mode projectedErrorRequestedMode =
        SolumMeadowProjectedErrorSelector.Mode.MEADOW_REP_BASELINE_R22;
    private boolean projectedErrorProofReady;
    private boolean projectedErrorConstructionFailed;
    private String projectedErrorStatus = "NOT_PREPARED";
    private long projectedErrorClusterBufferBytes;
    private long projectedErrorClusterAtlasBytes;
    private boolean projectedErrorForceMidDiagnosticRequested;
    private boolean projectedErrorForceMidDiagnosticActual;
    private int projectedErrorForceMidGroupsInScene;
    private boolean projectedErrorSelectorFrozen;
    private String projectedErrorFreezeStatus = "NOT_FROZEN";
    private long projectedErrorFrozenMembershipHash;
    private String projectedErrorFrozenSnapshotJson = "{}";
    private long projectedErrorSelectorEvalCalls;
    private long projectedErrorSelectorEvalNanos;
    private long projectedErrorSelectorFrozenBypassCalls;
    private long projectedErrorMembershipApplyCalls;
    private long projectedErrorMembershipApplyNanos;
    private long projectedErrorSceneAddCount;
    private long projectedErrorSceneAddNanos;
    private long projectedErrorSceneRemoveCount;
    private long projectedErrorSceneRemoveNanos;
    private long projectedErrorLastSelectorEvalNanos;
    private long projectedErrorLastMembershipApplyNanos;
    private long projectedErrorLastSceneAddNanos;
    private long projectedErrorLastSceneRemoveNanos;
    private long projectedErrorLastSceneAddMaxNanos;
    private long projectedErrorLastSceneRemoveMaxNanos;
    private long projectedErrorMembershipHash;
    // Diagnostic-only durable receipt state. These fields observe the existing initialization
    // transaction and never select a geometry, texture, material, visibility or fallback path.
    private final StringBuilder initializationTrace = new StringBuilder();
    private final StringBuilder initializationFailureTrace = new StringBuilder();
    private String initializationStage = "NOT_STARTED";
    private String initializationExceptionClass = "none";
    private String initializationExceptionMessage = "none";
    private String initializationRootCauseClass = "none";
    private String initializationRootCauseMessage = "none";
    private String initializationTextureActual = "NONE";
    private int initializationEntityCount;
    private int initializationGrassGroupCount;
    private int initializationFlowerGroupCount;
    private int initializationFamilyCount;

    public SolumPremiumGrassRenderer(
            AssetManager assets,
            Engine engine,
            Scene scene,
            com.google.android.filament.View view,
            int surfaceTextureResolution) {
        this(
            assets, engine, scene, view, surfaceTextureResolution,
            RuntimeMaterialTier.EXACT, GeometryMode.LEGACY_ONE_GRASS_FAMILY);
    }

    public SolumPremiumGrassRenderer(
            AssetManager assets,
            Engine engine,
            Scene scene,
            com.google.android.filament.View view,
            int surfaceTextureResolution,
            RuntimeMaterialTier initialTier) {
        this(assets, engine, scene, view, surfaceTextureResolution, initialTier,
            GeometryMode.LEGACY_ONE_GRASS_FAMILY);
    }

    public SolumPremiumGrassRenderer(
            AssetManager assets, Engine engine, Scene scene,
            com.google.android.filament.View view, int surfaceTextureResolution,
            RuntimeMaterialTier initialTier, GeometryMode geometryMode) {
        this(assets, engine, scene, view, surfaceTextureResolution, initialTier,
            geometryMode, true);
    }

    public SolumPremiumGrassRenderer(
            AssetManager assets, Engine engine, Scene scene,
            com.google.android.filament.View view, int surfaceTextureResolution,
            RuntimeMaterialTier initialTier, GeometryMode geometryMode,
            boolean optimizationCandidatesEnabled) {
        this(assets, engine, scene, view, surfaceTextureResolution, initialTier,
            geometryMode, optimizationCandidatesEnabled
                ? CandidateResidencyProfile.ALL : CandidateResidencyProfile.NONE);
    }

    public SolumPremiumGrassRenderer(
            AssetManager assets, Engine engine, Scene scene,
            com.google.android.filament.View view, int surfaceTextureResolution,
            RuntimeMaterialTier initialTier, GeometryMode geometryMode,
            CandidateResidencyProfile candidateResidencyProfile) {
        if (assets == null || engine == null || scene == null || view == null) {
            throw new IllegalArgumentException("grass_renderer_dependencies_missing");
        }
        if (initialTier == null) {
            throw new IllegalArgumentException("grass_renderer_initial_tier_missing");
        }
        if (geometryMode == null) throw new IllegalArgumentException("grass_geometry_mode_missing");
        requireTextureResolution(surfaceTextureResolution);
        this.assets = assets;
        this.engine = engine;
        this.cardinalManager = engine.getCardinalManager();
        this.scene = scene;
        this.view = view;
        this.requestedSurfaceTextureResolution = surfaceTextureResolution;
        this.surfaceTextureResolution = surfaceTextureResolution;
        this.runtimeMaterialTier = initialTier;
        this.requestedGeometryMode = geometryMode;
        if (candidateResidencyProfile == null) {
            throw new IllegalArgumentException("grass_candidate_residency_profile_missing");
        }
        this.candidateResidencyProfile = candidateResidencyProfile;
        this.fieldCandidatesEnabled = candidateResidencyProfile
            != CandidateResidencyProfile.NONE;
        this.sensusCandidatesEnabled = candidateResidencyProfile
            == CandidateResidencyProfile.ALL;
        this.optimizationCandidatesEnabled = fieldCandidatesEnabled
            || sensusCandidatesEnabled;
        this.runtimeMaterialReadbackStatus = initialTier.name() + "_NOT_VERIFIED";
    }

    public void initialize() {
        if (ready) return;
        RuntimeMaterialTier requestedTier = runtimeMaterialTier;
        release();
        beginInitializationReceipt();
        recordInitializationStage("START");
        runtimeMaterialTier = requestedTier;
        runtimeMaterialReadbackStatus = requestedTier.name() + "_NOT_VERIFIED";
        try {
            boolean staticPatchRequested =
                runtimeMaterialTier == RuntimeMaterialTier.STATIC_PATCH_V1;
            boolean nativeInstanceBufferRequested =
                runtimeMaterialTier == RuntimeMaterialTier.NATIVE_INSTANCE_BUFFER_V1;
            if (nativeInstanceBufferRequested && !instanceBufferBridge.isSupported()) {
                throw new IllegalStateException(
                    "filament_r22_instance_buffer_api_unavailable_fail_closed");
            }
            byte[] manifestBytes = readAsset(MANIFEST, 512 * 1024);
            recordInitializationStage("MANIFEST_OPEN_OK");
            JSONObject manifest = new JSONObject(new String(
                manifestBytes, java.nio.charset.StandardCharsets.UTF_8));
            require(
                "solum.private-premium-grass/v1".equals(manifest.getString("schema")),
                "manifest_schema");
            JSONObject acceptance = manifest.getJSONObject("acceptance");
            require(
                acceptance.getBoolean("sourceInstancesVerifiedBeforeAdaptation"),
                "source_instances_verified");
            require(acceptance.getBoolean("userApprovedDensityAdaptation"),
                "density_adaptation");
            require(acceptance.getBoolean("runtimeInstancesPreserved"),
                "runtime_instances");
            require(acceptance.getBoolean("sourceIndicesUnique"), "source_unique");
            require(acceptance.getBoolean("sourceInstancesOnExactMeadow"), "terrain_identity");
            JSONObject translation = manifest.getJSONObject("translation");
            require(
                translation.getInt("sourceInstanceCount") == EXPECTED_SOURCE_INSTANCES,
                "source_instance_count");
            require(
                translation.getInt("runtimeInstanceCount") == EXPECTED_INSTANCES,
                "runtime_instance_count");
            require(Math.abs(translation.getDouble("runtimeKeepRatio") - 0.35) < 1.0e-9,
                "runtime_keep_ratio");
            JSONObject outputs = manifest.getJSONObject("outputs");
            outputProofs = outputs;
            verifyInstanceLinearBasis(
                translation.getJSONObject("instanceLinearBasis"), "grass");
            recordInitializationStage("MANIFEST_SCHEMA_POLICY_ACCEPTED");

            byte[] tileBytes = verifiedAsset(outputs, TILES, 2 * 1024 * 1024);
            byte[] geometryBytes = verifiedAsset(outputs, GEOMETRY, 64 * 1024);
            // Static patches still consume the hash-bound affine transforms on the CPU to
            // reconstruct each instance's tangent frame exactly. They are not uploaded as the
            // legacy GPU transform texture.
            byte[] transformBytes = verifiedAsset(outputs, TRANSFORMS, 8 * 1024 * 1024);
            byte[] flowerManifestBytes =
                verifiedAsset(outputs, FLOWER_MANIFEST, 512 * 1024);
            byte[] materialBytes = staticPatchRequested ? null
                : verifiedAsset(
                    outputs,
                    nativeInstanceBufferRequested
                        ? NATIVE_INSTANCE_BUFFER_OPAQUE_V1_MATERIAL : MATERIAL,
                    2 * 1024 * 1024);
            byte[] nativeInstanceBufferMaskedMaterialBytes =
                nativeInstanceBufferRequested
                    ? verifiedAsset(
                        outputs, NATIVE_INSTANCE_BUFFER_V1_MATERIAL,
                        2 * 1024 * 1024)
                    : null;
            byte[] sensusMidMaskedBytes = nativeInstanceBufferRequested
                    && sensusCandidatesEnabled
                ? verifiedAsset(outputs, SENSUS_MID_MASKED_INSTANCE_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] sensusMidOpaqueBytes = nativeInstanceBufferRequested
                    && sensusCandidatesEnabled
                ? verifiedAsset(outputs, SENSUS_MID_OPAQUE_INSTANCE_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] sensusMidHqMaskedBytes = nativeInstanceBufferRequested
                    && sensusCandidatesEnabled
                ? verifiedAsset(outputs, SENSUS_MID_HQ_MASKED_INSTANCE_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] sensusMidHqOpaqueBytes = nativeInstanceBufferRequested
                    && sensusCandidatesEnabled
                ? verifiedAsset(outputs, SENSUS_MID_HQ_OPAQUE_INSTANCE_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] sensusFarMaskedBytes = nativeInstanceBufferRequested
                    && sensusCandidatesEnabled
                ? verifiedAsset(outputs, SENSUS_FAR_MASKED_INSTANCE_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] sensusFarOpaqueBytes = nativeInstanceBufferRequested
                    && sensusCandidatesEnabled
                ? verifiedAsset(outputs, SENSUS_FAR_OPAQUE_INSTANCE_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] formaPackedSourceOpaqueBytes = nativeInstanceBufferRequested
                    && sensusCandidatesEnabled
                ? verifiedAsset(outputs, FORMA_PACKED_SOURCE_OPAQUE_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] formaPackedMidHqOpaqueBytes = nativeInstanceBufferRequested
                    && sensusCandidatesEnabled
                ? verifiedAsset(outputs, FORMA_PACKED_MID_HQ_OPAQUE_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] tournamentMidHqBaseBytes = nativeInstanceBufferRequested
                    && (sensusCandidatesEnabled || fieldCandidatesEnabled)
                ? verifiedAsset(outputs, TOURNAMENT_MID_HQ_BASE_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] tournamentMidHqBaseAoBytes = nativeInstanceBufferRequested
                    && sensusCandidatesEnabled
                ? verifiedAsset(outputs, TOURNAMENT_MID_HQ_BASE_AO_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] tournamentMidHqBaseAoNormalBytes = nativeInstanceBufferRequested
                    && sensusCandidatesEnabled
                ? verifiedAsset(outputs, TOURNAMENT_MID_HQ_BASE_AO_NORMAL_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            // R27 loads the already hash-bound native unlit package for SOURCE and candidate
            // alike. Selection remains diagnostic-only; keeping the owner resident in both A
            // and B removes material-package residency as a measurement variable.
            byte[] ownerClosureUnlitBaseBytes = nativeInstanceBufferRequested
                ? verifiedAsset(outputs, OWNER_CLOSURE_UNLIT_BASE_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] aetherOpaqueBytes = nativeInstanceBufferRequested
                    && fieldCandidatesEnabled
                ? verifiedAsset(outputs, AETHER_OPAQUE_VISUAL_FIELD_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] aetherMaskedBytes = nativeInstanceBufferRequested
                    && fieldCandidatesEnabled
                ? verifiedAsset(outputs, AETHER_MASKED_VISUAL_FIELD_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] fieldCompactOpaqueBytes = nativeInstanceBufferRequested
                    && fieldCandidatesEnabled
                ? verifiedAsset(outputs, FIELD_COMPACT_OPAQUE_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] fieldCompactMaskedBytes = nativeInstanceBufferRequested
                    && fieldCandidatesEnabled
                ? verifiedAsset(outputs, FIELD_COMPACT_MASKED_V1_MATERIAL,
                    2 * 1024 * 1024) : null;
            byte[] materialFamilyBytes =
                verifiedAsset(outputs, MATERIAL_FAMILIES, 64 * 1024);
            verifyRuntimeMaterialFamilies(new JSONObject(new String(
                materialFamilyBytes, java.nio.charset.StandardCharsets.UTF_8)));
            JSONObject flowerManifest = new JSONObject(new String(
                flowerManifestBytes, java.nio.charset.StandardCharsets.UTF_8));
            require(
                "solum.private-premium-meadow-flowers/v1".equals(
                    flowerManifest.getString("schema")),
                "flower_manifest_schema");
            JSONObject flowerAcceptance = flowerManifest.getJSONObject("acceptance");
            require(flowerAcceptance.getBoolean("sourceFlowerInstancesPreserved"),
                "flower_instances_preserved");
            require(flowerAcceptance.getBoolean("speciesPreserved"),
                "flower_species_preserved");
            require(flowerAcceptance.getBoolean("sourceInstancesOnExactMeadow"),
                "flower_terrain_identity");
            verifyInstanceLinearBasis(
                flowerManifest.getJSONObject("translation")
                    .getJSONObject("instanceLinearBasis"),
                "flowers");
            JSONObject flowerSelection = flowerManifest.getJSONObject("selection");
            flowerInstanceCount = flowerSelection.getInt("sourceInstanceCount");
            flowerSpeciesCount = flowerSelection.getInt("sourceComponentCount");
            flowerRenderGroupCount =
                flowerManifest.getJSONObject("runtime").getInt("drawGroupCount");
            require(flowerInstanceCount == EXPECTED_FLOWER_INSTANCES,
                "flower_instance_count");
            require(flowerSpeciesCount == EXPECTED_FLOWER_SPECIES,
                "flower_species_count");
            require(
                flowerRenderGroupCount == EXPECTED_FLOWER_RENDER_GROUPS,
                "flower_render_group_count");
            JSONObject flowerOutputs = flowerManifest.getJSONObject("outputs");
            JSONObject flowerTransformContract =
                flowerManifest.getJSONObject("transformTexture");
            require("RGBA32F".equals(flowerTransformContract.getString("format")),
                "flower_transform_format");
            require(flowerTransformContract.getInt("texelsPerInstance") == 3,
                "flower_transform_texels");
            int flowerTransformWidth = flowerTransformContract.getInt("width");
            int flowerTransformHeight = flowerTransformContract.getInt("height");
            require(
                flowerTransformWidth == TRANSFORM_TEXTURE_WIDTH
                    && flowerTransformHeight > 0,
                "flower_transform_dimensions");
            byte[] flowerTransformBytes = verifiedAsset(
                flowerOutputs, FLOWER_TRANSFORMS, 2 * 1024 * 1024);
            require(
                flowerTransformBytes.length
                    == flowerTransformWidth * flowerTransformHeight * 16,
                "flower_transform_payload_size");

            JSONObject tilesContract = new JSONObject(new String(
                tileBytes, java.nio.charset.StandardCharsets.UTF_8));
            require("solum.grass-tiles/v1".equals(tilesContract.getString("schema")),
                "tiles_schema");
            instanceCount = tilesContract.getInt("instanceCount");
            tileCount = tilesContract.getInt("tileCount");
            require(instanceCount == EXPECTED_INSTANCES, "instance_count");
            require(tileCount == EXPECTED_TILES, "tile_count");
            JSONObject transformContract = tilesContract.getJSONObject("transformTexture");
            require("RGBA32F".equals(transformContract.getString("format")),
                "transform_format");
            require(transformContract.getInt("texelsPerInstance") == 3,
                "transform_texels");
            int transformWidth = transformContract.getInt("width");
            int transformHeight = transformContract.getInt("height");
            require(
                transformWidth == TRANSFORM_TEXTURE_WIDTH && transformHeight > 0,
                "transform_dimensions");
            require(transformBytes.length == transformWidth * transformHeight * 16,
                "transform_payload_size");

            Geometry geometry = parseGeometry(geometryBytes);
            require(geometry.vertexCount == EXPECTED_VERTEX_COUNT,
                "geometry_vertices");
            require(geometry.indexCount == EXPECTED_INDEX_COUNT,
                "geometry_indices");
            grassSourceTriangleCount = Math.multiplyExact(
                instanceCount, geometry.indexCount / 3);
            require(
                grassSourceTriangleCount == EXPECTED_GRASS_SOURCE_TRIANGLES,
                "grass_source_triangle_count");
            initializeSurfaceTexturesWithExplicitFallback(outputs);
            if (staticPatchRequested && requestedGeometryMode
                    == GeometryMode.SOURCE_MEADOW_REFERENCE_MIX_FIXED_BUDGET_V1) {
                throw new IllegalStateException("static_patch_variety_geometry_unsupported_fail_closed");
            }
            if (staticPatchRequested) {
                byte[] staticManifestBytes = verifiedAsset(
                    outputs, STATIC_PATCH_MANIFEST, 512 * 1024);
                SolumStaticPatchAsset staticAsset =
                    new SolumStaticPatchAsset(staticManifestBytes);
                require("private_premium_grass".equals(staticAsset.getAssetId()),
                    "static_patch_asset_id");
                require(TRANSFORMS.equals(staticAsset.getInstanceTransformSource()),
                    "static_patch_transform_source");
                byte[] staticPositions = verifiedAsset(
                    outputs, STATIC_PATCH_POSITIONS, 16 * 1024 * 1024);
                byte[] staticMaterialBytes = verifiedAsset(
                    outputs, STATIC_OPAQUE_MOBILE_V1_MATERIAL, 2 * 1024 * 1024);
                byte[] staticInteractiveMaterialBytes = verifiedAsset(
                    outputs, STATIC_INTERACTIVE_OPAQUE_MOBILE_V1_MATERIAL,
                    2 * 1024 * 1024);
                byte[] flowerMaterialBytes = verifiedAsset(
                    outputs, MOBILE_V1_MATERIAL, 2 * 1024 * 1024);
                createFlowerTransformTexture(
                    flowerTransformBytes, flowerTransformWidth, flowerTransformHeight);
                createStaticPatchGrass(
                    staticAsset, staticPositions, transformBytes, geometry,
                    staticMaterialBytes, staticInteractiveMaterialBytes);
                staticPatchFlowerMaterial = createMaterial(flowerMaterialBytes);
                staticPatchBackendActive = true;
                grassRenderGroupCount = EXPECTED_TILES;
            } else {
                material = createMaterial(materialBytes);
                nativeInstanceBufferMaskedMaterial = nativeInstanceBufferRequested
                    ? createMaterial(nativeInstanceBufferMaskedMaterialBytes) : null;
                aetherOpaqueMaterial = nativeInstanceBufferRequested
                        && fieldCandidatesEnabled
                    ? createMaterial(aetherOpaqueBytes) : null;
                aetherMaskedMaterial = nativeInstanceBufferRequested
                        && fieldCandidatesEnabled
                    ? createMaterial(aetherMaskedBytes) : null;
                fieldCompactOpaqueMaterial = nativeInstanceBufferRequested
                        && fieldCandidatesEnabled
                    ? createMaterial(fieldCompactOpaqueBytes) : null;
                fieldCompactMaskedMaterial = nativeInstanceBufferRequested
                        && fieldCandidatesEnabled
                    ? createMaterial(fieldCompactMaskedBytes) : null;
                sensusMidHqMaskedMaterial = nativeInstanceBufferRequested
                        && sensusCandidatesEnabled
                    ? createMaterial(sensusMidHqMaskedBytes) : null;
                sensusMidHqOpaqueMaterial = nativeInstanceBufferRequested
                        && sensusCandidatesEnabled
                    ? createMaterial(sensusMidHqOpaqueBytes) : null;
                sensusMidMaskedMaterial = nativeInstanceBufferRequested
                        && sensusCandidatesEnabled
                    ? createMaterial(sensusMidMaskedBytes) : null;
                sensusMidOpaqueMaterial = nativeInstanceBufferRequested
                        && sensusCandidatesEnabled
                    ? createMaterial(sensusMidOpaqueBytes) : null;
                sensusFarMaskedMaterial = nativeInstanceBufferRequested
                        && sensusCandidatesEnabled
                    ? createMaterial(sensusFarMaskedBytes) : null;
                sensusFarOpaqueMaterial = nativeInstanceBufferRequested
                        && sensusCandidatesEnabled
                    ? createMaterial(sensusFarOpaqueBytes) : null;
                formaPackedSourceOpaqueMaterial = nativeInstanceBufferRequested
                        && sensusCandidatesEnabled
                    ? createMaterial(formaPackedSourceOpaqueBytes) : null;
                formaPackedMidHqOpaqueMaterial = nativeInstanceBufferRequested
                        && sensusCandidatesEnabled
                    ? createMaterial(formaPackedMidHqOpaqueBytes) : null;
                if (nativeInstanceBufferRequested) {
                    materionTournamentMaterialOwners.put(
                        MaterionTournamentMode.L1_UNLIT_BASE,
                        createMaterial(ownerClosureUnlitBaseBytes));
                }
                if (nativeInstanceBufferRequested
                        && (sensusCandidatesEnabled || fieldCandidatesEnabled)) {
                    materionTournamentMaterialOwners.put(
                        MaterionTournamentMode.D1_BASE_LIT,
                        createMaterial(tournamentMidHqBaseBytes));
                }
                if (nativeInstanceBufferRequested && sensusCandidatesEnabled) {
                    materionTournamentMaterialOwners.put(
                        MaterionTournamentMode.D2_BASE_AO_LIT,
                        createMaterial(tournamentMidHqBaseAoBytes));
                    materionTournamentMaterialOwners.put(
                        MaterionTournamentMode.D3_BASE_AO_NORMAL_LIT,
                        createMaterial(tournamentMidHqBaseAoNormalBytes));
                    // D4 reuses the accepted exact MID_HQ owner; only MaterialInstance sharing
                    // differs from D5 so that D4->D5 measures that confound explicitly.
                    materionTournamentMaterialOwners.put(
                        MaterionTournamentMode.D4_FULL_SOURCE_SHARED,
                        sensusMidHqOpaqueMaterial);
                }
                nativeInstanceBufferBackendActive = nativeInstanceBufferRequested;
                nativeInstanceBufferStatus = nativeInstanceBufferRequested
                    ? "R22_API_READY_INITIALIZING" : "INACTIVE";
                if (nativeInstanceBufferRequested && fieldCandidatesEnabled) {
                    prepareAetherValueProofMaterials(
                        aetherOpaqueBytes, aetherMaskedBytes,
                        fieldCompactOpaqueBytes, fieldCompactMaskedBytes);
                }
                if (requestedGeometryMode
                        == GeometryMode.SOURCE_MEADOW_REFERENCE_MIX_FIXED_BUDGET_V1) {
                    recordInitializationStage("SOURCE_VARIETY_START");
                    initializeSourceVariety(flowerTransformBytes, flowerTransformWidth,
                        flowerTransformHeight);
                } else {
                    GeometryBuffers grassGeometry = createGeometry(geometry);
                    vertexBuffer = grassGeometry.vertices;
                    indexBuffer = grassGeometry.indices;
                    if (!nativeInstanceBufferBackendActive) {
                        createTransformTextures(
                            transformBytes, transformWidth, transformHeight,
                            flowerTransformBytes, flowerTransformWidth,
                            flowerTransformHeight);
                    }
                    createTiles(tilesContract.getJSONArray("tiles"), transformBytes);
                    actualGeometryMode = GeometryMode.LEGACY_ONE_GRASS_FAMILY;
                    geometryReadbackStatus = "VERIFIED_LEGACY_ONE_GRASS_FAMILY";
                    grassFamilyCount = 1;
                }
            }
            recordInitializationStage("FLOWERS_START");
            createFlowers(
                flowerManifest.getJSONArray("species"), flowerOutputs,
                flowerTransformBytes);
            if (sensusCandidatesEnabled) {
                completeProjectedErrorProof();
                prepareMainPassFirstStrike();
            } else {
                projectedErrorStatus = "SOURCE_CLEAN_CANDIDATES_NOT_INITIALIZED";
                cardinalNativeStatus = "SOURCE_CLEAN_NO_RESIDENTS";
                mainPassFirstStrikeFallbackReason = "SOURCE_CLEAN_NOT_INITIALIZED";
            }
            recordInitializationStage(
                "FLOWER_GROUPS_CREATED_" + flowerEntities.size());
            recordInitializationStage("SCENE_ADD_COMPLETE");
            // A disabled actor position keeps edit/orbit mode deformation-free.
            setCharacterInteraction(0.0f, -10_000.0f, 0.0f, false);
            ready = entities.size() == grassRenderGroupCount + flowerRenderGroupCount;
            if (ready) {
                if (nativeInstanceBufferBackendActive) {
                    nativeInstanceBufferStatus = verifyNativeInstanceBufferBackend();
                    require(nativeInstanceBufferStatus.startsWith(
                            "VERIFIED_NATIVE_INSTANCE_BUFFER_V1"),
                        "initial_native_instance_buffer_readback_"
                            + nativeInstanceBufferStatus);
                    diagnosticReadbackStatus =
                        "NOT_APPLICABLE_NATIVE_INSTANCE_BUFFER_BACKEND";
                    runtimeMaterialReadbackStatus =
                        "VERIFIED_NATIVE_INSTANCE_BUFFER_V1";
                    recordInitializationStage("NATIVE_INSTANCE_READBACK_OK");
                    boolean defaultAetherBudget =
                        aetherGrassTrianglesPerInstance
                            == AETHER_GRASS_TRIANGLES_PER_INSTANCE
                        && aetherFlowerTrianglesPerInstance
                            == AETHER_FLOWER_TRIANGLES_PER_INSTANCE;
                    long expectedAetherPrimitives = defaultAetherBudget
                        ? (long)EXPECTED_INSTANCES * aetherGrassTrianglesPerInstance
                            + (long)EXPECTED_FLOWER_INSTANCES
                                * aetherFlowerTrianglesPerInstance
                        : aetherPrimitiveCount;
                    aetherValueProofPrepared = fieldCandidatesEnabled &&
                        aetherGrassEntities.size() == EXPECTED_NATIVE_GRASS_GROUPS
                        && aetherFlowerEntities.size()
                            == EXPECTED_NATIVE_FLOWER_GROUPS
                        && aetherGrassSampleGeometryCount == 15
                        && aetherFlowerSampleGeometryCount
                            == EXPECTED_FLOWER_SPECIES
                        && aetherPrimitiveCount == expectedAetherPrimitives
                        && aetherOpaqueMaterialInstance != null
                        && aetherMaskedMaterialInstance != null
                        && fieldCompactResolvePrepared
                        && fieldAppearanceBindings.size() == EXPECTED_NATIVE_GROUPS;
                    aetherValueProofStatus = aetherValueProofPrepared
                        ? "PREPARED_WORLD_SPACE_CURRENT_VIEW_MICRO_SURFACE_V1"
                        : "PREPARE_MISMATCH_grassEntities_"
                            + aetherGrassEntities.size() + "_flowerEntities_"
                            + aetherFlowerEntities.size() + "_primitives_"
                            + aetherPrimitiveCount;
                    recordInitializationStage(aetherValueProofPrepared
                        ? "AETHER_VALUE_PROOF_PREPARED"
                        : fieldCandidatesEnabled
                            ? "AETHER_VALUE_PROOF_FAIL_CLOSED_SOURCE"
                            : "SOURCE_CLEAN_CANDIDATE_RESIDENCY_ZERO");
                } else {
                    diagnosticReadbackStatus = verifyDiagnosticMode(
                        DiagnosticMode.CURRENT);
                    require(
                        "VERIFIED_EXACT".equals(diagnosticReadbackStatus),
                        "initial_diagnostic_current_readback");
                    runtimeMaterialReadbackStatus = staticPatchBackendActive
                        ? "VERIFIED_STATIC_PATCH_V1"
                        : diagnosticReadbackStatus;
                }
            }
            status = ready
                ? readyStatus()
                : "tile_renderable_count_mismatch_" + entities.size();
            if (!ready) throw new IllegalStateException(status);
            recordInitializationStage("INITIALIZE_COMPLETE");
        } catch (Throwable error) {
            recordInitializationFailure(error);
            status = "initialize_failed_" + safe(error);
            releaseResources();
        }
    }

    public void setCharacterInteraction(
            float x, float y, float z, boolean characterActive) {
        if (!ready && characterActive) return;
        float safeX = finite(x);
        float safeY = finite(characterActive ? y : -10_000.0f);
        float safeZ = finite(z);
        if (characterInteractionGlobalUploaded
                && characterInteractionActive == characterActive
                && Float.floatToIntBits(characterInteractionX)
                    == Float.floatToIntBits(safeX)
                && Float.floatToIntBits(characterInteractionY)
                    == Float.floatToIntBits(safeY)
                && Float.floatToIntBits(characterInteractionZ)
                    == Float.floatToIntBits(safeZ)) {
            return;
        }
        if (characterInteractionActive != characterActive && !staticPatchBackendActive) {
            applyInteractionBounds(characterActive);
        }
        characterInteractionActive = characterActive;
        characterInteractionX = safeX;
        characterInteractionY = safeY;
        characterInteractionZ = safeZ;
        sensusInteractionRevision++;
        characterInteractionUpdates++;
        characterInteractionGlobal[0] = characterInteractionX;
        characterInteractionGlobal[1] = characterInteractionY;
        characterInteractionGlobal[2] = characterInteractionZ;
        characterInteractionGlobal[3] = characterActive ? INTERACTION_RADIUS_M : 0.0f;
        view.setMaterialGlobal(0, characterInteractionGlobal);
        characterInteractionGlobalUploaded = true;
        if (projectedErrorSelector != null && projectedErrorProofReady) {
            projectedErrorSelector.promoteInteraction(
                characterInteractionX,
                characterInteractionY,
                characterInteractionZ,
                characterActive);
            applyProjectedErrorMembership();
        }
        if (staticPatchBackendActive) {
            applyStaticPatchInteractionGroups(
                characterInteractionX,
                characterInteractionY,
                characterInteractionZ,
                characterActive);
        }
    }

    /**
     * Runs one bounded component proof through the real Character-global upload owner.
     * It first selects a naturally active MID chunk, proves the required SOURCE promotion, then
     * repeats the same contact after that chunk is already SOURCE to prove protection without an
     * artificial transition. Exact prior Character-global state is restored before returning.
     */
    public String runMeadowInteractionCorrectnessProof() {
        JSONObject out = new JSONObject();
        boolean savedActive = characterInteractionActive;
        float savedX = characterInteractionX;
        float savedY = characterInteractionY;
        float savedZ = characterInteractionZ;
        try {
            out.put("schema", "solum.sensus_interaction_proof/v1");
            if (!ready || projectedErrorSelector == null || !projectedErrorProofReady) {
                out.put("status", "FAIL_SELECTOR_NOT_READY");
                return out.toString();
            }
            SolumMeadowProjectedErrorSelector.InteractionTarget target =
                projectedErrorSelector.firstInteractionTarget(
                    SolumMeadowProjectedErrorSelector.Tier.MID_CLUSTER);
            if (target == null) {
                out.put("status", "NOT_APPLICABLE_NO_NATURAL_MID_TARGET");
                out.put("interactionProtectedChunks", 0);
                out.put("interactionPromotionRequired", 0);
                out.put("interactionPromotionsPerformed", 0);
                out.put("interactionPromotionFailures", 0);
                return out.toString();
            }
            out.put("targetChunkId", target.groupId);
            out.put("targetFamily", target.family);
            out.put("targetPreviousRepresentation",
                target.representation == null ? target.tier.name()
                    : target.representation.name());
            out.put("targetWorld", new JSONArray()
                .put(target.centerX).put(target.centerY).put(target.centerZ));
            out.put("interactionRadiusMeters", target.interactionRadiusMeters);

            setCharacterInteraction(0.0f, -10_000.0f, 0.0f, false);
            setCharacterInteraction(
                target.centerX, target.centerY, target.centerZ, true);
            JSONObject promotion = new JSONObject(
                projectedErrorSelector.interactionReceiptJson());
            out.put("promotionSample", promotion);

            setCharacterInteraction(0.0f, -10_000.0f, 0.0f, false);
            setCharacterInteraction(
                target.centerX, target.centerY, target.centerZ, true);
            JSONObject protectedControl = new JSONObject(
                projectedErrorSelector.interactionReceiptJson());
            out.put("alreadySourceControl", protectedControl);

            int promotionRequired = promotion.optInt(
                "interactionPromotionRequired", 0);
            int promotionsPerformed = promotion.optInt(
                "interactionPromotionsPerformed", 0);
            int promotionFailures = promotion.optInt(
                "interactionPromotionFailures", 0);
            int promotedProtected = promotion.optInt(
                "interactionProtectedChunks", 0);
            int controlProtected = protectedControl.optInt(
                "interactionProtectedChunks", 0);
            int controlRequired = protectedControl.optInt(
                "interactionPromotionRequired", -1);
            int controlFailures = protectedControl.optInt(
                "interactionPromotionFailures", -1);
            boolean passed = promotionRequired > 0
                && promotionsPerformed == promotionRequired
                && promotionFailures == 0
                && promotedProtected > 0
                && controlProtected > 0
                && controlRequired == 0
                && controlFailures == 0;
            out.put("interactionProtectedChunks",
                promotedProtected + controlProtected);
            out.put("interactionPromotionRequired", promotionRequired);
            out.put("interactionPromotionsPerformed", promotionsPerformed);
            out.put("interactionPromotionFailures",
                promotionFailures + Math.max(0, controlFailures));
            out.put("alreadySourceProtectedChunks", controlProtected);
            out.put("status", passed ? "PASS" : "FAIL_CONTRACT_MISMATCH");
            return out.toString();
        } catch (Throwable error) {
            try {
                out.put("status", "FAIL_EXCEPTION");
                out.put("exception", safe(error));
            } catch (Throwable ignored) { }
            return out.toString();
        } finally {
            try {
                setCharacterInteraction(savedX, savedY, savedZ, savedActive);
            } catch (Throwable ignored) { }
        }
    }

    public boolean isReady() {
        return ready;
    }

    public boolean areOptimizationCandidatesEnabled() {
        return optimizationCandidatesEnabled;
    }

    public String getCandidateResidencyProfile() {
        return candidateResidencyProfile.name();
    }

    public int getOptimizationCandidateResidentCount() {
        return aetherGrassEntities.size() + aetherFlowerEntities.size()
            + projectedErrorEntities.size();
    }

    public String getStatus() {
        return status;
    }

    public int getInstanceCount() {
        return instanceCount;
    }

    public int getTileCount() {
        return tileCount;
    }

    public String getGeometryModeActual() { return actualGeometryMode.name(); }
    public String getGeometryModeRequested() { return requestedGeometryMode.name(); }
    public String getGeometryReadbackStatus() { return geometryReadbackStatus; }
    public int getGrassFamilyCount() { return grassFamilyCount; }
    public int getVegetationFamilyCount() {
        return grassFamilyCount + initializedFlowerFamilyCount;
    }
    public int getGrassRenderGroupCount() { return grassRenderGroupCount; }

    /** Records Activity retention for the diagnostic receipt only. */
    public void markRuntimeReceiptRetained() {
        recordInitializationStage("RENDERER_RETAINED");
    }

    /** Records the first accepted main-view render return for the diagnostic receipt only. */
    public void markRuntimeReceiptFirstDrawPresented() {
        recordInitializationStage("FIRST_DRAW_SUBMISSION_PRESENTED");
    }

    /** Diagnostic-only initialization receipt; it does not mutate renderer state. */
    public String getRuntimeInitializationReceiptJson() {
        JSONObject json = new JSONObject();
        try {
            snapshotInitializationCounts();
            json.put("stage", initializationStage);
            json.put("trace", initializationTrace.toString());
            json.put("failureTrace", initializationFailureTrace.toString());
            json.put("ready", ready);
            json.put("status", status);
            json.put("geometryModeRequested", requestedGeometryMode.name());
            json.put("geometryModeActual", actualGeometryMode.name());
            json.put("geometryReadback", geometryReadbackStatus);
            json.put("textureTierRequested", requestedSurfaceTextureResolution);
            json.put("textureTierActual", initializationTextureActual);
            json.put("textureTierFallbackReason", surfaceTextureFallbackReason);
            json.put("materialModeActual", runtimeMaterialTier.name());
            json.put("materialReadback", runtimeMaterialReadbackStatus);
            json.put("nativeInstanceBufferStatus", nativeInstanceBufferStatus);
            json.put("nativeInstanceBufferCount", nativeInstanceBuffers.size());
            json.put("tesseraImportanceStatus", tesseraImportanceStatus);
            json.put("tesseraImportanceExactGroups", tesseraImportanceExactGroupCount);
            json.put("tesseraImportanceMobileGroups", tesseraImportanceMobileGroupCount);
            json.put("tesseraImportanceMaskedGroups", tesseraImportanceMaskedGroupCount);
            json.put("tesseraImportanceOpaqueGroups", tesseraImportanceOpaqueGroupCount);
            json.put("tesseraImportanceRevision", tesseraImportanceRevision);
            json.put("meadowProjectedError", new JSONObject(
                getMeadowProjectedErrorTelemetryJson()));
            json.put("familyCount", initializationFamilyCount);
            json.put("groundFamilyCount", grassFamilyCount);
            json.put("flowerFamilyCount", initializedFlowerFamilyCount);
            json.put("groundInstanceCount", instanceCount);
            json.put("flowerInstanceCount", flowerInstanceCount);
            json.put("totalVegetationCount", instanceCount + flowerInstanceCount);
            json.put("grassRenderGroups", initializationGrassGroupCount);
            json.put("flowerRenderGroups", initializationFlowerGroupCount);
            json.put("entityCount", initializationEntityCount);
            json.put("exceptionClass", initializationExceptionClass);
            json.put("exceptionMessage", initializationExceptionMessage);
            json.put("rootCauseClass", initializationRootCauseClass);
            json.put("rootCauseMessage", initializationRootCauseMessage);
        } catch (Throwable error) {
            return "{\"receiptError\":\"" + safe(error) + "\"}";
        }
        return json.toString();
    }

    public int getFlowerInstanceCount() {
        return flowerInstanceCount;
    }

    public int getFlowerSpeciesCount() {
        return flowerSpeciesCount;
    }

    public int getFlowerRenderGroupCount() {
        return flowerRenderGroupCount;
    }

    public int getGrassSourceTriangleCount() {
        return grassSourceTriangleCount;
    }

    public int getFlowerSourceTriangleCount() {
        return flowerSourceTriangleCount;
    }

    public int getVisibleSourceTriangleCount() {
        int visible = 0;
        if (ready && diagnosticGrassVisible) visible += grassSourceTriangleCount;
        if (ready && diagnosticFlowersVisible) visible += flowerSourceTriangleCount;
        return visible;
    }

    public boolean isDiagnosticGrassVisible() {
        return diagnosticGrassVisible;
    }

    public boolean isDiagnosticFlowersVisible() {
        return diagnosticFlowersVisible;
    }

    public int getVisibleGrassInstanceCount() {
        return ready && diagnosticGrassVisible ? instanceCount : 0;
    }

    public int getVisibleFlowerInstanceCount() {
        return ready && diagnosticFlowersVisible ? flowerInstanceCount : 0;
    }

    /**
     * Applies a non-persistent exact visibility override for bounded performance attribution.
     * Renderables and their GPU resources stay alive; only Scene membership changes. This method
     * never changes authored instance data, manifests, materials or saved project controls.
     */
    public void setDiagnosticVisibility(boolean grassVisible, boolean flowersVisible) {
        if (!ready) throw new IllegalStateException("grass_renderer_not_ready");
        diagnosticGrassVisible = setSceneMembership(
            grassEntities, diagnosticGrassVisible, grassVisible);
        diagnosticFlowersVisible = setSceneMembership(
            flowerEntities, diagnosticFlowersVisible, flowersVisible);
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            renderable.sourceInScene = renderable.flower
                ? diagnosticFlowersVisible : diagnosticGrassVisible;
        }
        applyProjectedErrorMembership();
        if (fieldExactOpaqueProbeActual) {
            // Reapply the capability split so a diagnostic content toggle cannot expose both
            // SOURCE and Field copies of the same logical work.
            setFieldExactOpaqueCapabilityProbeEnabled(true);
        } else if (aetherValueProofActual) {
            // Projected-error membership remains SOURCE semantic truth but must not leak a visible
            // SOURCE layer into the isolated Aether probe.
            applyAetherLayerMask(grassEntities, false);
            applyAetherLayerMask(flowerEntities, false);
            applyAetherLayerMask(aetherGrassEntities, diagnosticGrassVisible);
            applyAetherLayerMask(aetherFlowerEntities, diagnosticFlowersVisible);
        }
        status = readyStatus() + "_diagnostic_visibility_grass_"
            + diagnosticGrassVisible + "_flowers_" + diagnosticFlowersVisible;
    }

    /**
     * Destructive owner oracle selected only from live render capabilities.  Family/asset names
     * are not part of admission: a source renderable is selected iff its authored coverage is
     * MASKED and Filament reports that it casts shadows.  Resources stay resident and SOURCE is
     * restored on every failed transaction.
     */
    public String setDiagnosticMaskedShadowCasterVisibility(boolean requestedVisible) {
        JSONObject out = new JSONObject();
        boolean[] selected = new boolean[entities.size()];
        boolean[] membershipBefore = new boolean[entities.size()];
        RenderableManager manager = engine.getRenderableManager();
        int sceneEntitiesBefore = scene.getEntityCount();
        int sceneRenderablesBefore = scene.getRenderableCount();
        int selectedGroups = 0;
        int selectedInstances = 0;
        long selectedSourceTriangles = 0L;
        String reason = "NONE";
        boolean applied = false;
        try {
            require(ready, "capability_oracle_renderer_not_ready");
            require(nativeInstanceBufferBackendActive,
                "capability_oracle_native_instance_backend_inactive");
            require(candidateResidencyProfile == CandidateResidencyProfile.NONE,
                "capability_oracle_requires_source_only_residency");
            require(entities.size() == diagnosticBindings.size(),
                "capability_oracle_binding_count");
            require(diagnosticGrassVisible && diagnosticFlowersVisible,
                "capability_oracle_requires_source_visibility");

            // Validate the entire selection before changing Scene membership.
            for (int index = 0; index < entities.size(); index++) {
                int entity = entities.get(index);
                int instance = manager.getInstance(entity);
                require(instance != 0, "capability_oracle_renderable_" + index);
                membershipBefore[index] = scene.hasEntity(entity);
                DiagnosticMaterialBinding binding = diagnosticBindings.get(index);
                boolean match = !binding.opaqueCoverageSafe
                    && manager.isShadowCaster(instance);
                selected[index] = match;
                if (!match) {
                    require(membershipBefore[index],
                        "capability_oracle_non_selected_membership_" + index);
                    continue;
                }
                selectedGroups++;
                int logicalInstances = manager.getInstanceCount(instance);
                require(logicalInstances > 0,
                    "capability_oracle_instance_count_" + index);
                selectedInstances = Math.addExact(selectedInstances, logicalInstances);
                selectedSourceTriangles = Math.addExact(selectedSourceTriangles,
                    Math.multiplyExact((long)logicalInstances,
                        (long)binding.sourceTrianglesPerInstance));
            }
            boolean selectionExact = selectedGroups == EXPECTED_NATIVE_FLOWER_GROUPS
                && selectedInstances == EXPECTED_FLOWER_INSTANCES
                && selectedSourceTriangles == EXPECTED_FLOWER_SOURCE_TRIANGLES
                && selectedGroups == flowerEntities.size();
            require(selectionExact, "capability_oracle_selection_contract_"
                + selectedGroups + "_" + selectedInstances + "_"
                + selectedSourceTriangles);

            for (int index = 0; index < entities.size(); index++) {
                if (!selected[index]) continue;
                int entity = entities.get(index);
                if (requestedVisible && !scene.hasEntity(entity)) scene.addEntity(entity);
                else if (!requestedVisible && scene.hasEntity(entity)) {
                    scene.removeEntity(entity);
                }
            }
            for (int index = 0; index < entities.size(); index++) {
                boolean actualMembership = scene.hasEntity(entities.get(index));
                boolean expectedMembership = selected[index]
                    ? requestedVisible : membershipBefore[index];
                require(actualMembership == expectedMembership,
                    "capability_oracle_membership_readback_" + index);
            }
            applied = true;
        } catch (Throwable error) {
            reason = "CAPABILITY_ORACLE_APPLY_" + safe(error);
            // This oracle is admitted only from a full SOURCE baseline, so local rollback is exact.
            for (int index = 0; index < entities.size(); index++) {
                if (!selected[index] || membershipBefore[index] == scene.hasEntity(
                        entities.get(index))) continue;
                try {
                    if (membershipBefore[index]) scene.addEntity(entities.get(index));
                    else scene.removeEntity(entities.get(index));
                } catch (Throwable ignored) { }
            }
        }
        int sceneEntitiesAfter = scene.getEntityCount();
        int sceneRenderablesAfter = scene.getRenderableCount();
        try {
            out.put("schema", "solum.vegetation.capability_visibility_oracle/v1");
            out.put("requestedVisible", requestedVisible);
            out.put("actualVisible", applied && requestedVisible);
            out.put("applied", applied);
            out.put("healthy", applied);
            out.put("fallbackReason", applied ? "NONE" : reason);
            out.put("selectionOwner", "LIVE_COVERAGE_AND_RENDERABLE_CAPABILITY");
            out.put("coverageClass", "MASKED");
            out.put("castShadows", true);
            out.put("assetNamesUsedForSelection", false);
            out.put("selectedGroups", selectedGroups);
            out.put("selectedLogicalInstances", selectedInstances);
            out.put("selectedSourceTrianglesSubmitted", selectedSourceTriangles);
            out.put("expectedGroups", EXPECTED_NATIVE_FLOWER_GROUPS);
            out.put("expectedLogicalInstances", EXPECTED_FLOWER_INSTANCES);
            out.put("expectedSourceTrianglesSubmitted",
                EXPECTED_FLOWER_SOURCE_TRIANGLES);
            out.put("sceneEntitiesBefore", sceneEntitiesBefore);
            out.put("sceneEntitiesAfter", sceneEntitiesAfter);
            out.put("sceneRenderablesBefore", sceneRenderablesBefore);
            out.put("sceneRenderablesAfter", sceneRenderablesAfter);
            out.put("sceneEntityDelta", sceneEntitiesAfter - sceneEntitiesBefore);
            out.put("sceneRenderableDelta",
                sceneRenderablesAfter - sceneRenderablesBefore);
            out.put("resourcesResident", true);
            out.put("geometryUnchanged", true);
            out.put("materialsUnchanged", true);
            out.put("renderScaleUnchanged", true);
        } catch (Throwable ignored) { }
        return out.toString();
    }

    /**
     * Isolated Aether V1 value-proof switch.  Both SOURCE and Aether resources stay resident;
     * only Filament render layers change, so current-camera depth/raster remains authoritative.
     * Any incomplete Aether package fails visibly safe to SOURCE.
     */
    public boolean setAetherValueProofEnabled(boolean enabled) {
        if (!ready) throw new IllegalStateException("grass_renderer_not_ready");
        if (enabled && fieldExactOpaqueProbeActual) {
            setFieldExactOpaqueCapabilityProbeEnabled(false);
        }
        aetherValueProofRequested = enabled;
        if (enabled && !aetherValueProofPrepared) {
            applyAetherLayerMask(aetherGrassEntities, false);
            applyAetherLayerMask(aetherFlowerEntities, false);
            applyAetherLayerMask(grassEntities, diagnosticGrassVisible);
            applyAetherLayerMask(flowerEntities, diagnosticFlowersVisible);
            aetherValueProofActual = false;
            aetherValueProofStatus = "SOURCE_FALLBACK_AETHER_NOT_PREPARED";
            return false;
        }
        boolean sourceGrass = !enabled && diagnosticGrassVisible;
        boolean sourceFlowers = !enabled && diagnosticFlowersVisible;
        boolean aetherGrass = enabled && diagnosticGrassVisible;
        boolean aetherFlowers = enabled && diagnosticFlowersVisible;
        boolean applied = applyAetherLayerMask(grassEntities, sourceGrass)
            && applyAetherLayerMask(flowerEntities, sourceFlowers)
            && applyAetherLayerMask(aetherGrassEntities, aetherGrass)
            && applyAetherLayerMask(aetherFlowerEntities, aetherFlowers);
        if (!applied) {
            applyAetherLayerMask(aetherGrassEntities, false);
            applyAetherLayerMask(aetherFlowerEntities, false);
            applyAetherLayerMask(grassEntities, diagnosticGrassVisible);
            applyAetherLayerMask(flowerEntities, diagnosticFlowersVisible);
            aetherValueProofActual = false;
            aetherValueProofStatus = "SOURCE_FALLBACK_LAYER_APPLY_FAILED";
            return false;
        }
        aetherValueProofActual = enabled;
        aetherValueProofStatus = enabled
            ? "AETHER_WORLD_SPACE_CURRENT_VIEW_ACTIVE"
            : "SOURCE_ACTIVE_AETHER_RESIDENT_INACTIVE";
        return true;
    }

    /**
     * PROBE-only capability split for the measured masked flower owner. Grass remains exact
     * SOURCE; only the 117 source-proven masked flower groups switch to the resident source-derived
     * Field representation. Unknown/incomplete state restores the full SOURCE layer.
     */
    public boolean setMaskedFlowerFieldProbeEnabled(boolean enabled) {
        if (!ready) throw new IllegalStateException("grass_renderer_not_ready");
        maskedFlowerFieldProbeRequested = enabled;
        if (enabled && !aetherValueProofPrepared) {
            maskedFlowerFieldProbeActual = false;
            maskedFlowerFieldProbeStatus = "SOURCE_FALLBACK_FIELD_NOT_PREPARED";
            return false;
        }
        if (aetherValueProofActual) setAetherValueProofEnabled(false);
        if (fieldExactOpaqueProbeActual) setFieldExactOpaqueCapabilityProbeEnabled(false);
        boolean applied = applyAetherLayerMask(grassEntities, diagnosticGrassVisible)
            && applyAetherLayerMask(flowerEntities,
                !enabled && diagnosticFlowersVisible)
            && applyAetherLayerMask(aetherGrassEntities, false)
            && applyAetherLayerMask(aetherFlowerEntities,
                enabled && diagnosticFlowersVisible);
        if (!applied) {
            applyAetherLayerMask(aetherGrassEntities, false);
            applyAetherLayerMask(aetherFlowerEntities, false);
            applyAetherLayerMask(grassEntities, diagnosticGrassVisible);
            applyAetherLayerMask(flowerEntities, diagnosticFlowersVisible);
            maskedFlowerFieldProbeActual = false;
            maskedFlowerFieldProbeStatus = "SOURCE_FALLBACK_LAYER_APPLY_FAILED";
            return false;
        }
        maskedFlowerFieldProbeActual = enabled;
        maskedFlowerFieldProbeStatus = enabled
            ? "MASKED_FLOWER_FIELD_ACTIVE" : "SOURCE_ACTIVE_MASKED_FLOWER_FIELD_INACTIVE";
        return true;
    }

    public boolean isMaskedFlowerFieldProbeActual() {
        return maskedFlowerFieldProbeActual;
    }

    public String getMaskedFlowerFieldProbeReadbackJson() {
        JSONObject out = new JSONObject();
        long fieldFlowerPrimitives = 0L;
        int sourceFlowerGroupsInScene = 0;
        int fieldFlowerGroupsInScene = 0;
        for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
            if (!binding.flower) continue;
            fieldFlowerPrimitives += (long)binding.instanceCount
                * binding.primitivesPerInstance;
            if (scene.hasEntity(binding.sourceEntity)) sourceFlowerGroupsInScene++;
            if (scene.hasEntity(binding.entity)) fieldFlowerGroupsInScene++;
        }
        try {
            out.put("schema", "solum.field.masked_flower_probe/v1");
            out.put("requested", maskedFlowerFieldProbeRequested);
            out.put("actual", maskedFlowerFieldProbeActual);
            out.put("effective", maskedFlowerFieldProbeActual
                && sourceFlowerGroupsInScene == 0
                && fieldFlowerGroupsInScene == EXPECTED_NATIVE_FLOWER_GROUPS);
            out.put("healthy", sourceFlowerGroupsInScene + fieldFlowerGroupsInScene
                == EXPECTED_NATIVE_FLOWER_GROUPS);
            out.put("status", maskedFlowerFieldProbeStatus);
            out.put("selectionOwner", "LIVE_COVERAGE_AND_RENDERABLE_CAPABILITY");
            out.put("assetNamesUsedForSelection", false);
            out.put("coverageClass", "MASKED");
            out.put("sourceGrassPreserved", true);
            out.put("sourceFlowerGroupsInScene", sourceFlowerGroupsInScene);
            out.put("fieldFlowerGroupsInScene", fieldFlowerGroupsInScene);
            out.put("flowerPopulation", EXPECTED_FLOWER_INSTANCES);
            out.put("sourceFlowerPrimitives", EXPECTED_FLOWER_SOURCE_TRIANGLES);
            out.put("fieldFlowerPrimitives", fieldFlowerPrimitives);
            out.put("duplicateExecution", sourceFlowerGroupsInScene > 0
                    && fieldFlowerGroupsInScene > 0 ? 1 : 0);
            out.put("currentView", true);
            out.put("currentLightingEvaluated", true);
            out.put("screenHistoryUsed", false);
            out.put("sourceFallbackAvailable", true);
        } catch (Throwable ignored) { }
        return out.toString();
    }

    /**
     * PROBE-only capability split: only source-proven opaque surfaces use compact Field geometry,
     * with the exact SOURCE MaterialInstance and textures. Masked/thin surfaces remain SOURCE.
     * Selection is capability-driven; asset or family names never participate.
     */
    public boolean setFieldExactOpaqueCapabilityProbeEnabled(boolean enabled) {
        if (!ready) throw new IllegalStateException("grass_renderer_not_ready");
        fieldExactOpaqueProbeRequested = enabled;
        if (enabled && !aetherValueProofPrepared) {
            fieldExactOpaqueProbeActual = false;
            fieldExactOpaqueProbeStatus = "SOURCE_FALLBACK_FIELD_NOT_PREPARED";
            return false;
        }
        if (enabled && aetherValueProofActual) {
            setAetherValueProofEnabled(false);
        }
        RenderableManager manager = engine.getRenderableManager();
        int eligible = 0;
        int applied = 0;
        try {
            for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
                int sourceRenderable = manager.getInstance(binding.sourceEntity);
                int fieldRenderable = manager.getInstance(binding.entity);
                require(sourceRenderable != 0 && fieldRenderable != 0,
                    "field_exact_renderable_missing_" + applied);
                boolean contentVisible = binding.flower
                    ? diagnosticFlowersVisible : diagnosticGrassVisible;
                boolean fieldEligible = enabled && binding.opaqueCoverageSafe;
                manager.setMaterialInstanceAt(fieldRenderable, 0,
                    fieldEligible ? binding.exactSourceMaterial : binding.f0Material);
                manager.setLayerMask(sourceRenderable, 0xff,
                    contentVisible && !fieldEligible ? 0x01 : 0x00);
                manager.setLayerMask(fieldRenderable, 0xff,
                    contentVisible && fieldEligible ? 0x01 : 0x00);
                if (fieldEligible) eligible++;
                applied++;
            }
            require(applied == EXPECTED_NATIVE_GROUPS,
                "field_exact_binding_count_" + applied);
            if (enabled) require(eligible > 0, "field_exact_no_eligible_work");
        } catch (Throwable error) {
            restoreFieldExactOpaqueSourceBestEffort();
            fieldExactOpaqueProbeActual = false;
            fieldExactOpaqueProbeStatus = "SOURCE_FALLBACK_FIELD_EXACT_APPLY_"
                + safe(error);
            return false;
        }
        fieldExactOpaqueProbeActual = enabled;
        fieldExactOpaqueProbeStatus = enabled
            ? "FIELD_EXACT_SOURCE_MATERIAL_OPAQUE_CAPABILITY_ACTIVE"
            : "SOURCE_ACTIVE_FIELD_EXACT_RESIDENT_INACTIVE";
        return true;
    }

    private void restoreFieldExactOpaqueSourceBestEffort() {
        RenderableManager manager = engine.getRenderableManager();
        for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
            try {
                int sourceRenderable = manager.getInstance(binding.sourceEntity);
                int fieldRenderable = manager.getInstance(binding.entity);
                if (fieldRenderable != 0) {
                    manager.setMaterialInstanceAt(
                        fieldRenderable, 0, binding.f0Material);
                    manager.setLayerMask(fieldRenderable, 0xff, 0x00);
                }
                if (sourceRenderable != 0) {
                    boolean visible = binding.flower
                        ? diagnosticFlowersVisible : diagnosticGrassVisible;
                    manager.setLayerMask(sourceRenderable, 0xff,
                        visible ? 0x01 : 0x00);
                }
            } catch (Throwable ignored) { }
        }
    }

    public boolean isFieldExactOpaqueCapabilityProbeActual() {
        return fieldExactOpaqueProbeActual;
    }

    public String getFieldExactOpaqueCapabilityReadbackJson() {
        JSONObject out = new JSONObject();
        try {
            int eligibleGroups = 0;
            int sourceGroups = 0;
            int eligiblePopulation = 0;
            int sourcePopulation = 0;
            long fieldPrimitives = 0L;
            long sourcePreservedPrimitives = 0L;
            long sourceAvoidedPrimitives = 0L;
            int eligibleFlowerGroups = 0;
            for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
                if (binding.opaqueCoverageSafe) {
                    eligibleGroups++;
                    eligiblePopulation += binding.instanceCount;
                    fieldPrimitives += (long)binding.instanceCount
                        * binding.primitivesPerInstance;
                    sourceAvoidedPrimitives += (long)binding.instanceCount
                        * binding.sourcePrimitivesPerInstance;
                    if (binding.flower) eligibleFlowerGroups++;
                } else {
                    sourceGroups++;
                    sourcePopulation += binding.instanceCount;
                    sourcePreservedPrimitives += (long)binding.instanceCount
                        * binding.sourcePrimitivesPerInstance;
                }
            }
            out.put("schema", "solum.field.exact_opaque_capability_probe/v1");
            out.put("requested", fieldExactOpaqueProbeRequested);
            out.put("actual", fieldExactOpaqueProbeActual);
            out.put("effective", fieldExactOpaqueProbeActual
                && eligibleGroups > 0 && eligibleFlowerGroups == 0);
            out.put("status", fieldExactOpaqueProbeStatus);
            out.put("selectionOwner", "PROVEN_OPAQUE_COVERAGE_CAPABILITY");
            out.put("assetNamesInfluenceDecision", false);
            out.put("sourceMaterialExact", true);
            out.put("sourceTexturesExact", true);
            out.put("sourceSubsurfaceExact", true);
            out.put("sourceNormalExact", true);
            out.put("sourceAoExact", true);
            out.put("sourceSpecularExact", true);
            out.put("sourceInteractionExact", true);
            out.put("maskedSurfacesRemainSource", true);
            out.put("flowersRemainSource", eligibleFlowerGroups == 0);
            out.put("eligibleGroups", eligibleGroups);
            out.put("sourcePreservedGroups", sourceGroups);
            out.put("eligiblePopulation", eligiblePopulation);
            out.put("sourcePreservedPopulation", sourcePopulation);
            out.put("representedPopulation", eligiblePopulation + sourcePopulation);
            out.put("fieldPrimitiveCount", fieldPrimitives);
            out.put("sourcePreservedPrimitiveCount", sourcePreservedPrimitives);
            out.put("eligibleSourcePrimitiveCount", sourceAvoidedPrimitives);
            out.put("eligibleFlowerGroups", eligibleFlowerGroups);
            out.put("fieldTrianglesPerEligibleInstance",
                aetherGrassTrianglesPerInstance);
            out.put("screenHistoryUsed", false);
            out.put("currentView", true);
            out.put("currentLightingEvaluated", true);
        } catch (Throwable ignored) { }
        return out.toString();
    }

    /** Enables the M1 Hybrid Field probe; live camera classification is applied separately. */
    public boolean setHybridFieldM1Enabled(boolean enabled) {
        if (!ready) throw new IllegalStateException("grass_renderer_not_ready");
        hybridFieldM1Requested = enabled;
        if (enabled && !aetherValueProofPrepared) {
            hybridFieldM1Actual = false;
            hybridFieldM1Status = "SOURCE_FALLBACK_FIELD_NOT_PREPARED";
            restoreHybridFieldM1SourceBestEffort();
            return false;
        }
        if (aetherValueProofActual) setAetherValueProofEnabled(false);
        if (fieldExactOpaqueProbeActual) setFieldExactOpaqueCapabilityProbeEnabled(false);
        restoreHybridFieldM1SourceBestEffort();
        hybridFieldM1Actual = enabled;
        hybridFieldM1Status = enabled
            ? "HYBRID_FIELD_M1_WAITING_LIVE_CAMERA"
            : "SOURCE_ACTIVE_HYBRID_FIELD_INACTIVE";
        return true;
    }

    /** Capability-only SOURCE versus source-derived surface-element selection. */
    public void updateHybridFieldM1(
            float cameraX, float cameraY, float cameraZ,
            float forwardX, float forwardY, float forwardZ,
            float projectionXScale, float projectionYScale,
            int internalWidthPixels, int internalHeightPixels) {
        if (!hybridFieldM1Requested || !hybridFieldM1Actual) return;
        RenderableManager manager = engine.getRenderableManager();
        hybridFieldM1SourceGroups = 0;
        hybridFieldM1ClusterGroups = 0;
        hybridFieldM1SurfaceElementGroups = 0;
        hybridFieldM1AggregateCoverageGroups = 0;
        hybridFieldM1SourcePopulation = 0;
        hybridFieldM1ClusterPopulation = 0;
        hybridFieldM1SurfaceElementPopulation = 0;
        hybridFieldM1AggregateCoveragePopulation = 0;
        hybridFieldM1SourcePrimitives = 0L;
        hybridFieldM1ClusterPrimitives = 0L;
        hybridFieldM1SurfaceElementPrimitives = 0L;
        hybridFieldM1AggregateCoveragePrimitives = 0L;
        hybridFieldM1AvoidedPrimitives = 0L;
        hybridFieldM1MinimumProjectedError = Float.POSITIVE_INFINITY;
        hybridFieldM1MaximumProjectedError = Float.NEGATIVE_INFINITY;
        hybridFieldM1MinimumClusterProjectedError = Float.POSITIVE_INFINITY;
        hybridFieldM1MaximumClusterProjectedError = Float.NEGATIVE_INFINITY;
        hybridFieldM1MinimumSelectedClusterProjectedError = Float.POSITIVE_INFINITY;
        hybridFieldM1MaximumSelectedClusterProjectedError = Float.NEGATIVE_INFINITY;
        hybridFieldM1MinimumSelectedClusterPrimitives = Integer.MAX_VALUE;
        hybridFieldM1MaximumSelectedClusterPrimitives = 0;
        float focalPixels = Math.max(
            Math.abs(projectionXScale) * Math.max(1, internalWidthPixels) * 0.5f,
            Math.abs(projectionYScale) * Math.max(1, internalHeightPixels) * 0.5f);
        boolean inputValid = Float.isFinite(cameraX) && Float.isFinite(cameraY)
            && Float.isFinite(cameraZ) && Float.isFinite(forwardX)
            && Float.isFinite(forwardY) && Float.isFinite(forwardZ)
            && Float.isFinite(focalPixels) && focalPixels > 0.0f;
        try {
            require(inputValid, "hybrid_field_camera_invalid");
            for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
                int sourceRenderable = manager.getInstance(binding.sourceEntity);
                int fieldRenderable = manager.getInstance(binding.entity);
                require(sourceRenderable != 0 && fieldRenderable != 0,
                    "hybrid_field_renderable_missing");
                float dx = binding.centerX - cameraX;
                float dy = binding.centerY - cameraY;
                float dz = binding.centerZ - cameraZ;
                float centerDepth = dx * forwardX + dy * forwardY + dz * forwardZ;
                float radius = (float)Math.sqrt(
                    binding.extentX * binding.extentX
                    + binding.extentY * binding.extentY
                    + binding.extentZ * binding.extentZ);
                float nearestDepth = centerDepth - radius;
                float projectedError = nearestDepth > 1.0e-4f
                    ? focalPixels * binding.maximumWorldErrorMeters / nearestDepth
                    : Float.POSITIVE_INFINITY;
                float minimumClusterProjectedError = Float.POSITIVE_INFINITY;
                if (Float.isFinite(projectedError)) {
                    hybridFieldM1MinimumProjectedError = Math.min(
                        hybridFieldM1MinimumProjectedError, projectedError);
                    hybridFieldM1MaximumProjectedError = Math.max(
                        hybridFieldM1MaximumProjectedError, projectedError);
                }
                if (nearestDepth > 1.0e-4f) {
                    for (GeometryBuffers candidate : binding.clusterGeometries) {
                        float candidateError = focalPixels
                            * candidate.maximumApproximationErrorMeters
                            * binding.maximumUniformScale / nearestDepth;
                        if (!Float.isFinite(candidateError)) continue;
                        minimumClusterProjectedError = Math.min(
                            minimumClusterProjectedError, candidateError);
                        hybridFieldM1MinimumClusterProjectedError = Math.min(
                            hybridFieldM1MinimumClusterProjectedError, candidateError);
                        hybridFieldM1MaximumClusterProjectedError = Math.max(
                            hybridFieldM1MaximumClusterProjectedError, candidateError);
                    }
                }
                boolean contentVisible = binding.flower
                    ? diagnosticFlowersVisible : diagnosticGrassVisible;
                float exitThreshold = binding.surfaceElementsActive
                        || binding.activeClusterGeometry != null
                    ? 0.65f : 0.50f;
                boolean surfaceElements = contentVisible
                    && Float.isFinite(projectedError)
                    && projectedError <= exitThreshold
                    && !hybridFieldInteractionTouches(binding);
                GeometryBuffers selectedClusterGeometry = null;
                float selectedClusterProjectedError = Float.POSITIVE_INFINITY;
                if (!surfaceElements && contentVisible
                        && !hybridFieldInteractionTouches(binding)
                        && Float.isFinite(minimumClusterProjectedError)) {
                    for (GeometryBuffers candidate : binding.clusterGeometries) {
                        float candidateError = focalPixels
                            * candidate.maximumApproximationErrorMeters
                            * binding.maximumUniformScale / nearestDepth;
                        if (Float.isFinite(candidateError)
                                && candidateError <= exitThreshold) {
                            selectedClusterGeometry = candidate;
                            selectedClusterProjectedError = candidateError;
                            break;
                        }
                    }
                }
                boolean cluster = selectedClusterGeometry != null;
                manager.setMaterialInstanceAt(
                    fieldRenderable, 0, binding.exactSourceMaterial);
                if (surfaceElements && !binding.surfaceElementsActive) {
                    manager.setGeometryAt(
                        fieldRenderable, 0, RenderableManager.PrimitiveType.TRIANGLES,
                        binding.surfaceGeometry.vertices, binding.surfaceGeometry.indices,
                        0, binding.surfaceGeometry.primitiveCount * 3);
                } else if (cluster
                        && binding.activeClusterGeometry != selectedClusterGeometry) {
                    manager.setGeometryAt(
                        fieldRenderable, 0, RenderableManager.PrimitiveType.TRIANGLES,
                        selectedClusterGeometry.vertices, selectedClusterGeometry.indices,
                        0, selectedClusterGeometry.primitiveCount * 3);
                }
                manager.setLayerMask(sourceRenderable, 0xff,
                    contentVisible && !surfaceElements && !cluster ? 0x01 : 0x00);
                manager.setLayerMask(fieldRenderable, 0xff,
                    surfaceElements || cluster ? 0x01 : 0x00);
                binding.surfaceElementsActive = surfaceElements;
                binding.activeClusterGeometry = cluster
                    ? selectedClusterGeometry : null;
                if (surfaceElements) {
                    hybridFieldM1SurfaceElementGroups++;
                    hybridFieldM1SurfaceElementPopulation += binding.instanceCount;
                    hybridFieldM1SurfaceElementPrimitives +=
                        (long)binding.primitivesPerInstance * binding.instanceCount;
                    hybridFieldM1AvoidedPrimitives +=
                        (long)(binding.sourcePrimitivesPerInstance
                            - binding.primitivesPerInstance) * binding.instanceCount;
                } else if (cluster) {
                    hybridFieldM1AggregateCoverageGroups++;
                    hybridFieldM1AggregateCoveragePopulation += binding.instanceCount;
                    hybridFieldM1AggregateCoveragePrimitives +=
                        (long)selectedClusterGeometry.primitiveCount
                            * binding.instanceCount;
                    hybridFieldM1AvoidedPrimitives +=
                        (long)(binding.sourcePrimitivesPerInstance
                            - selectedClusterGeometry.primitiveCount)
                            * binding.instanceCount;
                    hybridFieldM1MinimumSelectedClusterProjectedError = Math.min(
                        hybridFieldM1MinimumSelectedClusterProjectedError,
                        selectedClusterProjectedError);
                    hybridFieldM1MaximumSelectedClusterProjectedError = Math.max(
                        hybridFieldM1MaximumSelectedClusterProjectedError,
                        selectedClusterProjectedError);
                    hybridFieldM1MinimumSelectedClusterPrimitives = Math.min(
                        hybridFieldM1MinimumSelectedClusterPrimitives,
                        selectedClusterGeometry.primitiveCount);
                    hybridFieldM1MaximumSelectedClusterPrimitives = Math.max(
                        hybridFieldM1MaximumSelectedClusterPrimitives,
                        selectedClusterGeometry.primitiveCount);
                } else {
                    hybridFieldM1SourceGroups++;
                    hybridFieldM1SourcePopulation += binding.instanceCount;
                    hybridFieldM1SourcePrimitives +=
                        (long)binding.sourcePrimitivesPerInstance * binding.instanceCount;
                }
            }
            require(hybridFieldM1SourceGroups + hybridFieldM1ClusterGroups
                    + hybridFieldM1SurfaceElementGroups
                    + hybridFieldM1AggregateCoverageGroups
                    == EXPECTED_NATIVE_GROUPS,
                "hybrid_field_group_count");
            require(hybridFieldM1SourcePopulation + hybridFieldM1ClusterPopulation
                    + hybridFieldM1SurfaceElementPopulation
                    + hybridFieldM1AggregateCoveragePopulation
                    == EXPECTED_INSTANCES + EXPECTED_FLOWER_INSTANCES,
                "hybrid_field_population");
            hybridFieldM1Status = hybridFieldM1SurfaceElementGroups > 0
                    || hybridFieldM1ClusterGroups > 0
                    || hybridFieldM1AggregateCoverageGroups > 0
                ? "HYBRID_FIELD_M1_CURRENT_VIEW_ACTIVE_WORK_REMOVED"
                : "HYBRID_FIELD_M1_ACTIVE_ZERO_ELIGIBLE_WORK";
        } catch (Throwable error) {
            restoreHybridFieldM1SourceBestEffort();
            hybridFieldM1Actual = false;
            hybridFieldM1Status = "SOURCE_FALLBACK_HYBRID_FIELD_" + safe(error);
        }
    }

    private boolean hybridFieldInteractionTouches(FieldAppearanceBinding binding) {
        if (!characterInteractionActive) return false;
        float dx = Math.max(0.0f, Math.abs(characterInteractionX - binding.centerX)
            - binding.extentX);
        float dy = Math.max(0.0f, Math.abs(characterInteractionY - binding.centerY)
            - binding.extentY);
        float dz = Math.max(0.0f, Math.abs(characterInteractionZ - binding.centerZ)
            - binding.extentZ);
        return dx * dx + dy * dy + dz * dz
            <= INTERACTION_RADIUS_M * INTERACTION_RADIUS_M;
    }

    private void restoreHybridFieldM1SourceBestEffort() {
        RenderableManager manager = engine.getRenderableManager();
        for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
            try {
                int sourceRenderable = manager.getInstance(binding.sourceEntity);
                int fieldRenderable = manager.getInstance(binding.entity);
                if (fieldRenderable != 0) {
                    manager.setMaterialInstanceAt(fieldRenderable, 0, binding.f0Material);
                    manager.setLayerMask(fieldRenderable, 0xff, 0x00);
                }
                if (sourceRenderable != 0) {
                    boolean visible = binding.flower
                        ? diagnosticFlowersVisible : diagnosticGrassVisible;
                    manager.setLayerMask(sourceRenderable, 0xff, visible ? 0x01 : 0x00);
                }
                binding.surfaceElementsActive = false;
                binding.activeClusterGeometry = null;
            } catch (Throwable ignored) { }
        }
        hybridFieldM1SourceGroups = fieldAppearanceBindings.size();
        hybridFieldM1ClusterGroups = 0;
        hybridFieldM1SurfaceElementGroups = 0;
        hybridFieldM1AggregateCoverageGroups = 0;
        hybridFieldM1ClusterPopulation = 0;
        hybridFieldM1SurfaceElementPopulation = 0;
        hybridFieldM1AggregateCoveragePopulation = 0;
        hybridFieldM1SurfaceElementPrimitives = 0L;
        hybridFieldM1AggregateCoveragePrimitives = 0L;
        hybridFieldM1ClusterPrimitives = 0L;
        hybridFieldM1AvoidedPrimitives = 0L;
    }

    public boolean isHybridFieldM1Actual() { return hybridFieldM1Actual; }

    public String getHybridFieldM1ReadbackJson() {
        JSONObject out = new JSONObject();
        try {
            out.put("schema", "solum.hybrid_field_m1/v1");
            out.put("requested", hybridFieldM1Requested);
            out.put("actual", hybridFieldM1Actual);
            out.put("effective", hybridFieldM1Actual
                && (hybridFieldM1SurfaceElementGroups > 0
                    || hybridFieldM1ClusterGroups > 0
                    || hybridFieldM1AggregateCoverageGroups > 0));
            out.put("status", hybridFieldM1Status);
            out.put("selectionOwner", "CAPABILITY_PLUS_PROJECTED_GEOMETRIC_ERROR");
            out.put("clusterConstructionOwner",
                "PROGRESSIVE_ADAPTIVE_ERROR_BOUNDED_SOURCE_CLUSTER_SET");
            out.put("fixedFiftyPercentClusterRejected", true);
            out.put("assetNamesInfluenceDecision", false);
            out.put("representationSOURCE", hybridFieldM1SourceGroups);
            out.put("representationCLUSTER_MICRO_MESH", hybridFieldM1ClusterGroups);
            out.put("representationSURFACE_ELEMENTS",
                hybridFieldM1SurfaceElementGroups);
            out.put("representationAGGREGATE_COVERAGE",
                hybridFieldM1AggregateCoverageGroups);
            out.put("sourcePopulation", hybridFieldM1SourcePopulation);
            out.put("clusterPopulation", hybridFieldM1ClusterPopulation);
            out.put("surfaceElementPopulation", hybridFieldM1SurfaceElementPopulation);
            out.put("aggregateCoveragePopulation",
                hybridFieldM1AggregateCoveragePopulation);
            out.put("representedPopulation",
                hybridFieldM1SourcePopulation + hybridFieldM1ClusterPopulation
                    + hybridFieldM1SurfaceElementPopulation
                    + hybridFieldM1AggregateCoveragePopulation);
            out.put("sourcePrimitivesExecuted", hybridFieldM1SourcePrimitives);
            out.put("surfaceElementPrimitivesExecuted",
                hybridFieldM1SurfaceElementPrimitives);
            out.put("clusterPrimitivesExecuted", hybridFieldM1ClusterPrimitives);
            out.put("aggregateCoveragePrimitivesExecuted",
                hybridFieldM1AggregateCoveragePrimitives);
            out.put("sourcePrimitivesAvoided", hybridFieldM1AvoidedPrimitives);
            out.put("enterErrorPixels", 0.50);
            out.put("exitErrorPixels", 0.65);
            out.put("minimumProjectedErrorPixels",
                Float.isFinite(hybridFieldM1MinimumProjectedError)
                    ? hybridFieldM1MinimumProjectedError : JSONObject.NULL);
            out.put("maximumProjectedErrorPixels",
                Float.isFinite(hybridFieldM1MaximumProjectedError)
                    ? hybridFieldM1MaximumProjectedError : JSONObject.NULL);
            out.put("minimumClusterProjectedErrorPixels",
                Float.isFinite(hybridFieldM1MinimumClusterProjectedError)
                    ? hybridFieldM1MinimumClusterProjectedError : JSONObject.NULL);
            out.put("maximumClusterProjectedErrorPixels",
                Float.isFinite(hybridFieldM1MaximumClusterProjectedError)
                    ? hybridFieldM1MaximumClusterProjectedError : JSONObject.NULL);
            out.put("minimumSelectedClusterProjectedErrorPixels",
                Float.isFinite(hybridFieldM1MinimumSelectedClusterProjectedError)
                    ? hybridFieldM1MinimumSelectedClusterProjectedError
                    : JSONObject.NULL);
            out.put("maximumSelectedClusterProjectedErrorPixels",
                Float.isFinite(hybridFieldM1MaximumSelectedClusterProjectedError)
                    ? hybridFieldM1MaximumSelectedClusterProjectedError
                    : JSONObject.NULL);
            out.put("adaptiveClusterGeometryCandidateCount",
                hybridFieldM1AdaptiveGeometryCandidateCount);
            out.put("minimumSelectedClusterPrimitives",
                hybridFieldM1MinimumSelectedClusterPrimitives == Integer.MAX_VALUE
                    ? JSONObject.NULL : hybridFieldM1MinimumSelectedClusterPrimitives);
            out.put("maximumSelectedClusterPrimitives",
                hybridFieldM1MaximumSelectedClusterPrimitives > 0
                    ? hybridFieldM1MaximumSelectedClusterPrimitives : JSONObject.NULL);
            out.put("sourceMaterialExact", true);
            out.put("sourceTexturesExact", true);
            out.put("currentLightingEvaluated", true);
            out.put("currentView", true);
            out.put("screenHistoryUsed", false);
            out.put("duplicateExecution", 0);
            out.put("sourceAndFieldResident", true);
            out.put("candidateResidencyContamination",
                "CONTROLLED_PROBE_ONLY_NOT_PRODUCTION");
        } catch (Throwable ignored) { }
        return out.toString();
    }

    /**
     * PROBE-only appearance switch for the already resident FIELD entities. Geometry, instance
     * buffers, bounds, layer membership and population are untouched; only primitive material 0
     * changes between the Stage-1 F0 owner and the compact current-light B owner.
     */
    public boolean setFieldFoliageCompactResolveEnabled(boolean enabled) {
        if (!ready) throw new IllegalStateException("grass_renderer_not_ready");
        fieldCompactResolveRequested = enabled;
        if (enabled && (!fieldCompactResolvePrepared || !aetherValueProofActual)) {
            fieldCompactResolveActual = false;
            fieldCompactResolveStatus = !fieldCompactResolvePrepared
                ? "SOURCE_FALLBACK_COMPACT_NOT_PREPARED"
                : "SOURCE_FALLBACK_COMPACT_FIELD_NOT_ACTIVE";
            return false;
        }
        RenderableManager manager = engine.getRenderableManager();
        int applied = 0;
        try {
            for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
                int renderable = manager.getInstance(binding.entity);
                if (renderable == 0) {
                    throw new IllegalStateException(
                        "field_compact_renderable_missing_" + applied);
                }
                manager.setMaterialInstanceAt(renderable, 0,
                    enabled ? binding.compactMaterial : binding.f0Material);
                applied++;
            }
            require(applied == EXPECTED_NATIVE_GROUPS,
                "field_compact_binding_count_" + applied);
            fieldCompactResolveActual = enabled;
            fieldCompactResolveStatus = enabled
                ? "FIELD_COMPACT_CURRENT_LIGHT_RESOLVE_V1_ACTIVE"
                : "FIELD_F0_STANDARD_LIT_ACTIVE";
            fieldAppearanceRevision++;
            sensusMaterialRevision++;
            return true;
        } catch (Throwable error) {
            for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
                try {
                    int renderable = manager.getInstance(binding.entity);
                    if (renderable != 0) {
                        manager.setMaterialInstanceAt(
                            renderable, 0, binding.f0Material);
                    }
                } catch (Throwable ignored) { }
            }
            fieldCompactResolveActual = false;
            fieldCompactResolveStatus =
                "SOURCE_FALLBACK_COMPACT_APPLY_FAILED_" + safe(error);
            fieldAppearanceRevision++;
            sensusMaterialRevision++;
            return false;
        }
    }

    /**
     * Installs and verifies the preferred real Field material before Unified Field publishes any
     * MID_HQ resident. This method changes only the already-resident Field entities; SOURCE stays
     * visible until {@code SolumUnifiedFieldRuntimeV1} completes its transactional commit.
     */
    public boolean prepareUnifiedFieldMaterialBindings() {
        unifiedFieldMaterialBindingRequested = true;
        unifiedFieldMaterialBindingActual = false;
        unifiedFieldMaterialBindingsAttempted = 0;
        unifiedFieldMaterialBindingsSucceeded = 0;
        unifiedFieldMaterialBindingsFailed = 0;
        if (!ready || !fieldCompactResolvePrepared
                || fieldAppearanceBindings.size() != EXPECTED_NATIVE_GROUPS) {
            unifiedFieldMaterialBindingsFailed = fieldAppearanceBindings.size();
            unifiedFieldMaterialBindingStatus = !ready
                ? "SOURCE_FALLBACK_RENDERER_NOT_READY"
                : !fieldCompactResolvePrepared
                    ? "SOURCE_FALLBACK_COMPACT_FIELD_MATERIAL_NOT_PREPARED"
                    : "SOURCE_FALLBACK_FIELD_BINDING_COUNT_"
                        + fieldAppearanceBindings.size() + "_EXPECTED_"
                        + EXPECTED_NATIVE_GROUPS;
            return false;
        }
        RenderableManager manager = engine.getRenderableManager();
        try {
            for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
                unifiedFieldMaterialBindingsAttempted++;
                int renderable = manager.getInstance(binding.entity);
                MaterialInstance expected = binding.compactMaterial;
                if (renderable == 0 || manager.getPrimitiveCount(renderable) != 1
                        || expected == null
                        || !isRealUnifiedFieldMaterial(expected)) {
                    unifiedFieldMaterialBindingsFailed++;
                    continue;
                }
                manager.setMaterialInstanceAt(renderable, 0, expected);
                MaterialInstance actual = manager.getMaterialInstanceAt(renderable, 0);
                if (actual == null
                        || actual.getNativeObject() != expected.getNativeObject()
                        || !isRealUnifiedFieldMaterial(actual)) {
                    unifiedFieldMaterialBindingsFailed++;
                    continue;
                }
                unifiedFieldMaterialBindingsSucceeded++;
            }
        } catch (Throwable error) {
            unifiedFieldMaterialBindingsFailed = Math.max(
                unifiedFieldMaterialBindingsFailed,
                unifiedFieldMaterialBindingsAttempted
                    - unifiedFieldMaterialBindingsSucceeded);
            unifiedFieldMaterialBindingStatus =
                "SOURCE_FALLBACK_FIELD_BIND_EXCEPTION_" + safe(error);
            restoreUnifiedFieldF0MaterialsBestEffort();
            return false;
        }
        unifiedFieldMaterialBindingActual =
            unifiedFieldMaterialBindingsAttempted == EXPECTED_NATIVE_GROUPS
                && unifiedFieldMaterialBindingsSucceeded == EXPECTED_NATIVE_GROUPS
                && unifiedFieldMaterialBindingsFailed == 0;
        if (!unifiedFieldMaterialBindingActual) {
            unifiedFieldMaterialBindingStatus =
                "SOURCE_FALLBACK_FIELD_BINDING_MISMATCH_"
                    + unifiedFieldMaterialBindingsSucceeded + "_OF_"
                    + unifiedFieldMaterialBindingsAttempted;
            restoreUnifiedFieldF0MaterialsBestEffort();
            return false;
        }
        fieldCompactResolveRequested = true;
        fieldCompactResolveActual = true;
        fieldCompactResolveStatus =
            "FIELD_CLASS_AWARE_COMPACT_CURRENT_LIGHT_RESOLVE_V1_ACTIVE";
        fieldAppearanceRevision++;
        sensusMaterialRevision++;
        unifiedFieldMaterialBindingStatus =
            "REAL_FIELD_MID_HQ_MATERIALS_BOUND_AND_VERIFIED";
        return true;
    }

    public String getUnifiedFieldMaterialBindingReadbackJson() {
        JSONObject out = new JSONObject();
        try {
            long declaredFieldPrimitives = 0L;
            for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
                declaredFieldPrimitives += (long)binding.instanceCount
                    * binding.primitivesPerInstance;
            }
            out.put("schema", "solum.field_material_binding/v1");
            out.put("requested", unifiedFieldMaterialBindingRequested);
            out.put("actual", unifiedFieldMaterialBindingActual);
            out.put("status", unifiedFieldMaterialBindingStatus);
            out.put("preferredResolve",
                "FIELD_CLASS_AWARE_COMPACT_CURRENT_LIGHT_RESOLVE_V1");
            out.put("declaredFieldPrimitives", declaredFieldPrimitives);
            out.put("fieldMaterialBindingsAttempted",
                unifiedFieldMaterialBindingsAttempted);
            out.put("fieldMaterialBindingsSucceeded",
                unifiedFieldMaterialBindingsSucceeded);
            out.put("fieldMaterialBindingsFailed",
                unifiedFieldMaterialBindingsFailed);
            out.put("bindingOwner", getClass().getSimpleName());
            out.put("bindingFunction", "prepareUnifiedFieldMaterialBindings");
            out.put("requiredCompiledOwnerPrefix", "SolumSensusMidHq");
            out.put("opaqueCompiledOwner", materialOwner(fieldCompactOpaqueMaterial));
            out.put("maskedCompiledOwner", materialOwner(fieldCompactMaskedMaterial));
            out.put("opaqueMaterialPackage", FIELD_COMPACT_OPAQUE_V1_MATERIAL);
            out.put("maskedMaterialPackage", FIELD_COMPACT_MASKED_V1_MATERIAL);
            out.put("assetNamesInfluenceDecision", false);
        } catch (Throwable ignored) { }
        return out.toString();
    }

    /**
     * Diagnostic-only surface/material/light cost decomposition on the exact canonical pool.
     *
     * <p>Every mode keeps SOURCE geometry, instance data, depth and raster coverage. Only the
     * MaterialInstance of the selected source renderable changes. COMPACT_CURRENT binds the
     * already-shipped compact Field material (one intrinsic texture plus fresh current-light
     * resolve); UNLIT_BASE binds the already-shipped base-colour unlit oracle. SOURCE restores
     * the exact original MaterialInstance. This is not a production selector.</p>
     */
    public boolean setUnifiedFieldSourceCostDiagnostic(
            long[] stableIds, UnifiedFieldSourceCostMode requested) {
        unifiedFieldSourceCostRequested = requested == null
            ? UnifiedFieldSourceCostMode.SOURCE : requested;
        unifiedFieldSourceCostStatus = "APPLYING";
        unifiedFieldSourceCostSelected = 0;
        unifiedFieldSourceCostFallbacks = 0;
        RenderableManager manager = engine.getRenderableManager();
        try {
            require(ready, "field_source_cost_renderer_not_ready");
            require(stableIds != null && stableIds.length > 0,
                "field_source_cost_empty_membership");
            require(requested != null, "field_source_cost_mode_null");
            require(unifiedFieldMaterialBindingActual,
                "field_source_cost_compact_binding_unavailable");
            require(candidateResidencyProfile == CandidateResidencyProfile.FIELD_F0_ONLY,
                "field_source_cost_requires_field_residency");
            if (requested == UnifiedFieldSourceCostMode.BASE_LIT_CURRENT) {
                ensureUnifiedFieldSourceBaseLitMaterials(stableIds);
            }
            if (requested == UnifiedFieldSourceCostMode.UNLIT_BASE) {
                ensureMainColorBasisOpaqueGrassMaterials();
            }

            // Complete preflight before the first mutation.
            for (int index = 0; index < stableIds.length; index++) {
                long stableId = stableIds[index];
                require(stableId != 0L, "field_source_cost_stable_id_zero");
                for (int earlier = 0; earlier < index; earlier++) {
                    require(stableIds[earlier] != stableId,
                        "field_source_cost_duplicate_stable_id");
                }
                int ordinal = fieldOrdinal(stableId);
                require(ordinal >= 0 && ordinal < fieldAppearanceBindings.size(),
                    "field_source_cost_unknown_stable_id");
                FieldAppearanceBinding binding = fieldAppearanceBindings.get(ordinal);
                SolumCanonicalWorkUnitV1 unit = unifiedFieldWorkUnits.get(ordinal);
                require(binding.sourceEntity == unit.sourceEntity
                        && binding.entity == unit.fieldEntity,
                    "field_source_cost_identity_mismatch");
                require(binding.opaqueCoverageSafe
                        && "OPAQUE".equals(unit.coverageClass),
                    "field_source_cost_requires_opaque");
                require(binding.exactSourceMaterial != null
                        && binding.compactMaterial != null,
                    "field_source_cost_material_missing");
                require(manager.getInstance(binding.sourceEntity) != 0,
                    "field_source_cost_source_renderable_missing");
                if (requested == UnifiedFieldSourceCostMode.BASE_LIT_CURRENT) {
                    require(ordinal < unifiedFieldSourceBaseLitMaterials.size()
                            && unifiedFieldSourceBaseLitMaterials.get(ordinal) != null,
                        "field_source_cost_base_lit_material_missing");
                } else if (requested == UnifiedFieldSourceCostMode.UNLIT_BASE) {
                    require(ordinal < mainColorBasisOpaqueGrassMaterials.size()
                            && mainColorBasisOpaqueGrassMaterials.get(ordinal) != null,
                        "field_source_cost_unlit_material_missing");
                }
            }

            for (long stableId : stableIds) {
                int ordinal = fieldOrdinal(stableId);
                FieldAppearanceBinding binding = fieldAppearanceBindings.get(ordinal);
                MaterialInstance expected = requested == UnifiedFieldSourceCostMode.SOURCE
                    ? binding.exactSourceMaterial
                    : requested == UnifiedFieldSourceCostMode.BASE_LIT_CURRENT
                        ? unifiedFieldSourceBaseLitMaterials.get(ordinal)
                    : requested == UnifiedFieldSourceCostMode.COMPACT_CURRENT
                        ? binding.compactMaterial
                        : mainColorBasisOpaqueGrassMaterials.get(ordinal);
                int renderable = manager.getInstance(binding.sourceEntity);
                manager.setMaterialInstanceAt(renderable, 0, expected);
                MaterialInstance actual = manager.getMaterialInstanceAt(renderable, 0);
                if (actual == null
                        || actual.getNativeObject() != expected.getNativeObject()) {
                    unifiedFieldSourceCostFallbacks++;
                } else {
                    unifiedFieldSourceCostSelected++;
                }
            }
            require(unifiedFieldSourceCostFallbacks == 0
                    && unifiedFieldSourceCostSelected == stableIds.length,
                "field_source_cost_readback_mismatch");
            unifiedFieldSourceCostActual = requested;
            unifiedFieldSourceCostStatus = "DIAGNOSTIC_ACTIVE_" + requested.name();
            return true;
        } catch (Throwable error) {
            if (stableIds != null) {
                for (long stableId : stableIds) {
                    try {
                        int ordinal = fieldOrdinal(stableId);
                        if (ordinal < 0 || ordinal >= fieldAppearanceBindings.size()) continue;
                        FieldAppearanceBinding binding = fieldAppearanceBindings.get(ordinal);
                        int renderable = manager.getInstance(binding.sourceEntity);
                        if (renderable != 0 && binding.exactSourceMaterial != null) {
                            manager.setMaterialInstanceAt(
                                renderable, 0, binding.exactSourceMaterial);
                        }
                    } catch (Throwable ignored) { }
                }
            }
            unifiedFieldSourceCostActual = UnifiedFieldSourceCostMode.SOURCE;
            unifiedFieldSourceCostStatus = "FAIL_CLOSED_SOURCE_" + safe(error);
            return false;
        }
    }

    private void ensureUnifiedFieldSourceBaseLitMaterials(long[] stableIds) {
        if (unifiedFieldSourceBaseLitMaterials.isEmpty()) {
            for (int index = 0; index < fieldAppearanceBindings.size(); index++) {
                unifiedFieldSourceBaseLitMaterials.add(null);
            }
        }
        require(unifiedFieldSourceBaseLitMaterials.size()
                == fieldAppearanceBindings.size(),
            "field_source_cost_base_lit_count_stale");
        Material owner = materionTournamentMaterialOwners.get(
            MaterionTournamentMode.D1_BASE_LIT);
        require(owner != null, "field_source_cost_base_lit_owner_missing");
        SurfaceTextures surface = currentSurfaceTextures();
        require(surface != null, "field_source_cost_base_lit_surface_missing");
        TextureSampler sampler = surfaceSampler();
        try {
            for (long stableId : stableIds) {
                int ordinal = fieldOrdinal(stableId);
                require(ordinal >= 0 && ordinal < fieldAppearanceBindings.size(),
                    "field_source_cost_base_lit_ordinal");
                if (unifiedFieldSourceBaseLitMaterials.get(ordinal) != null) continue;
                FieldAppearanceBinding binding = fieldAppearanceBindings.get(ordinal);
                MaterialInstance instance = owner.createInstance();
                instance.setParameter("baseColorAoTexture", surface.baseColorAo, sampler);
                instance.setParameter("interactionRadius", binding.interactionRadius);
                instance.setParameter("interactionStrength", binding.interactionStrength);
                instance.setDoubleSided(true);
                unifiedFieldSourceBaseLitMaterials.set(ordinal, instance);
            }
        } catch (Throwable error) {
            destroyUnifiedFieldSourceBaseLitMaterials();
            if (error instanceof RuntimeException) throw (RuntimeException)error;
            if (error instanceof Error) throw (Error)error;
            throw new IllegalStateException("field_source_cost_base_lit_prepare", error);
        }
    }

    private void destroyUnifiedFieldSourceBaseLitMaterials() {
        for (MaterialInstance instance : unifiedFieldSourceBaseLitMaterials) {
            if (instance == null) continue;
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
        }
        unifiedFieldSourceBaseLitMaterials.clear();
    }

    public String getUnifiedFieldSourceCostDiagnosticReadbackJson() {
        JSONObject out = new JSONObject();
        try {
            out.put("schema", "solum.field_source_cost_diagnostic/v1");
            out.put("diagnosticOnly", true);
            out.put("productionCandidate", false);
            out.put("requested", unifiedFieldSourceCostRequested.name());
            out.put("actual", unifiedFieldSourceCostActual.name());
            out.put("status", unifiedFieldSourceCostStatus);
            out.put("selected", unifiedFieldSourceCostSelected);
            out.put("fallbacks", unifiedFieldSourceCostFallbacks);
            out.put("geometry", "EXACT_SOURCE");
            out.put("instanceData", "EXACT_SOURCE");
            out.put("depthCoverage", "EXACT_SOURCE_RASTER_COVERAGE");
            out.put("assetNamesUsed", false);
            out.put("material", unifiedFieldSourceCostActual
                == UnifiedFieldSourceCostMode.SOURCE ? "EXACT_SOURCE_3_TEXTURE_PBR"
                : unifiedFieldSourceCostActual == UnifiedFieldSourceCostMode.BASE_LIT_CURRENT
                    ? "BASE_COLOR_1_TEXTURE_FILAMENT_CURRENT_LIGHT"
                : unifiedFieldSourceCostActual == UnifiedFieldSourceCostMode.COMPACT_CURRENT
                    ? "FIELD_COMPACT_1_TEXTURE_CURRENT_LIGHT"
                    : "BASE_COLOR_TEXTURE_UNLIT");
            out.put("currentLight", unifiedFieldSourceCostActual
                == UnifiedFieldSourceCostMode.SOURCE ? "SOURCE_FILAMENT_CURRENT"
                : unifiedFieldSourceCostActual == UnifiedFieldSourceCostMode.BASE_LIT_CURRENT
                    ? "FILAMENT_CURRENT_MINIMAL_LIT"
                : unifiedFieldSourceCostActual == UnifiedFieldSourceCostMode.COMPACT_CURRENT
                    ? "FIELD_CUSTOM_DIRECT_PLUS_CURRENT_IBL_FOG_SHADOW"
                    : "REMOVED_DIAGNOSTIC_BOUND");
            out.put("duplicateLighting", 0);
        } catch (Throwable ignored) { }
        return out.toString();
    }

    /**
     * Diagnostic-only proof that the selected alternate executor owns real rendered pixels.
     *
     * <p>The target is resolved through the canonical WorkUnit stable id and must be an opaque
     * Field-capable unit. The existing Field entity receives a dedicated unlit magenta material;
     * SOURCE geometry, layer ownership and Cardinal decisions are untouched. Disabling restores
     * the verified compact Field material. Resources live with this renderer and are destroyed by
     * its normal lifecycle, so no in-flight GPU resource is recycled between frames.</p>
     */
    public boolean setUnifiedFieldPhysicalCanary(long stableId, boolean enabled) {
        unifiedFieldCanaryRequested = enabled;
        unifiedFieldCanaryStatus = "APPLYING";
        RenderableManager manager = engine.getRenderableManager();
        FieldAppearanceBinding target = null;
        SolumCanonicalWorkUnitV1 targetUnit = null;
        try {
            require(ready, "field_canary_renderer_not_ready");
            if (!enabled) {
                if (unifiedFieldCanaryActual) {
                    int renderable = manager.getInstance(unifiedFieldCanaryEntity);
                    require(renderable != 0, "field_canary_restore_renderable_missing");
                    int ordinal = fieldOrdinal(unifiedFieldCanaryStableId);
                    require(ordinal >= 0 && ordinal < fieldAppearanceBindings.size(),
                        "field_canary_restore_ordinal_invalid");
                    FieldAppearanceBinding binding = fieldAppearanceBindings.get(ordinal);
                    require(binding.entity == unifiedFieldCanaryEntity,
                        "field_canary_restore_entity_mismatch");
                    manager.setMaterialInstanceAt(renderable, 0, binding.compactMaterial);
                    MaterialInstance actual = manager.getMaterialInstanceAt(renderable, 0);
                    require(actual != null && actual.getNativeObject()
                            == binding.compactMaterial.getNativeObject(),
                        "field_canary_restore_verification_failed");
                }
                unifiedFieldCanaryActual = false;
                unifiedFieldCanaryStableId = 0L;
                unifiedFieldCanaryEntity = 0;
                unifiedFieldCanaryStatus = "RESTORED_COMPACT_FIELD_MATERIAL";
                fieldAppearanceRevision++;
                sensusMaterialRevision++;
                return true;
            }

            require(stableId != 0L, "field_canary_stable_id_zero");
            require(!unifiedFieldCanaryActual || unifiedFieldCanaryStableId == stableId,
                "field_canary_different_target_already_active");
            int ordinal = fieldOrdinal(stableId);
            require(ordinal >= 0 && ordinal < fieldAppearanceBindings.size(),
                "field_canary_target_not_owned");
            targetUnit = unifiedFieldWorkUnits.get(ordinal);
            target = fieldAppearanceBindings.get(ordinal);
            require(targetUnit.fieldAvailable() && targetUnit.sourceAvailable(),
                "field_canary_representation_unavailable");
            require("OPAQUE".equals(targetUnit.coverageClass)
                    && target.opaqueCoverageSafe,
                "field_canary_requires_opaque_capability");
            require(target.entity == targetUnit.fieldEntity,
                "field_canary_field_entity_mismatch");
            ensureUnifiedFieldCanaryResources(target);
            int renderable = manager.getInstance(target.entity);
            require(renderable != 0 && manager.getPrimitiveCount(renderable) == 1,
                "field_canary_renderable_missing");
            manager.setMaterialInstanceAt(renderable, 0, unifiedFieldCanaryMaterial);
            MaterialInstance actual = manager.getMaterialInstanceAt(renderable, 0);
            require(actual != null && actual.getNativeObject()
                    == unifiedFieldCanaryMaterial.getNativeObject(),
                "field_canary_material_verification_failed");
            unifiedFieldCanaryStableId = stableId;
            unifiedFieldCanaryEntity = target.entity;
            unifiedFieldCanaryActual = true;
            unifiedFieldCanaryStatus = "PHYSICAL_FIELD_ENTITY_MAGENTA_MATERIAL_BOUND";
            fieldAppearanceRevision++;
            sensusMaterialRevision++;
            return true;
        } catch (Throwable error) {
            if (target != null) {
                try {
                    int renderable = manager.getInstance(target.entity);
                    if (renderable != 0 && target.compactMaterial != null) {
                        manager.setMaterialInstanceAt(renderable, 0, target.compactMaterial);
                    }
                } catch (Throwable ignored) { }
            }
            unifiedFieldCanaryActual = false;
            unifiedFieldCanaryStableId = 0L;
            unifiedFieldCanaryEntity = 0;
            unifiedFieldCanaryStatus = "FAIL_" + safe(error);
            return false;
        }
    }

    public String getUnifiedFieldPhysicalCanaryReadbackJson() {
        JSONObject out = new JSONObject();
        try {
            out.put("schema", "solum.field_physical_canary/v1");
            out.put("requested", unifiedFieldCanaryRequested);
            out.put("actual", unifiedFieldCanaryActual);
            out.put("stableId", unifiedFieldCanaryStableId);
            out.put("fieldEntity", unifiedFieldCanaryEntity);
            out.put("status", unifiedFieldCanaryStatus);
            out.put("marker", "MAGENTA_UNLIT_ON_ACTUAL_FIELD_ENTITY");
            out.put("overlay", false);
            out.put("assetNameSelection", false);
            out.put("materialOwner", unifiedFieldCanaryMaterial == null
                ? "NONE" : materialOwner(unifiedFieldCanaryMaterial.getMaterial()));
        } catch (Throwable ignored) { }
        return out.toString();
    }

    private int fieldOrdinal(long stableId) {
        for (int index = 0; index < unifiedFieldWorkUnits.size(); index++) {
            if (unifiedFieldWorkUnits.get(index).stableId == stableId) return index;
        }
        return -1;
    }

    private void ensureUnifiedFieldCanaryResources(FieldAppearanceBinding target) {
        if (unifiedFieldCanaryMaterial != null && unifiedFieldCanaryTexture != null) return;
        Material owner = materionTournamentMaterialOwners.get(
            MaterionTournamentMode.L1_UNLIT_BASE);
        require(owner != null, "field_canary_unlit_owner_missing");
        Texture texture = null;
        MaterialInstance instance = null;
        try {
            texture = new Texture.Builder()
                .width(1).height(1).levels(1)
                .sampler(Texture.Sampler.SAMPLER_2D)
                .format(Texture.InternalFormat.SRGB8_A8)
                .usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE)
                .build(engine);
            ByteBuffer pixel = ByteBuffer.allocateDirect(4).order(ByteOrder.nativeOrder());
            pixel.put((byte)0xff).put((byte)0x00).put((byte)0xff).put((byte)0xff).flip();
            texture.setImage(engine, 0, new Texture.PixelBufferDescriptor(
                pixel, Texture.Format.RGBA, Texture.Type.UBYTE, 1));
            instance = owner.createInstance();
            TextureSampler sampler = new TextureSampler(
                TextureSampler.MinFilter.NEAREST,
                TextureSampler.MagFilter.NEAREST,
                TextureSampler.WrapMode.CLAMP_TO_EDGE);
            instance.setParameter("baseColorAoTexture", texture, sampler);
            instance.setParameter("interactionRadius", target.interactionRadius);
            instance.setParameter("interactionStrength", target.interactionStrength);
            instance.setDoubleSided(true);
            unifiedFieldCanaryTexture = texture;
            unifiedFieldCanaryMaterial = instance;
        } catch (Throwable error) {
            if (instance != null) {
                try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
            }
            if (texture != null) {
                try { engine.destroyTexture(texture); } catch (Throwable ignored) { }
            }
            if (error instanceof RuntimeException) throw (RuntimeException)error;
            if (error instanceof Error) throw (Error)error;
            throw new IllegalStateException("field_canary_resource_create_failed", error);
        }
    }

    private void destroyUnifiedFieldCanaryResources() {
        if (unifiedFieldCanaryMaterial != null) {
            try { engine.destroyMaterialInstance(unifiedFieldCanaryMaterial); }
            catch (Throwable ignored) { }
        }
        if (unifiedFieldCanaryTexture != null) {
            try { engine.destroyTexture(unifiedFieldCanaryTexture); }
            catch (Throwable ignored) { }
        }
        unifiedFieldCanaryMaterial = null;
        unifiedFieldCanaryTexture = null;
        unifiedFieldCanaryStableId = 0L;
        unifiedFieldCanaryEntity = 0;
        unifiedFieldCanaryRequested = false;
        unifiedFieldCanaryActual = false;
        unifiedFieldCanaryStatus = "RELEASED";
    }

    private static boolean isRealUnifiedFieldMaterial(MaterialInstance instance) {
        if (instance == null || instance.getMaterial() == null) return false;
        String name = instance.getMaterial().getName();
        return name != null && name.startsWith("SolumSensusMidHq");
    }

    private static String materialOwner(Material material) {
        if (material == null) return "NONE";
        String name = material.getName();
        return name == null || name.isEmpty() ? "UNKNOWN" : name;
    }

    private void restoreUnifiedFieldF0MaterialsBestEffort() {
        RenderableManager manager = engine.getRenderableManager();
        for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
            try {
                int renderable = manager.getInstance(binding.entity);
                if (renderable != 0 && binding.f0Material != null) {
                    manager.setMaterialInstanceAt(renderable, 0, binding.f0Material);
                }
            } catch (Throwable ignored) { }
        }
        fieldCompactResolveActual = false;
    }

    public boolean isFieldFoliageCompactResolveRequested() {
        return fieldCompactResolveRequested;
    }

    public boolean isFieldFoliageCompactResolveActual() {
        return fieldCompactResolveActual;
    }

    private String fieldGeometryFingerprint() throws Exception {
        return sha256(fieldGeometryFingerprintInput.toString().getBytes(
            java.nio.charset.StandardCharsets.UTF_8));
    }

    private String fieldMembershipFingerprint() throws Exception {
        StringBuilder value = new StringBuilder(fieldAppearanceBindings.size() * 48);
        for (FieldAppearanceBinding binding : fieldAppearanceBindings) {
            value.append(binding.entity).append(':')
                .append(binding.flower ? 'F' : 'G').append(':')
                .append(binding.opaqueCoverageSafe ? 'O' : 'M').append(':')
                .append(binding.instanceCount).append(':')
                .append(binding.primitivesPerInstance).append(';');
        }
        return sha256(value.toString().getBytes(
            java.nio.charset.StandardCharsets.UTF_8));
    }

    private boolean applyAetherLayerMask(List<Integer> targets, boolean visible) {
        RenderableManager manager = engine.getRenderableManager();
        int applied = 0;
        for (int entity : targets) {
            int instance = manager.getInstance(entity);
            if (instance == 0) return false;
            manager.setLayerMask(instance, 0xff, visible ? 0x01 : 0x00);
            applied++;
        }
        return applied == targets.size();
    }

    public boolean isAetherValueProofRequested() {
        return aetherValueProofRequested;
    }

    public boolean isAetherValueProofActual() {
        return aetherValueProofActual;
    }

    /** Canonical source/Field pairs for the unified Cardinal owner. */
    public List<SolumCanonicalWorkUnitV1> getUnifiedFieldWorkUnits() {
        for (SolumCanonicalWorkUnitV1 unit : unifiedFieldWorkUnits) {
            unit.bindRevisionAuthority(unifiedFieldRevisionAuthority);
        }
        return Collections.unmodifiableList(
            new ArrayList<>(unifiedFieldWorkUnits));
    }

    /** Hands the one native Cardinal resident universe to the unified Field runtime. */
    public void setUnifiedCardinalExternalOwner(boolean external) {
        unifiedCardinalExternalOwner = external;
        if (!external && cardinalResidentsPublished) {
            publishCardinalResidents();
            publishCardinalDecisions(true);
        }
    }

    public String getAetherValueProofReadbackJson() {
        JSONObject json = new JSONObject();
        try {
            long sourcePrimitives = (long)grassSourceTriangleCount
                + flowerSourceTriangleCount;
            long persistentKnownBytes = aetherGeometryLogicalBytes
                + aetherMaterialPackageBytes;
            long cpuReferenceLowerBoundBytes =
                (long)(aetherGrassEntities.size() + aetherFlowerEntities.size())
                    * Integer.BYTES;
            json.put("schema", "solum.aether.value_proof/v1");
            json.put("requested", aetherValueProofRequested);
            json.put("actual", aetherValueProofActual);
            json.put("prepared", aetherValueProofPrepared);
            json.put("status", aetherValueProofStatus);
            json.put("representation",
                "WORLD_SPACE_Z_BUFFERED_TEXTURED_MICRO_SURFACE_FIELD_V1");
            json.put("userFacingName", "SOLUM_FIELD_STAGE1");
            json.put("currentView", true);
            json.put("screenHistoryUsed", false);
            json.put("currentLightingEvaluated", true);
            json.put("directLighting", true);
            json.put("indirectLighting", true);
            json.put("fogResponse", true);
            json.put("shadowReceiver", true);
            json.put("sourcePopulation", instanceCount + flowerInstanceCount);
            json.put("representedPopulation", instanceCount + flowerInstanceCount);
            json.put("sourcePrimitiveCount", sourcePrimitives);
            json.put("aetherPrimitiveCount", aetherPrimitiveCount);
            json.put("grassTrianglesPerInstance",
                aetherGrassTrianglesPerInstance);
            json.put("flowerTrianglesPerInstance",
                aetherFlowerTrianglesPerInstance);
            json.put("residentAetherGrassEntities", aetherGrassEntities.size());
            json.put("residentAetherFlowerEntities", aetherFlowerEntities.size());
            json.put("residentAetherEntityCount",
                aetherGrassEntities.size() + aetherFlowerEntities.size());
            json.put("aetherGrassFamilyGeometryCount",
                aetherGrassSampleGeometryCount);
            json.put("aetherFlowerFamilyGeometryCount",
                aetherFlowerSampleGeometryCount);
            json.put("opaqueMaterialPackage",
                AETHER_OPAQUE_VISUAL_FIELD_V1_MATERIAL);
            json.put("maskedMaterialPackage",
                AETHER_MASKED_VISUAL_FIELD_V1_MATERIAL);
            json.put("materialInstancesPrepared",
                aetherOpaqueMaterialInstance != null
                    && aetherMaskedMaterialInstance != null);
            json.put("aetherGeometryLogicalBytes", aetherGeometryLogicalBytes);
            json.put("aetherMaterialPackageBytes", aetherMaterialPackageBytes);
            json.put("aetherGpuKnownLogicalBytes", aetherGeometryLogicalBytes);
            json.put("aetherCpuReferenceLowerBoundBytes",
                cpuReferenceLowerBoundBytes);
            json.put("persistentDataKnownBytes", persistentKnownBytes);
            json.put("fieldStackPersistentKnownBytes",
                persistentKnownBytes + fieldCompactMaterialPackageBytes);
            json.put("sourceAndFieldResident", true);
            json.put("duplicateSourceFieldGeometryResident", true);
            json.put("uploadPerFrameBytes", 0L);
            json.put("temporaryFrameBytesAppOwned", 0L);
            json.put("sharedSourceTextures", true);
            json.put("sharedSourceInstanceBuffers", true);
            json.put("coverageCompensationMode",
                "BOUNDED_SOURCE_AREA_MICRO_SURFACE_EXPANSION");
            json.put("coverageScaleMinimum", aetherCoverageScaleMinimum);
            json.put("coverageScaleMaximum", aetherCoverageScaleMaximum);
            json.put("coverageScaleAverage", aetherCoverageScaleSampleCount == 0
                ? 1.0 : aetherCoverageScaleSum / aetherCoverageScaleSampleCount);
            json.put("coverageScaleSampleCount", aetherCoverageScaleSampleCount);
            json.put("fieldMaterialInstanceCount",
                aetherFieldMaterialInstances.size() + 2);
            json.put("driverObjectBytes", "UNKNOWN_NO_PUBLIC_FILAMENT_COUNTER");
            json.put("appearanceScale", AETHER_APPEARANCE_SCALE);
            SolumFieldRepresentationPolicyV1.Decision opaquePolicy =
                SolumFieldRepresentationPolicyV1.decide(
                    new SolumFieldRepresentationPolicyV1.SurfaceContract(
                        true, true, true, true, true, true, false,
                        SolumFieldRepresentationPolicyV1.Coverage.OPAQUE,
                        true, true));
            SolumFieldRepresentationPolicyV1.Decision maskedPolicy =
                SolumFieldRepresentationPolicyV1.decide(
                    new SolumFieldRepresentationPolicyV1.SurfaceContract(
                        true, true, true, true, true, true, false,
                        SolumFieldRepresentationPolicyV1.Coverage.MASKED,
                        true, true));
            json.put("genericPolicyOwner",
                SolumFieldRepresentationPolicyV1.class.getSimpleName());
            json.put("opaquePolicy", opaquePolicy.toJson());
            json.put("maskedPolicy", maskedPolicy.toJson());
            json.put("assetNamesInfluenceDecision", false);
            json.put("qualityClass", "PROBE_USER_VISUAL_REVIEW_REQUIRED");
            json.put("fieldAppearanceRequested",
                fieldCompactResolveRequested
                    ? "FIELD_FOLIAGE_COMPACT_RESOLVE_V1" : "FIELD_F0_STANDARD_LIT");
            json.put("fieldAppearanceActual",
                fieldCompactResolveActual
                    ? "FIELD_FOLIAGE_COMPACT_RESOLVE_V1" : "FIELD_F0_STANDARD_LIT");
            json.put("fieldAppearancePrepared", fieldCompactResolvePrepared);
            json.put("fieldAppearanceStatus", fieldCompactResolveStatus);
            json.put("fieldAppearanceRevision", fieldAppearanceRevision);
            json.put("fieldGeometryFingerprint", fieldGeometryFingerprint());
            json.put("fieldMembershipFingerprint", fieldMembershipFingerprint());
            json.put("fieldExpectedPopulation",
                EXPECTED_INSTANCES + EXPECTED_FLOWER_INSTANCES);
            json.put("fieldActualPopulation", instanceCount + flowerInstanceCount);
            json.put("fieldExpectedPrimitives",
                aetherGrassTrianglesPerInstance == AETHER_GRASS_TRIANGLES_PER_INSTANCE
                    && aetherFlowerTrianglesPerInstance
                        == AETHER_FLOWER_TRIANGLES_PER_INSTANCE
                    ? 224_776L : aetherPrimitiveCount);
            json.put("fieldActualPrimitives", aetherPrimitiveCount);
            json.put("fieldRenderGroupCount", fieldAppearanceBindings.size());
            json.put("fieldCompactOpaquePackage", FIELD_COMPACT_OPAQUE_V1_MATERIAL);
            json.put("fieldCompactMaskedPackage", FIELD_COMPACT_MASKED_V1_MATERIAL);
            json.put("fieldCompactOpaquePackageSha256",
                fieldCompactOpaquePackageSha256);
            json.put("fieldCompactMaskedPackageSha256",
                fieldCompactMaskedPackageSha256);
            json.put("fieldCompactMaterialPackageBytes",
                fieldCompactMaterialPackageBytes);
            json.put("fieldCompactPayload",
                "FIELD0_BASECOLOR_AO;FIELD1_MASKED_FILTERED_NORMAL_COVERAGE;"
                    + "PROFILE_ROUGHNESS_REFLECTANCE_THICKNESS_SUBSURFACE_POWER_"
                    + "NORMAL_VARIANCE_SCALE");
            json.put("fieldNormalVariance",
                "SOURCE_GEOMETRY_PROFILE_PLUS_MASKED_FILTERED_NORMAL_LENGTH_PROXY");
            json.put("fieldNormalVarianceMinimum", fieldNormalVarianceMinimum);
            json.put("fieldNormalVarianceMaximum", fieldNormalVarianceMaximum);
            json.put("fieldCurrentLightResolve",
                "CUSTOM_DIRECT_LIGHTDATA_VISIBILITY_ATTENUATION_PLUS_MANAGED_IBL_FOG");
            json.put("fieldFinalColorCache", false);
            json.put("fieldPerFramePayloadUploadBytes", 0L);
            json.put("fieldGeometryMutableByAppearanceSwitch", false);
            json.put("sensusRequired", false);
            json.put("fieldCardinalResidentCount", 0);
            json.put("fieldSensusExecutionOwner",
                "ABSENT_CURRENT_FIELD_ENTITIES_NOT_CARDINAL_RESIDENTS");
            json.put("tesseraRequired", false);
            json.put("fieldTesseraReuseOwner",
                "ABSENT_NO_WORLD_VALID_FIELD_REUSE_ADAPTER");
            json.put("tesseraActual",
                runtimeMaterialTier == RuntimeMaterialTier.TESSERA_IMPORTANCE_V1);
        } catch (Throwable error) {
            return "{\"schema\":\"solum.aether.value_proof/v1\","
                + "\"actual\":false,\"status\":\"READBACK_"
                + safe(error) + "\"}";
        }
        return json.toString();
    }

    public DiagnosticMode getDiagnosticMode() {
        return diagnosticMode;
    }

    public String getDiagnosticModeName() {
        return diagnosticModeName;
    }

    public boolean isDiagnosticDoubleSided() {
        List<MaterialInstance> active = activeDiagnosticMaterials();
        if (active.size() != entities.size()) return false;
        for (MaterialInstance instance : active) {
            if (!instance.isDoubleSided()) return false;
        }
        return true;
    }

    public long getDiagnosticModeSwitches() {
        return diagnosticModeSwitches;
    }

    public String getDiagnosticReadbackStatus() {
        return diagnosticReadbackStatus;
    }

    public RuntimeMaterialTier getRuntimeMaterialTier() {
        return runtimeMaterialTier;
    }

    public String getRuntimeMaterialTierName() {
        return runtimeMaterialTier.name();
    }

    public String getRuntimeMaterialReadbackStatus() {
        return runtimeMaterialReadbackStatus;
    }

    public String getTesseraImportanceStatus() { return tesseraImportanceStatus; }
    public int getTesseraImportanceExactGroupCount() {
        return tesseraImportanceExactGroupCount;
    }
    public int getTesseraImportanceMobileGroupCount() {
        return tesseraImportanceMobileGroupCount;
    }
    public int getTesseraImportanceMaskedGroupCount() {
        return tesseraImportanceMaskedGroupCount;
    }
    public int getTesseraImportanceOpaqueGroupCount() {
        return tesseraImportanceOpaqueGroupCount;
    }
    public long getTesseraImportanceRevision() { return tesseraImportanceRevision; }
    public long getTesseraImportanceMaterialSwitches() {
        return tesseraImportanceMaterialSwitches;
    }

    /**
     * Perception-safe vegetation material LOD. Geometry, transforms, 1K textures, two-sided
     * state and Character interaction remain unchanged. Flowers, near groups, the foveal camera
     * sector and groups near the Character always keep the exact source-semantic material.
     * Far/peripheral families use masked Mobile V1 unless exact UV-triangle evidence proves that
     * their opacity sample cannot reject a fragment; only those hash-bound families use opaque
     * Mobile Coverage. Hysteresis prevents distance-boundary flicker.
     */
    public void updateTesseraImportance(
            float cameraX, float cameraY, float cameraZ,
            float forwardX, float forwardY, float forwardZ,
            float characterX, float characterY, float characterZ,
            boolean characterActive) {
        if (!ready || runtimeMaterialTier != RuntimeMaterialTier.TESSERA_IMPORTANCE_V1) {
            return;
        }
        float safeCameraX = finite(cameraX);
        float safeCameraY = finite(cameraY);
        float safeCameraZ = finite(cameraZ);
        float forwardLength = (float)Math.sqrt(
            forwardX * forwardX + forwardY * forwardY + forwardZ * forwardZ);
        if (!Float.isFinite(forwardLength) || forwardLength < 0.0001f) {
            failTesseraImportance("camera_forward_invalid", null);
            return;
        }
        float safeForwardX = forwardX / forwardLength;
        float safeForwardY = forwardY / forwardLength;
        float safeForwardZ = forwardZ / forwardLength;
        float cameraMoveSquared = distanceSquared(
            safeCameraX, safeCameraY, safeCameraZ,
            tesseraImportanceLastCameraX, tesseraImportanceLastCameraY,
            tesseraImportanceLastCameraZ);
        float forwardDot = safeForwardX * tesseraImportanceLastForwardX
            + safeForwardY * tesseraImportanceLastForwardY
            + safeForwardZ * tesseraImportanceLastForwardZ;
        float characterMoveSquared = distanceSquared(
            characterX, characterY, characterZ,
            tesseraImportanceLastCharacterX, tesseraImportanceLastCharacterY,
            tesseraImportanceLastCharacterZ);
        boolean first = !Float.isFinite(tesseraImportanceLastCameraX);
        boolean cameraMoved = first
            || cameraMoveSquared >= IMPORTANCE_CAMERA_MOVE_METERS
                * IMPORTANCE_CAMERA_MOVE_METERS
            || !Float.isFinite(forwardDot)
            || forwardDot < IMPORTANCE_FORWARD_DOT_UPDATE;
        boolean characterChanged = characterActive != tesseraImportanceLastCharacterActive
            || (characterActive && (!Float.isFinite(characterMoveSquared)
                || characterMoveSquared >= IMPORTANCE_CAMERA_MOVE_METERS
                    * IMPORTANCE_CAMERA_MOVE_METERS));
        if (!cameraMoved && !characterChanged) return;

        try {
            require(staticBounds.size() == entities.size(),
                "tessera_importance_bounds_count");
            require(tesseraImportanceExact.size() == entities.size(),
                "tessera_importance_state_count");
            require(tesseraImportanceCenters.size() == entities.size()
                    && tesseraImportanceHalfExtents.size() == entities.size(),
                "tessera_importance_cached_bounds_count");
            List<MaterialInstance> exact = diagnosticMaterialInstances.get(
                DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1);
            List<MaterialInstance> mobile = diagnosticMaterialInstances.get(
                DiagnosticMode.MOBILE_V1);
            List<MaterialInstance> coverage = diagnosticMaterialInstances.get(
                DiagnosticMode.MOBILE_COVERAGE_V1);
            require(exact != null && exact.size() == entities.size(),
                "tessera_importance_exact_material_count");
            require(mobile != null && mobile.size() == entities.size(),
                "tessera_importance_mobile_material_count");
            require(coverage != null && coverage.size() == entities.size(),
                "tessera_importance_coverage_material_count");
            RenderableManager manager = engine.getRenderableManager();
            int exactCount = 0;
            int maskedCount = 0;
            int opaqueCount = 0;
            long switches = 0L;
            for (int index = 0; index < entities.size(); index++) {
                float[] center = tesseraImportanceCenters.get(index);
                float[] halfExtent = tesseraImportanceHalfExtents.get(index);
                float dx = center[0] - safeCameraX;
                float dy = center[1] - safeCameraY;
                float dz = center[2] - safeCameraZ;
                float distance = (float)Math.sqrt(dx * dx + dy * dy + dz * dz);
                float viewDot = distance > 0.0001f
                    ? (dx * safeForwardX + dy * safeForwardY + dz * safeForwardZ)
                        / distance
                    : 1.0f;
                boolean wasExact = tesseraImportanceExact.get(index);
                float nearThreshold = wasExact
                    ? IMPORTANCE_EXACT_EXIT_METERS : IMPORTANCE_EXACT_ENTER_METERS;
                boolean flower = index >= grassEntities.size();
                boolean near = distance <= nearThreshold;
                boolean foveal = viewDot >= IMPORTANCE_FOVEAL_COSINE
                    && distance <= IMPORTANCE_FOVEAL_MAX_METERS;
                boolean interaction = characterActive && distanceToBoxSquared(
                    center, halfExtent, characterX, characterY, characterZ)
                        <= square(INTERACTION_RADIUS_M + INTERACTION_STRENGTH_M);
                boolean useExact = flower || near || foveal || interaction;
                boolean opaqueCoverage = !useExact
                    && diagnosticBindings.get(index).opaqueCoverageSafe;
                MaterialInstance expected = useExact
                    ? exact.get(index)
                    : opaqueCoverage ? coverage.get(index) : mobile.get(index);
                int renderable = manager.getInstance(entities.get(index));
                require(renderable != 0,
                    "tessera_importance_renderable_missing_" + index);
                if (useExact != wasExact) {
                    manager.setMaterialInstanceAt(renderable, 0, expected);
                    switches++;
                }
                MaterialInstance actual = manager.getMaterialInstanceAt(renderable, 0);
                require(actual != null
                        && actual.getNativeObject() == expected.getNativeObject(),
                    "tessera_importance_readback_" + index);
                tesseraImportanceExact.set(index, useExact);
                if (useExact) exactCount++;
                else if (opaqueCoverage) opaqueCount++;
                else maskedCount++;
            }
            tesseraImportanceExactGroupCount = exactCount;
            tesseraImportanceMaskedGroupCount = maskedCount;
            tesseraImportanceOpaqueGroupCount = opaqueCount;
            tesseraImportanceMobileGroupCount = maskedCount + opaqueCount;
            tesseraImportanceMaterialSwitches += switches;
            tesseraImportanceRevision++;
            tesseraImportanceLastCameraX = safeCameraX;
            tesseraImportanceLastCameraY = safeCameraY;
            tesseraImportanceLastCameraZ = safeCameraZ;
            tesseraImportanceLastForwardX = safeForwardX;
            tesseraImportanceLastForwardY = safeForwardY;
            tesseraImportanceLastForwardZ = safeForwardZ;
            tesseraImportanceLastCharacterX = characterX;
            tesseraImportanceLastCharacterY = characterY;
            tesseraImportanceLastCharacterZ = characterZ;
            tesseraImportanceLastCharacterActive = characterActive;
            tesseraImportanceStatus = "ACTIVE_EXACT_" + exactCount
                + "_MASKED_" + maskedCount + "_OPAQUE_" + opaqueCount;
            runtimeMaterialReadbackStatus = "VERIFIED_TESSERA_IMPORTANCE_V1";
            diagnosticModeName = "TESSERA_IMPORTANCE_V1_MIXED";
            status = readyStatus() + "_importance_exact=" + exactCount
                + "_masked=" + maskedCount + "_opaque=" + opaqueCount;
        } catch (Throwable error) {
            failTesseraImportance("update_failed", error);
        }
    }

    /**
     * Conservative world-space radius whose projected area can change when the Character moves.
     * Includes both the authored interaction falloff and maximum vertex displacement; callers
     * use it only to dilate Tessera dirty coverage, never to change vegetation behavior.
     */
    public float getInteractionDirtyRadiusMeters() {
        float radius = INTERACTION_RADIUS_M + INTERACTION_STRENGTH_M;
        for (DiagnosticMaterialBinding binding : diagnosticBindings) {
            radius = Math.max(radius,
                binding.interactionRadius + binding.interactionStrength);
        }
        return radius;
    }

    public String getV3CostDiscriminatorName() {
        return v3CostDiscriminator.name();
    }

    public String getV3CostDiscriminatorStatus() {
        return v3CostDiscriminatorStatus;
    }

    /** Applies one bounded grass-only cost discriminator with exact material/shadow rollback. */
    public void setV3CostDiscriminator(V3CostDiscriminator requested) {
        if (!ready || runtimeMaterialTier != RuntimeMaterialTier.V3_FAST_RESPONSE) {
            throw new IllegalStateException("v3_cost_requires_active_v3_runtime_tier");
        }
        if (requested == null) throw new IllegalArgumentException("v3_cost_mode_missing");
        try {
            restoreV3ShadowReceiveBaseline();
            DiagnosticMode target = requested == V3CostDiscriminator.NO_SPECULAR
                ? DiagnosticMode.V3_NO_SPECULAR : DiagnosticMode.V3_FAST_RESPONSE;
            applyDiagnosticModeExact(target);
            String materialReadback = verifyDiagnosticMode(target);
            if (!"VERIFIED_EXACT".equals(materialReadback)) {
                throw new IllegalStateException(
                    "v3_cost_material_readback_" + materialReadback);
            }
            diagnosticMode = target;
            diagnosticModeName = target.name();
            diagnosticReadbackStatus = materialReadback;
            if (requested == V3CostDiscriminator.NO_SHADOW_RECEIVE) {
                captureV3ShadowReceiveBaseline();
                int changed = setGrassReceiveShadows(false);
                if (changed <= 0) {
                    restoreV3ShadowReceiveBaseline();
                    throw new IllegalStateException(
                        "v3_no_shadow_not_active_baseline_has_no_receivers");
                }
            }
            v3CostDiscriminator = requested;
            v3CostDiscriminatorStatus = "APPLIED_VERIFIED_" + requested.name();
        } catch (Throwable error) {
            try {
                restoreV3ShadowReceiveBaseline();
                applyDiagnosticModeExact(DiagnosticMode.V3_FAST_RESPONSE);
                diagnosticMode = DiagnosticMode.V3_FAST_RESPONSE;
                diagnosticModeName = DiagnosticMode.V3_FAST_RESPONSE.name();
            } catch (Throwable ignored) { }
            v3CostDiscriminator = V3CostDiscriminator.FULL_CURRENT;
            v3CostDiscriminatorStatus = "APPLY_FAILED_" + safe(error);
            throw new IllegalStateException(v3CostDiscriminatorStatus, error);
        }
    }

    public void resetV3CostDiscriminator() {
        if (!ready) return;
        try {
            restoreV3ShadowReceiveBaseline();
            if (runtimeMaterialTier == RuntimeMaterialTier.V3_FAST_RESPONSE) {
                applyDiagnosticModeExact(DiagnosticMode.V3_FAST_RESPONSE);
                diagnosticMode = DiagnosticMode.V3_FAST_RESPONSE;
                diagnosticModeName = DiagnosticMode.V3_FAST_RESPONSE.name();
                diagnosticReadbackStatus = verifyDiagnosticMode(
                    DiagnosticMode.V3_FAST_RESPONSE);
            }
            v3CostDiscriminator = V3CostDiscriminator.FULL_CURRENT;
            v3CostDiscriminatorStatus = "RESTORED_FULL_CURRENT";
        } catch (Throwable error) {
            v3CostDiscriminatorStatus = "RESTORE_FAILED_" + safe(error);
            throw new IllegalStateException(v3CostDiscriminatorStatus, error);
        }
    }

    public boolean isStaticPatchBackendActive() {
        return staticPatchBackendActive;
    }

    public int getStaticPatchGroupCount() {
        return staticPatchBackendActive ? staticPatchContracts.size() : 0;
    }

    public int getStaticPatchInteractionGroupCount() {
        return staticPatchInteractionGroupCount;
    }

    public long getStaticPatchLogicalBytes() {
        return staticPatchLogicalBytes;
    }

    public String getStaticPatchVisibilityDepthPolicy() {
        return staticPatchVisibilityDepthPolicy;
    }

    public boolean isNativeInstanceBufferBackendActive() {
        return nativeInstanceBufferBackendActive;
    }

    public String getNativeInstanceBufferStatus() {
        return nativeInstanceBufferStatus;
    }

    public int getNativeInstanceBufferCount() {
        return nativeInstanceBuffers.size();
    }

    public void setMeadowRepresentationMode(
            SolumMeadowProjectedErrorSelector.Mode requested) {
        if (!ready) throw new IllegalStateException("grass_renderer_not_ready");
        if (requested == null) throw new IllegalArgumentException(
            "meadow_representation_mode_missing");
        if (projectedErrorRequestedMode != requested) sensusRepresentationRevision++;
        projectedErrorRequestedMode = requested;
        if (requested != SolumMeadowProjectedErrorSelector.Mode
                .MEADOW_REP_PROJECTED_ERROR_V1) {
            unfreezeMeadowProjectedErrorSelector();
        }
        if (requested
                != SolumMeadowProjectedErrorSelector.Mode
                    .MEADOW_REP_PROJECTED_ERROR_V1) {
            projectedErrorForceMidDiagnosticRequested = false;
            projectedErrorForceMidDiagnosticActual = false;
        }
        if (projectedErrorSelector == null) {
            return;
        }
        boolean sensusRequested = requested
            == SolumMeadowProjectedErrorSelector.Mode.MEADOW_REP_PROJECTED_ERROR_V1;
        boolean prewarmed = projectedErrorProofReady
            && !projectedErrorRenderables.isEmpty();
        if (prewarmed) {
            for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
                if (renderable.candidateEntities.isEmpty()) {
                    prewarmed = false;
                    break;
                }
            }
        }
        // requestEnabled() reports whether the request transaction was accepted.  A successful
        // disable therefore returns true while Conductor actual is SOURCE_BASELINE.  Native mode
        // must follow actual execution state, not transaction success (the old interpretation
        // left A0/A1 in CARDINAL_NATIVE_DEBUG after requesting SOURCE).
        sensusConductor.requestEnabled(
            sensusRequested, projectedErrorProofReady, prewarmed);
        boolean activated = sensusConductor.actual();
        projectedErrorSelector.requestMode(activated
            ? SolumMeadowProjectedErrorSelector.Mode.MEADOW_REP_PROJECTED_ERROR_V1
            : SolumMeadowProjectedErrorSelector.Mode.MEADOW_REP_BASELINE_R22);
        if (sensusRequested && !activated) {
            projectedErrorSelector.failClosed("sensus_conductor_prevalidation_failed");
            projectedErrorStatus = "FAIL_CLOSED_SOURCE_SENSUS_PREVALIDATION";
        }
        applyProjectedErrorMembership();
        publishCardinalDecisions(false);
        cardinalManager.requestMode(activated
                ? cardinalStructureReuseRequested
                    ? CardinalManager.MODE_CARDINAL_FULL_V1
                    : CardinalManager.MODE_CARDINAL_NATIVE
                : CardinalManager.MODE_BASELINE_SOURCE,
            ++sensusRepresentationRevision);
        recordSensusActualMembership();
    }

    /** One-time Patch 2 authority handoff; existing Conductor remains the decision owner. */
    public void bindScenexusAuthority(
            SolumScenexusProvider provider, int providerLoadCount,
            String loadState, String loadDetail) {
        if (!ready || projectedErrorSelector == null) {
            scenexusAuthorityStatus = "SELECTOR_UNAVAILABLE_SOURCE_BASELINE";
            return;
        }
        if (provider == null) {
            scenexusAuthorityStatus = "FATAL_PROVIDER_UNAVAILABLE_SOURCE_BASELINE";
            return;
        }
        if (scenexusAuthority != null
                && scenexusAuthority.packageGeneration
                    == provider.summary().packageGeneration
                && scenexusAuthority.inventoryFingerprint.equals(
                    provider.summary().inventoryFingerprint)) {
            return;
        }
        SolumScenexusSensusAdapter.Result prepared =
            SolumScenexusSensusAdapter.build(
                provider.scene(), projectedErrorSelector.groups(),
                provider.packageBuildId(), provider.packageRootSha256(),
                provider.mappedPackageBytes(), providerLoadCount,
                loadState, loadDetail);
        if (!prepared.activationReady()) {
            scenexusAuthorityStatus = "AUTHORITY_BUILD_FAILED_SOURCE_BASELINE_"
                + prepared.mismatchDetail;
            return;
        }
        projectedErrorSelector.replacePreparedGroups(prepared.authoritativeGroups);
        sensusConductor.bindUniversalAuthority(prepared);
        scenexusAuthority = prepared;
        scenexusAuthorityStatus = prepared.healthy
            ? "UNIVERSAL_AUTHORITY_READY_164_PARITY_PASS"
            : "UNIVERSAL_AUTHORITY_DEGRADED_LOCAL_SOURCE_FALLBACK";
        sensusGeometryRevision++;
        sensusRepresentationRevision++;
    }

    /** Debug experiment only; representation decisions remain owned by Sensus Conductor. */
    public void setCardinalStructureReuseEnabled(boolean enabled) {
        cardinalStructureReuseRequested = enabled;
        if (!ready || cardinalManager == null) return;
        boolean cardinal = projectedErrorRequestedMode
            == SolumMeadowProjectedErrorSelector.Mode.MEADOW_REP_PROJECTED_ERROR_V1
            && sensusConductor.actual();
        cardinalManager.requestMode(cardinal
                ? enabled
                    ? CardinalManager.MODE_CARDINAL_FULL_V1
                    : CardinalManager.MODE_CARDINAL_NATIVE
                : CardinalManager.MODE_BASELINE_SOURCE,
            ++sensusRepresentationRevision);
    }

    public boolean isCardinalStructureReuseEnabled() {
        return cardinalStructureReuseRequested;
    }

    /** Pre-render selection from projected footprint/error; raw distance is never a tier gate. */
    public void updateMeadowProjectedError(
            long presentedFrame, long monotonicNanos,
            float cameraX, float cameraY, float cameraZ,
            float forwardX, float forwardY, float forwardZ,
            float projectionXScale, float projectionYScale,
            int viewportWidthPixels, int viewportHeightPixels,
            int internalRenderWidthPixels, int internalRenderHeightPixels,
            float actualRenderScaleX, float actualRenderScaleY,
            float[] viewMatrix, double[] projectionMatrix) {
        if (!ready || projectedErrorSelector == null) return;
        long selectorStartedNs = System.nanoTime();
        SolumMeadowProjectedErrorSelector.Input input =
            new SolumMeadowProjectedErrorSelector.Input();
        input.presentedFrame = presentedFrame;
        input.monotonicNanos = monotonicNanos;
        input.cameraX = cameraX;
        input.cameraY = cameraY;
        input.cameraZ = cameraZ;
        input.forwardX = forwardX;
        input.forwardY = forwardY;
        input.forwardZ = forwardZ;
        input.projectionXScale = projectionXScale;
        input.projectionYScale = projectionYScale;
        input.viewportWidthPixels = viewportWidthPixels;
        input.viewportHeightPixels = viewportHeightPixels;
        input.internalRenderWidthPixels = internalRenderWidthPixels;
        input.internalRenderHeightPixels = internalRenderHeightPixels;
        input.actualRenderScaleX = actualRenderScaleX;
        input.actualRenderScaleY = actualRenderScaleY;
        input.viewMatrix = viewMatrix;
        input.projectionMatrix = projectionMatrix;
        input.characterActive = characterInteractionActive;
        input.characterX = characterInteractionX;
        input.characterY = characterInteractionY;
        input.characterZ = characterInteractionZ;
        if (projectedErrorSelectorFrozen) {
            projectedErrorSelector.updateCosmoforgeVisibilityOnly(input);
            projectedErrorSelectorFrozenBypassCalls++;
            projectedErrorLastSelectorEvalNanos = Math.max(
                0L, System.nanoTime() - selectorStartedNs);
            applyProjectedErrorMembership();
            publishCardinalDecisions(false);
            recordSensusActualMembership();
            projectedErrorLastSceneAddNanos = 0L;
            projectedErrorLastSceneRemoveNanos = 0L;
            projectedErrorLastSceneAddMaxNanos = 0L;
            projectedErrorLastSceneRemoveMaxNanos = 0L;
            return;
        }
        SolumSensusConductor.FrameInput conductorInput =
            new SolumSensusConductor.FrameInput();
        conductorInput.presentedFrame = presentedFrame;
        conductorInput.cameraX = cameraX;
        conductorInput.cameraY = cameraY;
        conductorInput.cameraZ = cameraZ;
        conductorInput.forwardX = forwardX;
        conductorInput.forwardY = forwardY;
        conductorInput.forwardZ = forwardZ;
        conductorInput.projectionX = projectionXScale;
        conductorInput.projectionY = projectionYScale;
        conductorInput.viewportWidth = viewportWidthPixels;
        conductorInput.viewportHeight = viewportHeightPixels;
        conductorInput.characterX = characterInteractionX;
        conductorInput.characterY = characterInteractionY;
        conductorInput.characterZ = characterInteractionZ;
        conductorInput.characterActive = characterInteractionActive;
        conductorInput.geometryRevision = sensusGeometryRevision;
        // Selector output revisions are results, not invalidation inputs. Feeding the output
        // revision back here would force a full selector scan every frame forever.
        conductorInput.representationRevision = sensusRepresentationRevision;
        conductorInput.materialRevision = sensusMaterialRevision;
        conductorInput.interactionRevision = sensusInteractionRevision;
        try {
            sensusConductor.beginPresentedFrame(presentedFrame);
            boolean evaluate = sensusConductor.shouldEvaluate(
                conductorInput, projectedErrorSelector.hasPendingStabilityDwell());
            if (evaluate || !sensusConductor.actual()) {
                projectedErrorSelector.update(input);
            }
            projectedErrorLastSelectorEvalNanos = Math.max(
                0L, System.nanoTime() - selectorStartedNs);
            if (evaluate || !sensusConductor.actual()) {
                projectedErrorSelectorEvalCalls++;
                projectedErrorSelectorEvalNanos += projectedErrorLastSelectorEvalNanos;
            } else {
                projectedErrorSelectorFrozenBypassCalls++;
                projectedErrorLastSelectorEvalNanos = 0L;
            }
            applyProjectedErrorMembership();
            publishCardinalDecisions(false);
            recordSensusActualMembership();
            SolumMeadowProjectedErrorSelector.Snapshot value =
                projectedErrorSelector.snapshot();
            projectedErrorStatus = projectedErrorSelector.actualMode()
                == SolumMeadowProjectedErrorSelector.Mode
                    .MEADOW_REP_PROJECTED_ERROR_V1
                ? (projectedErrorForceMidDiagnosticActual
                    ? "DEBUG_FORCE_MID_NOT_PERFORMANCE_ACCEPTANCE"
                    : value.clusterGroupsSelected > 0
                        && value.sourceTrianglesNotSubmitted > 0L
                        && value.percentageSubmittedTriangleWorkRemoved > 0.0f
                        ? "ACTIVE_PROJECTED_ERROR_V1_WORK_REMOVED"
                        : "ACTIVE_PROJECTED_ERROR_V1_NO_WORK_REMOVED")
                : "ACTIVE_BASELINE_R22";
        } catch (Throwable error) {
            projectedErrorLastSelectorEvalNanos = Math.max(
                0L, System.nanoTime() - selectorStartedNs);
            projectedErrorSelectorEvalCalls++;
            projectedErrorSelectorEvalNanos += projectedErrorLastSelectorEvalNanos;
            projectedErrorSelector.failClosed(
                "runtime_selection_failed_" + safe(error));
            projectedErrorStatus = "FAIL_CLOSED_SOURCE_" + safe(error);
            applyProjectedErrorMembership();
            publishCardinalDecisions(false);
            recordSensusActualMembership();
        }
    }

    /** Diagnostic-only membership override; never valid for selector/performance acceptance. */
    public void setMeadowProjectedErrorForceMidDiagnostic(boolean requested) {
        projectedErrorForceMidDiagnosticRequested = requested;
        projectedErrorForceMidDiagnosticActual = requested
            && ready && projectedErrorProofReady && projectedErrorSelector != null
            && projectedErrorRequestedMode
                == SolumMeadowProjectedErrorSelector.Mode
                    .MEADOW_REP_PROJECTED_ERROR_V1;
        applyProjectedErrorMembership();
        if (requested && !projectedErrorForceMidDiagnosticActual) {
            projectedErrorStatus = "DEBUG_FORCE_MID_FAIL_CLOSED_SOURCE";
        } else if (projectedErrorForceMidDiagnosticActual) {
            projectedErrorStatus = "DEBUG_FORCE_MID_NOT_PERFORMANCE_ACCEPTANCE";
        }
    }

    public String getMeadowProjectedErrorDebugSummary() {
        SolumScenexusSensusAdapter.Result authority = sensusConductor.authority();
        return projectedErrorSelector == null
            ? "Meadow Projected Error V1\nSOURCE fallback: selector unavailable"
                + "\ncontract=" + projectedErrorStatus
            : projectedErrorSelector.debugSummary()
                + "\ncontract=" + projectedErrorStatus
                + "\nselector=representation error; footprint=telemetry only"
                + "\nforceMID=" + projectedErrorForceMidDiagnosticActual
                + " groups=" + projectedErrorForceMidGroupsInScene
                + "\nMID format=source triangle component cluster"
                + "\nScenexus=" + scenexusAuthorityStatus
                + " total/eligible/sourceOnly="
                    + (authority == null ? "0/0/0" : authority.totalRecords + "/"
                        + authority.alternateEligibleRecords + "/"
                        + authority.sourceOnlyRecords)
                + "\nVeritas req/actual/healthy=" + sensusConductor.requested()
                    + "/" + sensusConductor.actual() + "/"
                    + (authority != null && authority.healthy);
    }

    public String getSensusConductorReadbackJson() {
        return sensusConductor.snapshot().toJson();
    }

    /** Transfer execution authority to the unified runtime, not a second Conductor instance. */
    public SolumSensusConductor getUnifiedConductorOwner() {
        if (!unifiedCardinalExternalOwner) {
            throw new IllegalStateException("UNIFIED_CONDUCTOR_AUTHORITY_NOT_TRANSFERRED");
        }
        return sensusConductor;
    }

    /** Exact native R23 execution receipt; semantic selector telemetry is intentionally separate. */
    public String getCardinalNativeReadbackJson() {
        JSONObject json = new JSONObject();
        try {
            CardinalManager.Readback value = cardinalManager.getReadback();
            json.put("schema", "solum.filament.cardinal_native/v1");
            json.put("status", cardinalNativeStatus);
            json.put("scopeNote",
                "CARDINAL_FULL_V1_IS_CURRENT_SUBSET_EXECUTION_NOT_FULL_RENDERER_WIDE_SENSUS");
            json.put("requestedMode", value.requestedMode);
            json.put("actualMode", value.actualMode);
            json.put("requestedModeName", cardinalModeName(value.requestedMode));
            json.put("actualModeName", cardinalModeName(value.actualMode));
            int presentedMode = value.presentedModeRevision == value.modeRevision
                ? value.actualMode : -1;
            json.put("presentedMode", presentedMode);
            json.put("presentedModeName", cardinalModeName(presentedMode));
            json.put("modeRevision", value.modeRevision);
            json.put("decisionBufferRevision", value.decisionBufferRevision);
            json.put("presentedModeRevision", value.presentedModeRevision);
            json.put("presentedDecisionBufferRevision",
                value.presentedDecisionBufferRevision);
            json.put("fallbackReason", value.fallbackReason);
            json.put("fallbackReasonName", cardinalFallbackReasonName(value.fallbackReason));
            json.put("decisionBufferBytes", value.decisionBufferBytes);
            json.put("residentSourceCount", value.residentSourceCount);
            json.put("residentMidHqCount", value.residentMidHqCount);
            json.put("residentMidCount", value.residentMidCount);
            json.put("residentFarCount", value.residentFarCount);
            json.put("sourceClusters", value.sourceClusters);
            json.put("midHqClusters", value.midHqClusters);
            json.put("midClusters", value.midClusters);
            json.put("farClusters", value.farClusters);
            json.put("skippedClusters", value.skippedClusters);
            json.put("frustumSkippedClusters", value.frustumSkippedClusters);
            json.put("fallbackClusters", value.fallbackClusters);
            json.put("candidateCommands", value.candidateCommands);
            json.put("emittedCommands", value.emittedCommands);
            json.put("commandsRemoved", value.commandsRemoved);
            json.put("candidatePrimitives", value.candidatePrimitives);
            json.put("emittedPrimitives", value.emittedPrimitives);
            json.put("primitivesRemoved", value.primitivesRemoved);
            json.put("structureCandidateCommands", value.structureCandidateCommands);
            json.put("structureReusedCommands", value.structureReusedCommands);
            json.put("structureEmittedCommands", value.structureEmittedCommands);
            json.put("structureCandidatePrimitives", value.structureCandidatePrimitives);
            json.put("structureAvoidedPrimitives", value.structureAvoidedPrimitives);
            json.put("structureStaticCandidateCommands",
                value.structureStaticCandidateCommands);
            json.put("structureStaticCandidatePrimitives",
                value.structureStaticCandidatePrimitives);
            json.put("structureBaselineCommands", value.structureBaselineCommands);
            json.put("structureBaselinePrimitives", value.structureBaselinePrimitives);
            json.put("structureFallbackCount", value.structureFallbackCount);
            json.put("structureFallbackReason", value.structureFallbackReason);
            json.put("structureFallbackReasonName",
                cardinalFallbackReasonName(value.structureFallbackReason));
            json.put("structureReuseRequested",
                value.actualMode == CardinalManager.MODE_CARDINAL_FULL_V1);
            json.put("structureReuseActual", value.structureReuseActual);
            json.put("historyAllocated", value.structureHistoryAllocated);
            json.put("historyValid", value.structureHistoryValid);
            json.put("historyGeneration", value.structureHistoryGeneration);
            json.put("historyReadGeneration", value.structureHistoryReadGeneration);
            json.put("historyWriteGeneration", value.structureHistoryWriteGeneration);
            json.put("historySourceFrame", value.structureHistorySourceFrame);
            json.put("historyAgePresentedFrames",
                value.structureHistoryAgePresentedFrames);
            json.put("historyInvalidationReason",
                cardinalFallbackReasonName(value.structureHistoryInvalidationReason));
            json.put("materialSourceCommands", value.materialSourceCommands);
            json.put("materialMidHqCommands", value.materialMidHqCommands);
            json.put("materialMidCommands", value.materialMidCommands);
            json.put("materialFarCommands", value.materialFarCommands);
            json.put("actualMaterialVariantMask", value.actualMaterialVariantMask);
            json.put("materialVariantFallbackCommands",
                value.materialVariantFallbackCommands);
            JSONArray actualMaterialVariantIds = new JSONArray();
            if ((value.actualMaterialVariantMask
                    & (1L << CardinalManager.MATERIAL_SOURCE)) != 0L) {
                actualMaterialVariantIds.put("SOURCE:0");
            }
            if ((value.actualMaterialVariantMask
                    & (1L << CardinalManager.MATERIAL_MID_HQ)) != 0L) {
                actualMaterialVariantIds.put("MID_HQ:1");
            }
            if ((value.actualMaterialVariantMask
                    & (1L << CardinalManager.MATERIAL_MID)) != 0L) {
                actualMaterialVariantIds.put("MID:2");
            }
            if ((value.actualMaterialVariantMask
                    & (1L << CardinalManager.MATERIAL_FAR)) != 0L) {
                actualMaterialVariantIds.put("FAR:3");
            }
            json.put("actualMaterialVariantIds", actualMaterialVariantIds);
            json.put("javaSceneAdds", value.javaSceneAdds);
            json.put("javaSceneRemoves", value.javaSceneRemoves);
            json.put("generationCount", value.generationCount);
            json.put("mainPassOrderingRequested", value.mainPassOrderingRequested);
            json.put("mainPassOrderingActual", value.mainPassOrderingActual);
            json.put("mainPassOrderingModeRevision", value.mainPassOrderingModeRevision);
            json.put("mainPassOrderingPresentedModeRevision",
                value.mainPassOrderingPresentedModeRevision);
            json.put("mainPassOrderingGeneration", value.mainPassOrderingGeneration);
            json.put("mainPassOrderingPresentedGeneration",
                value.mainPassOrderingPresentedGeneration);
            json.put("mainPassOrderingHealthy", value.mainPassOrderingHealthy);
            json.put("mainPassOrderingAdmittedWorkCount",
                value.mainPassOrderingAdmittedWorkCount);
            json.put("mainPassOrderingOrderedWorkCount",
                value.mainPassOrderingOrderedWorkCount);
            json.put("mainPassOrderingFallbackWorkCount",
                value.mainPassOrderingFallbackWorkCount);
            json.put("mainPassOrderingBuildNanos", value.mainPassOrderingBuildNanos);
            json.put("mainPassOrderingReusedCount", value.mainPassOrderingReusedCount);
            json.put("mainPassOrderingRebuiltCount", value.mainPassOrderingRebuiltCount);
            json.put("mainPassOrderingAlgorithm", value.mainPassOrderingAlgorithm);
            json.put("mainPassOrderingCameraValid", value.mainPassOrderingCameraValid);
            json.put("mainPassOrderingFallbackReason",
                value.mainPassOrderingFallbackReason);
            json.put("mainPassOrderingFallbackReasonName",
                cardinalMainPassOrderingFallbackName(
                    value.mainPassOrderingFallbackReason));
        } catch (Throwable error) {
            try { json.put("readbackError", safe(error)); }
            catch (Throwable ignored) { }
        }
        return json.toString();
    }

    private static String cardinalModeName(int mode) {
        if (mode == CardinalManager.MODE_BASELINE_SOURCE) return "BASELINE_SOURCE";
        if (mode == CardinalManager.MODE_CARDINAL_NATIVE) return "CARDINAL_NATIVE_DEBUG";
        if (mode == CardinalManager.MODE_CARDINAL_FULL_V1) return "CARDINAL_FULL_V1";
        return "UNKNOWN";
    }

    private static String cardinalFallbackReasonName(int reason) {
        switch (reason) {
            case 0: return "NONE";
            case 1: return "MISSING_DECISION_BUFFER";
            case 2: return "INVALID_RECORD";
            case 3: return "DUPLICATE_ENTITY";
            case 4: return "MISSING_SELECTED_HANDLE";
            case 5: return "SELECTED_HANDLE_TIER_MISMATCH";
            case 6: return "MATERIAL_VARIANT_MISMATCH";
            case 7: return "STRUCTURE_HISTORY_MISSING";
            case 8: return "STRUCTURE_DESCRIPTOR_MISMATCH";
            case 9: return "STRUCTURE_CAMERA_MISMATCH";
            case 10: return "STRUCTURE_SCENE_MISMATCH";
            case 11: return "STRUCTURE_DYNAMIC_UNSAFE";
            case 12: return "STRUCTURE_PICKING_INCOMPATIBLE";
            default: return "UNKNOWN_" + reason;
        }
    }

    /** R25 changes only native Main Color order; Sensus admission remains independent. */
    public boolean setR25MainPassOrderingEnabled(boolean enabled) {
        if (!ready || cardinalManager == null || !projectedErrorProofReady
                || projectedErrorRenderables.size()
                    != EXPECTED_PROJECTED_ERROR_NATIVE_GROUPS) {
            return false;
        }
        cardinalManager.requestMainPassOrdering(enabled
                ? CardinalManager.MAIN_PASS_ORDER_R25_CAMERA_CURRENT
                : CardinalManager.MAIN_PASS_ORDER_R24_SOURCE,
            ++cardinalMainPassOrderingRevision);
        return true;
    }

    public String getR25MainPassOrderingReadbackJson() {
        JSONObject out = new JSONObject();
        try {
            CardinalManager.Readback value = cardinalManager.getReadback();
            boolean requested = value.mainPassOrderingRequested
                == CardinalManager.MAIN_PASS_ORDER_R25_CAMERA_CURRENT;
            boolean actual = value.mainPassOrderingActual
                == CardinalManager.MAIN_PASS_ORDER_R25_CAMERA_CURRENT;
            boolean presented = value.mainPassOrderingPresentedModeRevision
                >= value.mainPassOrderingModeRevision
                && value.mainPassOrderingPresentedGeneration
                    == value.mainPassOrderingGeneration;
            boolean effective = actual && presented
                && value.mainPassOrderingOrderedWorkCount > 0L;
            out.put("schema", "solum.sensus_v2.r25_main_pass_ordering/v1");
            out.put("genericOwner",
                "NATIVE_CAMERA_CURRENT_PER_INSTANCE_CLUSTER_ORDERED_SUBMISSION");
            out.put("requested", requested);
            out.put("actual", actual);
            out.put("presented", presented);
            out.put("effective", effective);
            out.put("healthy", value.mainPassOrderingHealthy);
            out.put("modeRevision", value.mainPassOrderingModeRevision);
            out.put("presentedModeRevision",
                value.mainPassOrderingPresentedModeRevision);
            out.put("generation", value.mainPassOrderingGeneration);
            out.put("presentedGeneration",
                value.mainPassOrderingPresentedGeneration);
            out.put("admittedWorkCount",
                value.mainPassOrderingAdmittedWorkCount);
            out.put("orderedWorkCount",
                value.mainPassOrderingOrderedWorkCount);
            out.put("fallbackWorkCount",
                value.mainPassOrderingFallbackWorkCount);
            out.put("orderBuildNanos", value.mainPassOrderingBuildNanos);
            out.put("orderBuildSampleCount",
                value.mainPassOrderingBuildSampleCount);
            out.put("orderBuildP50Nanos",
                value.mainPassOrderingBuildP50Nanos);
            out.put("orderBuildP95Nanos",
                value.mainPassOrderingBuildP95Nanos);
            out.put("orderReusedCount", value.mainPassOrderingReusedCount);
            out.put("orderRebuiltCount", value.mainPassOrderingRebuiltCount);
            out.put("algorithm", value.mainPassOrderingAlgorithm
                == CardinalManager
                    .MAIN_PASS_ORDER_ALGORITHM_R25_EXACT_CLUSTER_AABB_NEAR_DEPTH
                    ? "CAMERA_CURRENT_EXACT_CLUSTER_AABB_NEAR_DEPTH_IN_EXISTING_SORT_V1"
                    : "R24_DEPTH_BUCKET_MATERIAL");
            out.put("cameraValidity", value.mainPassOrderingCameraValid
                ? "CURRENT_CAMERA_VALID" : "INVALID");
            out.put("fallbackReason",
                cardinalMainPassOrderingFallbackName(
                    value.mainPassOrderingFallbackReason));
            out.put("geometryChanged", false);
            out.put("materialChanged", false);
            out.put("populationChanged", false);
            out.put("visibilityChanged", false);
        } catch (Throwable error) {
            try {
                out.put("requested", false);
                out.put("actual", false);
                out.put("effective", false);
                out.put("healthy", false);
                out.put("fallbackReason", "READBACK_" + safe(error));
            } catch (Throwable ignored) { }
        }
        return out.toString();
    }

    private static String cardinalMainPassOrderingFallbackName(int reason) {
        switch (reason) {
            case 0: return "NONE";
            case 1: return "MISSING_DECISION_BUFFER";
            case 2: return "INVALID_BOUNDS";
            case 3: return "INVALID_CAMERA";
            case 4: return "INELIGIBLE_COMMAND";
            default: return "UNKNOWN_" + reason;
        }
    }

    public boolean isSensusRequested() { return sensusConductor.requested(); }

    public boolean isSensusActual() { return sensusConductor.actual(); }

    /** Independent Patch 5 A/B control; representation and Cardinal mode remain unchanged. */
    public void setCosmoforgeVisibilityEnabled(boolean enabled) {
        if (!ready || projectedErrorSelector == null) {
            throw new IllegalStateException("cosmoforge_visibility_selector_not_ready");
        }
        projectedErrorSelector.requestCosmoforgeVisibility(enabled);
        sensusRepresentationRevision++;
    }

    public boolean isCosmoforgeVisibilityRequested() {
        return projectedErrorSelector != null
            && projectedErrorSelector.cosmoforgeVisibilityRequested();
    }

    /** Combines generic decision truth with exact native pre-submission execution counters. */
    public String getCosmoforgeVisibilityReadbackJson() {
        try {
            if (projectedErrorSelector == null) {
                return "{\"schema\":\"solum.patch5.cosmoforge_visibility/v1\","
                    + "\"requested\":false,\"actual\":false,\"effective\":false,"
                    + "\"healthy\":false,\"fallbackReason\":\"SELECTOR_UNAVAILABLE\"}";
            }
            JSONObject out = new JSONObject(
                projectedErrorSelector.cosmoforgeVisibilityJson());
            JSONObject nativeState = new JSONObject(getCardinalNativeReadbackJson());
            boolean requested = out.optBoolean("requested", false);
            boolean decisionActual = out.optBoolean("actual", false);
            boolean cardinalActual = "CARDINAL_FULL_V1".equals(
                nativeState.optString("actualModeName", ""));
            boolean nativeHealthy = nativeState.optInt("fallbackReason", -1) == 0;
            out.put("decisionActual", decisionActual);
            out.put("submissionOwner",
                "Filament::FCardinalManager::resolveEntity -> FScene::prepare");
            out.put("actual", requested && decisionActual && cardinalActual);
            out.put("effective", requested && decisionActual && cardinalActual
                && out.optInt("testedClusters", 0) > 0);
            out.put("healthy", out.optBoolean("healthy", false)
                && cardinalActual && nativeHealthy);
            out.put("nativeCardinalMode", nativeState.optString(
                "actualModeName", "UNKNOWN"));
            out.put("nativePresentedMode", nativeState.optString(
                "presentedModeName", "UNKNOWN"));
            out.put("nativeCandidateCommands", nativeState.optLong(
                "candidateCommands", -1L));
            out.put("nativeEmittedCommands", nativeState.optLong(
                "emittedCommands", -1L));
            out.put("nativeCommandsRemoved", nativeState.optLong(
                "commandsRemoved", -1L));
            out.put("nativeCandidatePrimitives", nativeState.optLong(
                "candidatePrimitives", -1L));
            out.put("nativeEmittedPrimitives", nativeState.optLong(
                "emittedPrimitives", -1L));
            out.put("nativePrimitivesRemoved", nativeState.optLong(
                "primitivesRemoved", -1L));
            out.put("nativeFrustumSkippedClusters", nativeState.optLong(
                "frustumSkippedClusters", -1L));
            out.put("javaSceneAdds", nativeState.optLong("javaSceneAdds", -1L));
            out.put("javaSceneRemoves", nativeState.optLong("javaSceneRemoves", -1L));
            out.put("nativeCounterEvidence", "EXACT_NATIVE");
            return out.toString();
        } catch (Throwable error) {
            return "{\"schema\":\"solum.patch5.cosmoforge_visibility/v1\","
                + "\"requested\":false,\"actual\":false,\"effective\":false,"
                + "\"healthy\":false,\"fallbackReason\":\"READBACK_"
                + safe(error) + "\"}";
        }
    }

    public long getMeadowProjectedErrorRevision() {
        return projectedErrorSelector == null
            ? Long.MIN_VALUE : projectedErrorSelector.snapshot().revision;
    }

    public int getMeadowProjectedErrorPendingStabilityDwellCount() {
        return projectedErrorSelector == null
            ? 0 : projectedErrorSelector.pendingStabilityDwellCount();
    }

    /** Freezes the exact natural selector/membership output; renderer content remains unchanged. */
    public boolean freezeMeadowProjectedErrorSelector() {
        if (!ready || !projectedErrorProofReady || projectedErrorSelector == null
                || projectedErrorSelector.actualMode()
                    != SolumMeadowProjectedErrorSelector.Mode
                        .MEADOW_REP_PROJECTED_ERROR_V1
                || projectedErrorForceMidDiagnosticActual) {
            projectedErrorFreezeStatus = "FREEZE_REJECTED_SELECTOR_NOT_NATURAL_ACTIVE";
            return false;
        }
        projectedErrorMembershipHash = computeProjectedErrorMembershipHash();
        projectedErrorFrozenMembershipHash = projectedErrorMembershipHash;
        projectedErrorFrozenSnapshotJson = buildProjectedErrorMembershipSnapshotJson();
        projectedErrorSelectorFrozen = true;
        projectedErrorFreezeStatus = "FROZEN_EXACT_NATURAL_MEMBERSHIP";
        return true;
    }

    public void unfreezeMeadowProjectedErrorSelector() {
        projectedErrorSelectorFrozen = false;
        projectedErrorFrozenMembershipHash = 0L;
        projectedErrorFrozenSnapshotJson = "{}";
        projectedErrorFreezeStatus = "NOT_FROZEN";
    }

    public boolean isMeadowProjectedErrorSelectorFrozen() {
        return projectedErrorSelectorFrozen;
    }

    public String getMeadowProjectedErrorFrozenSnapshotJson() {
        return projectedErrorFrozenSnapshotJson;
    }

    public long getMeadowProjectedErrorMembershipHash() {
        return projectedErrorMembershipHash;
    }

    public long getMeadowProjectedErrorSelectorEvalCalls() {
        return projectedErrorSelectorEvalCalls;
    }

    public long getMeadowProjectedErrorSelectorEvalNanos() {
        return projectedErrorSelectorEvalNanos;
    }

    public long getMeadowProjectedErrorSnapshotBuildCalls() {
        return projectedErrorSelector == null
            ? 0L : projectedErrorSelector.snapshotBuildCalls();
    }

    public long getMeadowProjectedErrorSnapshotBuildNanos() {
        return projectedErrorSelector == null
            ? 0L : projectedErrorSelector.snapshotBuildNanos();
    }

    public long getMeadowProjectedErrorLastSnapshotBuildNanos() {
        return projectedErrorSelector == null
            ? 0L : projectedErrorSelector.lastSnapshotBuildNanos();
    }

    public long getMeadowProjectedErrorSelectorFrozenBypassCalls() {
        return projectedErrorSelectorFrozenBypassCalls;
    }

    public long getMeadowProjectedErrorMembershipApplyCalls() {
        return projectedErrorMembershipApplyCalls;
    }

    public long getMeadowProjectedErrorMembershipApplyNanos() {
        return projectedErrorMembershipApplyNanos;
    }

    public long getMeadowProjectedErrorSceneAddCount() {
        return projectedErrorSceneAddCount;
    }

    public long getMeadowProjectedErrorSceneAddNanos() {
        return projectedErrorSceneAddNanos;
    }

    public long getMeadowProjectedErrorSceneRemoveCount() {
        return projectedErrorSceneRemoveCount;
    }

    public long getMeadowProjectedErrorSceneRemoveNanos() {
        return projectedErrorSceneRemoveNanos;
    }

    public long getMeadowProjectedErrorLastSelectorEvalNanos() {
        return projectedErrorLastSelectorEvalNanos;
    }

    public long getMeadowProjectedErrorLastMembershipApplyNanos() {
        return projectedErrorLastMembershipApplyNanos;
    }

    public long getMeadowProjectedErrorLastSceneAddNanos() {
        return projectedErrorLastSceneAddNanos;
    }

    public long getMeadowProjectedErrorLastSceneRemoveNanos() {
        return projectedErrorLastSceneRemoveNanos;
    }

    public long getMeadowProjectedErrorLastSceneAddMaxNanos() {
        return projectedErrorLastSceneAddMaxNanos;
    }

    public long getMeadowProjectedErrorLastSceneRemoveMaxNanos() {
        return projectedErrorLastSceneRemoveMaxNanos;
    }

    public long getMeadowProjectedErrorSourceToClusterTransitions() {
        return projectedErrorSelector == null ? 0L
            : projectedErrorSelector.sourceToClusterTransitions();
    }

    public long getMeadowProjectedErrorClusterToSourceTransitions() {
        return projectedErrorSelector == null ? 0L
            : projectedErrorSelector.clusterToSourceTransitions();
    }

    public long getMeadowProjectedErrorVisibilitySkipToRenderTransitions() {
        return projectedErrorSelector == null ? 0L
            : projectedErrorSelector.visibilitySkipToRenderTransitions();
    }

    public long getMeadowProjectedErrorVisibilityRenderToSkipTransitions() {
        return projectedErrorSelector == null ? 0L
            : projectedErrorSelector.visibilityRenderToSkipTransitions();
    }

    public String getMeadowProjectedErrorTelemetryJson() {
        JSONObject json = new JSONObject();
        try {
            json.put("schema", "solum.meadow.projected_error_runtime/v1");
            json.put("status", projectedErrorStatus);
            json.put("proofReady", projectedErrorProofReady);
            json.put("chunkBoundsOwner",
                "WORLD_BOUNDS_CONTRACT_V1_F32_SOURCE_DOUBLE_EVAL");
            json.put("selectionMetric", "PROJECTED_REPRESENTATION_ERROR");
            json.put("footprintSelectionGate", false);
            json.put("footprintRole", "TELEMETRY_ONLY");
            json.put("logicalPopulation", EXPECTED_INSTANCES + EXPECTED_FLOWER_INSTANCES);
            json.put("clusterBufferBytes", projectedErrorClusterBufferBytes);
            json.put("clusterAtlasBytes", projectedErrorClusterAtlasBytes);
            json.put("proofRenderableCount", projectedErrorRenderables.size());
            int candidateRenderableCount = 0;
            for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
                candidateRenderableCount += renderable.candidateEntities.size();
            }
            json.put("candidateRenderableCount", candidateRenderableCount);
            json.put("materionForma", new JSONObject(getMaterionFormaReadbackJson()));
            json.put("forceMidDiagnosticRequested",
                projectedErrorForceMidDiagnosticRequested);
            json.put("forceMidDiagnosticActual",
                projectedErrorForceMidDiagnosticActual);
            json.put("forceMidDiagnosticGroupsInScene",
                projectedErrorForceMidGroupsInScene);
            json.put("performanceAcceptanceEligible",
                !projectedErrorForceMidDiagnosticActual);
            json.put("selectorFrozen", projectedErrorSelectorFrozen);
            json.put("selectorFreezeStatus", projectedErrorFreezeStatus);
            json.put("membershipSetHash",
                String.format(Locale.US, "%016x", projectedErrorMembershipHash));
            json.put("frozenMembershipSetHash",
                String.format(Locale.US, "%016x", projectedErrorFrozenMembershipHash));
            json.put("selectorEvalCalls", projectedErrorSelectorEvalCalls);
            json.put("selectorEvalNanos", projectedErrorSelectorEvalNanos);
            json.put("snapshotBuildCalls", projectedErrorSelector == null
                ? 0L : projectedErrorSelector.snapshotBuildCalls());
            json.put("snapshotBuildNanos", projectedErrorSelector == null
                ? 0L : projectedErrorSelector.snapshotBuildNanos());
            json.put("selectorFrozenBypassCalls",
                projectedErrorSelectorFrozenBypassCalls);
            json.put("membershipApplyCalls", projectedErrorMembershipApplyCalls);
            json.put("membershipApplyNanos", projectedErrorMembershipApplyNanos);
            json.put("sceneAddEntityCount", projectedErrorSceneAddCount);
            json.put("sceneAddEntityNanos", projectedErrorSceneAddNanos);
            json.put("sceneRemoveEntityCount", projectedErrorSceneRemoveCount);
            json.put("sceneRemoveEntityNanos", projectedErrorSceneRemoveNanos);
            if (projectedErrorSelector == null) {
                json.put("requested", projectedErrorRequestedMode.name());
                json.put("actual", "MEADOW_REP_BASELINE_R22");
                json.put("fallbackReason", "selector_unavailable");
                return json.toString();
            }
            SolumMeadowProjectedErrorSelector.Snapshot value =
                projectedErrorSelector.snapshot();
            json.put("requested", value.requestedMode.name());
            json.put("actual", value.actualMode.name());
            json.put("fallbackReason", value.fallbackReason);
            json.put("proofFamilySourceInstances", value.proofFamilySourceInstances);
            json.put("sourceGroupsSelected", value.sourceGroupsSelected);
            json.put("clusterGroupsSelected", value.clusterGroupsSelected);
            JSONObject representationGroups = new JSONObject();
            JSONObject representationInstances = new JSONObject();
            JSONObject representationTriangles = new JSONObject();
            for (SolumMeadowProjectedErrorSelector.Representation representation
                    : SolumMeadowProjectedErrorSelector.Representation.values()) {
                int index = representation.ordinal();
                representationGroups.put(representation.name(),
                    value.representationGroupsSelected[index]);
                representationInstances.put(representation.name(),
                    value.representationInstancesRepresented[index]);
                representationTriangles.put(representation.name(),
                    value.representationTrianglesSubmitted[index]);
            }
            json.put("representationGroupsSelected", representationGroups);
            json.put("representationInstancesRepresented", representationInstances);
            json.put("representationTrianglesSubmitted", representationTriangles);
            json.put("sourceInstancesRepresented", value.sourceInstancesRepresented);
            json.put("proofFamilySourceTrianglesWouldSubmitBaseline",
                value.sourceTrianglesWouldSubmitBaseline);
            json.put("proofFamilySourceTrianglesActuallySubmitted",
                value.sourceTrianglesActuallySubmitted);
            json.put("clusterTrianglesSubmitted", value.clusterTrianglesSubmitted);
            // Filament R22 exposes no exact post-cull rasterized-triangle counter here.  These
            // names deliberately describe submitted logical triangle work, never rasterization.
            json.put("sourceTrianglesNotSubmitted", value.sourceTrianglesNotSubmitted);
            json.put("submittedTriangleWorkRemoved",
                value.submittedTriangleWorkRemoved);
            json.put("percentageSubmittedTriangleWorkRemoved",
                value.percentageSubmittedTriangleWorkRemoved);
            json.put("activationReady",
                !projectedErrorForceMidDiagnosticActual
                    && value.actualMode
                        == SolumMeadowProjectedErrorSelector.Mode
                            .MEADOW_REP_PROJECTED_ERROR_V1
                    && value.clusterGroupsSelected > 0
                    && value.sourceTrianglesNotSubmitted > 0L
                    && value.percentageSubmittedTriangleWorkRemoved > 0.0f);
            long vegetationSubmitted = (long)grassSourceTriangleCount
                + flowerSourceTriangleCount - value.sourceTrianglesWouldSubmitBaseline
                + value.sourceTrianglesActuallySubmitted + value.clusterTrianglesSubmitted;
            json.put("vegetationTrianglesActuallySubmitted", vegetationSubmitted);
            JSONArray groupHistogram = new JSONArray();
            JSONArray instanceHistogram = new JSONArray();
            for (long count : value.footprintGroupHistogram) groupHistogram.put(count);
            for (long count : value.footprintInstanceHistogram) instanceHistogram.put(count);
            json.put("projectedFootprintGroupHistogramLt1_1to4_4to16_gt16",
                groupHistogram);
            json.put("projectedFootprintInstanceHistogramLt1_1to4_4to16_gt16",
                instanceHistogram);
            JSONArray errorHistogram = new JSONArray();
            for (long count : value.representationErrorGroupHistogram) {
                errorHistogram.put(count);
            }
            json.put("projectedRepresentationErrorGroupHistogramLt0_5_0_5to1_1to2_gt2",
                errorHistogram);
            JSONObject reasons = new JSONObject();
            SolumMeadowProjectedErrorSelector.SourceReason[] reasonValues =
                SolumMeadowProjectedErrorSelector.SourceReason.values();
            for (int index = 0; index < reasonValues.length; index++) {
                reasons.put(reasonValues[index].name(), value.sourceReasonHistogram[index]);
            }
            json.put("sourceReasonHistogram", reasons);
            json.put("sourceReasonFootprint",
                reasons.optLong("FOOTPRINT", 0L));
            json.put("sourceReasonScreenError",
                reasons.optLong("SCREEN_ERROR", 0L));
            json.put("sourceReasonInteraction",
                reasons.optLong("INTERACTION", 0L));
            json.put("sourceReasonMotion", reasons.optLong("MOTION", 0L));
            json.put("sourceReasonImportance",
                reasons.optLong("IMPORTANCE", 0L));
            json.put("sourceReasonSilhouette",
                reasons.optLong("SILHOUETTE", 0L));
            json.put("sourceReasonInvalidMetadata",
                reasons.optLong("INVALID_METADATA", 0L));
            json.put("sourceReasonFailClosed",
                reasons.optLong("FAIL_CLOSED", 0L));
            json.put("sourceReasonStabilityDwell",
                reasons.optLong("STABILITY_DWELL", 0L));
            json.put("interactionReceipt", new JSONObject(
                projectedErrorSelector.interactionReceiptJson()));
            json.put("errorPixelSpace", new JSONObject(
                projectedErrorSelector.pixelSpaceJson()));
            json.put("familySummary", new JSONArray(
                projectedErrorSelector.familySummaryJson()));
            json.put("candidateScanSummary", new JSONArray(
                projectedErrorSelector.candidateScanSummaryJson()));
            json.put("representativeChunkTraces", new JSONArray(
                projectedErrorSelector.representativeTracesJson()));
            json.put("actualChunkBindings", buildSensusActualChunkBindings());
            json.put("cosmoforgeVisibility", new JSONObject(
                getCosmoforgeVisibilityReadbackJson()));
            json.put("selectorMathSelfCheck", new JSONObject(
                projectedErrorSelector.selfCheckJson()));
            json.put("sourceToClusterTransitions", value.sourceToClusterTransitions);
            json.put("clusterToSourceTransitions", value.clusterToSourceTransitions);
            json.put("representationToRepresentationTransitions",
                value.representationToRepresentationTransitions);
            json.put("frustumRejectedClusters", value.frustumRejectedGroups);
            json.put("frustumRejectedInstances", value.frustumRejectedInstances);
            json.put("occlusionRejectedClusters", value.occlusionRejectedGroups);
            json.put("uncertainRenderedClusters", value.uncertainRenderedGroups);
            json.put("sceneMembershipTrianglesSkipped",
                value.sceneMembershipTrianglesSkipped);
            json.put("frustumBaselineTrianglesSkipped",
                value.frustumBaselineTrianglesSkipped);
            json.put("representationTrianglesRemovedAfterFrustum",
                value.representationTrianglesRemovedAfterFrustum);
            json.put("finalSceneTrianglesSubmitted",
                value.finalSceneTrianglesSubmitted);
            json.put("sensusConductor", new JSONObject(
                sensusConductor.snapshot().toJson()));
            json.put("cardinalNative", new JSONObject(getCardinalNativeReadbackJson()));
            json.put("visibilitySkipToRenderTransitions",
                value.visibilitySkipToRenderTransitions);
            json.put("visibilityRenderToSkipTransitions",
                value.visibilityRenderToSkipTransitions);
            json.put("visibilityOwner",
                "COSMOFORGE_CONSERVATIVE_VIEW_PLUS_R23_PRE_COMMAND_NATIVE_CULLING");
            json.put("occlusionOwner",
                "UNAVAILABLE_R22_PUBLIC_DEPTH_QUERY_UNCERTAIN_RENDER");
            json.put("visibilityWorkClaim",
                "R23_EXACT_NATIVE_COMMAND_AND_PRIMITIVE_ACCOUNTING");
            json.put("interactionPromotions", value.interactionPromotions);
            json.put("motionPromotions", value.motionPromotions);
            json.put("failClosedFallbacks", value.failClosedFallbacks);
            json.put("motionPromotionActive", value.motionPromotionActive);
            json.put("revision", value.revision);
        } catch (Throwable error) {
            return "{\"telemetryError\":\"" + safe(error) + "\"}";
        }
        return json.toString();
    }

    /** Lightweight startup gate; excludes group traces/histograms from the 100 ms readiness poll. */
    public String getMeadowProjectedErrorReadinessJson() {
        if (!ready || projectedErrorSelector == null) {
            return "{\"cameraState\":\"WAITING\",\"displayState\":\"WAITING\","
                + "\"projectionState\":\"WAITING\"}";
        }
        return projectedErrorSelector.pixelSpaceJson();
    }

    /**
     * Selects the normal vegetation material owner without changing geometry, coverage or state.
     * A failed Mobile V1 transaction restores the exact material and reports that exact fallback.
     */
    public void setRuntimeMaterialTier(RuntimeMaterialTier requestedTier) {
        if (!ready) throw new IllegalStateException("grass_renderer_not_ready");
        if (requestedTier == null) {
            throw new IllegalArgumentException("runtime_material_tier_missing");
        }
        if (nativeInstanceBufferBackendActive
                || requestedTier == RuntimeMaterialTier.NATIVE_INSTANCE_BUFFER_V1) {
            if (nativeInstanceBufferBackendActive
                    && requestedTier == RuntimeMaterialTier.NATIVE_INSTANCE_BUFFER_V1) {
                runtimeMaterialTier = requestedTier;
                runtimeMaterialReadbackStatus = "VERIFIED_NATIVE_INSTANCE_BUFFER_V1";
                status = readyStatus();
                return;
            }
            throw new IllegalStateException(
                "runtime_representation_reinitialize_required_"
                    + runtimeMaterialTier.name() + "_to_" + requestedTier.name());
        }
        if (staticPatchBackendActive || requestedTier == RuntimeMaterialTier.STATIC_PATCH_V1) {
            if (staticPatchBackendActive
                    && requestedTier == RuntimeMaterialTier.STATIC_PATCH_V1) {
                runtimeMaterialTier = requestedTier;
                runtimeMaterialReadbackStatus = "VERIFIED_STATIC_PATCH_V1";
                status = readyStatus();
                return;
            }
            throw new IllegalStateException(
                "runtime_representation_reinitialize_required_"
                    + runtimeMaterialTier.name() + "_to_" + requestedTier.name());
        }
        DiagnosticMode requestedMode;
        if (requestedTier == RuntimeMaterialTier.SOURCE_SEMANTIC_FOLIAGE_V1) {
            requestedMode = DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1;
        } else if (requestedTier == RuntimeMaterialTier.T3_MASK_AWARE_DEPTH_V1) {
            requestedMode = DiagnosticMode.T3_MASK_AWARE_DEPTH_V1;
        } else if (requestedTier == RuntimeMaterialTier.MOBILE_COVERAGE_V1) {
            requestedMode = DiagnosticMode.MOBILE_COVERAGE_V1;
        } else if (requestedTier == RuntimeMaterialTier.V3_FAST_RESPONSE) {
            requestedMode = DiagnosticMode.V3_FAST_RESPONSE;
        } else if (requestedTier == RuntimeMaterialTier.MOBILE_V1) {
            requestedMode = DiagnosticMode.MOBILE_V1;
        } else if (requestedTier == RuntimeMaterialTier.TESSERA_IMPORTANCE_V1) {
            requestedMode = DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1;
        } else {
            requestedMode = DiagnosticMode.CURRENT;
        }
        DiagnosticMode previousMode = diagnosticMode;
        try {
            if (requestedTier == RuntimeMaterialTier.SOURCE_SEMANTIC_FOLIAGE_V1) {
                recordInitializationStage("MATERIAL_SOURCE_SEMANTIC_START");
            } else if (requestedTier == RuntimeMaterialTier.MOBILE_COVERAGE_V1) {
                recordInitializationStage("MATERIAL_FALLBACK_START");
            }
            if (requestedMode != DiagnosticMode.CURRENT) {
                ensureDiagnosticMaterialReady(requestedMode);
            }
            if (requestedTier == RuntimeMaterialTier.TESSERA_IMPORTANCE_V1) {
                ensureDiagnosticMaterialReady(DiagnosticMode.MOBILE_V1);
                ensureDiagnosticMaterialReady(DiagnosticMode.MOBILE_COVERAGE_V1);
            }
            applyDiagnosticModeExact(requestedMode);
            String readback = verifyDiagnosticMode(requestedMode);
            if (!"VERIFIED_EXACT".equals(readback)) {
                throw new IllegalStateException("runtime_material_readback_" + readback);
            }
            runtimeMaterialTier = requestedTier;
            runtimeMaterialReadbackStatus = readback;
            diagnosticMode = requestedMode;
            diagnosticModeName = requestedMode.name();
            diagnosticReadbackStatus = readback;
            if (requestedTier == RuntimeMaterialTier.TESSERA_IMPORTANCE_V1) {
                tesseraImportanceExact.clear();
                tesseraImportanceCenters.clear();
                tesseraImportanceHalfExtents.clear();
                for (int index = 0; index < entities.size(); index++) {
                    tesseraImportanceExact.add(true);
                    tesseraImportanceCenters.add(staticBounds.get(index).getCenter());
                    tesseraImportanceHalfExtents.add(
                        staticBounds.get(index).getHalfExtent());
                }
                tesseraImportanceExactGroupCount = entities.size();
                tesseraImportanceMobileGroupCount = 0;
                tesseraImportanceMaskedGroupCount = 0;
                tesseraImportanceOpaqueGroupCount = 0;
                tesseraImportanceStatus = "ARMED_WAITING_CAMERA_STATE";
                resetTesseraImportanceInputs();
            } else {
                clearTesseraImportanceState("INACTIVE_" + requestedTier.name());
            }
            if (previousMode != requestedMode) diagnosticModeSwitches++;
            status = readyStatus() + "_runtime_material_" + requestedTier.name();
            if (requestedTier == RuntimeMaterialTier.SOURCE_SEMANTIC_FOLIAGE_V1) {
                recordInitializationStage("MATERIAL_SOURCE_SEMANTIC_OK");
            } else if (requestedTier == RuntimeMaterialTier.MOBILE_COVERAGE_V1) {
                recordInitializationStage("MATERIAL_FALLBACK_OK");
            }
        } catch (Throwable error) {
            recordInitializationFailure(error);
            String restore = restoreDiagnosticCurrentBestEffort();
            runtimeMaterialTier = RuntimeMaterialTier.EXACT;
            clearTesseraImportanceState("APPLY_FAILED_EXACT_RESTORE");
            runtimeMaterialReadbackStatus = "APPLY_FAILED_" + safe(error)
                + "_EXACT_RESTORE_" + restore;
            diagnosticMode = DiagnosticMode.CURRENT;
            diagnosticModeName = DiagnosticMode.CURRENT.name();
            diagnosticReadbackStatus = restore;
            status = readyStatus() + "_runtime_material_EXACT_FAIL_CLOSED";
            throw new IllegalStateException(runtimeMaterialReadbackStatus, error);
        }
    }

    public void setRuntimeMaterialTier(String tierName) {
        if (tierName == null) {
            throw new IllegalArgumentException("runtime_material_tier_missing");
        }
        try {
            setRuntimeMaterialTier(RuntimeMaterialTier.valueOf(
                tierName.trim().toUpperCase(Locale.US)));
        } catch (IllegalArgumentException error) {
            throw new IllegalArgumentException(
                "runtime_material_tier_unknown_" + tierName, error);
        }
    }

    public int getDiagnosticProductionMaterialCount() {
        return tileMaterials.size();
    }

    public int getDiagnosticActiveMaterialCount() {
        return activeDiagnosticMaterials().size();
    }

    /** Stable within one renderer lifetime; exact native instance handles, not package identity. */
    public String getDiagnosticMaterialHandleFingerprint() {
        List<MaterialInstance> active = activeDiagnosticMaterials();
        if (active.size() != entities.size()) return "COUNT_MISMATCH";
        long hash = 0xcbf29ce484222325L;
        for (MaterialInstance instance : active) {
            long handle = instance == null ? 0L : instance.getNativeObject();
            if (handle == 0L) return "ZERO_HANDLE";
            hash ^= handle;
            hash *= 0x100000001b3L;
        }
        return String.format(Locale.US, "%016x", hash);
    }

    public int getDiagnosticAlphaMaterialCount() {
        List<MaterialInstance> instances =
            diagnosticMaterialInstances.get(DiagnosticMode.ALPHA_FLOOR);
        return instances == null ? 0 : instances.size();
    }

    /** On-demand diagnostic counter. It is never called from the normal per-frame renderer path. */
    public int getDiagnosticDoubleSidedMaterialCount() {
        int count = 0;
        for (MaterialInstance instance : activeDiagnosticMaterials()) {
            if (instance.isDoubleSided()) count++;
        }
        return count;
    }

    /** On-demand T3 readback; never used by the normal per-frame material path. */
    public int getActiveAlphaToCoverageMaterialCount() {
        int count = 0;
        for (MaterialInstance instance : activeDiagnosticMaterials()) {
            if (instance != null && instance.getMaterial().isAlphaToCoverageEnabled()) count++;
        }
        return count;
    }

    /** On-demand diagnostic counter. It is never called from the normal per-frame renderer path. */
    public String getDiagnosticCullingModeHistogram() {
        int none = 0;
        int front = 0;
        int back = 0;
        int frontAndBack = 0;
        for (MaterialInstance instance : activeDiagnosticMaterials()) {
            Material.CullingMode mode = instance.getCullingMode();
            if (mode == Material.CullingMode.NONE) none++;
            else if (mode == Material.CullingMode.FRONT) front++;
            else if (mode == Material.CullingMode.BACK) back++;
            else if (mode == Material.CullingMode.FRONT_AND_BACK) frontAndBack++;
        }
        return "none=" + none + ",front=" + front + ",back=" + back
            + ",frontAndBack=" + frontAndBack;
    }

    public float getDiagnosticMaskThresholdMinimum() {
        float minimum = Float.POSITIVE_INFINITY;
        List<MaterialInstance> active = activeDiagnosticMaterials();
        for (int index = 0; index < active.size(); index++) {
            if (isOpaqueCoverageInstance(diagnosticMode, index)
                    || isTesseraImportanceOpaque(index)) continue;
            MaterialInstance instance = active.get(index);
            minimum = Math.min(minimum, instance.getMaskThreshold());
        }
        return minimum == Float.POSITIVE_INFINITY ? Float.NaN : minimum;
    }

    public float getDiagnosticMaskThresholdMaximum() {
        float maximum = Float.NEGATIVE_INFINITY;
        List<MaterialInstance> active = activeDiagnosticMaterials();
        for (int index = 0; index < active.size(); index++) {
            if (isOpaqueCoverageInstance(diagnosticMode, index)
                    || isTesseraImportanceOpaque(index)) continue;
            MaterialInstance instance = active.get(index);
            maximum = Math.max(maximum, instance.getMaskThreshold());
        }
        return maximum == Float.NEGATIVE_INFINITY ? Float.NaN : maximum;
    }

    /**
     * Applies one explicit, non-persistent vegetation diagnostic mode.
     *
     * <p>Every instance is changed and read back as one transaction. Any failure restores the
     * production material, exact mask threshold and two-sided state before the error escapes.</p>
     */
    public void setDiagnosticMode(DiagnosticMode requestedMode) {
        if (!ready) throw new IllegalStateException("grass_renderer_not_ready");
        if (requestedMode == null) {
            throw new IllegalArgumentException("diagnostic_mode_missing");
        }
        if ((staticPatchBackendActive || nativeInstanceBufferBackendActive)
                && requestedMode != DiagnosticMode.CURRENT) {
            throw new IllegalStateException("diagnostic_requires_legacy_transform_backend");
        }
        DiagnosticMode previousMode = diagnosticMode;
        try {
            if (requestedMode != DiagnosticMode.CURRENT) {
                ensureDiagnosticMaterialReady(requestedMode);
            }
            applyDiagnosticModeExact(requestedMode);
            String readback = verifyDiagnosticMode(requestedMode);
            if (!"VERIFIED_EXACT".equals(readback)) {
                throw new IllegalStateException("diagnostic_readback_" + readback);
            }
            diagnosticMode = requestedMode;
            diagnosticModeName = requestedMode.name();
            if (previousMode != requestedMode) diagnosticModeSwitches++;
            diagnosticReadbackStatus = readback;
            status = readyStatus() + "_diagnostic_mode_" + requestedMode.name();
        } catch (Throwable error) {
            String restore = restoreDiagnosticCurrentBestEffort();
            diagnosticMode = DiagnosticMode.CURRENT;
            diagnosticModeName = DiagnosticMode.CURRENT.name();
            diagnosticReadbackStatus = "APPLY_FAILED_" + safe(error)
                + "_RESTORE_" + restore;
            throw new IllegalStateException(diagnosticReadbackStatus, error);
        }
    }

    /** String adapter used by the higher-level one-button diagnostic orchestrator. */
    public void setDiagnosticMode(String modeName, boolean doubleSided) {
        if (modeName == null) throw new IllegalArgumentException("diagnostic_mode_missing");
        DiagnosticMode requested;
        try {
            requested = DiagnosticMode.valueOf(modeName.trim().toUpperCase(Locale.US));
        } catch (IllegalArgumentException error) {
            throw new IllegalArgumentException("diagnostic_mode_unknown_" + modeName, error);
        }
        if (!doubleSided) {
            throw new IllegalArgumentException(
                "diagnostic_one_sided_out_of_scope");
        }
        setDiagnosticMode(requested);
    }

    /** Forces and verifies the production path even after a cancelled or failed diagnostic. */
    public void restoreDiagnosticCurrent() {
        if (!ready) return;
        DiagnosticMode previousMode = diagnosticMode;
        String restore = restoreDiagnosticCurrentBestEffort();
        diagnosticMode = DiagnosticMode.CURRENT;
        diagnosticModeName = DiagnosticMode.CURRENT.name();
        if (previousMode != DiagnosticMode.CURRENT) diagnosticModeSwitches++;
        diagnosticReadbackStatus = restore;
        if (!"VERIFIED_EXACT".equals(restore)) {
            throw new IllegalStateException("diagnostic_restore_" + restore);
        }
        status = readyStatus();
    }

    public int getSurfaceTextureResolution() {
        return surfaceTextureResolution;
    }

    public int getRequestedSurfaceTextureResolution() {
        return requestedSurfaceTextureResolution;
    }

    public String getSurfaceTextureFallbackReason() {
        return surfaceTextureFallbackReason;
    }

    public boolean isCharacterInteractionActive() {
        return characterInteractionActive;
    }

    public String getCharacterInteractionPosition() {
        return characterInteractionX + ","
            + characterInteractionY + "," + characterInteractionZ;
    }

    public long getCharacterInteractionUpdates() {
        return characterInteractionUpdates;
    }

    /** Exact bytes read by this owner from packaged assets since initialization. */
    public long getSourceBytesRead() {
        return sourceBytesRead;
    }

    /** Exact CPU payload bytes submitted to Filament; not driver/Vulkan residency. */
    public long getKnownUploadBytes() {
        return knownUploadBytes;
    }

    /** Current logical buffer/texture payload including generated mips; not heap residency. */
    public long getActiveLogicalPayloadBytes() {
        return activeLogicalPayloadBytes;
    }

    /**
     * Rebinds one of the two independently cooked 4K-source adapters.
     *
     * <p>This is an explicit user action, never a per-frame quality heuristic. New textures are
     * fully verified and uploaded before the old set is released, so a failed switch preserves
     * the currently visible set.</p>
     */
    public void setSurfaceTextureResolution(int resolution) throws Exception {
        requireTextureResolution(resolution);
        requestedSurfaceTextureResolution = resolution;
        if (!ready) {
            surfaceTextureResolution = resolution;
            surfaceTextureFallbackReason = "none";
            return;
        }
        if (resolution == surfaceTextureResolution) return;
        require(outputProofs != null, "surface_output_proofs_missing");
        SurfaceTextures replacement = loadSurfaceTextures(outputProofs, resolution);
        installSurfaceTextures(replacement, true);
        sensusMaterialRevision++;
        initializationTextureActual = Integer.toString(resolution);
        surfaceTextureFallbackReason = "none";
        status = readyStatus();
    }

    public void release() {
        releaseResources();
        ready = false;
        if (!status.startsWith("initialize_failed_")) status = "released";
    }

    private List<MaterialInstance> activeDiagnosticMaterials() {
        if (runtimeMaterialTier == RuntimeMaterialTier.TESSERA_IMPORTANCE_V1
                && tesseraImportanceExact.size() == entities.size()) {
            List<MaterialInstance> exact = diagnosticMaterialInstances.get(
                DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1);
            List<MaterialInstance> mobile = diagnosticMaterialInstances.get(
                DiagnosticMode.MOBILE_V1);
            List<MaterialInstance> coverage = diagnosticMaterialInstances.get(
                DiagnosticMode.MOBILE_COVERAGE_V1);
            if (exact != null && mobile != null && coverage != null
                    && exact.size() == entities.size()
                    && mobile.size() == entities.size()
                    && coverage.size() == entities.size()) {
                List<MaterialInstance> active = new ArrayList<>(entities.size());
                for (int index = 0; index < entities.size(); index++) {
                    active.add(tesseraImportanceExact.get(index)
                        ? exact.get(index)
                        : diagnosticBindings.get(index).opaqueCoverageSafe
                            ? coverage.get(index) : mobile.get(index));
                }
                return active;
            }
        }
        List<MaterialInstance> active = diagnosticMaterialInstances.get(diagnosticMode);
        if (diagnosticMode != DiagnosticMode.CURRENT
                && active != null && active.size() == entities.size()) {
            return active;
        }
        return tileMaterials;
    }

    private void failTesseraImportance(String reason, Throwable cause) {
        try {
            applyDiagnosticModeExact(DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1);
            runtimeMaterialTier = RuntimeMaterialTier.SOURCE_SEMANTIC_FOLIAGE_V1;
            diagnosticMode = DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1;
            diagnosticModeName = DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1.name();
            diagnosticReadbackStatus = verifyDiagnosticMode(
                DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1);
            runtimeMaterialReadbackStatus = "TESSERA_IMPORTANCE_FAIL_CLOSED_SOURCE_"
                + reason;
            clearTesseraImportanceState("FAIL_CLOSED_SOURCE_" + reason);
        } catch (Throwable rollback) {
            runtimeMaterialReadbackStatus = "TESSERA_IMPORTANCE_ROLLBACK_FAILED_"
                + safe(rollback);
            tesseraImportanceStatus = runtimeMaterialReadbackStatus;
        }
        throw new IllegalStateException("tessera_importance_" + reason, cause);
    }

    private void clearTesseraImportanceState(String status) {
        tesseraImportanceExact.clear();
        tesseraImportanceCenters.clear();
        tesseraImportanceHalfExtents.clear();
        tesseraImportanceExactGroupCount = 0;
        tesseraImportanceMobileGroupCount = 0;
        tesseraImportanceMaskedGroupCount = 0;
        tesseraImportanceOpaqueGroupCount = 0;
        tesseraImportanceStatus = status;
        resetTesseraImportanceInputs();
    }

    private void resetTesseraImportanceInputs() {
        tesseraImportanceLastCameraX = Float.NaN;
        tesseraImportanceLastCameraY = Float.NaN;
        tesseraImportanceLastCameraZ = Float.NaN;
        tesseraImportanceLastForwardX = Float.NaN;
        tesseraImportanceLastForwardY = Float.NaN;
        tesseraImportanceLastForwardZ = Float.NaN;
        tesseraImportanceLastCharacterX = Float.NaN;
        tesseraImportanceLastCharacterY = Float.NaN;
        tesseraImportanceLastCharacterZ = Float.NaN;
        tesseraImportanceLastCharacterActive = false;
    }

    private static float distanceSquared(
            float ax, float ay, float az, float bx, float by, float bz) {
        if (!Float.isFinite(ax) || !Float.isFinite(ay) || !Float.isFinite(az)
                || !Float.isFinite(bx) || !Float.isFinite(by) || !Float.isFinite(bz)) {
            return Float.NaN;
        }
        float dx = ax - bx;
        float dy = ay - by;
        float dz = az - bz;
        return dx * dx + dy * dy + dz * dz;
    }

    private static float distanceToBoxSquared(
            float[] center, float[] halfExtent, float x, float y, float z) {
        float dx = Math.max(Math.abs(x - center[0]) - halfExtent[0], 0.0f);
        float dy = Math.max(Math.abs(y - center[1]) - halfExtent[1], 0.0f);
        float dz = Math.max(Math.abs(z - center[2]) - halfExtent[2], 0.0f);
        return dx * dx + dy * dy + dz * dz;
    }

    private static float square(float value) { return value * value; }

    private void ensureDiagnosticMaterialReady(DiagnosticMode mode) throws Exception {
        if (mode == null || mode == DiagnosticMode.CURRENT) return;
        if (mode == DiagnosticMode.MOBILE_COVERAGE_V1) {
            ensureMobileCoverageMaterialReady();
            return;
        }
        if (mode == DiagnosticMode.V3_FAST_RESPONSE) {
            ensureV3FastResponseMaterialReady();
            return;
        }
        if (mode == DiagnosticMode.V3_NO_SPECULAR) {
            ensureV3GrassVariantReady(
                DiagnosticMode.V3_NO_SPECULAR, V3_NO_SPECULAR_MATERIAL,
                "v3_no_specular");
            return;
        }
        Material existingMaterial = diagnosticMaterials.get(mode);
        List<MaterialInstance> existingInstances = diagnosticMaterialInstances.get(mode);
        if (existingMaterial != null) {
            require(existingInstances != null && existingInstances.size() == entities.size(),
                "diagnostic_material_count_" + mode.name());
            return;
        }
        require(outputProofs != null, "diagnostic_output_proofs_missing");
        require(normalOpacityTexture != null, "diagnostic_opacity_texture_missing");
        if (mode == DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1
                || mode == DiagnosticMode.T3_MASK_AWARE_DEPTH_V1) {
            require(sourceSpecularTexture != null,
                "source_semantic_specular_texture_missing");
        }
        if (mode != DiagnosticMode.ALPHA_FLOOR) {
            require(baseColorAoTexture != null, "diagnostic_base_color_ao_texture_missing");
        }
        require(
            diagnosticBindings.size() == entities.size(),
            "diagnostic_binding_count");
        byte[] payload = verifiedAsset(
            outputProofs, diagnosticArtifact(mode), 2 * 1024 * 1024);
        ByteBuffer materialPayload = direct(payload);
        Material candidateMaterial = null;
        List<MaterialInstance> candidateInstances = new ArrayList<>();
        try {
            candidateMaterial = new Material.Builder()
                .payload(materialPayload, materialPayload.remaining())
                .build(engine);
            TextureSampler transformSampler = new TextureSampler(
                TextureSampler.MinFilter.NEAREST,
                TextureSampler.MagFilter.NEAREST,
                TextureSampler.WrapMode.CLAMP_TO_EDGE);
            TextureSampler surfaceSampler = surfaceSampler();
            for (DiagnosticMaterialBinding binding : diagnosticBindings) {
                MaterialInstance instance = candidateMaterial.createInstance();
                instance.setParameter(
                    "transformTexture", binding.transformTexture, transformSampler);
                instance.setParameter(
                    "normalOpacityTexture", normalOpacityTexture, surfaceSampler);
                if (mode != DiagnosticMode.ALPHA_FLOOR) {
                    instance.setParameter(
                        "baseColorAoTexture", baseColorAoTexture, surfaceSampler);
                }
                if (mode == DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1
                        || mode == DiagnosticMode.T3_MASK_AWARE_DEPTH_V1) {
                    instance.setParameter(
                        "sourceSpecularTexture", sourceSpecularTexture, surfaceSampler);
                }
                instance.setParameter("interactionRadius", binding.interactionRadius);
                instance.setParameter("interactionStrength", binding.interactionStrength);
                instance.setParameter("instanceBase", binding.instanceBase);
                instance.setMaskThreshold(MASK_THRESHOLD);
                instance.setDoubleSided(true);
                candidateInstances.add(instance);
            }
            require(
                candidateInstances.size() == entities.size(),
                "diagnostic_instance_count_" + mode.name());
            diagnosticMaterials.put(mode, candidateMaterial);
            diagnosticMaterialInstances.put(mode, candidateInstances);
        } catch (Throwable error) {
            for (MaterialInstance instance : candidateInstances) {
                try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
            }
            if (candidateMaterial != null) {
                try { engine.destroyMaterial(candidateMaterial); } catch (Throwable ignored) { }
            }
            if (error instanceof Exception) throw (Exception)error;
            throw new IllegalStateException(
                "diagnostic_prepare_failed_" + mode.name(), error);
        }
    }

    private void ensureMobileCoverageMaterialReady() throws Exception {
        Material existingGrassMaterial =
            diagnosticMaterials.get(DiagnosticMode.MOBILE_COVERAGE_V1);
        List<MaterialInstance> existingInstances =
            diagnosticMaterialInstances.get(DiagnosticMode.MOBILE_COVERAGE_V1);
        if (existingGrassMaterial != null || mobileCoverageFlowerMaterial != null) {
            require(existingGrassMaterial != null && mobileCoverageFlowerMaterial != null,
                "mobile_coverage_material_pair_incomplete");
            require(existingInstances != null && existingInstances.size() == entities.size(),
                "mobile_coverage_material_count");
            return;
        }
        require(outputProofs != null, "mobile_coverage_output_proofs_missing");
        require(baseColorAoTexture != null && normalOpacityTexture != null,
            "mobile_coverage_surface_textures_missing");
        require(diagnosticBindings.size() == entities.size(),
            "mobile_coverage_binding_count");
        require(grassRenderGroupCount > 0
                && grassEntities.size() == grassRenderGroupCount,
            "mobile_coverage_grass_group_count");

        byte[] grassPayload = verifiedAsset(
            outputProofs, OPAQUE_MOBILE_V1_MATERIAL, 2 * 1024 * 1024);
        byte[] flowerPayload = verifiedAsset(
            outputProofs, MOBILE_V1_MATERIAL, 2 * 1024 * 1024);
        Material grassMaterial = null;
        Material flowerMaterial = null;
        List<MaterialInstance> candidateInstances = new ArrayList<>();
        try {
            ByteBuffer grassBuffer = direct(grassPayload);
            grassMaterial = new Material.Builder()
                .payload(grassBuffer, grassBuffer.remaining())
                .build(engine);
            ByteBuffer flowerBuffer = direct(flowerPayload);
            flowerMaterial = new Material.Builder()
                .payload(flowerBuffer, flowerBuffer.remaining())
                .build(engine);
            TextureSampler transformSampler = new TextureSampler(
                TextureSampler.MinFilter.NEAREST,
                TextureSampler.MagFilter.NEAREST,
                TextureSampler.WrapMode.CLAMP_TO_EDGE);
            TextureSampler surfaceSampler = surfaceSampler();
            for (int index = 0; index < diagnosticBindings.size(); index++) {
                DiagnosticMaterialBinding binding = diagnosticBindings.get(index);
                boolean opaqueCoverage = binding.opaqueCoverageSafe;
                MaterialInstance instance = (opaqueCoverage
                    ? grassMaterial : flowerMaterial).createInstance();
                instance.setParameter(
                    "transformTexture", binding.transformTexture, transformSampler);
                instance.setParameter(
                    "baseColorAoTexture", baseColorAoTexture, surfaceSampler);
                if (!opaqueCoverage) {
                    instance.setParameter(
                        "normalOpacityTexture", normalOpacityTexture, surfaceSampler);
                    instance.setMaskThreshold(MASK_THRESHOLD);
                }
                instance.setParameter("interactionRadius", binding.interactionRadius);
                instance.setParameter("interactionStrength", binding.interactionStrength);
                instance.setParameter("instanceBase", binding.instanceBase);
                instance.setDoubleSided(true);
                candidateInstances.add(instance);
            }
            require(candidateInstances.size() == entities.size(),
                "mobile_coverage_instance_count");
            diagnosticMaterials.put(DiagnosticMode.MOBILE_COVERAGE_V1, grassMaterial);
            mobileCoverageFlowerMaterial = flowerMaterial;
            diagnosticMaterialInstances.put(
                DiagnosticMode.MOBILE_COVERAGE_V1, candidateInstances);
        } catch (Throwable error) {
            for (MaterialInstance instance : candidateInstances) {
                try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
            }
            if (grassMaterial != null) {
                try { engine.destroyMaterial(grassMaterial); } catch (Throwable ignored) { }
            }
            if (flowerMaterial != null) {
                try { engine.destroyMaterial(flowerMaterial); } catch (Throwable ignored) { }
            }
            if (error instanceof Exception) throw (Exception)error;
            throw new IllegalStateException("mobile_coverage_prepare_failed", error);
        }
    }

    /**
     * Prepares the session-only V3 family without changing any renderable, geometry or texture.
     * Only hash-bound opaque-safe families receive the custom direct-light response; every
     * unproven Grass/Flower family retains masked Mobile V1 so the transaction remains safe.
     */
    private void ensureV3FastResponseMaterialReady() throws Exception {
        ensureV3GrassVariantReady(
            DiagnosticMode.V3_FAST_RESPONSE, V3_FAST_RESPONSE_MATERIAL,
            "v3_fast_response");
    }

    private void ensureV3GrassVariantReady(
            DiagnosticMode mode, String artifact, String label) throws Exception {
        Material existingGrassMaterial =
            diagnosticMaterials.get(mode);
        List<MaterialInstance> existingInstances =
            diagnosticMaterialInstances.get(mode);
        if (existingGrassMaterial != null) {
            require(existingInstances != null && existingInstances.size() == entities.size(),
                label + "_material_count");
            return;
        }
        ensureMobileCoverageMaterialReady();
        require(outputProofs != null, label + "_output_proofs_missing");
        require(baseColorAoTexture != null && normalOpacityTexture != null,
            label + "_surface_textures_missing");
        require(diagnosticBindings.size() == entities.size(),
            label + "_binding_count");
        require(mobileCoverageFlowerMaterial != null,
            label + "_flower_baseline_missing");

        byte[] grassPayload = verifiedAsset(
            outputProofs, artifact, 2 * 1024 * 1024);
        Material grassMaterial = null;
        List<MaterialInstance> candidateInstances = new ArrayList<>();
        try {
            ByteBuffer grassBuffer = direct(grassPayload);
            grassMaterial = new Material.Builder()
                .payload(grassBuffer, grassBuffer.remaining())
                .build(engine);
            TextureSampler transformSampler = new TextureSampler(
                TextureSampler.MinFilter.NEAREST,
                TextureSampler.MagFilter.NEAREST,
                TextureSampler.WrapMode.CLAMP_TO_EDGE);
            TextureSampler surfaceSampler = surfaceSampler();
            for (int index = 0; index < diagnosticBindings.size(); index++) {
                DiagnosticMaterialBinding binding = diagnosticBindings.get(index);
                boolean opaqueCoverage = binding.opaqueCoverageSafe;
                MaterialInstance instance = (opaqueCoverage
                    ? grassMaterial : mobileCoverageFlowerMaterial).createInstance();
                instance.setParameter(
                    "transformTexture", binding.transformTexture, transformSampler);
                instance.setParameter(
                    "baseColorAoTexture", baseColorAoTexture, surfaceSampler);
                if (!opaqueCoverage) {
                    instance.setParameter(
                        "normalOpacityTexture", normalOpacityTexture, surfaceSampler);
                    instance.setMaskThreshold(MASK_THRESHOLD);
                }
                instance.setParameter("interactionRadius", binding.interactionRadius);
                instance.setParameter("interactionStrength", binding.interactionStrength);
                instance.setParameter("instanceBase", binding.instanceBase);
                instance.setDoubleSided(true);
                candidateInstances.add(instance);
            }
            require(candidateInstances.size() == entities.size(),
                label + "_instance_count");
            diagnosticMaterials.put(mode, grassMaterial);
            diagnosticMaterialInstances.put(mode, candidateInstances);
        } catch (Throwable error) {
            for (MaterialInstance instance : candidateInstances) {
                try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
            }
            if (grassMaterial != null) {
                try { engine.destroyMaterial(grassMaterial); } catch (Throwable ignored) { }
            }
            if (error instanceof Exception) throw (Exception)error;
            throw new IllegalStateException(label + "_prepare_failed", error);
        }
    }

    private void captureV3ShadowReceiveBaseline() {
        if (!v3ShadowReceiverBaseline.isEmpty()) return;
        RenderableManager manager = engine.getRenderableManager();
        for (int entity : grassEntities) {
            int instance = manager.getInstance(entity);
            v3ShadowReceiverBaseline.add(
                instance != 0 && manager.isShadowReceiver(instance));
        }
    }

    private int setGrassReceiveShadows(boolean enabled) {
        RenderableManager manager = engine.getRenderableManager();
        int changed = 0;
        for (int entity : grassEntities) {
            int instance = manager.getInstance(entity);
            if (instance == 0) continue;
            boolean before = manager.isShadowReceiver(instance);
            manager.setReceiveShadows(instance, enabled);
            boolean after = manager.isShadowReceiver(instance);
            if (before != after) changed++;
            if (after != enabled) {
                throw new IllegalStateException("v3_shadow_receive_readback_mismatch");
            }
        }
        return changed;
    }

    private void restoreV3ShadowReceiveBaseline() {
        if (v3ShadowReceiverBaseline.isEmpty()) return;
        RenderableManager manager = engine.getRenderableManager();
        int count = Math.min(grassEntities.size(), v3ShadowReceiverBaseline.size());
        for (int index = 0; index < count; index++) {
            int instance = manager.getInstance(grassEntities.get(index));
            if (instance == 0) continue;
            boolean expected = v3ShadowReceiverBaseline.get(index);
            manager.setReceiveShadows(instance, expected);
            if (manager.isShadowReceiver(instance) != expected) {
                throw new IllegalStateException(
                    "v3_shadow_receive_restore_mismatch_" + index);
            }
        }
        v3ShadowReceiverBaseline.clear();
    }

    private static String diagnosticArtifact(DiagnosticMode mode) {
        if (mode == DiagnosticMode.ALPHA_FLOOR) return DIAGNOSTIC_ALPHA_MATERIAL;
        if (mode == DiagnosticMode.BASE_LIT) return DIAGNOSTIC_BASE_LIT_MATERIAL;
        if (mode == DiagnosticMode.BASE_NORMAL_LIT) {
            return DIAGNOSTIC_BASE_NORMAL_LIT_MATERIAL;
        }
        if (mode == DiagnosticMode.BASE_AO_LIT) return DIAGNOSTIC_BASE_AO_LIT_MATERIAL;
        if (mode == DiagnosticMode.MOBILE_V1) return MOBILE_V1_MATERIAL;
        if (mode == DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1) {
            return SOURCE_SEMANTIC_FOLIAGE_V1_MATERIAL;
        }
        if (mode == DiagnosticMode.T3_MASK_AWARE_DEPTH_V1) {
            return T3_MASK_AWARE_DEPTH_V1_MATERIAL;
        }
        throw new IllegalArgumentException("diagnostic_artifact_missing_" + mode);
    }

    private void applyDiagnosticModeExact(DiagnosticMode requestedMode) throws Exception {
        if (requestedMode != DiagnosticMode.CURRENT) {
            ensureDiagnosticMaterialReady(requestedMode);
        }
        require(tileMaterials.size() == entities.size(), "production_material_count");
        List<MaterialInstance> requestedInstances =
            diagnosticMaterialInstances.get(requestedMode);
        require(requestedMode == DiagnosticMode.CURRENT
                || (requestedInstances != null
                    && requestedInstances.size() == entities.size()),
            "active_diagnostic_material_count_" + requestedMode.name());
        RenderableManager manager = engine.getRenderableManager();
        for (int index = 0; index < entities.size(); index++) {
            MaterialInstance production = tileMaterials.get(index);
            production.setMaskThreshold(MASK_THRESHOLD);
            production.setDoubleSided(true);
            for (java.util.Map.Entry<DiagnosticMode, List<MaterialInstance>> entry
                    : diagnosticMaterialInstances.entrySet()) {
                List<MaterialInstance> instances = entry.getValue();
                if (instances.size() != entities.size()) continue;
                MaterialInstance diagnostic = instances.get(index);
                if (!isOpaqueCoverageInstance(entry.getKey(), index)) {
                    diagnostic.setMaskThreshold(MASK_THRESHOLD);
                }
                diagnostic.setDoubleSided(true);
            }
            MaterialInstance selected = requestedMode == DiagnosticMode.CURRENT
                ? production : requestedInstances.get(index);
            int renderable = manager.getInstance(entities.get(index));
            if (renderable == 0) {
                throw new IllegalStateException("diagnostic_renderable_missing_" + index);
            }
            manager.setMaterialInstanceAt(renderable, 0, selected);
        }
    }

    private String verifyDiagnosticMode(DiagnosticMode expectedMode) {
        if (tileMaterials.size() != entities.size()) return "PRODUCTION_COUNT_MISMATCH";
        List<MaterialInstance> expectedInstances =
            diagnosticMaterialInstances.get(expectedMode);
        if (expectedMode != DiagnosticMode.CURRENT
                && (expectedInstances == null
                    || expectedInstances.size() != entities.size())) {
            return "DIAGNOSTIC_COUNT_MISMATCH_" + expectedMode.name();
        }
        RenderableManager manager = engine.getRenderableManager();
        for (int index = 0; index < entities.size(); index++) {
            MaterialInstance expected = expectedMode == DiagnosticMode.CURRENT
                ? tileMaterials.get(index) : expectedInstances.get(index);
            int renderable = manager.getInstance(entities.get(index));
            if (renderable == 0) return "RENDERABLE_MISSING_" + index;
            MaterialInstance actual = manager.getMaterialInstanceAt(renderable, 0);
            if (actual == null
                    || actual.getNativeObject() != expected.getNativeObject()) {
                return "MATERIAL_MISMATCH_" + index;
            }
            if (!expected.isDoubleSided()) {
                return "DOUBLE_SIDED_MISMATCH_" + index;
            }
            if (!isOpaqueCoverageInstance(expectedMode, index)
                    && Float.floatToIntBits(expected.getMaskThreshold())
                        != Float.floatToIntBits(MASK_THRESHOLD)) {
                return "MASK_THRESHOLD_MISMATCH_" + index;
            }
        }
        return "VERIFIED_EXACT";
    }

    /**
     * R22 has no transform-texture diagnostic backend. Verify its actual native population,
     * renderables and material bindings instead of applying the legacy CURRENT contract.
     */
    private String verifyNativeInstanceBufferBackend() {
        if (!nativeInstanceBufferBackendActive) return "BACKEND_INACTIVE";
        if (!instanceBufferBridge.isSupported()) return "API_UNAVAILABLE";
        if (grassEntities.size() != EXPECTED_NATIVE_GRASS_GROUPS) {
            return "GRASS_GROUP_COUNT_" + grassEntities.size();
        }
        if (flowerEntities.size() != EXPECTED_NATIVE_FLOWER_GROUPS) {
            return "FLOWER_GROUP_COUNT_" + flowerEntities.size();
        }
        if (entities.size() != EXPECTED_NATIVE_GROUPS
                || nativeInstanceBuffers.size() != EXPECTED_NATIVE_GROUPS
                || tileMaterials.size() != EXPECTED_NATIVE_GROUPS
                || diagnosticBindings.size() != EXPECTED_NATIVE_GROUPS) {
            return "OWNER_COUNT_ENTITIES_" + entities.size()
                + "_BUFFERS_" + nativeInstanceBuffers.size()
                + "_MATERIALS_" + tileMaterials.size()
                + "_BINDINGS_" + diagnosticBindings.size();
        }
        int population = 0;
        RenderableManager manager = engine.getRenderableManager();
        for (int index = 0; index < EXPECTED_NATIVE_GROUPS; index++) {
            int count;
            try {
                count = instanceBufferBridge.getInstanceCount(
                    nativeInstanceBuffers.get(index));
            } catch (Throwable error) {
                return "BUFFER_READBACK_" + index + "_" + safe(error);
            }
            if (count <= 0 || count > NATIVE_INSTANCE_BUFFER_GROUP_LIMIT) {
                return "BUFFER_COUNT_" + index + "_" + count;
            }
            population = Math.addExact(population, count);
            int renderable = manager.getInstance(entities.get(index));
            if (renderable == 0) return "RENDERABLE_MISSING_" + index;
            MaterialInstance expected = tileMaterials.get(index);
            MaterialInstance actual = manager.getMaterialInstanceAt(renderable, 0);
            if (actual == null
                    || actual.getNativeObject() != expected.getNativeObject()) {
                return "MATERIAL_MISMATCH_" + index;
            }
            if (!expected.isDoubleSided()) return "DOUBLE_SIDED_MISMATCH_" + index;
            if (!diagnosticBindings.get(index).opaqueCoverageSafe
                    && Float.floatToIntBits(expected.getMaskThreshold())
                        != Float.floatToIntBits(MASK_THRESHOLD)) {
                return "MASK_THRESHOLD_MISMATCH_" + index;
            }
        }
        int expectedPopulation = EXPECTED_INSTANCES + EXPECTED_FLOWER_INSTANCES;
        if (population != expectedPopulation) {
            return "POPULATION_" + population + "_EXPECTED_" + expectedPopulation;
        }
        return "VERIFIED_NATIVE_INSTANCE_BUFFER_V1_GROUPS_"
            + EXPECTED_NATIVE_GROUPS + "_INSTANCES_" + population;
    }

    private String restoreDiagnosticCurrentBestEffort() {
        int failures = 0;
        RenderableManager manager = engine.getRenderableManager();
        for (int index = 0; index < entities.size(); index++) {
            try {
                MaterialInstance production = tileMaterials.get(index);
                production.setMaskThreshold(MASK_THRESHOLD);
                production.setDoubleSided(true);
                int renderable = manager.getInstance(entities.get(index));
                if (renderable == 0) throw new IllegalStateException("renderable_missing");
                manager.setMaterialInstanceAt(renderable, 0, production);
            } catch (Throwable ignored) {
                failures++;
            }
        }
        for (java.util.Map.Entry<DiagnosticMode, List<MaterialInstance>> entry
                : diagnosticMaterialInstances.entrySet()) {
            List<MaterialInstance> instances = entry.getValue();
            for (int index = 0; index < instances.size(); index++) {
                MaterialInstance diagnostic = instances.get(index);
                try {
                    if (!isOpaqueCoverageInstance(entry.getKey(), index)) {
                        diagnostic.setMaskThreshold(MASK_THRESHOLD);
                    }
                    diagnostic.setDoubleSided(true);
                } catch (Throwable ignored) {
                    failures++;
                }
            }
        }
        if (failures > 0) return "FAILED_COUNT_" + failures;
        return verifyDiagnosticMode(DiagnosticMode.CURRENT);
    }

    private boolean isOpaqueCoverageInstance(DiagnosticMode mode, int index) {
        return (mode == DiagnosticMode.MOBILE_COVERAGE_V1
                || mode == DiagnosticMode.V3_FAST_RESPONSE
                || mode == DiagnosticMode.V3_NO_SPECULAR)
            && index >= 0 && index < diagnosticBindings.size()
            && diagnosticBindings.get(index).opaqueCoverageSafe;
    }

    private boolean isTesseraImportanceOpaque(int index) {
        return runtimeMaterialTier == RuntimeMaterialTier.TESSERA_IMPORTANCE_V1
            && index >= 0 && index < tesseraImportanceExact.size()
            && !tesseraImportanceExact.get(index)
            && index < diagnosticBindings.size()
            && diagnosticBindings.get(index).opaqueCoverageSafe;
    }

    /**
     * Builds one bounded family-local Aether micro-surface package from authored source triangles.
     * The highest projected-area candidates are retained with a small crown bias for flowers.
     * Positions, UVs and normals remain authored world-object data; no camera or screen sample is
     * stored.  V1 intentionally keeps a fixed per-instance budget to test value before designing
     * a production hierarchy.
     */
    public static void configureDeviceTwinAetherTriangleBudgetsForProcess(
            int grassTriangles, int flowerTriangles) {
        deviceTwinAetherGrassTriangles = diagnosticAetherBudget(
            grassTriangles, AETHER_GRASS_TRIANGLES_PER_INSTANCE);
        deviceTwinAetherFlowerTriangles = diagnosticAetherBudget(
            flowerTriangles, AETHER_FLOWER_TRIANGLES_PER_INSTANCE);
    }

    private static int diagnosticAetherBudget(int requested, int fallback) {
        // Per-family construction still validates the authored range and fails closed.
        return requested >= 1 && requested <= 64 ? requested : fallback;
    }

    private GeometryBuffers createAetherSampleGeometry(
            Geometry source, boolean flower) throws Exception {
        int requested = flower
            ? aetherFlowerTrianglesPerInstance
            : aetherGrassTrianglesPerInstance;
        return createFieldSampleGeometry(
            source, flower, requested, true, "SURFACE_ELEMENTS");
    }

    /**
     * Progressive error-bounded aggregate-coverage set. Candidate construction spans the useful
     * source-derived work range; current-view selection later chooses the cheapest member whose
     * measured projected error is within the fixed quality contract. This is not an asset or
     * distance policy: unsupported / over-budget work still executes SOURCE.
     */
    private GeometryBuffers[] createAdaptiveHybridClusterGeometries(
            Geometry source, boolean flower) throws Exception {
        int sourceTriangles = source.indexCount / 3;
        int surfaceBudget = flower
            ? aetherFlowerTrianglesPerInstance
            : aetherGrassTrianglesPerInstance;
        int firstRequested = Math.max(surfaceBudget + 1,
            (sourceTriangles + 1) / 2);
        firstRequested = Math.max(firstRequested,
            countCoverageUvSignatures(source));
        if (firstRequested >= sourceTriangles) return new GeometryBuffers[0];
        List<GeometryBuffers> candidates = new ArrayList<>();
        for (int requested = firstRequested; requested < sourceTriangles; requested++) {
            candidates.add(createFieldSampleGeometry(
                source, flower, requested, false,
                "ADAPTIVE_ERROR_BOUNDED_CLUSTER_" + requested));
        }
        hybridFieldM1AdaptiveGeometryCandidateCount += candidates.size();
        return candidates.toArray(new GeometryBuffers[0]);
    }

    private static int[] selectFieldSurfaceTriangles(
            Geometry source, boolean flower, int selectedCount) {
        int sourceTriangles = source.indexCount / 3;
        boolean[] selected = new boolean[sourceTriangles];
        int[] result = new int[selectedCount];
        float height = Math.max(1.0e-5f, source.maximum[1] - source.minimum[1]);
        for (int output = 0; output < selectedCount; output++) {
            int best = -1;
            double bestScore = Double.NEGATIVE_INFINITY;
            for (int triangle = 0; triangle < sourceTriangles; triangle++) {
                if (selected[triangle]) continue;
                double[] center = triangleCentroid(source, triangle);
                double crown = Math.max(0.0, Math.min(1.0,
                    (center[1] - source.minimum[1]) / height));
                double score = sourceTriangleArea(source, triangle)
                    * (flower ? 0.75 + 1.50 * crown : 0.90 + 0.25 * crown);
                if (score > bestScore) {
                    bestScore = score;
                    best = triangle;
                }
            }
            require(best >= 0, "field_surface_triangle_selection_" + output);
            selected[best] = true;
            result[output] = best;
        }
        return result;
    }

    /** Farthest-first source coverage representatives, constrained by exact UV semantics. */
    private static int[] selectAggregateCoverageRepresentatives(
            Geometry source, boolean flower, int selectedCount) {
        int sourceTriangles = source.indexCount / 3;
        boolean[] selected = new boolean[sourceTriangles];
        int[] result = new int[selectedCount];
        float height = Math.max(1.0e-5f, source.maximum[1] - source.minimum[1]);
        double diagonalSquared = squared(
            source.maximum[0] - source.minimum[0],
            source.maximum[1] - source.minimum[1],
            source.maximum[2] - source.minimum[2]);
        for (int output = 0; output < selectedCount; output++) {
            int best = -1;
            double bestScore = Double.NEGATIVE_INFINITY;
            for (int triangle = 0; triangle < sourceTriangles; triangle++) {
                if (selected[triangle]) continue;
                double[] center = triangleCentroid(source, triangle);
                double crown = Math.max(0.0, Math.min(1.0,
                    (center[1] - source.minimum[1]) / height));
                double areaBias = sourceTriangleArea(source, triangle)
                    * (flower ? 0.75 + 1.50 * crown : 0.90 + 0.25 * crown);
                boolean compatibleRepresentative = false;
                double nearest = Double.POSITIVE_INFINITY;
                for (int prior = 0; prior < output; prior++) {
                    int representative = result[prior];
                    if (!coverageUvCompatible(source, triangle, representative)) continue;
                    compatibleRepresentative = true;
                    nearest = Math.min(nearest,
                        triangleCentroidDistanceSquared(source, triangle, representative)
                        + triangleNormalDistanceSquared(source, triangle, representative)
                            * diagonalSquared * 0.25);
                }
                double score = compatibleRepresentative
                    ? nearest + areaBias * 1.0e-6
                    : 1.0e30 + areaBias;
                if (score > bestScore) {
                    bestScore = score;
                    best = triangle;
                }
            }
            require(best >= 0, "aggregate_coverage_representative_" + output);
            selected[best] = true;
            result[output] = best;
        }
        return result;
    }

    private static CoverageAggregate[] buildCoverageAggregates(
            Geometry source, int[] representatives) {
        CoverageAggregate[] result = new CoverageAggregate[representatives.length];
        double[] area = new double[representatives.length];
        double[][] weightedCenter = new double[representatives.length][3];
        int sourceTriangles = source.indexCount / 3;
        double diagonalSquared = squared(
            source.maximum[0] - source.minimum[0],
            source.maximum[1] - source.minimum[1],
            source.maximum[2] - source.minimum[2]);
        for (int triangle = 0; triangle < sourceTriangles; triangle++) {
            int nearestIndex = -1;
            double nearest = Double.POSITIVE_INFINITY;
            for (int candidate = 0; candidate < representatives.length; candidate++) {
                int representative = representatives[candidate];
                if (!coverageUvCompatible(source, triangle, representative)) continue;
                double distance = triangleCentroidDistanceSquared(
                    source, triangle, representative)
                    + triangleNormalDistanceSquared(source, triangle, representative)
                        * diagonalSquared * 0.25;
                if (distance < nearest) {
                    nearest = distance;
                    nearestIndex = candidate;
                }
            }
            require(nearestIndex >= 0, "aggregate_coverage_uv_unrepresented");
            double triangleArea = sourceTriangleArea(source, triangle);
            double[] center = triangleCentroid(source, triangle);
            area[nearestIndex] += triangleArea;
            for (int axis = 0; axis < 3; axis++) {
                weightedCenter[nearestIndex][axis] += center[axis] * triangleArea;
            }
        }
        for (int candidate = 0; candidate < representatives.length; candidate++) {
            int representative = representatives[candidate];
            double representativeArea = sourceTriangleArea(source, representative);
            require(area[candidate] > 1.0e-12 && representativeArea > 1.0e-12,
                "aggregate_coverage_area_invalid");
            float[] center = new float[3];
            for (int axis = 0; axis < 3; axis++) {
                center[axis] = (float)(weightedCenter[candidate][axis] / area[candidate]);
            }
            float scale = (float)Math.sqrt(area[candidate] / representativeArea);
            require(Float.isFinite(scale) && scale >= 1.0f,
                "aggregate_coverage_scale_invalid");
            result[candidate] = new CoverageAggregate(center, scale);
        }
        return result;
    }

    private static int countCoverageUvSignatures(Geometry source) {
        int sourceTriangles = source.indexCount / 3;
        int signatures = 0;
        for (int triangle = 0; triangle < sourceTriangles; triangle++) {
            boolean seen = false;
            for (int prior = 0; prior < triangle; prior++) {
                if (coverageUvCompatible(source, triangle, prior)) {
                    seen = true;
                    break;
                }
            }
            if (!seen) signatures++;
        }
        return signatures;
    }

    private static boolean coverageUvCompatible(
            Geometry source, int first, int second) {
        for (int corner = 0; corner < 3; corner++) {
            int firstVertex = source.indices.getShort(first * 6 + corner * 2) & 0xffff;
            int secondVertex = source.indices.getShort(second * 6 + corner * 2) & 0xffff;
            int firstOffset = firstVertex * SOURCE_VERTEX_STRIDE + 24;
            int secondOffset = secondVertex * SOURCE_VERTEX_STRIDE + 24;
            if (Float.floatToIntBits(source.vertices.getFloat(firstOffset))
                    != Float.floatToIntBits(source.vertices.getFloat(secondOffset))
                    || Float.floatToIntBits(source.vertices.getFloat(firstOffset + 4))
                    != Float.floatToIntBits(source.vertices.getFloat(secondOffset + 4))) {
                return false;
            }
        }
        return true;
    }

    private static double[] triangleCentroid(Geometry source, int triangle) {
        double[] result = new double[3];
        for (int corner = 0; corner < 3; corner++) {
            int vertex = source.indices.getShort(triangle * 6 + corner * 2) & 0xffff;
            int offset = vertex * SOURCE_VERTEX_STRIDE;
            for (int axis = 0; axis < 3; axis++) {
                result[axis] += source.vertices.getFloat(offset + axis * 4) / 3.0;
            }
        }
        return result;
    }

    private static double triangleCentroidDistanceSquared(
            Geometry source, int first, int second) {
        double[] a = triangleCentroid(source, first);
        double[] b = triangleCentroid(source, second);
        return squared(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
    }

    private static double triangleNormalDistanceSquared(
            Geometry source, int first, int second) {
        double[] a = triangleAverageNormal(source, first);
        double[] b = triangleAverageNormal(source, second);
        return squared(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
    }

    private static double[] triangleAverageNormal(Geometry source, int triangle) {
        double[] result = new double[3];
        for (int corner = 0; corner < 3; corner++) {
            int vertex = source.indices.getShort(triangle * 6 + corner * 2) & 0xffff;
            int offset = vertex * SOURCE_VERTEX_STRIDE + 12;
            for (int axis = 0; axis < 3; axis++) {
                result[axis] += source.vertices.getFloat(offset + axis * 4) / 3.0;
            }
        }
        double length = Math.sqrt(squared(result[0], result[1], result[2]));
        if (length > 1.0e-12) {
            for (int axis = 0; axis < 3; axis++) result[axis] /= length;
        }
        return result;
    }

    private GeometryBuffers createFieldSampleGeometry(
            Geometry source, boolean flower, int requested,
            boolean primarySurfaceElements, String representationName)
            throws Exception {
        int sourceTriangles = source.indexCount / 3;
        int selectedCount = Math.min(requested, sourceTriangles);
        int[] selectedTriangles = primarySurfaceElements
            ? selectFieldSurfaceTriangles(source, flower, selectedCount)
            : selectAggregateCoverageRepresentatives(source, flower, selectedCount);
        boolean[] selected = new boolean[sourceTriangles];
        for (int triangle : selectedTriangles) selected[triangle] = true;

        // Surface-splat coverage principle, bounded for raster stability: source-derived samples
        // expand only enough to recover a small portion of omitted surface area.  This remains
        // world-space current-view geometry and never changes logical population or render scale.
        double totalArea = 0.0;
        double selectedArea = 0.0;
        for (int triangle = 0; triangle < sourceTriangles; triangle++) {
            double area = sourceTriangleArea(source, triangle);
            totalArea += area;
            if (selected[triangle]) selectedArea += area;
        }
        float coverageScale = 1.0f;
        if (selectedArea > 1.0e-12 && totalArea > selectedArea) {
            coverageScale = (float)Math.min(FIELD_MAX_COVERAGE_SCALE,
                Math.max(1.0, Math.sqrt(totalArea / selectedArea)));
        }
        if (primarySurfaceElements) {
            aetherCoverageScaleSum += coverageScale;
            aetherCoverageScaleSampleCount++;
            aetherCoverageScaleMinimum = aetherCoverageScaleSampleCount == 1
                ? coverageScale : Math.min(aetherCoverageScaleMinimum, coverageScale);
            aetherCoverageScaleMaximum = Math.max(
                aetherCoverageScaleMaximum, coverageScale);
        }

        int vertices = selectedCount * 3;
        int indices = vertices;
        byte[] vertexPayload = new byte[vertices * SOURCE_VERTEX_STRIDE];
        byte[] indexPayload = new byte[indices * 2];
        ByteBuffer vertexOutput = ByteBuffer.wrap(vertexPayload)
            .order(ByteOrder.LITTLE_ENDIAN);
        ByteBuffer indexOutput = ByteBuffer.wrap(indexPayload)
            .order(ByteOrder.LITTLE_ENDIAN);
        float[] minimum = {
            Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY,
        };
        float[] maximum = {
            Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY,
        };
        CoverageAggregate[] aggregates = primarySurfaceElements
            ? null : buildCoverageAggregates(source, selectedTriangles);
        int outputVertex = 0;
        for (int selectedIndex = 0; selectedIndex < selectedTriangles.length;
                selectedIndex++) {
            int triangle = selectedTriangles[selectedIndex];
            float[] centroid = new float[3];
            for (int corner = 0; corner < 3; corner++) {
                int sourceIndex = source.indices.getShort(
                    triangle * 6 + corner * 2) & 0xffff;
                int sourceOffset = sourceIndex * SOURCE_VERTEX_STRIDE;
                centroid[0] += source.vertices.getFloat(sourceOffset);
                centroid[1] += source.vertices.getFloat(sourceOffset + 4);
                centroid[2] += source.vertices.getFloat(sourceOffset + 8);
            }
            centroid[0] /= 3.0f;
            centroid[1] /= 3.0f;
            centroid[2] /= 3.0f;
            CoverageAggregate aggregate = aggregates == null
                ? null : aggregates[selectedIndex];
            float localCoverageScale = aggregate == null
                ? coverageScale : aggregate.coverageScale;
            for (int corner = 0; corner < 3; corner++) {
                int sourceIndex = source.indices.getShort(
                    triangle * 6 + corner * 2) & 0xffff;
                int sourceOffset = sourceIndex * SOURCE_VERTEX_STRIDE;
                int targetOffset = outputVertex * SOURCE_VERTEX_STRIDE;
                for (int byteOffset = 0; byteOffset < SOURCE_VERTEX_STRIDE;
                        byteOffset += 4) {
                    vertexOutput.putFloat(targetOffset + byteOffset,
                        source.vertices.getFloat(sourceOffset + byteOffset));
                }
                for (int axis = 0; axis < 3; axis++) {
                    float sourceValue = source.vertices.getFloat(
                        sourceOffset + axis * 4);
                    float aggregateCenter = aggregate == null
                        ? centroid[axis] : aggregate.center[axis];
                    float value = aggregateCenter
                        + (sourceValue - centroid[axis]) * localCoverageScale;
                    if (aggregate != null) {
                        value = Math.max(source.minimum[axis],
                            Math.min(source.maximum[axis], value));
                    }
                    vertexOutput.putFloat(targetOffset + axis * 4, value);
                    minimum[axis] = Math.min(minimum[axis], value);
                    maximum[axis] = Math.max(maximum[axis], value);
                }
                indexOutput.putShort(outputVertex * 2, (short)outputVertex);
                outputVertex++;
            }
        }
        Geometry compact = new Geometry(
            vertices, indices,
            direct(vertexPayload).order(ByteOrder.LITTLE_ENDIAN),
            direct(indexPayload).order(ByteOrder.LITTLE_ENDIAN),
            minimum, maximum, sha256(vertexPayload), sha256(indexPayload));
        fieldGeometryFingerprintInput.append(representationName).append(':')
            .append(flower ? "FLOWER" : "GRASS")
            .append(':').append(compact.vertexCount)
            .append(':').append(compact.indexCount)
            .append(':').append(compact.vertexPayloadSha256)
            .append(':').append(compact.indexPayloadSha256).append(';');
        GeometryBuffers gpu = createGeometry(compact);
        float normalVariance = sourceNormalVariance(source);
        GeometryBuffers result = new GeometryBuffers(
            gpu.vertices, gpu.indices, gpu.primitiveCount,
            gpu.logicalBytes, normalVariance,
            maximumBidirectionalVertexSurfaceDistance(source, compact));
        fieldNormalVarianceMinimum = Math.min(
            fieldNormalVarianceMinimum, normalVariance);
        fieldNormalVarianceMaximum = Math.max(
            fieldNormalVarianceMaximum, normalVariance);
        aetherGeometryLogicalBytes += result.logicalBytes;
        if (primarySurfaceElements) {
            if (flower) aetherFlowerSampleGeometryCount++;
            else aetherGrassSampleGeometryCount++;
        }
        return result;
    }

    /**
     * Conservative sampled surface-distance bound over both triangle sets. Vertices alone miss
     * an expanded aggregate triangle crossing a source gap, so edges and centroids participate in
     * the same fixed projected-error gate. Device image parity remains the final visual proof.
     */
    private static float maximumBidirectionalVertexSurfaceDistance(
            Geometry source, Geometry field) {
        double maximumSquared = Math.max(
            maximumSampledSurfaceDistanceSquared(source, field),
            maximumSampledSurfaceDistanceSquared(field, source));
        require(Double.isFinite(maximumSquared) && maximumSquared >= 0.0,
            "field_approximation_error_invalid");
        return (float)Math.sqrt(maximumSquared);
    }

    private static double maximumSampledSurfaceDistanceSquared(
            Geometry sampled, Geometry surface) {
        double maximum = 0.0;
        for (int triangle = 0; triangle < sampled.indexCount / 3; triangle++) {
            int[] indices = {
                sampled.indices.getShort(triangle * 6) & 0xffff,
                sampled.indices.getShort(triangle * 6 + 2) & 0xffff,
                sampled.indices.getShort(triangle * 6 + 4) & 0xffff,
            };
            double[][] points = new double[7][3];
            for (int corner = 0; corner < 3; corner++) {
                int offset = indices[corner] * SOURCE_VERTEX_STRIDE;
                points[corner][0] = sampled.vertices.getFloat(offset);
                points[corner][1] = sampled.vertices.getFloat(offset + 4);
                points[corner][2] = sampled.vertices.getFloat(offset + 8);
            }
            for (int edge = 0; edge < 3; edge++) {
                int next = (edge + 1) % 3;
                for (int axis = 0; axis < 3; axis++) {
                    points[3 + edge][axis] =
                        (points[edge][axis] + points[next][axis]) * 0.5;
                }
            }
            for (int axis = 0; axis < 3; axis++) {
                points[6][axis] =
                    (points[0][axis] + points[1][axis] + points[2][axis]) / 3.0;
            }
            for (double[] point : points) {
                double nearest = Double.POSITIVE_INFINITY;
                for (int target = 0; target < surface.indexCount / 3; target++) {
                    int i0 = surface.indices.getShort(target * 6) & 0xffff;
                    int i1 = surface.indices.getShort(target * 6 + 2) & 0xffff;
                    int i2 = surface.indices.getShort(target * 6 + 4) & 0xffff;
                    nearest = Math.min(nearest, pointTriangleDistanceSquared(
                        point[0], point[1], point[2], surface, i0, i1, i2));
                }
                maximum = Math.max(maximum, nearest);
            }
        }
        return maximum;
    }

    // Christer Ericson closest-point region test; double intermediates keep cooker/runtime error
    // classification deterministic for the same f32 source payload.
    private static double pointTriangleDistanceSquared(
            double px, double py, double pz, Geometry geometry,
            int i0, int i1, int i2) {
        int o0 = i0 * SOURCE_VERTEX_STRIDE;
        int o1 = i1 * SOURCE_VERTEX_STRIDE;
        int o2 = i2 * SOURCE_VERTEX_STRIDE;
        double ax = geometry.vertices.getFloat(o0);
        double ay = geometry.vertices.getFloat(o0 + 4);
        double az = geometry.vertices.getFloat(o0 + 8);
        double bx = geometry.vertices.getFloat(o1);
        double by = geometry.vertices.getFloat(o1 + 4);
        double bz = geometry.vertices.getFloat(o1 + 8);
        double cx = geometry.vertices.getFloat(o2);
        double cy = geometry.vertices.getFloat(o2 + 4);
        double cz = geometry.vertices.getFloat(o2 + 8);
        double abx = bx - ax, aby = by - ay, abz = bz - az;
        double acx = cx - ax, acy = cy - ay, acz = cz - az;
        double apx = px - ax, apy = py - ay, apz = pz - az;
        double d1 = abx * apx + aby * apy + abz * apz;
        double d2 = acx * apx + acy * apy + acz * apz;
        if (d1 <= 0.0 && d2 <= 0.0) return squared(apx, apy, apz);
        double bpx = px - bx, bpy = py - by, bpz = pz - bz;
        double d3 = abx * bpx + aby * bpy + abz * bpz;
        double d4 = acx * bpx + acy * bpy + acz * bpz;
        if (d3 >= 0.0 && d4 <= d3) return squared(bpx, bpy, bpz);
        double vc = d1 * d4 - d3 * d2;
        if (vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0) {
            double v = d1 / (d1 - d3);
            return squared(apx - v * abx, apy - v * aby, apz - v * abz);
        }
        double cpx = px - cx, cpy = py - cy, cpz = pz - cz;
        double d5 = abx * cpx + aby * cpy + abz * cpz;
        double d6 = acx * cpx + acy * cpy + acz * cpz;
        if (d6 >= 0.0 && d5 <= d6) return squared(cpx, cpy, cpz);
        double vb = d5 * d2 - d1 * d6;
        if (vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0) {
            double w = d2 / (d2 - d6);
            return squared(apx - w * acx, apy - w * acy, apz - w * acz);
        }
        double va = d3 * d6 - d5 * d4;
        if (va <= 0.0 && (d4 - d3) >= 0.0 && (d5 - d6) >= 0.0) {
            double w = (d4 - d3) / ((d4 - d3) + (d5 - d6));
            double bcx = cx - bx, bcy = cy - by, bcz = cz - bz;
            return squared(bpx - w * bcx, bpy - w * bcy, bpz - w * bcz);
        }
        double denominator = va + vb + vc;
        if (!(Math.abs(denominator) > 1.0e-30)) {
            return Math.min(squared(apx, apy, apz),
                Math.min(squared(bpx, bpy, bpz), squared(cpx, cpy, cpz)));
        }
        double inverse = 1.0 / denominator;
        double v = vb * inverse;
        double w = vc * inverse;
        return squared(apx - abx * v - acx * w,
            apy - aby * v - acy * w, apz - abz * v - acz * w);
    }

    private static double squared(double x, double y, double z) {
        return x * x + y * y + z * z;
    }

    /** Source-derived orientation variance for the compact per-family foliage profile. */
    private static float sourceNormalVariance(Geometry source) {
        double sumX = 0.0;
        double sumY = 0.0;
        double sumZ = 0.0;
        int samples = 0;
        for (int vertex = 0; vertex < source.vertexCount; vertex++) {
            int offset = vertex * SOURCE_VERTEX_STRIDE + 12;
            double x = source.vertices.getFloat(offset);
            double y = source.vertices.getFloat(offset + 4);
            double z = source.vertices.getFloat(offset + 8);
            double length = Math.sqrt(x * x + y * y + z * z);
            if (!(length > 1.0e-8) || !Double.isFinite(length)) continue;
            sumX += x / length;
            sumY += y / length;
            sumZ += z / length;
            samples++;
        }
        require(samples > 0, "field_source_normal_variance_empty");
        double meanLength = Math.sqrt(
            sumX * sumX + sumY * sumY + sumZ * sumZ) / samples;
        return (float)Math.max(0.0, Math.min(
            FIELD_COMPACT_MAX_NORMAL_VARIANCE, 1.0 - meanLength));
    }

    private static double sourceTriangleArea(Geometry source, int triangle) {
        int i0 = source.indices.getShort(triangle * 6) & 0xffff;
        int i1 = source.indices.getShort(triangle * 6 + 2) & 0xffff;
        int i2 = source.indices.getShort(triangle * 6 + 4) & 0xffff;
        int o0 = i0 * SOURCE_VERTEX_STRIDE;
        int o1 = i1 * SOURCE_VERTEX_STRIDE;
        int o2 = i2 * SOURCE_VERTEX_STRIDE;
        double ax = source.vertices.getFloat(o0);
        double ay = source.vertices.getFloat(o0 + 4);
        double az = source.vertices.getFloat(o0 + 8);
        double ux = source.vertices.getFloat(o1) - ax;
        double uy = source.vertices.getFloat(o1 + 4) - ay;
        double uz = source.vertices.getFloat(o1 + 8) - az;
        double vx = source.vertices.getFloat(o2) - ax;
        double vy = source.vertices.getFloat(o2 + 4) - ay;
        double vz = source.vertices.getFloat(o2 + 8) - az;
        double crossX = uy * vz - uz * vy;
        double crossY = uz * vx - ux * vz;
        double crossZ = ux * vy - uy * vx;
        return 0.5 * Math.sqrt(crossX * crossX + crossY * crossY + crossZ * crossZ);
    }

    private GeometryBuffers createGeometry(Geometry geometry) {
        FloatBuffer positions = directFloat(geometry.vertexCount * 3);
        FloatBuffer normals = directFloat(geometry.vertexCount * 3);
        FloatBuffer uvs = directFloat(geometry.vertexCount * 2);
        ByteBuffer runtimePositionUv = ByteBuffer.allocateDirect(
            geometry.vertexCount * RUNTIME_POSITION_UV_STRIDE)
            .order(ByteOrder.nativeOrder());
        for (int vertex = 0; vertex < geometry.vertexCount; vertex++) {
            int base = vertex * SOURCE_VERTEX_STRIDE;
            float positionX = geometry.vertices.getFloat(base);
            float positionY = geometry.vertices.getFloat(base + 4);
            float positionZ = geometry.vertices.getFloat(base + 8);
            float uvX = geometry.vertices.getFloat(base + 24);
            float uvY = geometry.vertices.getFloat(base + 28);
            positions.put(positionX);
            positions.put(positionY);
            positions.put(positionZ);
            normals.put(geometry.vertices.getFloat(base + 12));
            normals.put(geometry.vertices.getFloat(base + 16));
            normals.put(geometry.vertices.getFloat(base + 20));
            uvs.put(uvX);
            uvs.put(uvY);
            // Source normals are consumed once by SurfaceOrientation to create the exact tangent
            // quaternion. They are not a runtime vertex attribute, so upload only position + UV.
            runtimePositionUv.putFloat(positionX);
            runtimePositionUv.putFloat(positionY);
            runtimePositionUv.putFloat(positionZ);
            runtimePositionUv.putFloat(uvX);
            runtimePositionUv.putFloat(uvY);
        }
        positions.flip();
        normals.flip();
        uvs.flip();
        runtimePositionUv.flip();
        ShortBuffer orientationIndices = geometry.indices.asShortBuffer();
        SurfaceOrientation orientation = new SurfaceOrientation.Builder()
            .vertexCount(geometry.vertexCount)
            .positions(positions)
            .normals(normals)
            .uvs(uvs)
            .triangleCount(geometry.indexCount / 3)
            .triangles_uint16(orientationIndices)
            .build();
        FloatBuffer tangentQuaternions = directFloat(geometry.vertexCount * 4);
        try {
            orientation.getQuatsAsFloat(tangentQuaternions);
            tangentQuaternions.position(0);
        } finally {
            orientation.destroy();
        }

        VertexBuffer vertices = new VertexBuffer.Builder()
            .vertexCount(geometry.vertexCount)
            .bufferCount(2)
            .attribute(
                VertexBuffer.VertexAttribute.POSITION, 0,
                VertexBuffer.AttributeType.FLOAT3, 0, RUNTIME_POSITION_UV_STRIDE)
            .attribute(
                VertexBuffer.VertexAttribute.UV0, 0,
                VertexBuffer.AttributeType.FLOAT2, 12, RUNTIME_POSITION_UV_STRIDE)
            .attribute(
                VertexBuffer.VertexAttribute.TANGENTS, 1,
                VertexBuffer.AttributeType.FLOAT4, 0, 16)
            .build(engine);
        vertices.setBufferAt(engine, 0, runtimePositionUv);
        vertices.setBufferAt(engine, 1, tangentQuaternions);
        IndexBuffer indices = new IndexBuffer.Builder()
            .indexCount(geometry.indexCount)
            .bufferType(IndexBuffer.Builder.IndexType.USHORT)
            .build(engine);
        geometry.indices.position(0);
        indices.setBuffer(engine, geometry.indices);
        long geometryPayloadBytes = (long)geometry.vertexCount
            * (RUNTIME_POSITION_UV_STRIDE + 16L)
            + (long)geometry.indexCount * 2L;
        knownUploadBytes += geometryPayloadBytes;
        activeLogicalPayloadBytes += geometryPayloadBytes;
        vertexBuffers.add(vertices);
        indexBuffers.add(indices);
        return new GeometryBuffers(
            vertices, indices, geometry.indexCount / 3, geometryPayloadBytes);
    }

    private void createTransformTextures(
            byte[] transforms,
            int transformWidth,
            int transformHeight,
            byte[] flowerTransforms,
            int flowerTransformWidth,
            int flowerTransformHeight) {
        require(
            Texture.isTextureFormatSupported(engine, Texture.InternalFormat.RGBA32F),
            "rgba32f_unsupported");
        transformTexture = new Texture.Builder()
            .width(transformWidth)
            .height(transformHeight)
            .levels(1)
            .sampler(Texture.Sampler.SAMPLER_2D)
            .format(Texture.InternalFormat.RGBA32F)
            .usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE)
            .build(engine);
        transformTexture.setImage(
            engine,
            0,
            new Texture.PixelBufferDescriptor(
                direct(transforms), Texture.Format.RGBA, Texture.Type.FLOAT, 1));
        textures.add(transformTexture);
        knownUploadBytes += transforms.length;
        activeLogicalPayloadBytes += transforms.length;
        createFlowerTransformTexture(
            flowerTransforms, flowerTransformWidth, flowerTransformHeight);
    }

    private void createFlowerTransformTexture(
            byte[] flowerTransforms,
            int flowerTransformWidth,
            int flowerTransformHeight) {
        require(
            Texture.isTextureFormatSupported(engine, Texture.InternalFormat.RGBA32F),
            "rgba32f_unsupported");
        flowerTransformTexture = new Texture.Builder()
            .width(flowerTransformWidth)
            .height(flowerTransformHeight)
            .levels(1)
            .sampler(Texture.Sampler.SAMPLER_2D)
            .format(Texture.InternalFormat.RGBA32F)
            .usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE)
            .build(engine);
        flowerTransformTexture.setImage(
            engine,
            0,
            new Texture.PixelBufferDescriptor(
                direct(flowerTransforms), Texture.Format.RGBA, Texture.Type.FLOAT, 1));
        textures.add(flowerTransformTexture);
        knownUploadBytes += flowerTransforms.length;
        activeLogicalPayloadBytes += flowerTransforms.length;
    }

    private Texture uploadRgbAlpha(
            byte[] rgbPayload,
            byte[] alphaPayload,
            boolean srgb,
            String rgbRole,
            String alphaRole,
            int resolution) {
        Bitmap rgb = BitmapFactory.decodeByteArray(rgbPayload, 0, rgbPayload.length);
        Bitmap alpha = BitmapFactory.decodeByteArray(alphaPayload, 0, alphaPayload.length);
        if (rgb == null || alpha == null) {
            if (rgb != null) rgb.recycle();
            if (alpha != null) alpha.recycle();
            throw new IllegalArgumentException(
                "png_decode_" + rgbRole + "_" + alphaRole);
        }
        try {
            require(rgb.getWidth() == resolution && rgb.getHeight() == resolution,
                "png_dimensions_" + rgbRole);
            require(alpha.getWidth() == resolution && alpha.getHeight() == resolution,
                "png_dimensions_" + alphaRole);
            int[] rgbPixels = new int[resolution * resolution];
            int[] alphaPixels = new int[resolution * resolution];
            rgb.getPixels(
                rgbPixels, 0, resolution, 0, 0, resolution, resolution);
            alpha.getPixels(
                alphaPixels, 0, resolution, 0, 0, resolution, resolution);
            ByteBuffer rgba = ByteBuffer.allocateDirect(resolution * resolution * 4)
                .order(ByteOrder.nativeOrder());
            for (int index = 0; index < rgbPixels.length; index++) {
                int argb = rgbPixels[index];
                rgba.put((byte)((argb >> 16) & 0xff));
                rgba.put((byte)((argb >> 8) & 0xff));
                rgba.put((byte)(argb & 0xff));
                // Exact source masks are sampled from R. Alpha remains linear for both formats.
                rgba.put((byte)((alphaPixels[index] >> 16) & 0xff));
            }
            rgba.flip();
            Texture.InternalFormat format =
                srgb ? Texture.InternalFormat.SRGB8_A8 : Texture.InternalFormat.RGBA8;
            boolean mipmapped = Texture.isTextureFormatMipmappable(engine, format);
            int levels = mipmapped
                ? Integer.numberOfTrailingZeros(resolution) + 1
                : 1;
            Texture.Builder builder = new Texture.Builder()
                .width(resolution).height(resolution).levels(levels)
                .sampler(Texture.Sampler.SAMPLER_2D)
                .format(format);
            if (mipmapped) {
                builder.usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE
                    | Texture.Usage.GEN_MIPMAPPABLE);
            }
            Texture texture = builder.build(engine);
            texture.setImage(engine, 0, new Texture.PixelBufferDescriptor(
                rgba, Texture.Format.RGBA, Texture.Type.UBYTE, 1));
            if (mipmapped) texture.generateMipmaps(engine);
            knownUploadBytes += (long)resolution * resolution * 4L;
            return texture;
        } finally {
            rgb.recycle();
            alpha.recycle();
        }
    }

    private Texture uploadLinearRed(
            byte[] payload,
            String role,
            int resolution) {
        Bitmap bitmap = BitmapFactory.decodeByteArray(payload, 0, payload.length);
        if (bitmap == null) {
            throw new IllegalArgumentException("png_decode_" + role);
        }
        try {
            require(bitmap.getWidth() == resolution && bitmap.getHeight() == resolution,
                "png_dimensions_" + role);
            int[] pixels = new int[resolution * resolution];
            bitmap.getPixels(pixels, 0, resolution, 0, 0, resolution, resolution);
            ByteBuffer red = ByteBuffer.allocateDirect(resolution * resolution)
                .order(ByteOrder.nativeOrder());
            for (int pixel : pixels) {
                // M_Vegetation connects T_Vegetation_spec RGB to scalar Specular. The verified
                // UE material contract resolves that scalar through the source R component.
                red.put((byte)((pixel >> 16) & 0xff));
            }
            red.flip();
            Texture.InternalFormat format = Texture.InternalFormat.R8;
            boolean mipmapped = Texture.isTextureFormatMipmappable(engine, format);
            int levels = mipmapped
                ? Integer.numberOfTrailingZeros(resolution) + 1
                : 1;
            Texture.Builder builder = new Texture.Builder()
                .width(resolution).height(resolution).levels(levels)
                .sampler(Texture.Sampler.SAMPLER_2D)
                .format(format);
            if (mipmapped) {
                builder.usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE
                    | Texture.Usage.GEN_MIPMAPPABLE);
            }
            Texture texture = builder.build(engine);
            texture.setImage(engine, 0, new Texture.PixelBufferDescriptor(
                red, Texture.Format.R, Texture.Type.UBYTE, 1));
            if (mipmapped) texture.generateMipmaps(engine);
            knownUploadBytes += (long)resolution * resolution;
            return texture;
        } finally {
            bitmap.recycle();
        }
    }

    private void initializeSurfaceTexturesWithExplicitFallback(JSONObject outputs)
            throws Exception {
        int requested = requestedSurfaceTextureResolution;
        recordInitializationStage("TEXTURE_" + requested + "_START");
        try {
            installSurfaceTextures(loadSurfaceTextures(outputs, requested), false);
            initializationTextureActual = Integer.toString(requested);
            surfaceTextureFallbackReason = "none";
            recordInitializationStage("TEXTURE_" + requested + "_OK");
            return;
        } catch (Throwable requestedError) {
            if (requested != 1024) {
                if (requestedError instanceof Exception) {
                    throw (Exception)requestedError;
                }
                throw new IllegalStateException(
                    "surface_texture_initialization_failed_" + requested,
                    requestedError);
            }
            surfaceTextureFallbackReason =
                "technical_1024_failure_" + safe(requestedError);
            recordInitializationStage(
                "TEXTURE_1024_FAIL_" + safe(requestedError));
        }
        recordInitializationStage("TEXTURE_512_RETRY_START");
        installSurfaceTextures(loadSurfaceTextures(outputs, 512), false);
        initializationTextureActual = "512";
        recordInitializationStage("TEXTURE_512_RETRY_OK");
    }

    private SurfaceTextures loadSurfaceTextures(
            JSONObject outputs,
            int resolution) throws Exception {
        requireTextureResolution(resolution);
        String colourName = surfaceAssetName("colour", resolution);
        String opacityName = surfaceAssetName("opacity", resolution);
        String aoName = surfaceAssetName("ao", resolution);
        String specName = surfaceAssetName("spec", resolution);
        String normalName = surfaceAssetName("normal", resolution);
        byte[] colour = verifiedAsset(outputs, colourName, 8 * 1024 * 1024);
        byte[] opacity = verifiedAsset(outputs, opacityName, 8 * 1024 * 1024);
        byte[] ao = verifiedAsset(outputs, aoName, 8 * 1024 * 1024);
        byte[] spec = verifiedAsset(outputs, specName, 8 * 1024 * 1024);
        byte[] normal = verifiedAsset(outputs, normalName, 8 * 1024 * 1024);
        List<Texture> uploaded = new ArrayList<>();
        try {
            Texture baseColorAoResult = uploadRgbAlpha(
                colour, ao, true, colourName, aoName, resolution);
            uploaded.add(baseColorAoResult);
            Texture normalOpacityResult = uploadRgbAlpha(
                normal, opacity, false, normalName, opacityName, resolution);
            uploaded.add(normalOpacityResult);
            Texture sourceSpecularResult = uploadLinearRed(
                spec, specName, resolution);
            uploaded.add(sourceSpecularResult);
            // Candidate #2 is prepacked before gameplay. RGB is the exact normal payload and
            // alpha is the exact source specular R payload. Opaque BladeGrass does not consume
            // the authored opacity channel, so no source semantic is lost.
            Texture normalSpecularResult = uploadRgbAlpha(
                normal, spec, false, normalName, specName, resolution);
            uploaded.add(normalSpecularResult);
            return new SurfaceTextures(
                resolution,
                baseColorAoResult,
                normalOpacityResult,
                sourceSpecularResult,
                normalSpecularResult,
                textureLogicalBytes(resolution, Texture.InternalFormat.SRGB8_A8)
                    + textureLogicalBytes(resolution, Texture.InternalFormat.RGBA8)
                    + textureLogicalBytes(resolution, Texture.InternalFormat.R8)
                    + textureLogicalBytes(resolution, Texture.InternalFormat.RGBA8));
        } catch (Throwable error) {
            for (Texture texture : uploaded) {
                try { engine.destroyTexture(texture); } catch (Throwable ignored) { }
            }
            if (error instanceof Exception) throw (Exception)error;
            throw new IllegalStateException("surface_texture_upload_failed", error);
        }
    }

    private void installSurfaceTextures(
            SurfaceTextures replacement,
            boolean rebindMaterials) {
        TextureSampler sampler = surfaceSampler();
        SurfaceTextures previous = currentSurfaceTextures();
        try {
            if (rebindMaterials) {
                for (int index = 0; index < tileMaterials.size(); index++) {
                    bindProductionSurfaceTextures(
                        index, tileMaterials.get(index), replacement, sampler);
                }
                for (DiagnosticMode mode : diagnosticMaterialInstances.keySet()) {
                    List<MaterialInstance> instances =
                        diagnosticMaterialInstances.get(mode);
                    for (int index = 0; index < instances.size(); index++) {
                        bindDiagnosticSurfaceTextures(
                            mode, index, instances.get(index), replacement, sampler);
                    }
                }
                for (MaterialInstance instance : projectedErrorMaterials) {
                    bindNativeInstanceSurfaceTextures(
                        instance, replacement, sampler);
                }
                for (MaterialInstance instance : materionSharedMaterials) {
                    bindFormaPackedSurfaceTextures(instance, replacement, sampler);
                }
                for (MaterialInstance instance : mainPassSharedMaterials) {
                    bindNativeInstanceSurfaceTextures(instance, replacement, sampler);
                }
                for (Map.Entry<MaterionTournamentMode, MaterialInstance> entry
                        : materionTournamentMaterialInstances.entrySet()) {
                    bindMaterionTournamentTextures(
                        entry.getKey(), entry.getValue(), replacement, sampler);
                }
            }
        } catch (Throwable error) {
            if (previous != null) {
                for (int index = 0; index < tileMaterials.size(); index++) {
                    try {
                        bindProductionSurfaceTextures(
                            index, tileMaterials.get(index), previous, sampler);
                    } catch (Throwable ignored) { }
                }
                for (DiagnosticMode mode : diagnosticMaterialInstances.keySet()) {
                    List<MaterialInstance> instances =
                        diagnosticMaterialInstances.get(mode);
                    for (int index = 0; index < instances.size(); index++) {
                        try {
                            bindDiagnosticSurfaceTextures(
                                mode, index, instances.get(index), previous, sampler);
                        } catch (Throwable ignored) { }
                        }
                    }
                }
                for (MaterialInstance instance : projectedErrorMaterials) {
                    try {
                        bindNativeInstanceSurfaceTextures(instance, previous, sampler);
                    } catch (Throwable ignored) { }
                }
                for (MaterialInstance instance : materionSharedMaterials) {
                    try {
                        bindFormaPackedSurfaceTextures(instance, previous, sampler);
                    } catch (Throwable ignored) { }
                }
                for (MaterialInstance instance : mainPassSharedMaterials) {
                    try {
                        bindNativeInstanceSurfaceTextures(instance, previous, sampler);
                    } catch (Throwable ignored) { }
                }
                for (Map.Entry<MaterionTournamentMode, MaterialInstance> entry
                        : materionTournamentMaterialInstances.entrySet()) {
                    try {
                        bindMaterionTournamentTextures(
                            entry.getKey(), entry.getValue(), previous, sampler);
                    } catch (Throwable ignored) { }
                }
            destroySurfaceTextures(replacement);
            if (error instanceof RuntimeException) {
                throw (RuntimeException)error;
            }
            throw new IllegalStateException("surface_texture_rebind_failed", error);
        }
        baseColorAoTexture = replacement.baseColorAo;
        normalOpacityTexture = replacement.normalOpacity;
        sourceSpecularTexture = replacement.sourceSpecular;
        normalSpecularTexture = replacement.normalSpecular;
        surfaceTextureResolution = replacement.resolution;
        textures.addAll(replacement.asList());
        activeLogicalPayloadBytes += replacement.logicalBytes;
        if (previous != null) activeLogicalPayloadBytes -= previous.logicalBytes;
        if (previous != null) destroySurfaceTextures(previous);
    }

    private void bindSurfaceTextures(
            MaterialInstance instance,
            SurfaceTextures surface,
            TextureSampler sampler) {
        instance.setParameter("baseColorAoTexture", surface.baseColorAo, sampler);
        instance.setParameter("normalOpacityTexture", surface.normalOpacity, sampler);
    }

    private void bindNativeInstanceSurfaceTextures(
            MaterialInstance instance,
            SurfaceTextures surface,
            TextureSampler sampler) {
        bindSurfaceTextures(instance, surface, sampler);
        instance.setParameter(
            "sourceSpecularTexture", surface.sourceSpecular, sampler);
    }

    private void bindFormaPackedSurfaceTextures(
            MaterialInstance instance,
            SurfaceTextures surface,
            TextureSampler sampler) {
        instance.setParameter("baseColorAoTexture", surface.baseColorAo, sampler);
        instance.setParameter("normalSpecularTexture", surface.normalSpecular, sampler);
    }

    private void bindMaterionTournamentTextures(
            MaterionTournamentMode mode,
            MaterialInstance instance,
            SurfaceTextures surface,
            TextureSampler sampler) {
        require(mode != null && instance != null && surface != null,
            "materion_tournament_surface_missing");
        instance.setParameter("baseColorAoTexture", surface.baseColorAo, sampler);
        if (mode == MaterionTournamentMode.D3_BASE_AO_NORMAL_LIT
                || mode == MaterionTournamentMode.D4_FULL_SOURCE_SHARED) {
            instance.setParameter(
                "normalOpacityTexture", surface.normalOpacity, sampler);
        }
        if (mode == MaterionTournamentMode.D4_FULL_SOURCE_SHARED) {
            instance.setParameter(
                "sourceSpecularTexture", surface.sourceSpecular, sampler);
        }
    }

    private void bindProductionSurfaceTextures(
            int index,
            MaterialInstance instance,
            SurfaceTextures surface,
            TextureSampler sampler) {
        if (staticPatchBackendActive && index < grassEntities.size()) {
            instance.setParameter("baseColorAoTexture", surface.baseColorAo, sampler);
            MaterialInstance interactive = staticPatchInteractiveGrassMaterials.get(index);
            interactive.setParameter("baseColorAoTexture", surface.baseColorAo, sampler);
            return;
        }
        if (nativeInstanceBufferBackendActive) {
            bindNativeInstanceSurfaceTextures(instance, surface, sampler);
        } else {
            bindSurfaceTextures(instance, surface, sampler);
        }
    }

    private void bindDiagnosticSurfaceTextures(
            DiagnosticMode mode,
            int index,
            MaterialInstance instance,
            SurfaceTextures surface,
            TextureSampler sampler) {
        if (mode != DiagnosticMode.ALPHA_FLOOR) {
            instance.setParameter("baseColorAoTexture", surface.baseColorAo, sampler);
        }
        if (!isOpaqueCoverageInstance(mode, index)) {
            instance.setParameter("normalOpacityTexture", surface.normalOpacity, sampler);
        }
        if (mode == DiagnosticMode.SOURCE_SEMANTIC_FOLIAGE_V1
                || mode == DiagnosticMode.T3_MASK_AWARE_DEPTH_V1) {
            instance.setParameter(
                "sourceSpecularTexture", surface.sourceSpecular, sampler);
        }
    }

    private SurfaceTextures currentSurfaceTextures() {
        if (baseColorAoTexture == null || normalOpacityTexture == null
                || sourceSpecularTexture == null || normalSpecularTexture == null) {
            return null;
        }
        return new SurfaceTextures(
            surfaceTextureResolution,
            baseColorAoTexture,
            normalOpacityTexture,
            sourceSpecularTexture,
            normalSpecularTexture,
            textureLogicalBytes(
                surfaceTextureResolution, Texture.InternalFormat.SRGB8_A8)
                + textureLogicalBytes(
                    surfaceTextureResolution, Texture.InternalFormat.RGBA8)
                + textureLogicalBytes(
                    surfaceTextureResolution, Texture.InternalFormat.R8)
                + textureLogicalBytes(
                    surfaceTextureResolution, Texture.InternalFormat.RGBA8));
    }

    private void destroySurfaceTextures(SurfaceTextures surface) {
        if (surface == null) return;
        for (Texture texture : surface.asList()) {
            textures.remove(texture);
            try { engine.destroyTexture(texture); } catch (Throwable ignored) { }
        }
    }

    private static TextureSampler surfaceSampler() {
        TextureSampler sampler = new TextureSampler(
            TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,
            TextureSampler.MagFilter.LINEAR,
            TextureSampler.WrapMode.REPEAT);
        sampler.setAnisotropy(4.0f);
        return sampler;
    }

    private Material createMaterial(byte[] payload) {
        ByteBuffer buffer = direct(payload);
        return new Material.Builder()
            .payload(buffer, buffer.remaining())
            .build(engine);
    }

    private void prepareAetherValueProofMaterials(
            byte[] f0OpaqueBytes,
            byte[] f0MaskedBytes,
            byte[] compactOpaqueBytes,
            byte[] compactMaskedBytes) throws Exception {
        require(aetherOpaqueMaterial != null && aetherMaskedMaterial != null,
            "aether_material_owner_missing");
        require(fieldCompactOpaqueMaterial != null && fieldCompactMaskedMaterial != null,
            "field_compact_material_owner_missing");
        SurfaceTextures surface = currentSurfaceTextures();
        require(surface != null, "aether_surface_missing");
        TextureSampler sampler = surfaceSampler();
        aetherOpaqueMaterialInstance = createAetherFieldMaterialInstance(
            true, INTERACTION_RADIUS_M, INTERACTION_STRENGTH_M, surface, sampler);
        aetherMaskedMaterialInstance = createAetherFieldMaterialInstance(
            false, INTERACTION_RADIUS_M, INTERACTION_STRENGTH_M, surface, sampler);
        fieldCompactOpaqueMaterialInstance = createFieldCompactMaterialInstance(
            true, INTERACTION_RADIUS_M, INTERACTION_STRENGTH_M,
            0.0f, surface, sampler);
        fieldCompactMaskedMaterialInstance = createFieldCompactMaterialInstance(
            false, INTERACTION_RADIUS_M, INTERACTION_STRENGTH_M,
            0.0f, surface, sampler);
        aetherMaterialPackageBytes = f0OpaqueBytes.length + f0MaskedBytes.length;
        fieldCompactMaterialPackageBytes = compactOpaqueBytes.length + compactMaskedBytes.length;
        fieldCompactOpaquePackageSha256 = sha256(compactOpaqueBytes);
        fieldCompactMaskedPackageSha256 = sha256(compactMaskedBytes);
        fieldCompactResolvePrepared = fieldCompactOpaqueMaterialInstance != null
            && fieldCompactMaskedMaterialInstance != null;
        fieldCompactResolveStatus = fieldCompactResolvePrepared
            ? "PREPARED_COMPACT_CURRENT_LIGHT_RESOLVE_V1"
            : "SOURCE_FALLBACK_COMPACT_NOT_PREPARED";
        aetherValueProofStatus =
            "FIELD_MATERIALS_READY_CURRENT_LIGHT_IBL_FOG_SHADOW_V1";
    }

    private MaterialInstance createAetherFieldMaterialInstance(
            boolean opaqueCoverageSafe,
            float interactionRadius,
            float interactionStrength,
            SurfaceTextures surface,
            TextureSampler sampler) {
        Material owner = opaqueCoverageSafe ? aetherOpaqueMaterial : aetherMaskedMaterial;
        require(owner != null, "field_material_owner_missing");
        MaterialInstance instance = owner.createInstance();
        instance.setParameter("baseColorAoTexture", surface.baseColorAo, sampler);
        if (!opaqueCoverageSafe) {
            instance.setParameter("normalOpacityTexture", surface.normalOpacity, sampler);
            instance.setMaskThreshold(MASK_THRESHOLD);
        }
        instance.setParameter("appearanceScale", AETHER_APPEARANCE_SCALE);
        instance.setParameter("interactionRadius", interactionRadius);
        instance.setParameter("interactionStrength", interactionStrength);
        instance.setDoubleSided(true);
        return instance;
    }

    private MaterialInstance aetherFieldMaterialInstance(
            boolean opaqueCoverageSafe,
            float interactionRadius,
            float interactionStrength) {
        String key = (opaqueCoverageSafe ? "OPAQUE" : "MASKED") + ':'
            + Integer.toHexString(Float.floatToIntBits(interactionRadius)) + ':'
            + Integer.toHexString(Float.floatToIntBits(interactionStrength));
        MaterialInstance existing = aetherFieldMaterialPool.get(key);
        if (existing != null) return existing;
        SurfaceTextures surface = currentSurfaceTextures();
        require(surface != null, "field_surface_missing");
        MaterialInstance created = createAetherFieldMaterialInstance(
            opaqueCoverageSafe, interactionRadius, interactionStrength,
            surface, surfaceSampler());
        aetherFieldMaterialPool.put(key, created);
        aetherFieldMaterialInstances.add(created);
        return created;
    }

    private MaterialInstance createFieldCompactMaterialInstance(
            boolean opaqueCoverageSafe,
            float interactionRadius,
            float interactionStrength,
            float normalVariance,
            SurfaceTextures surface,
            TextureSampler sampler) {
        Material owner = opaqueCoverageSafe
            ? fieldCompactOpaqueMaterial : fieldCompactMaskedMaterial;
        require(owner != null, "field_compact_material_owner_missing");
        MaterialInstance instance = owner.createInstance();
        instance.setParameter("baseColorAoTexture", surface.baseColorAo, sampler);
        if (!opaqueCoverageSafe) {
            instance.setParameter("normalOpacityTexture", surface.normalOpacity, sampler);
            instance.setParameter(
                "profileNormalVarianceScale", FIELD_COMPACT_NORMAL_VARIANCE_SCALE);
            instance.setMaskThreshold(MASK_THRESHOLD);
        }
        instance.setParameter("appearanceScale", AETHER_APPEARANCE_SCALE);
        instance.setParameter("interactionRadius", interactionRadius);
        instance.setParameter("interactionStrength", interactionStrength);
        instance.setParameter("profileRoughness", FIELD_COMPACT_ROUGHNESS);
        instance.setParameter("profileReflectance", FIELD_COMPACT_REFLECTANCE);
        instance.setParameter("profileNormalVariance", normalVariance);
        instance.setParameter("profileThickness", FIELD_COMPACT_THICKNESS);
        instance.setParameter(
            "profileSubsurfacePower", FIELD_COMPACT_SUBSURFACE_POWER);
        instance.setDoubleSided(true);
        return instance;
    }

    private MaterialInstance fieldCompactMaterialInstance(
            boolean opaqueCoverageSafe,
            float interactionRadius,
            float interactionStrength,
            float normalVariance) {
        String key = (opaqueCoverageSafe ? "OPAQUE" : "MASKED") + ':'
            + Integer.toHexString(Float.floatToIntBits(interactionRadius)) + ':'
            + Integer.toHexString(Float.floatToIntBits(interactionStrength)) + ':'
            + Integer.toHexString(Float.floatToIntBits(normalVariance));
        MaterialInstance existing = fieldCompactMaterialPool.get(key);
        if (existing != null) return existing;
        SurfaceTextures surface = currentSurfaceTextures();
        require(surface != null, "field_compact_surface_missing");
        MaterialInstance created = createFieldCompactMaterialInstance(
            opaqueCoverageSafe, interactionRadius, interactionStrength, normalVariance,
            surface, surfaceSampler());
        fieldCompactMaterialPool.put(key, created);
        fieldCompactMaterialInstances.add(created);
        return created;
    }

    private SolumStaticPatchGeometryFactory.BaseMesh createStaticPatchBaseMesh(
            Geometry geometry) {
        float[] normalArray = new float[geometry.vertexCount * 3];
        float[] uvArray = new float[geometry.vertexCount * 2];
        for (int vertex = 0; vertex < geometry.vertexCount; vertex++) {
            int base = vertex * SOURCE_VERTEX_STRIDE;
            normalArray[vertex * 3] = geometry.vertices.getFloat(base + 12);
            normalArray[vertex * 3 + 1] = geometry.vertices.getFloat(base + 16);
            normalArray[vertex * 3 + 2] = geometry.vertices.getFloat(base + 20);
            float uvX = geometry.vertices.getFloat(base + 24);
            float uvY = geometry.vertices.getFloat(base + 28);
            uvArray[vertex * 2] = uvX;
            uvArray[vertex * 2 + 1] = uvY;
        }
        geometry.indices.position(0);
        short[] indexArray = new short[geometry.indexCount];
        for (int index = 0; index < geometry.indexCount; index++) {
            indexArray[index] = geometry.indices.getShort(index * 2);
        }
        return new SolumStaticPatchGeometryFactory.BaseMesh(
            geometry.vertexCount,
            geometry.indexCount,
            uvArray,
            normalArray,
            indexArray,
            geometry.vertexPayloadSha256,
            geometry.indexPayloadSha256);
    }

    private void createStaticPatchGrass(
            SolumStaticPatchAsset asset,
            byte[] positions,
            byte[] instanceTransforms,
            Geometry baseGeometry,
            byte[] staticMaterialPayload,
            byte[] interactiveMaterialPayload) throws Exception {
        require(asset.getInstanceCount() == EXPECTED_INSTANCES,
            "static_patch_instance_count");
        require(asset.getPatches().size() == EXPECTED_TILES,
            "static_patch_group_count");
        require(asset.getTriangleCount() == EXPECTED_GRASS_SOURCE_TRIANGLES,
            "static_patch_triangle_count");
        require(asset.isDoubleSided(), "static_patch_grass_sidedness");
        require("UDS_SHORT_GRASS_CHARACTER_BEND_V1".equals(
                asset.getDeformationProgramId()),
            "static_patch_deformation_program");
        require("SOLUM_MATERIAL_GLOBAL0_CHARACTER_V1".equals(
                asset.getDeformationRuntimeAdapterId()),
            "static_patch_deformation_adapter");
        staticPatchVisibilityDepthPolicy = asset.getVisibilityDepthPolicy();
        staticPatchGrassMaterial = createMaterial(staticMaterialPayload);
        staticPatchInteractiveGrassMaterial = createMaterial(interactiveMaterialPayload);
        List<SolumStaticPatchGeometryFactory.PatchGeometry> geometries =
            SolumStaticPatchGeometryFactory.create(
                engine,
                asset,
                positions,
                instanceTransforms,
                createStaticPatchBaseMesh(baseGeometry));
        TextureSampler sampler = surfaceSampler();
        SurfaceTextures surface = currentSurfaceTextures();
        require(surface != null, "static_patch_surface_textures_missing");
        for (SolumStaticPatchGeometryFactory.PatchGeometry geometry : geometries) {
            SolumStaticPatchAsset.Patch contract = geometry.contract;
            vertexBuffers.add(geometry.vertices);
            indexBuffers.add(geometry.indices);
            knownUploadBytes += geometry.logicalBytes;
            activeLogicalPayloadBytes += geometry.logicalBytes;
            staticPatchLogicalBytes += geometry.logicalBytes;

            MaterialInstance staticInstance = staticPatchGrassMaterial.createInstance();
            staticInstance.setParameter("baseColorAoTexture", surface.baseColorAo, sampler);
            staticInstance.setMaskThreshold(MASK_THRESHOLD);
            staticInstance.setDoubleSided(true);
            MaterialInstance interactiveInstance =
                staticPatchInteractiveGrassMaterial.createInstance();
            interactiveInstance.setParameter(
                "baseColorAoTexture", surface.baseColorAo, sampler);
            interactiveInstance.setParameter("interactionRadius", INTERACTION_RADIUS_M);
            interactiveInstance.setParameter("interactionStrength", INTERACTION_STRENGTH_M);
            interactiveInstance.setMaskThreshold(MASK_THRESHOLD);
            interactiveInstance.setDoubleSided(true);

            Box restBox = box(contract.restBoundsMin, contract.restBoundsMax);
            Box interactionBox = box(
                contract.interactionBoundsMin, contract.interactionBoundsMax);
            int entity = EntityManager.get().create();
            new RenderableManager.Builder(1)
                .geometry(
                    0,
                    RenderableManager.PrimitiveType.TRIANGLES,
                    geometry.vertices,
                    geometry.indices)
                .material(0, staticInstance)
                .boundingBox(restBox)
                .culling(true)
                .castShadows(false)
                .receiveShadows(true)
                .screenSpaceContactShadows(false)
                .layerMask(0xff, 0x01)
                .priority(4)
                .build(engine, entity);
            scene.addEntity(entity);
            entities.add(entity);
            grassEntities.add(entity);
            tileMaterials.add(staticInstance);
            staticPatchGrassMaterials.add(staticInstance);
            staticPatchInteractiveGrassMaterials.add(interactiveInstance);
            staticPatchContracts.add(contract);
            staticPatchInteractionActive.add(false);
            staticBounds.add(restBox);
            interactionBounds.add(interactionBox);
        }
        require(grassEntities.size() == EXPECTED_TILES, "static_patch_entities");
    }

    private static Box box(float[] minimum, float[] maximum) {
        float centerX = (minimum[0] + maximum[0]) * 0.5f;
        float centerY = (minimum[1] + maximum[1]) * 0.5f;
        float centerZ = (minimum[2] + maximum[2]) * 0.5f;
        return new Box(
            centerX, centerY, centerZ,
            (maximum[0] - minimum[0]) * 0.5f,
            (maximum[1] - minimum[1]) * 0.5f,
            (maximum[2] - minimum[2]) * 0.5f);
    }

    private void prepareProjectedErrorProof() {
        projectedErrorProofReady = false;
        projectedErrorConstructionFailed = false;
        projectedErrorStatus = "PREPARING";
        projectedErrorFamilies.clear();
        try {
            require(nativeInstanceBufferBackendActive,
                "projected_error_requires_native_instance_buffer_r22");
            byte[] bytes = verifiedAsset(
                outputProofs, PROJECTED_ERROR_MANIFEST, 128 * 1024);
            JSONObject manifest = new JSONObject(new String(
                bytes, java.nio.charset.StandardCharsets.UTF_8));
            require("solum.sensus.render_representation_lab/v1".equals(
                    manifest.getString("schema")),
                "projected_error_schema");
            require("PROJECTED_ERROR_MEADOW_REPRESENTATION_V1".equals(
                    manifest.getString("policy")),
                "projected_error_policy");
            JSONObject runtime = manifest.getJSONObject("runtime");
            require(runtime.getInt("logicalPopulation")
                    == EXPECTED_INSTANCES + EXPECTED_FLOWER_INSTANCES,
                "projected_error_logical_population");
            require(runtime.getInt("proofFamilySourceInstances")
                    == EXPECTED_PROJECTED_ERROR_INSTANCES,
                "projected_error_instances");
            require(runtime.getLong("sourceTrianglesWouldSubmitBaseline")
                    == EXPECTED_PROJECTED_ERROR_SOURCE_TRIANGLES,
                "projected_error_source_triangles");
            projectedErrorSelector = new SolumMeadowProjectedErrorSelector(
                new SolumMeadowProjectedErrorSelector.Policy(
                    runtime.getInt("minimumDwellPresentedFrames"),
                    runtime.getLong("minimumDwellMilliseconds") * 1_000_000L,
                    runtime.getLong("motionPromotionHoldMilliseconds") * 1_000_000L,
                    (float)Math.toRadians(
                        runtime.getDouble("angularMotionPromotionDegreesPerSecond")),
                    finite((float)runtime.getDouble(
                        "linearMotionPromotionMetersPerSecond"))));
            double interactionMargin = runtime.getDouble(
                "interactionPromotionMarginMeters");
            require(interactionMargin >= 0.0 && interactionMargin <= 2.0,
                "projected_error_interaction_margin");
            JSONArray families = manifest.getJSONArray("families");
            require(families.length() == EXPECTED_PROJECTED_ERROR_FAMILIES,
                "projected_error_family_count");
            for (int index = 0; index < families.length(); index++) {
                JSONObject row = families.getJSONObject(index);
                String family = row.getString("family");
                require("SM_DaisyVer2".equals(family)
                        || "SM_BladeGrassVer2".equals(family),
                    "projected_error_family_" + family);
                require(!projectedErrorFamilies.containsKey(family),
                    "projected_error_family_duplicate_" + family);
                String sourceTransforms = row.getString("sourceTransforms");
                verifiedVarietyAsset(
                    row, "sourceTransforms", "sourceTransformsSha256",
                    sourceTransforms, 2 * 1024 * 1024);
                JSONArray representationRows = row.getJSONArray("representations");
                require(representationRows.length() >= 2
                        && representationRows.length() <= 5,
                    "projected_error_representation_count_" + family);
                EnumMap<SolumMeadowProjectedErrorSelector.Representation,
                    ProjectedErrorRepresentationContract> representations =
                        new EnumMap<>(
                            SolumMeadowProjectedErrorSelector.Representation.class);
                for (int representationIndex = 0;
                        representationIndex < representationRows.length();
                        representationIndex++) {
                    JSONObject candidateRow =
                        representationRows.getJSONObject(representationIndex);
                    SolumMeadowProjectedErrorSelector.Representation representation =
                        SolumMeadowProjectedErrorSelector.Representation.valueOf(
                            candidateRow.getString("id"));
                    require(!representations.containsKey(representation),
                        "projected_error_representation_duplicate_" + family
                            + "_" + representation.name());
                    String geometryName = candidateRow.getString("geometry");
                    JSONObject packagedProof = outputProofs.getJSONObject(geometryName);
                    require(candidateRow.getString("geometrySha256").equals(
                            packagedProof.getString("sha256")),
                        "projected_error_candidate_hash_" + family
                            + "_" + representation.name());
                    Geometry geometry = parseGeometry(verifiedAsset(
                        outputProofs, geometryName, 2 * 1024 * 1024));
                    int triangles = candidateRow.getInt("triangleCount");
                    require(geometry.indexCount / 3 == triangles
                            && triangles > 0
                            && triangles < row.getInt("sourceTrianglesPerInstance"),
                        "projected_error_candidate_triangles_" + family
                            + "_" + representation.name());
                    GeometryBuffers buffers = createGeometry(geometry);
                    projectedErrorClusterBufferBytes +=
                        (long)geometry.vertexCount * (RUNTIME_POSITION_UV_STRIDE + 16L)
                        + (long)geometry.indexCount * 2L;
                    representations.put(representation,
                        new ProjectedErrorRepresentationContract(
                            representation, geometryName,
                            candidateRow.getString("geometrySha256"), triangles,
                            finite((float)candidateRow.getDouble(
                                "maximumObjectSpaceErrorMeters")),
                            parseSensusRepresentationMetadata(
                                candidateRow, row.getString("sourceGeometrySha256")),
                            buffers));
                }
                require(representations.containsKey(
                            SolumMeadowProjectedErrorSelector.Representation.CURRENT_MID_V1)
                        && representations.containsKey(
                            SolumMeadowProjectedErrorSelector.Representation.MID_HQ_V1)
                        && ("SM_BladeGrassVer2".equals(family)
                            == representations.containsKey(
                                SolumMeadowProjectedErrorSelector.Representation
                                    .MID_BALANCED_V1))
                        && ("SM_BladeGrassVer2".equals(family)
                            == representations.containsKey(
                                SolumMeadowProjectedErrorSelector.Representation
                                    .MID_THIN_V2))
                        && ("SM_BladeGrassVer2".equals(family)
                            == representations.containsKey(
                                SolumMeadowProjectedErrorSelector.Representation
                                    .MID_SILHOUETTE_V2)),
                    "projected_error_representation_set_" + family);
                ProjectedErrorRepresentationContract current = representations.get(
                    SolumMeadowProjectedErrorSelector.Representation.CURRENT_MID_V1);
                require(row.getString("clusterGeometry").equals(current.geometryName)
                        && row.getString("clusterGeometrySha256").equals(
                            current.geometrySha256)
                        && row.getInt("clusterTrianglesPerInstance")
                            == current.trianglesPerInstance,
                    "projected_error_current_mid_unchanged_" + family);
                ProjectedErrorFamilyContract contract =
                    new ProjectedErrorFamilyContract(
                        family,
                        "FLOWER".equals(row.getString("kind")),
                        row.getString("sourceGeometry"),
                        row.getString("sourceGeometrySha256"),
                        row.getInt("logicalInstanceCount"),
                        row.getInt("sourceTrianglesPerInstance"),
                        row.getInt("nativeChunkCount"),
                        finite((float)row.getDouble("sourceBoundingRadiusMeters")),
                        finite((float)row.getDouble("maximumUniformScale")),
                        finite((float)row.getDouble("importanceScale")),
                        finite((float)row.getDouble("enterClusterErrorPixels")),
                        finite((float)row.getDouble("exitClusterErrorPixels")),
                        finite((float)row.getDouble("enterClusterFootprintPixels")),
                        finite((float)row.getDouble("exitClusterFootprintPixels")),
                        finite((float)interactionMargin),
                        representations);
                projectedErrorFamilies.put(family, contract);
            }
            require(projectedErrorFamilies.size() == EXPECTED_PROJECTED_ERROR_FAMILIES,
                "projected_error_unique_families");
            projectedErrorStatus = "CONTRACT_HASH_VERIFIED_BUILDING_GROUPS";
        } catch (Throwable error) {
            projectedErrorFamilies.clear();
            projectedErrorSelector = null;
            projectedErrorConstructionFailed = true;
            projectedErrorStatus = "FAIL_CLOSED_SOURCE_PREPARE_" + safe(error);
        }
    }

    private void createProjectedErrorChunk(
            ProjectedErrorFamilyContract contract,
            Material materialOwner,
            Box staticBox,
            byte[] transforms,
            int chunkBase,
            int chunkCount,
            float interactionRadius,
            float interactionStrength,
            boolean flower,
            boolean opaqueCoverageSafe,
            boolean castShadows,
            int sourceEntity,
            float[] sourceGeometryMinimum,
            float[] sourceGeometryMaximum) {
        if (projectedErrorConstructionFailed || projectedErrorSelector == null) return;
        List<MaterialInstance> candidateMaterialInstances = new ArrayList<>();
        Object instanceBuffer = null;
        EnumMap<SolumMeadowProjectedErrorSelector.Representation, Integer>
            candidateEntities = new EnumMap<>(
                SolumMeadowProjectedErrorSelector.Representation.class);
        EnumMap<SolumMeadowProjectedErrorSelector.Representation, Integer>
            candidateMaterialHandles = new EnumMap<>(
                SolumMeadowProjectedErrorSelector.Representation.class);
        EnumMap<SolumMeadowProjectedErrorSelector.Representation, MaterialInstance>
            candidateMaterialInstancesByRepresentation = new EnumMap<>(
                SolumMeadowProjectedErrorSelector.Representation.class);
        EnumMap<SolumMeadowProjectedErrorSelector.Representation, MaterialInstance>
            formaMaterialInstancesByRepresentation = new EnumMap<>(
                SolumMeadowProjectedErrorSelector.Representation.class);
        MaterialInstance sourceMaterialInstance = null;
        MaterialInstance formaSourceMaterialInstance = null;
        try {
            require(contract.flower == flower,
                "projected_error_kind_" + contract.family);
            require(sourceGeometryMinimum != null && sourceGeometryMaximum != null,
                "projected_error_source_geometry_bounds_" + contract.family);
            FloatBuffer matrices = SolumAffineInstanceTransformCodec
                .toFilamentColumnMajor(transforms, chunkBase, chunkCount);
            instanceBuffer = instanceBufferBridge.create(engine, matrices, chunkCount);
            RenderableManager renderableManager = engine.getRenderableManager();
            int sourceRenderableInstance = renderableManager.getInstance(sourceEntity);
            require(sourceRenderableInstance != 0,
                "materion_source_renderable_missing_" + contract.family);
            sourceMaterialInstance = renderableManager.getMaterialInstanceAt(
                sourceRenderableInstance, 0);
            require(sourceMaterialInstance != null,
                "materion_source_material_missing_" + contract.family);
            if (MATERION_TARGET_FAMILY.equals(contract.family)
                    && !flower && opaqueCoverageSafe) {
                formaSourceMaterialInstance = acquirePackedFormaMaterialInstance(
                    formaPackedSourceOpaqueMaterial,
                    interactionRadius, interactionStrength);
            }
            for (ProjectedErrorRepresentationContract representation
                    : contract.representations.values()) {
                Material candidateOwner = sensusMaterialOwner(
                    representation.representation, flower, materialOwner);
                MaterialInstance instance = candidateOwner.createInstance();
                bindSensusCandidateTextures(
                    instance, currentSurfaceTextures(), surfaceSampler(),
                    representation.representation, flower);
                instance.setParameter("interactionRadius", interactionRadius);
                instance.setParameter("interactionStrength", interactionStrength);
                if (flower) instance.setMaskThreshold(MASK_THRESHOLD);
                instance.setDoubleSided(true);
                candidateMaterialInstances.add(instance);
                candidateMaterialInstancesByRepresentation.put(
                    representation.representation, instance);
                candidateMaterialHandles.put(
                    representation.representation,
                    System.identityHashCode(candidateOwner));
                MaterialInstance forma = acquireExactFormaMaterialInstance(
                    contract.family, flower, opaqueCoverageSafe,
                    instance, interactionRadius, interactionStrength,
                    representation.representation);
                if (forma != null) {
                    formaMaterialInstancesByRepresentation.put(
                        representation.representation, forma);
                }
                RenderableManager.Builder builder = new RenderableManager.Builder(1)
                    .geometry(0, RenderableManager.PrimitiveType.TRIANGLES,
                        representation.geometry.vertices,
                        representation.geometry.indices)
                    .material(0, instance)
                    .boundingBox(staticBox);
                instanceBufferBridge.attach(builder, chunkCount, instanceBuffer);
                int entity = EntityManager.get().create();
                builder.culling(true)
                    .castShadows(castShadows)
                    .receiveShadows(true)
                    .screenSpaceContactShadows(false)
                    .layerMask(0xff, 0x01)
                    .priority(4)
                    .build(engine, entity);
                candidateEntities.put(representation.representation, entity);
            }
            float[] chunkWorldCenterExtents = SolumAffineInstanceTransformCodec
                .computeWorldCenterExtents(
                    transforms, chunkBase, chunkCount,
                    sourceGeometryMinimum, sourceGeometryMaximum);
            float centerX = chunkWorldCenterExtents[0];
            float centerY = chunkWorldCenterExtents[1];
            float centerZ = chunkWorldCenterExtents[2];
            float halfX = chunkWorldCenterExtents[3];
            float halfY = chunkWorldCenterExtents[4];
            float halfZ = chunkWorldCenterExtents[5];
            float localCenterX = (sourceGeometryMinimum[0]
                + sourceGeometryMaximum[0]) * 0.5f;
            float localCenterY = (sourceGeometryMinimum[1]
                + sourceGeometryMaximum[1]) * 0.5f;
            float localCenterZ = (sourceGeometryMinimum[2]
                + sourceGeometryMaximum[2]) * 0.5f;
            float localHalfX = (sourceGeometryMaximum[0]
                - sourceGeometryMinimum[0]) * 0.5f;
            float localHalfY = (sourceGeometryMaximum[1]
                - sourceGeometryMinimum[1]) * 0.5f;
            float localHalfZ = (sourceGeometryMaximum[2]
                - sourceGeometryMinimum[2]) * 0.5f;
            SolumMeadowProjectedErrorSelector.Candidate[] candidates =
                new SolumMeadowProjectedErrorSelector.Candidate[
                    contract.representations.size()];
            int candidateIndex = 0;
            for (ProjectedErrorRepresentationContract representation
                    : contract.representations.values()) {
                candidates[candidateIndex++] =
                    new SolumMeadowProjectedErrorSelector.Candidate(
                        representation.representation,
                        representation.metadata);
            }
            int selectorIndex = projectedErrorSelector.addGroup(
                new SolumMeadowProjectedErrorSelector.Group(
                    contract.family + "_" + chunkBase + "_" + chunkCount,
                    contract.family,
                    flower,
                    chunkCount,
                    contract.sourceTrianglesPerInstance,
                    candidates,
                    centerX, centerY, centerZ,
                    halfX, halfY, halfZ,
                    contract.sourceRadiusMeters,
                    contract.maximumUniformScale,
                    contract.importanceScale,
                    contract.enterErrorPixels,
                    contract.exitErrorPixels,
                    contract.enterFootprintPixels,
                    contract.exitFootprintPixels,
                    interactionRadius + contract.interactionPromotionMarginMeters,
                    localCenterX, localCenterY, localCenterZ,
                    localHalfX, localHalfY, localHalfZ), sourceEntity);
            projectedErrorEntities.addAll(candidateEntities.values());
            projectedErrorMaterials.addAll(candidateMaterialInstances);
            projectedErrorInstanceBuffers.add(instanceBuffer);
            projectedErrorRenderables.add(new ProjectedErrorRenderable(
                sourceEntity,
                contract.family,
                contract.sourceGeometry,
                flower ? NATIVE_INSTANCE_BUFFER_V1_MATERIAL
                    : NATIVE_INSTANCE_BUFFER_OPAQUE_V1_MATERIAL,
                System.identityHashCode(materialOwner),
                sourceMaterialInstance, formaSourceMaterialInstance,
                candidateEntities, candidateMaterialHandles,
                candidateMaterialInstancesByRepresentation,
                formaMaterialInstancesByRepresentation,
                selectorIndex, flower));
            contract.createdInstances += chunkCount;
            contract.createdChunks++;
            long instanceBytes = (long)chunkCount * 16L * Float.BYTES;
            projectedErrorClusterBufferBytes += instanceBytes;
            knownUploadBytes += instanceBytes;
            activeLogicalPayloadBytes += instanceBytes;
        } catch (Throwable error) {
            projectedErrorMaterials.removeAll(candidateMaterialInstances);
            for (int entity : candidateEntities.values()) {
                try { engine.getRenderableManager().destroy(entity); }
                catch (Throwable ignored) { }
                try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
            }
            if (instanceBuffer != null) {
                try { instanceBufferBridge.destroy(engine, instanceBuffer); }
                catch (Throwable ignored) { }
            }
            for (MaterialInstance instance : candidateMaterialInstances) {
                try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
            }
            projectedErrorConstructionFailed = true;
            projectedErrorStatus = "FAIL_CLOSED_SOURCE_CHUNK_" + safe(error);
            projectedErrorSelector.failClosed(projectedErrorStatus);
        }
    }

    private MaterialInstance acquireExactFormaMaterialInstance(
            String family, boolean flower, boolean opaqueCoverageSafe,
            MaterialInstance sourceInstance,
            float interactionRadius, float interactionStrength,
            SolumMeadowProjectedErrorSelector.Representation representation) {
        if (!MATERION_TARGET_FAMILY.equals(family) || flower || !opaqueCoverageSafe) {
            return null;
        }
        SolumSensusConductor.SemanticTier tier = SolumSensusConductor.semanticTier(
            representation);
        if (tier != SolumSensusConductor.SemanticTier.MID_HQ) {
            // MID already omits the independent specular fetch and FAR omits normal/specular.
            // Reuse the exact SOURCE instance instead of claiming another optimization.
            return sourceInstance;
        }
        return acquirePackedFormaMaterialInstance(
            formaPackedMidHqOpaqueMaterial, interactionRadius, interactionStrength);
    }

    private MaterialInstance acquirePackedFormaMaterialInstance(
            Material materialOwner, float interactionRadius, float interactionStrength) {
        if (materialOwner == null) {
            materionPreparationFailure = "LOCAL_SOURCE_FALLBACK_PACKED_MATERIAL_MISSING";
            return null;
        }
        MaterionInstanceKey key = new MaterionInstanceKey(
            materialOwner, interactionRadius, interactionStrength, null);
        MaterialInstance existing = materionSharedPool.get(key);
        if (existing != null) return existing;
        MaterialInstance created = null;
        try {
            created = materialOwner.createInstance();
            bindFormaPackedSurfaceTextures(
                created, currentSurfaceTextures(), surfaceSampler());
            created.setParameter("interactionRadius", interactionRadius);
            created.setParameter("interactionStrength", interactionStrength);
            created.setDoubleSided(true);
            materionSharedPool.put(key, created);
            materionSharedMaterials.add(created);
            return created;
        } catch (Throwable error) {
            if (created != null) {
                try { engine.destroyMaterialInstance(created); } catch (Throwable ignored) { }
            }
            materionPreparationFailure = "LOCAL_SOURCE_FALLBACK_" + safe(error);
            return null;
        }
    }

    private Material sensusMaterialOwner(
            SolumMeadowProjectedErrorSelector.Representation representation,
            boolean flower, Material exactOwner) {
        com.solum.engine.runtime.renderexperiments.SolumSensusConductor.SemanticTier tier =
            com.solum.engine.runtime.renderexperiments.SolumSensusConductor.semanticTier(
                representation);
        if (tier == com.solum.engine.runtime.renderexperiments.SolumSensusConductor
                .SemanticTier.MID_HQ) {
            Material selected = flower
                ? sensusMidHqMaskedMaterial : sensusMidHqOpaqueMaterial;
            require(selected != null, "sensus_material_not_prewarmed_MID_HQ");
            return selected;
        }
        Material selected = tier == com.solum.engine.runtime.renderexperiments
                .SolumSensusConductor.SemanticTier.FAR
            ? (flower ? sensusFarMaskedMaterial : sensusFarOpaqueMaterial)
            : (flower ? sensusMidMaskedMaterial : sensusMidOpaqueMaterial);
        require(selected != null, "sensus_material_not_prewarmed_" + tier.name());
        return selected;
    }

    private void bindSensusCandidateTextures(
            MaterialInstance instance, SurfaceTextures textures,
            TextureSampler sampler,
            SolumMeadowProjectedErrorSelector.Representation representation,
            boolean flower) {
        require(instance != null && textures != null && sampler != null,
            "sensus_candidate_surface_missing");
        bindNativeInstanceSurfaceTextures(instance, textures, sampler);
    }

    private void completeProjectedErrorProof() {
        if (projectedErrorSelector == null || projectedErrorConstructionFailed) return;
        int instances = 0;
        int chunks = 0;
        for (ProjectedErrorFamilyContract contract : projectedErrorFamilies.values()) {
            if (contract.createdInstances != contract.logicalInstances
                    || contract.createdChunks != contract.expectedNativeChunks) {
                projectedErrorConstructionFailed = true;
                projectedErrorStatus = "FAIL_CLOSED_SOURCE_GROUP_CONTRACT_"
                    + contract.family;
                projectedErrorSelector.failClosed(projectedErrorStatus);
                return;
            }
            instances += contract.createdInstances;
            chunks += contract.createdChunks;
        }
        if (instances != EXPECTED_PROJECTED_ERROR_INSTANCES
                || chunks != EXPECTED_PROJECTED_ERROR_NATIVE_GROUPS
                || projectedErrorRenderables.size() != chunks
                || projectedErrorSelector.snapshot().sourceTrianglesWouldSubmitBaseline
                    != EXPECTED_PROJECTED_ERROR_SOURCE_TRIANGLES) {
            projectedErrorConstructionFailed = true;
            projectedErrorStatus = "FAIL_CLOSED_SOURCE_FINAL_CONTRACT";
            projectedErrorSelector.failClosed(projectedErrorStatus);
            return;
        }
        prepareMaterionAnalysis();
        publishCardinalResidents();
        projectedErrorProofReady = true;
        projectedErrorStatus = "READY_CARDINAL_NATIVE_R23";
        publishCardinalDecisions(true);
        cardinalManager.requestMode(
            CardinalManager.MODE_BASELINE_SOURCE, ++sensusRepresentationRevision);
        cardinalManager.requestMainPassOrdering(
            CardinalManager.MAIN_PASS_ORDER_R24_SOURCE,
            ++cardinalMainPassOrderingRevision);
        for (int entity : projectedErrorEntities) scene.addEntity(entity);
        cardinalNativeStatus = "RESIDENT_BASELINE_SOURCE_READY";
    }

    /**
     * Prepares an exact SOURCE-equivalent MaterialInstance pool for the Main-pass first strike.
     *
     * <p>The native instance-buffer path currently creates one immutable source MaterialInstance
     * per render group. Filament includes MaterialInstance identity in its render sort key, so
     * those otherwise identical states fragment batching/depth ordering. This pool canonicalizes
     * only states whose compiled owner, texture set and exact per-family interaction constants
     * match. Geometry, coverage, shader packages, lighting and render state are unchanged.</p>
     */
    private void prepareMainPassFirstStrike() {
        mainPassSharedByEntity.clear();
        mainPassSharedPool.clear();
        mainPassSharedMaterials.clear();
        mainPassFirstStrikePreparedRecords = 0;
        mainPassFirstStrikeEffectiveRecords = 0;
        mainPassFirstStrikeFallbackRecords = 0;
        mainPassFirstStrikeRequested = false;
        mainPassFirstStrikeActual = false;
        mainPassFirstStrikeEffective = false;
        mainPassFirstStrikeHealthy = true;
        mainPassFirstStrikeFallbackReason = "SOURCE_IDLE";
        if (!nativeInstanceBufferBackendActive) {
            mainPassFirstStrikeHealthy = false;
            mainPassFirstStrikeFallbackReason =
                "SOURCE_FALLBACK_NATIVE_INSTANCE_BUFFER_REQUIRED";
            return;
        }
        List<MaterialInstance> created = new ArrayList<>();
        try {
            require(tileMaterials.size() == entities.size(),
                "main_pass_source_material_count");
            require(sourceMaterialOwners.size() == entities.size(),
                "main_pass_source_owner_count");
            require(diagnosticBindings.size() == entities.size(),
                "main_pass_source_binding_count");
            SurfaceTextures surface = currentSurfaceTextures();
            TextureSampler sampler = surfaceSampler();
            require(surface != null && sampler != null,
                "main_pass_surface_texture_set_missing");
            for (int index = 0; index < entities.size(); index++) {
                DiagnosticMaterialBinding binding = diagnosticBindings.get(index);
                Material owner = sourceMaterialOwners.get(index);
                ExactSourceMaterialStateKey key = new ExactSourceMaterialStateKey(
                    owner,
                    binding.interactionRadius,
                    binding.interactionStrength,
                    binding.opaqueCoverageSafe,
                    MASK_THRESHOLD);
                MaterialInstance shared = mainPassSharedPool.get(key);
                if (shared == null) {
                    shared = owner.createInstance();
                    bindNativeInstanceSurfaceTextures(shared, surface, sampler);
                    shared.setParameter("interactionRadius", binding.interactionRadius);
                    shared.setParameter("interactionStrength", binding.interactionStrength);
                    if (!binding.opaqueCoverageSafe) {
                        shared.setMaskThreshold(MASK_THRESHOLD);
                    }
                    shared.setDoubleSided(true);
                    shared.setCullingMode(Material.CullingMode.NONE);
                    mainPassSharedPool.put(key, shared);
                    mainPassSharedMaterials.add(shared);
                    created.add(shared);
                }
                mainPassSharedByEntity.add(shared);
            }
            require(mainPassSharedByEntity.size() == entities.size(),
                "main_pass_shared_mapping_count");
            require(!mainPassSharedPool.isEmpty()
                    && mainPassSharedPool.size() < tileMaterials.size(),
                "main_pass_no_canonicalization");
            mainPassFirstStrikePreparedRecords = mainPassSharedByEntity.size();
            mainPassFirstStrikeFallbackReason = "NONE_PREPARED_SOURCE_ACTIVE";
        } catch (Throwable error) {
            for (MaterialInstance instance : created) {
                try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
            }
            mainPassSharedByEntity.clear();
            mainPassSharedPool.clear();
            mainPassSharedMaterials.clear();
            mainPassFirstStrikeHealthy = false;
            mainPassFirstStrikeFallbackReason =
                "SOURCE_FALLBACK_PREPARE_" + safe(error);
        }
    }

    /** Applies only exact-equivalent source state identity; any mismatch restores local SOURCE. */
    public boolean setMainPassFirstStrikeEnabled(boolean requested) {
        mainPassFirstStrikeRequested = requested;
        mainPassFirstStrikeEffectiveRecords = 0;
        mainPassFirstStrikeFallbackRecords = 0;
        if (!ready || !nativeInstanceBufferBackendActive
                || mainPassSharedByEntity.size() != entities.size()
                || mainPassFirstStrikePreparedRecords != entities.size()) {
            mainPassFirstStrikeActual = false;
            mainPassFirstStrikeEffective = false;
            mainPassFirstStrikeHealthy = !requested;
            mainPassFirstStrikeFallbackRecords = requested ? entities.size() : 0;
            mainPassFirstStrikeFallbackReason = requested
                ? "SOURCE_FALLBACK_CANDIDATE_NOT_PREPARED"
                : "SOURCE_ACTIVE";
            return !requested;
        }
        RenderableManager manager = engine.getRenderableManager();
        boolean applied = true;
        try {
            for (int index = 0; index < entities.size(); index++) {
                MaterialInstance expected = requested
                    ? mainPassSharedByEntity.get(index) : tileMaterials.get(index);
                int renderable = manager.getInstance(entities.get(index));
                require(renderable != 0,
                    "main_pass_renderable_missing_" + index);
                manager.setMaterialInstanceAt(renderable, 0, expected);
                MaterialInstance actual = manager.getMaterialInstanceAt(renderable, 0);
                require(actual != null
                        && actual.getNativeObject() == expected.getNativeObject(),
                    "main_pass_material_readback_" + index);
                require(actual.isDoubleSided()
                        && actual.getCullingMode() == Material.CullingMode.NONE,
                    "main_pass_raster_readback_" + index);
                if (!diagnosticBindings.get(index).opaqueCoverageSafe) {
                    require(Float.floatToIntBits(actual.getMaskThreshold())
                            == Float.floatToIntBits(MASK_THRESHOLD),
                        "main_pass_mask_readback_" + index);
                }
            }
        } catch (Throwable error) {
            applied = false;
            mainPassFirstStrikeFallbackReason =
                "SOURCE_FALLBACK_APPLY_" + safe(error);
        }
        if (!applied) {
            int failures = restoreMainPassSourceInstances();
            mainPassFirstStrikeActual = false;
            mainPassFirstStrikeEffective = false;
            mainPassFirstStrikeHealthy = failures == 0;
            mainPassFirstStrikeEffectiveRecords = 0;
            mainPassFirstStrikeFallbackRecords = entities.size();
            if (failures > 0) {
                mainPassFirstStrikeFallbackReason +=
                    "_SOURCE_RESTORE_FAILURES_" + failures;
            }
            return false;
        }
        mainPassFirstStrikeActual = requested;
        mainPassFirstStrikeEffective = requested;
        mainPassFirstStrikeHealthy = true;
        mainPassFirstStrikeEffectiveRecords = requested ? entities.size() : 0;
        mainPassFirstStrikeFallbackRecords = 0;
        mainPassFirstStrikeFallbackReason = requested
            ? "NONE_EXACT_STATE_CANONICALIZATION_ACTIVE" : "SOURCE_ACTIVE";
        return true;
    }

    private int restoreMainPassSourceInstances() {
        RenderableManager manager = engine.getRenderableManager();
        int failures = 0;
        for (int index = 0; index < entities.size(); index++) {
            try {
                int renderable = manager.getInstance(entities.get(index));
                MaterialInstance expected = tileMaterials.get(index);
                if (renderable == 0 || expected == null) {
                    failures++;
                    continue;
                }
                manager.setMaterialInstanceAt(renderable, 0, expected);
                MaterialInstance actual = manager.getMaterialInstanceAt(renderable, 0);
                if (actual == null
                        || actual.getNativeObject() != expected.getNativeObject()) {
                    failures++;
                }
            } catch (Throwable ignored) {
                failures++;
            }
        }
        return failures;
    }

    public String getMainPassFirstStrikeReadbackJson() {
        JSONObject out = new JSONObject();
        try {
            out.put("schema", "solum.sensus_main_pass_first_strike/v1");
            out.put("candidateId", MAIN_PASS_FIRST_STRIKE_CANDIDATE);
            out.put("genericOwner",
                "MAIN_COLOR_FRAGMENT_OVERLAP_PLUS_MATERIAL_STATE_FRAGMENTATION");
            out.put("requested", mainPassFirstStrikeRequested);
            out.put("actual", mainPassFirstStrikeActual);
            out.put("effective", mainPassFirstStrikeEffective);
            out.put("healthy", mainPassFirstStrikeHealthy);
            out.put("fallbackReason", mainPassFirstStrikeFallbackReason);
            out.put("preparedRecords", mainPassFirstStrikePreparedRecords);
            out.put("effectiveRecords", mainPassFirstStrikeEffectiveRecords);
            out.put("fallbackRecords", mainPassFirstStrikeFallbackRecords);
            out.put("sourceMaterialInstances", tileMaterials.size());
            out.put("canonicalMaterialInstances", mainPassSharedPool.size());
            out.put("stateKeysRemoved", Math.max(0,
                tileMaterials.size() - mainPassSharedPool.size()));
            out.put("geometryChanged", false);
            out.put("coverageChanged", false);
            out.put("shaderChanged", false);
            out.put("textureSetChanged", false);
            out.put("lightingChanged", false);
            out.put("populationChanged", false);
            out.put("qualityClass", "A_IDENTICAL_BY_EXACT_STATE_KEY");
            out.put("executionBoundary",
                "FILAMENT_MATERIAL_INSTANCE_SORT_KEY_BEFORE_MAIN_COLOR");
            out.put("sensusIntegrationPath",
                "FORMA_EXACT_STATE_CERTIFICATE_TO_CONDUCTOR_CARDINAL");
        } catch (Throwable error) {
            try { out.put("readbackError", safe(error)); }
            catch (Throwable ignored) { }
        }
        return out.toString();
    }

    private void prepareMaterionAnalysis() {
        ProjectedErrorFamilyContract blade = projectedErrorFamilies.get(
            MATERION_TARGET_FAMILY);
        ProjectedErrorFamilyContract daisy = projectedErrorFamilies.get("SM_DaisyVer2");
        require(blade != null && daisy != null, "materion_proof_family_missing");
        int sourceInstances = materionSourceMaterialInstanceCount();
        int sharedInstances = materionSharedPool.size();
        long bladeTriangles = (long)blade.logicalInstances
            * blade.sourceTrianglesPerInstance;
        long daisyTriangles = (long)daisy.logicalInstances
            * daisy.sourceTrianglesPerInstance;
        long opaqueCapabilities = MATERION_CAP_OPAQUE | MATERION_CAP_TWO_SIDED
            | MATERION_CAP_NORMAL | MATERION_CAP_AO
            | MATERION_CAP_SOURCE_SPECULAR | MATERION_CAP_INTERACTION;
        String constantFingerprint = String.format(Locale.US,
            "roughness=0.5;metallic=0;interactionRadiusBits=%08x;"
                + "interactionStrengthBits=%08x;doubleSided=1;coverage=opaque",
            Float.floatToIntBits(INTERACTION_RADIUS_M),
            Float.floatToIntBits(INTERACTION_STRENGTH_M));
        String textureFingerprint = "HASH_VERIFIED_LOGICAL_BASE_NORMAL_AO_SPECULAR_"
            + surfaceTextureResolution;
        SolumMaterionFormaV1.CostVector bladeSourceCost =
            new SolumMaterionFormaV1.CostVector(
                bladeTriangles, 1.0f, 1.0f, 3, 16, 1865,
                sourceInstances, 0L, SolumMaterionFormaV1.Confidence.UNKNOWN);
        SolumMaterionFormaV1.MaterialTruth bladeTruth =
            new SolumMaterionFormaV1.MaterialTruth(
                MATERION_TARGET_MATERIAL, MATERION_TARGET_FAMILY,
                "SENSUS_OPAQUE_INSTANCE_TIER_SET",
                "MID_HQ_OPAQUE+MID_OPAQUE+FAR_OPAQUE",
                opaqueCapabilities, SolumMaterionFormaV1.CoverageClass.OPAQUE_SOLID,
                true, constantFingerprint, textureFingerprint, bladeSourceCost,
                SolumMaterionFormaV1.Confidence.EXACT);
        SolumMaterionFormaV1.MaterialTruth daisyTruth =
            new SolumMaterionFormaV1.MaterialTruth(
                "MEADOW_DAISY_V2_MASKED_SENSUS", "SM_DaisyVer2",
                "SENSUS_MASKED_INSTANCE_TIER_SET",
                "SOURCE_MASKED+MID_HQ_MASKED+FAR_MASKED",
                MATERION_CAP_TWO_SIDED | MATERION_CAP_NORMAL | MATERION_CAP_AO
                    | MATERION_CAP_SOURCE_SPECULAR | MATERION_CAP_INTERACTION,
                SolumMaterionFormaV1.CoverageClass.THIN_CUTOUT,
                true, "maskThresholdBits="
                    + Integer.toHexString(Float.floatToIntBits(MASK_THRESHOLD))
                    + ";doubleSided=1",
                textureFingerprint,
                new SolumMaterionFormaV1.CostVector(
                    daisyTriangles, 1.0f, 1.0f, 3, 18, 3532,
                    0, 0L, SolumMaterionFormaV1.Confidence.UNKNOWN),
                SolumMaterionFormaV1.Confidence.EXACT);
        SolumMaterionFormaV1.Candidate candidate =
            new SolumMaterionFormaV1.Candidate(
                FORMA_EXACT_PACKED_SPECULAR_CANDIDATE, MATERION_TARGET_MATERIAL,
                SolumMaterionFormaV1.CandidateKind.EXACT,
                opaqueCapabilities, SolumMaterionFormaV1.CoverageClass.OPAQUE_SOLID,
                true, constantFingerprint, textureFingerprint,
                "opaque BladeGrass only; source opacity is proven irrelevant; normal RGB and "
                    + "source specular R are preserved byte-for-byte in one RGBA sample; "
                    + "SOURCE and MID_HQ specialized packages only; MID/FAR remain unchanged",
                new SolumMaterionFormaV1.ErrorVector(0.0f, 0.0f, 0.0f, 0.0f),
                new SolumMaterionFormaV1.CostVector(
                    bladeTriangles, 1.0f, 1.0f, 2, 15, 1863,
                    sharedInstances,
                    textureLogicalBytes(surfaceTextureResolution,
                        Texture.InternalFormat.RGBA8),
                    SolumMaterionFormaV1.Confidence.EXACT));
        List<SolumMaterionFormaV1.MaterialTruth> truths = new ArrayList<>();
        truths.add(bladeTruth);
        truths.add(daisyTruth);
        List<SolumMaterionFormaV1.Candidate> candidates = new ArrayList<>();
        candidates.add(candidate);
        materionAnalysis = SolumMaterionFormaV1.analyze(
            truths, candidates, MATERION_TARGET_MATERIAL);
        int prepared = materionPreparedRecordCount();
        boolean healthy = materionAnalysis.healthy
            && "NONE".equals(materionPreparationFailure)
            && prepared > 0;
        materionReadback = new SolumMaterionFormaV1.RuntimeReadback(
            false, false, false, healthy,
            "SOURCE", MATERION_TARGET_MATERIAL,
            materionAnalysis.materials.size(), materionAnalysis.candidates.size(),
            prepared, 0, healthy ? 0 : 124,
            sourceInstances, sharedInstances,
            healthy ? "NONE" : materionPreparationFailure,
            materionAnalysis.deterministicHash);
        sensusConductor.recordFormaActual(materionReadback);
    }

    /**
     * Switches only MaterialInstance identity for the exact target family. Geometry, selector,
     * population, textures, shader packages, render state and Scene membership stay unchanged.
     */
    public boolean setMaterionFormaExactEnabled(boolean requested) {
        if (!ready || !projectedErrorProofReady || materionAnalysis == null) {
            return false;
        }
        int prepared = materionPreparedRecordCount();
        SolumMaterionFormaV1.Admission admission = sensusConductor.admitForma(
            requested, materionAnalysis, FORMA_EXACT_PACKED_SPECULAR_CANDIDATE, prepared);
        boolean applyCandidate = requested && admission.admitted;
        RenderableManager manager = engine.getRenderableManager();
        int fallbackRecords = 0;
        int switchedRecords = 0;
        String failure = admission.reason;
        try {
            for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
                if (!MATERION_TARGET_FAMILY.equals(renderable.family)) continue;
                boolean complete = true;
                int sourceRenderable = manager.getInstance(renderable.sourceEntity);
                MaterialInstance selectedSource = applyCandidate
                    ? renderable.formaSourceMaterialInstance
                    : renderable.sourceMaterialInstance;
                if (sourceRenderable == 0 || selectedSource == null) {
                    complete = false;
                } else {
                    manager.setMaterialInstanceAt(sourceRenderable, 0, selectedSource);
                    MaterialInstance actualSource = manager.getMaterialInstanceAt(
                        sourceRenderable, 0);
                    if (actualSource == null || actualSource.getNativeObject()
                            != selectedSource.getNativeObject()) {
                        complete = false;
                    }
                }
                for (Map.Entry<SolumMeadowProjectedErrorSelector.Representation, Integer>
                        entry : renderable.candidateEntities.entrySet()) {
                    MaterialInstance source = renderable.sourceCandidateMaterialInstances.get(
                        entry.getKey());
                    MaterialInstance forma = renderable.formaCandidateMaterialInstances.get(
                        entry.getKey());
                    MaterialInstance selected = applyCandidate && forma != null ? forma : source;
                    if (source == null || selected == null) {
                        complete = false;
                        continue;
                    }
                    int instance = manager.getInstance(entry.getValue());
                    if (instance == 0) {
                        complete = false;
                        continue;
                    }
                    manager.setMaterialInstanceAt(instance, 0, selected);
                    MaterialInstance actual = manager.getMaterialInstanceAt(instance, 0);
                    if (actual == null
                            || actual.getNativeObject() != selected.getNativeObject()) {
                        complete = false;
                    }
                }
                if (complete && applyCandidate) switchedRecords++;
                else if (!complete && applyCandidate) fallbackRecords++;
            }
        } catch (Throwable error) {
            failure = "APPLY_" + safe(error);
            fallbackRecords = prepared;
            applyCandidate = false;
            if (!restoreMaterionSourceInstancesVerified()) {
                failure += "_SOURCE_RESTORE_FAILED";
            }
        }
        boolean actual = applyCandidate && fallbackRecords == 0
            && switchedRecords == prepared;
        if (requested && !actual && "NONE".equals(failure)) {
            failure = "LOCAL_SOURCE_FALLBACK";
        }
        if (!actual && !restoreMaterionSourceInstancesVerified()) {
            failure = "NONE".equals(failure)
                ? "SOURCE_RESTORE_FAILED" : failure + "_SOURCE_RESTORE_FAILED";
        }
        sensusMaterialRevision++;
        if (cardinalResidentsPublished) publishCardinalDecisions(true);
        int effective = actual ? materionEffectiveRecordCount() : 0;
        materionReadback = new SolumMaterionFormaV1.RuntimeReadback(
            requested, actual, actual && effective > 0,
            !requested || actual,
            actual ? FORMA_EXACT_PACKED_SPECULAR_CANDIDATE : "SOURCE",
            MATERION_TARGET_MATERIAL,
            materionAnalysis.materials.size(), materionAnalysis.candidates.size(),
            prepared, effective, fallbackRecords,
            materionSourceMaterialInstanceCount(), materionSharedPool.size(),
            actual || !requested ? "NONE" : failure,
            materionAnalysis.deterministicHash);
        sensusConductor.recordFormaActual(materionReadback);
        return requested ? actual : "NONE".equals(failure);
    }

    /**
     * R27 destructive Main Color cost-basis oracle.
     *
     * <p>Only source-proven opaque Grass groups change material. Geometry, native InstanceBuffer,
     * population, entity membership, interaction parameters and raster coverage stay fixed;
     * masked Grass and every Flower remain on their exact SOURCE material. This is attribution
     * evidence, never a production quality candidate.</p>
     */
    public boolean setMainColorBasisOpaqueGrassUnlitEnabled(boolean enabled) {
        mainColorBasisRequested = enabled;
        mainColorBasisFallbackReason = "NONE";
        try {
            require(ready, "main_color_basis_renderer_not_ready");
            require(nativeInstanceBufferBackendActive,
                "main_color_basis_native_instance_backend_required");
            require(!fieldExactOpaqueProbeActual,
                "main_color_basis_field_exact_probe_active");
            require(!materionReadback.actual,
                "main_color_basis_materion_candidate_active");
            require(materionTournamentActual == MaterionTournamentMode.SOURCE,
                "main_color_basis_tournament_active");
            require(entities.size() == tileMaterials.size()
                    && entities.size() == diagnosticBindings.size()
                    && entities.size() == nativeInstanceBuffers.size(),
                "main_color_basis_owner_count_mismatch");
            if (enabled) ensureMainColorBasisOpaqueGrassMaterials();
            applyMainColorBasisOpaqueGrassExact(enabled);
            mainColorBasisActual = enabled;
            return true;
        } catch (Throwable error) {
            mainColorBasisActual = false;
            mainColorBasisFallbackReason = safe(error);
            try {
                applyMainColorBasisOpaqueGrassExact(false);
            } catch (Throwable restoreError) {
                mainColorBasisFallbackReason += "_SOURCE_RESTORE_" + safe(restoreError);
            }
            return false;
        }
    }

    public String getMainColorBasisOpaqueGrassUnlitReadbackJson() {
        JSONObject out = new JSONObject();
        try {
            out.put("schema", "solum.r27.main_color_cost_basis/v1");
            out.put("diagnosticOnly", true);
            out.put("productionCandidate", false);
            out.put("requested", mainColorBasisRequested);
            out.put("actual", mainColorBasisActual);
            out.put("effective", mainColorBasisRequested && mainColorBasisActual
                && mainColorBasisEligibleGroups > 0);
            out.put("healthy", !mainColorBasisRequested || mainColorBasisActual);
            out.put("fallbackReason", mainColorBasisFallbackReason);
            out.put("owner", "SolumPremiumGrassRenderer");
            out.put("selectionOwner", "PROVEN_OPAQUE_COVERAGE_CAPABILITY");
            out.put("declaredVariable",
                "OPAQUE_GRASS_MAIN_COLOR_PBR_TO_BASE_COLOR_UNLIT");
            out.put("nativeInstanceBuffer", nativeInstanceBufferBackendActive);
            out.put("geometryMode", actualGeometryMode.name());
            out.put("geometryUnchanged", true);
            out.put("instanceBuffersUnchanged", true);
            out.put("populationUnchanged", true);
            out.put("entityMembershipUnchanged", true);
            out.put("rasterCoverageUnchanged", true);
            out.put("interactionParametersUnchanged", true);
            out.put("maskedGrassRemainsSource", true);
            out.put("flowersRemainSource", true);
            out.put("eligibleGroups", mainColorBasisEligibleGroups);
            out.put("eligiblePopulation", mainColorBasisEligiblePopulation);
            out.put("totalGroups", entities.size());
            out.put("totalPopulation", instanceCount + flowerInstanceCount);
            out.put("removedWork",
                "NORMAL_AO_SPECULAR_SUBSURFACE_DIRECT_IBL_SHADOW_RECEIVE_LIGHTING");
            out.put("preservedWork",
                "VERTEX_INTERACTION_RASTER_DEPTH_BASE_COLOR_TEXTURE");
            out.put("sourceFallbackAvailable",
                entities.size() == tileMaterials.size() && !tileMaterials.isEmpty());
            out.put("sourceRestoreExact", !mainColorBasisActual
                && verifyMainColorBasisOpaqueGrassSelection(false));
            out.put("selectionExact", verifyMainColorBasisOpaqueGrassSelection(
                mainColorBasisActual));
        } catch (Throwable error) {
            try { out.put("readbackError", safe(error)); }
            catch (Throwable ignored) { }
        }
        return out.toString();
    }

    private void ensureMainColorBasisOpaqueGrassMaterials() {
        if (!mainColorBasisOpaqueGrassMaterials.isEmpty()) {
            require(mainColorBasisOpaqueGrassMaterials.size() == entities.size(),
                "main_color_basis_material_count_stale");
            return;
        }
        Material owner = materionTournamentMaterialOwners.get(
            MaterionTournamentMode.L1_UNLIT_BASE);
        require(owner != null, "main_color_basis_material_owner_missing");
        SurfaceTextures surface = currentSurfaceTextures();
        require(surface != null, "main_color_basis_surface_missing");
        TextureSampler sampler = surfaceSampler();
        int eligibleGroups = 0;
        int eligiblePopulation = 0;
        try {
            for (int index = 0; index < entities.size(); index++) {
                DiagnosticMaterialBinding binding = diagnosticBindings.get(index);
                boolean eligible = index < grassEntities.size()
                    && binding.opaqueCoverageSafe;
                if (!eligible) {
                    mainColorBasisOpaqueGrassMaterials.add(null);
                    continue;
                }
                MaterialInstance diagnostic = owner.createInstance();
                diagnostic.setParameter("baseColorAoTexture", surface.baseColorAo, sampler);
                diagnostic.setParameter("interactionRadius", binding.interactionRadius);
                diagnostic.setParameter("interactionStrength", binding.interactionStrength);
                diagnostic.setDoubleSided(true);
                mainColorBasisOpaqueGrassMaterials.add(diagnostic);
                eligibleGroups++;
                eligiblePopulation = Math.addExact(eligiblePopulation,
                    instanceBufferBridge.getInstanceCount(nativeInstanceBuffers.get(index)));
            }
        } catch (Throwable error) {
            destroyMainColorBasisOpaqueGrassMaterials();
            if (error instanceof RuntimeException) throw (RuntimeException) error;
            if (error instanceof Error) throw (Error) error;
            throw new IllegalStateException("main_color_basis_material_prepare", error);
        }
        require(eligibleGroups > 0 && eligiblePopulation > 0,
            "main_color_basis_empty_domain");
        mainColorBasisEligibleGroups = eligibleGroups;
        mainColorBasisEligiblePopulation = eligiblePopulation;
    }

    private void applyMainColorBasisOpaqueGrassExact(boolean enabled) {
        require(!enabled || mainColorBasisOpaqueGrassMaterials.size() == entities.size(),
            "main_color_basis_material_count");
        RenderableManager manager = engine.getRenderableManager();
        for (int index = 0; index < entities.size(); index++) {
            MaterialInstance diagnostic = enabled
                ? mainColorBasisOpaqueGrassMaterials.get(index) : null;
            MaterialInstance expected = diagnostic == null
                ? tileMaterials.get(index) : diagnostic;
            int renderable = manager.getInstance(entities.get(index));
            require(renderable != 0, "main_color_basis_renderable_missing_" + index);
            manager.setMaterialInstanceAt(renderable, 0, expected);
            MaterialInstance actual = manager.getMaterialInstanceAt(renderable, 0);
            require(actual != null
                    && actual.getNativeObject() == expected.getNativeObject(),
                "main_color_basis_readback_mismatch_" + index);
        }
        require(verifyMainColorBasisOpaqueGrassSelection(enabled),
            "main_color_basis_final_readback_mismatch");
    }

    private boolean verifyMainColorBasisOpaqueGrassSelection(boolean enabled) {
        if (!ready || entities.size() != tileMaterials.size()) return false;
        if (enabled && mainColorBasisOpaqueGrassMaterials.size() != entities.size()) {
            return false;
        }
        RenderableManager manager = engine.getRenderableManager();
        for (int index = 0; index < entities.size(); index++) {
            MaterialInstance diagnostic = enabled
                ? mainColorBasisOpaqueGrassMaterials.get(index) : null;
            MaterialInstance expected = diagnostic == null
                ? tileMaterials.get(index) : diagnostic;
            int renderable = manager.getInstance(entities.get(index));
            MaterialInstance actual = renderable == 0 ? null
                : manager.getMaterialInstanceAt(renderable, 0);
            if (actual == null
                    || actual.getNativeObject() != expected.getNativeObject()) {
                return false;
            }
        }
        return true;
    }

    private void destroyMainColorBasisOpaqueGrassMaterials() {
        for (MaterialInstance instance : mainColorBasisOpaqueGrassMaterials) {
            if (instance == null) continue;
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
        }
        mainColorBasisOpaqueGrassMaterials.clear();
        mainColorBasisEligibleGroups = 0;
        mainColorBasisEligiblePopulation = 0;
    }

    /**
     * Applies one diagnostic-only Session C/D attribution state to the currently selected MID_HQ
     * BladeGrass records. The selector must already be frozen. Geometry, membership, resident
     * records, Cardinal representation IDs and Scene membership are never changed here.
     */
    public boolean setMaterionTournamentMode(MaterionTournamentMode requested) {
        materionTournamentApplyStage = "ENTRY";
        materionTournamentFailureCode = "NONE";
        materionTournamentFailureDetail = "NONE";
        materionTournamentResourcePresent = true;
        materionTournamentMaterialPresent = true;
        materionTournamentSourceFallbackAvailable = true;
        materionTournamentCullingModeActual = "UNKNOWN";
        if (!ready || !projectedErrorProofReady || requested == null) {
            materionTournamentFailureCode = requested == null
                ? "STEP_MODE_UNKNOWN" : "APPLY_REJECTED";
            materionTournamentFailureDetail = !ready ? "renderer_not_ready"
                : !projectedErrorProofReady ? "projected_error_proof_not_ready"
                : "requested_mode_null";
            materionTournamentStatus = "DIAGNOSTIC_FAIL_CLOSED_SOURCE_"
                + materionTournamentFailureCode;
            return false;
        }
        materionTournamentRequested = requested;
        int eligible = materionTournamentEligibleActiveRecordCount();
        int switched = 0;
        int fallback = 0;
        String failure = "NONE";
        try {
            materionTournamentApplyStage = "SOURCE_PREFLIGHT";
            if (materionReadback.actual && !setMaterionFormaExactEnabled(false)) {
                materionTournamentFailureCode = "SOURCE_FALLBACK_UNAVAILABLE";
                materionTournamentFailureDetail = "candidate2_source_restore_failed";
                throw new IllegalStateException("candidate2_source_restore_failed");
            }
            if (!restoreMaterionSourceInstancesVerified()) {
                materionTournamentFailureCode = "SOURCE_FALLBACK_UNAVAILABLE";
                materionTournamentFailureDetail = "source_restore_preflight_failed";
                throw new IllegalStateException("source_restore_preflight_failed");
            }
            if (!restoreMaterionOwnerClosureRasterState()) {
                materionTournamentFailureCode = "SOURCE_FALLBACK_UNAVAILABLE";
                materionTournamentFailureDetail = "raster_state_restore_preflight_failed";
                throw new IllegalStateException("raster_state_restore_preflight_failed");
            }
            materionTournamentDoubleSidedActual = true;
            materionTournamentCullingModeActual = "NONE";
            materionTournamentTargetVisibleActual = true;
            if (requested != MaterionTournamentMode.SOURCE) {
                materionTournamentApplyStage = "FOUNDATION_VALIDATION";
                if (!projectedErrorSelectorFrozen) {
                    materionTournamentFailureCode = "FROZEN_MEMBERSHIP_MISMATCH";
                    materionTournamentFailureDetail =
                        "tournament_requires_frozen_membership";
                }
                require(projectedErrorSelectorFrozen,
                    "tournament_requires_frozen_membership");
                if (eligible <= 0) {
                    materionTournamentFailureCode = "TARGET_EMPTY";
                    materionTournamentFailureDetail = "tournament_mid_hq_domain_empty";
                }
                require(eligible > 0, "tournament_mid_hq_domain_empty");
                RenderableManager manager = engine.getRenderableManager();
                if (requested == MaterionTournamentMode.T1_ONE_SIDED) {
                    materionTournamentApplyStage = "TARGET_SELECTION";
                    for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
                        if (!materionTournamentRecordEligible(renderable)) continue;
                        Integer entity = renderable.candidateEntities.get(
                            renderable.candidateInScene);
                        MaterialInstance expected = renderable
                            .sourceCandidateMaterialInstances.get(
                                renderable.candidateInScene);
                        int renderableInstance = entity == null
                            ? 0 : manager.getInstance(entity);
                        MaterialInstance actual = renderableInstance == 0 ? null
                            : manager.getMaterialInstanceAt(renderableInstance, 0);
                        if (expected == null) {
                            materionTournamentMaterialPresent = false;
                            if ("NONE".equals(materionTournamentFailureCode)) {
                                materionTournamentFailureCode = "MATERIAL_VARIANT_MISSING";
                                materionTournamentFailureDetail =
                                    "source_candidate_material_instance_missing";
                            }
                            fallback++;
                            continue;
                        }
                        if (actual == null || actual.getNativeObject()
                                != expected.getNativeObject()) {
                            if ("NONE".equals(materionTournamentFailureCode)) {
                                materionTournamentFailureCode = "READBACK_MISMATCH";
                                materionTournamentFailureDetail =
                                    "target_material_instance_identity_mismatch";
                            }
                            fallback++;
                            continue;
                        }
                        materionTournamentApplyStage = "RUNTIME_RASTER_STATE_APPLY";
                        actual.setDoubleSided(false);
                        // Filament exposes these as two independent MaterialInstance raster
                        // states. setDoubleSided(false) does not promise to change the culling
                        // override inherited from the source two-sided material.
                        actual.setCullingMode(Material.CullingMode.BACK);
                        boolean doubleSidedActual = actual.isDoubleSided();
                        Material.CullingMode cullingActual = actual.getCullingMode();
                        materionTournamentCullingModeActual = cullingActual.name();
                        if (doubleSidedActual
                                || cullingActual != Material.CullingMode.BACK) {
                            if ("NONE".equals(materionTournamentFailureCode)) {
                                materionTournamentFailureCode = "CULL_STATE_NOT_APPLIED";
                                materionTournamentFailureDetail =
                                    "requested_doubleSided_false_culling_BACK_actual_"
                                        + doubleSidedActual + "_" + cullingActual.name();
                            }
                            fallback++;
                        } else {
                            switched++;
                        }
                    }
                    materionTournamentDoubleSidedActual = fallback != 0;
                } else if (requested
                        == MaterionTournamentMode.F1_TARGET_FAMILY_HIDDEN) {
                    for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
                        if (!materionTournamentRecordEligible(renderable)) continue;
                        Integer entity = renderable.candidateEntities.get(
                            renderable.candidateInScene);
                        int renderableInstance = entity == null
                            ? 0 : manager.getInstance(entity);
                        if (renderableInstance == 0) {
                            fallback++;
                            continue;
                        }
                        manager.setLayerMask(renderableInstance, 0xFF, 0x00);
                        switched++;
                    }
                    materionTournamentTargetVisibleActual = fallback != 0;
                } else {
                    materionTournamentApplyStage = "DIAGNOSTIC_VARIANT_LOOKUP";
                    MaterialInstance diagnostic =
                        acquireMaterionTournamentInstance(requested);
                    materionTournamentMaterialPresent = diagnostic != null;
                    for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
                        if (!materionTournamentRecordEligible(renderable)) continue;
                        Integer entity = renderable.candidateEntities.get(
                            renderable.candidateInScene);
                        int renderableInstance = entity == null
                            ? 0 : manager.getInstance(entity);
                        if (renderableInstance == 0) {
                            fallback++;
                            continue;
                        }
                        manager.setMaterialInstanceAt(renderableInstance, 0, diagnostic);
                        MaterialInstance actual = manager.getMaterialInstanceAt(
                            renderableInstance, 0);
                        if (actual == null || actual.getNativeObject()
                                != diagnostic.getNativeObject()) {
                            fallback++;
                        } else {
                            switched++;
                        }
                    }
                }
                materionTournamentApplyStage = "APPLY_READBACK";
                if ((switched != eligible || fallback != 0)
                        && "NONE".equals(materionTournamentFailureCode)) {
                    materionTournamentFailureCode = "APPLY_REJECTED";
                    materionTournamentFailureDetail = "tournament_apply_" + switched
                        + "_of_" + eligible + "_fallback_" + fallback;
                }
                require(switched == eligible && fallback == 0,
                    "tournament_apply_" + switched + "_of_" + eligible
                        + "_fallback_" + fallback);
            } else {
                switched = eligible;
            }
        } catch (Throwable error) {
            failure = safe(error);
            if ("NONE".equals(materionTournamentFailureCode)) {
                materionTournamentFailureCode = failure.contains("material_owner_missing")
                    ? "MATERIAL_VARIANT_MISSING" : "APPLY_REJECTED";
                materionTournamentFailureDetail = failure;
            }
            if ("MATERIAL_VARIANT_MISSING".equals(
                    materionTournamentFailureCode)) {
                materionTournamentResourcePresent = false;
                materionTournamentMaterialPresent = false;
            }
            fallback = Math.max(fallback, eligible - switched);
            switched = 0;
            materionTournamentApplyStage = "LOCAL_SOURCE_FALLBACK";
            boolean sourceRestored = restoreMaterionSourceInstancesVerified();
            boolean rasterRestored = restoreMaterionOwnerClosureRasterState();
            materionTournamentSourceFallbackAvailable = sourceRestored && rasterRestored;
            if (!materionTournamentSourceFallbackAvailable) {
                materionTournamentFailureDetail += "_source_fallback_failed";
            }
        }
        boolean actual = "NONE".equals(failure) && fallback == 0
            && switched == eligible;
        if (!actual) {
            materionTournamentDoubleSidedActual = true;
            materionTournamentTargetVisibleActual = true;
        } else {
            materionTournamentFailureCode = "NONE";
            materionTournamentFailureDetail = "NONE";
        }
        materionTournamentActual = actual ? requested : MaterionTournamentMode.SOURCE;
        materionTournamentEffectiveRecords = actual ? switched : 0;
        materionTournamentFallbackRecords = fallback;
        materionTournamentStatus = actual
            ? "DIAGNOSTIC_ACTIVE_" + requested.name()
            : "DIAGNOSTIC_FAIL_CLOSED_SOURCE_" + failure;
        materionTournamentApplyStage = actual ? "COMPLETE" : "FAIL_CLOSED_SOURCE";
        sensusMaterialRevision++;
        if (cardinalResidentsPublished) publishCardinalDecisions(true);
        return actual;
    }

    public boolean setMaterionTournamentMode(String modeName) {
        if (modeName == null) return false;
        try {
            return setMaterionTournamentMode(MaterionTournamentMode.valueOf(
                modeName.trim().toUpperCase(Locale.US)));
        } catch (IllegalArgumentException error) {
            materionTournamentStatus = "DIAGNOSTIC_UNKNOWN_MODE_"
                + modeName.trim().toUpperCase(Locale.US);
            return false;
        }
    }

    public String getMaterionTournamentReadbackJson() {
        int eligible = materionTournamentEligibleActiveRecordCount();
        JSONObject out = new JSONObject();
        try {
            out.put("schema", "solum.patch3.main_color_owner_closure_runtime/v1");
            out.put("diagnosticOnly", true);
            out.put("productionCandidate", false);
            out.put("targetFamily", MATERION_TARGET_FAMILY);
            out.put("targetTier", "MID_HQ");
            out.put("requestedMode", materionTournamentRequested.name());
            out.put("actualMode", materionTournamentActual.name());
            out.put("actual", materionTournamentRequested == materionTournamentActual);
            out.put("healthy", materionTournamentFallbackRecords == 0
                && materionTournamentRequested == materionTournamentActual);
            out.put("selectorFrozen", projectedErrorSelectorFrozen);
            out.put("membershipHash", projectedErrorMembershipHash);
            out.put("frozenMembershipHash", projectedErrorFrozenMembershipHash);
            out.put("preparedRecords", materionPreparedRecordCount());
            out.put("eligibleActiveRecords", eligible);
            out.put("effectiveRecords", materionTournamentEffectiveRecords);
            out.put("fallbackRecords", materionTournamentFallbackRecords);
            out.put("sharedDiagnosticMaterialInstances",
                materionTournamentMaterialInstances.size());
            out.put("status", materionTournamentStatus);
            out.put("applyStage", materionTournamentApplyStage);
            out.put("failureCode", materionTournamentFailureCode);
            out.put("failureDetail", materionTournamentFailureDetail);
            out.put("targetMaterialId", MATERION_TARGET_MATERIAL);
            out.put("targetMaterialClass", "OPAQUE_SOLID");
            out.put("targetRecordCount", eligible);
            out.put("preparedRecordCount", materionPreparedRecordCount());
            out.put("eligibleRecordCount", eligible);
            out.put("resourceId", materionTournamentRequested
                    == MaterionTournamentMode.T1_ONE_SIDED
                ? "FILAMENT_PUBLIC_MATERIAL_INSTANCE_RASTER_STATE"
                : "MATERION_TOURNAMENT_" + materionTournamentRequested.name());
            out.put("variantId", materionTournamentRequested
                    == MaterionTournamentMode.T1_ONE_SIDED
                ? "SOURCE_MATERIAL_INSTANCE" : materionTournamentRequested.name());
            out.put("resourcePresent", materionTournamentResourcePresent);
            out.put("materialPresent", materionTournamentMaterialPresent);
            out.put("membershipSetHash", projectedErrorMembershipHash);
            out.put("frozenMembershipSetHash", projectedErrorFrozenMembershipHash);
            out.put("requestedCullState", materionTournamentRequested
                    == MaterionTournamentMode.T1_ONE_SIDED ? "BACK" : "NONE");
            out.put("actualCullState", materionTournamentCullingModeActual);
            out.put("sourceFallbackAvailable",
                materionTournamentSourceFallbackAvailable);
            out.put("isolationClass", materionTournamentIsolationClass());
            out.put("doubleSidedActual", materionTournamentDoubleSidedActual);
            out.put("cullingModeActual", materionTournamentCullingModeActual);
            out.put("targetFamilyVisibleActual",
                materionTournamentTargetVisibleActual);
            out.put("visibilityWriteReadback",
                "PUBLIC_SET_LAYER_MASK_NO_GETTER_GPU_BOUND_IS_AUTHORITATIVE");
            out.put("fillBoundType", materionTournamentActual
                    == MaterionTournamentMode.F1_TARGET_FAMILY_HIDDEN
                ? "AGGREGATE_TARGET_FAMILY_UPPER_BOUND_NOT_PURE_FILL"
                : "NOT_ACTIVE");
            out.put("lightingMode", materionTournamentActual
                    == MaterionTournamentMode.L1_UNLIT_BASE
                ? "BASE_COLOR_UNLIT" : materionTournamentActual
                    == MaterionTournamentMode.D1_BASE_LIT
                    ? "BASE_COLOR_MINIMAL_LIT" : "CURRENT_SOURCE");
            out.put("actualMaterialIdentityHash",
                materionTournamentActualMaterialIdentityHash());
            out.put("candidate2Requested", materionReadback.requested);
            out.put("candidate2Actual", materionReadback.actual);
            out.put("candidate2ExtraRgba8LogicalBytes",
                textureLogicalBytes(surfaceTextureResolution, Texture.InternalFormat.RGBA8));
            out.put("candidate2OriginalNormalOpacityRetained", true);
            out.put("candidate2OriginalSpecularRetained", true);
            out.put("sampler", "LINEAR_MIPMAP_LINEAR_LINEAR_REPEAT_ANISO4");
            JSONArray features = new JSONArray();
            switch (materionTournamentActual) {
                case T1_ONE_SIDED:
                    features.put("CURRENT_SOURCE_MATERIAL")
                        .put("ONE_SIDED_BACKFACE_CULL");
                    break;
                case F1_TARGET_FAMILY_HIDDEN:
                    features.put("CURRENT_SOURCE_MATERIAL")
                        .put("TARGET_FAMILY_LAYER_HIDDEN")
                        .put("AGGREGATE_UPPER_BOUND");
                    break;
                case L1_UNLIT_BASE:
                    features.put("BASE_COLOR").put("UNLIT");
                    break;
                case D1_BASE_LIT:
                    features.put("BASE_COLOR").put("LIT");
                    break;
                case D2_BASE_AO_LIT:
                    features.put("BASE_COLOR").put("AO").put("LIT");
                    break;
                case D3_BASE_AO_NORMAL_LIT:
                    features.put("BASE_COLOR").put("AO").put("NORMAL").put("LIT");
                    break;
                case D4_FULL_SOURCE_SHARED:
                    features.put("BASE_COLOR").put("AO").put("NORMAL")
                        .put("SOURCE_SPECULAR").put("LIT");
                    break;
                default:
                    features.put("CURRENT_SOURCE_BY_REPRESENTATION");
                    break;
            }
            out.put("features", features);
        } catch (Throwable error) {
            try { out.put("readbackError", safe(error)); }
            catch (Throwable ignored) { }
        }
        return out.toString();
    }

    private String materionTournamentIsolationClass() {
        switch (materionTournamentActual) {
            case T1_ONE_SIDED:
                return "TWO_SIDED_ONE_VARIABLE_RENDER_STATE_BOUND";
            case F1_TARGET_FAMILY_HIDDEN:
                return "FILL_OVERLAP_AGGREGATE_FAMILY_UPPER_BOUND";
            case L1_UNLIT_BASE:
                return "LIGHTING_MINIMAL_LIT_TO_UNLIT_BOUND";
            case D1_BASE_LIT:
                return "LIGHTING_MINIMAL_LIT_CONTROL";
            default:
                return "CURRENT_SOURCE_CONTROL";
        }
    }

    private long materionTournamentActualMaterialIdentityHash() {
        RenderableManager manager = engine.getRenderableManager();
        long hash = 0xcbf29ce484222325L;
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            if (!materionTournamentRecordEligible(renderable)) continue;
            Integer entity = renderable.candidateEntities.get(renderable.candidateInScene);
            int instance = entity == null ? 0 : manager.getInstance(entity);
            MaterialInstance actual = instance == 0 ? null
                : manager.getMaterialInstanceAt(instance, 0);
            hash ^= actual == null ? 0L : actual.getNativeObject();
            hash *= 0x100000001b3L;
        }
        return hash;
    }

    private MaterialInstance acquireMaterionTournamentInstance(
            MaterionTournamentMode mode) {
        MaterialInstance existing = materionTournamentMaterialInstances.get(mode);
        if (existing != null) return existing;
        Material owner = materionTournamentMaterialOwners.get(mode);
        require(owner != null, "tournament_material_owner_missing_" + mode.name());
        MaterialInstance created = owner.createInstance();
        try {
            bindMaterionTournamentTextures(
                mode, created, currentSurfaceTextures(), surfaceSampler());
            created.setParameter("interactionRadius", INTERACTION_RADIUS_M);
            created.setParameter("interactionStrength", INTERACTION_STRENGTH_M);
            created.setDoubleSided(true);
            materionTournamentMaterialInstances.put(mode, created);
            return created;
        } catch (Throwable error) {
            try { engine.destroyMaterialInstance(created); } catch (Throwable ignored) { }
            if (error instanceof RuntimeException) throw (RuntimeException)error;
            throw new IllegalStateException(
                "tournament_material_instance_create_failed_" + mode.name(), error);
        }
    }

    private boolean materionTournamentRecordEligible(ProjectedErrorRenderable renderable) {
        return renderable != null
            && MATERION_TARGET_FAMILY.equals(renderable.family)
            && !renderable.sourceInScene
            && renderable.candidateInScene != null
            && SolumSensusConductor.semanticTier(renderable.candidateInScene)
                == SolumSensusConductor.SemanticTier.MID_HQ;
    }

    private int materionTournamentEligibleActiveRecordCount() {
        int count = 0;
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            if (materionTournamentRecordEligible(renderable)) count++;
        }
        return count;
    }

    private boolean restoreMaterionOwnerClosureRasterState() {
        RenderableManager manager = engine.getRenderableManager();
        boolean restored = true;
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            if (!MATERION_TARGET_FAMILY.equals(renderable.family)) continue;
            try {
                if (renderable.sourceMaterialInstance != null) {
                    restored &= restoreMaterionSourceRasterState(
                        renderable.sourceMaterialInstance);
                }
                if (renderable.formaSourceMaterialInstance != null) {
                    restored &= restoreMaterionSourceRasterState(
                        renderable.formaSourceMaterialInstance);
                }
                int source = manager.getInstance(renderable.sourceEntity);
                if (source == 0) restored = false;
                else manager.setLayerMask(source, 0xFF, 0x01);
                for (MaterialInstance instance
                        : renderable.sourceCandidateMaterialInstances.values()) {
                    restored &= restoreMaterionSourceRasterState(instance);
                }
                for (MaterialInstance instance
                        : renderable.formaCandidateMaterialInstances.values()) {
                    restored &= restoreMaterionSourceRasterState(instance);
                }
                for (int entity : renderable.candidateEntities.values()) {
                    int renderableInstance = manager.getInstance(entity);
                    if (renderableInstance == 0) restored = false;
                    else manager.setLayerMask(renderableInstance, 0xFF, 0x01);
                }
            } catch (Throwable ignored) {
                restored = false;
            }
        }
        if (restored) {
            materionTournamentDoubleSidedActual = true;
            materionTournamentCullingModeActual = "NONE";
            materionTournamentTargetVisibleActual = true;
        }
        return restored;
    }

    private static boolean restoreMaterionSourceRasterState(MaterialInstance instance) {
        if (instance == null) return false;
        instance.setDoubleSided(true);
        instance.setCullingMode(Material.CullingMode.NONE);
        return instance.isDoubleSided()
            && instance.getCullingMode() == Material.CullingMode.NONE;
    }

    public boolean isMaterionFormaExactActual() {
        return materionReadback.actual;
    }

    public String getMaterionFormaReadbackJson() {
        refreshMaterionEffectiveReadback();
        JSONObject root;
        try {
            root = new JSONObject(materionReadback.toJson());
        } catch (JSONException error) {
            // RuntimeReadback owns a deterministic generated JSON payload. If that contract is
            // ever broken, omit the debug extension so the profile rejects B and SOURCE remains.
            return materionReadback.toJson();
        }
        if (materionAnalysis == null) return root.toString();
        SolumMaterionFormaV1.MaterialTruth source = materionAnalysis.target();
        SolumMaterionFormaV1.Candidate candidate = materionAnalysis.candidate(
            FORMA_EXACT_PACKED_SPECULAR_CANDIDATE);
        try {
            root.put("materialClass", "OPAQUE_SOLID_TWO_SIDED_SUBSURFACE_OR_LIT");
            root.put("configuredCandidateId", FORMA_EXACT_PACKED_SPECULAR_CANDIDATE);
            root.put("compiledVariant", 39);
            root.put("instructionProxyMethod",
                "SPIRV_VARIANT_39_EXECUTABLE_FUNCTION_OPCODE_COUNT");
            root.put("featuresBefore", new JSONArray()
                .put("BASE_COLOR_AO_SAMPLE").put("NORMAL_SAMPLE")
                .put("INDEPENDENT_SPECULAR_SAMPLE").put("DIRECT_LIGHT")
                .put("IBL").put("FOG").put("SHADOW_RECEIVE"));
            root.put("featuresAfter", new JSONArray()
                .put("BASE_COLOR_AO_SAMPLE").put("PACKED_NORMAL_SPECULAR_SAMPLE")
                .put("DIRECT_LIGHT").put("IBL").put("FOG")
                .put("SHADOW_RECEIVE"));
            if (source != null) {
                root.put("textureSamplesBefore", source.cost.sourceTextureSamples);
                root.put("compiledImageSamplesBefore", source.cost.compiledImageSamples);
                root.put("instructionProxyBefore", source.cost.compiledInstructionCount);
                root.put("costSource", materionCostJson(source.cost));
            }
            if (candidate != null) {
                root.put("textureSamplesAfter", candidate.cost.sourceTextureSamples);
                root.put("compiledImageSamplesAfter", candidate.cost.compiledImageSamples);
                root.put("instructionProxyAfter", candidate.cost.compiledInstructionCount);
                root.put("exact", candidate.kind
                    == SolumMaterionFormaV1.CandidateKind.EXACT
                    && candidate.error.exact());
                root.put("validity", candidate.validityDomain);
                root.put("validityReadback", candidate.validityFailure(source));
                root.put("errorVector", new JSONObject()
                    .put("visual", candidate.error.visual)
                    .put("silhouette", candidate.error.silhouette)
                    .put("coverage", candidate.error.coverage)
                    .put("motion", candidate.error.motion));
                root.put("costCandidate", materionCostJson(candidate.cost));
            }
        } catch (Throwable error) {
            try { root.put("debugExtensionError", safe(error)); }
            catch (Throwable ignored) { }
        }
        return root.toString();
    }

    private static JSONObject materionCostJson(SolumMaterionFormaV1.CostVector cost)
            throws JSONException {
        JSONObject row = new JSONObject();
        row.put("triangles", cost.triangles);
        row.put("projectedCoverageProxy", cost.projectedCoverageProxy);
        row.put("overlapProxy", cost.overlapProxy);
        row.put("sourceTextureSamples", cost.sourceTextureSamples);
        row.put("compiledImageSamples", cost.compiledImageSamples);
        row.put("compiledInstructionCount", cost.compiledInstructionCount);
        row.put("materialInstanceCount", cost.materialInstanceCount);
        row.put("residentBytes", cost.residentBytes);
        row.put("residentBytesConfidence", cost.residentBytesConfidence.name());
        return row;
    }

    private void refreshMaterionEffectiveReadback() {
        if (!materionReadback.actual || materionAnalysis == null) return;
        int effective = materionEffectiveRecordCount();
        materionReadback = new SolumMaterionFormaV1.RuntimeReadback(
            true, true, effective > 0, materionReadback.healthy,
            materionReadback.candidateId, materionReadback.targetMaterialId,
            materionReadback.analyzedMaterials, materionReadback.candidateCount,
            materionReadback.preparedRecords, effective,
            materionReadback.fallbackRecords,
            materionReadback.sourceMaterialInstances,
            materionReadback.candidateMaterialInstances,
            materionReadback.fallbackReason, materionReadback.analysisHash);
        sensusConductor.recordFormaActual(materionReadback);
    }

    private int materionPreparedRecordCount() {
        int count = 0;
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            if (MATERION_TARGET_FAMILY.equals(renderable.family)
                    && renderable.sourceMaterialInstance != null
                    && renderable.formaSourceMaterialInstance != null
                    && renderable.formaCandidateMaterialInstances.size()
                        == renderable.candidateEntities.size()) count++;
        }
        return count;
    }

    private int materionEffectiveRecordCount() {
        int count = 0;
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            if (!MATERION_TARGET_FAMILY.equals(renderable.family)) continue;
            if (renderable.sourceInScene) {
                count++;
                continue;
            }
            if (renderable.candidateInScene != null
                    && SolumSensusConductor.semanticTier(renderable.candidateInScene)
                        == SolumSensusConductor.SemanticTier.MID_HQ) count++;
        }
        return count;
    }

    private int materionSourceMaterialInstanceCount() {
        int count = 0;
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            if (MATERION_TARGET_FAMILY.equals(renderable.family)) {
                count += renderable.sourceCandidateMaterialInstances.size();
            }
        }
        return count;
    }

    private boolean restoreMaterionSourceInstancesVerified() {
        RenderableManager manager = engine.getRenderableManager();
        boolean restored = true;
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            if (!MATERION_TARGET_FAMILY.equals(renderable.family)) continue;
            try {
                int sourceRenderable = manager.getInstance(renderable.sourceEntity);
                if (sourceRenderable != 0 && renderable.sourceMaterialInstance != null) {
                    manager.setMaterialInstanceAt(
                        sourceRenderable, 0, renderable.sourceMaterialInstance);
                    MaterialInstance actualSource = manager.getMaterialInstanceAt(
                        sourceRenderable, 0);
                    if (actualSource == null || actualSource.getNativeObject()
                            != renderable.sourceMaterialInstance.getNativeObject()) {
                        restored = false;
                    }
                } else {
                    restored = false;
                }
            } catch (Throwable ignored) {
                restored = false;
            }
            for (Map.Entry<SolumMeadowProjectedErrorSelector.Representation, Integer>
                    entry : renderable.candidateEntities.entrySet()) {
                try {
                    int instance = manager.getInstance(entry.getValue());
                    MaterialInstance source = renderable.sourceCandidateMaterialInstances.get(
                        entry.getKey());
                    if (instance != 0 && source != null) {
                        manager.setMaterialInstanceAt(instance, 0, source);
                        MaterialInstance actual = manager.getMaterialInstanceAt(instance, 0);
                        if (actual == null
                                || actual.getNativeObject() != source.getNativeObject()) {
                            restored = false;
                        }
                    } else {
                        restored = false;
                    }
                } catch (Throwable ignored) {
                    restored = false;
                }
            }
        }
        return restored;
    }

    private void publishCardinalResidents() {
        require(cardinalManager != null, "cardinal_manager_missing");
        int count = 0;
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            count += 1 + renderable.candidateEntities.size();
        }
        ByteBuffer payload = ByteBuffer.allocateDirect(
            count * CardinalManager.RESIDENT_RECORD_BYTES).order(ByteOrder.nativeOrder());
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            int chunkId = renderable.selectorIndex + 1;
            CardinalManager.putResident(payload, chunkId, renderable.sourceEntity,
                CardinalManager.REPRESENTATION_SOURCE, CardinalManager.MATERIAL_SOURCE);
            for (Map.Entry<SolumMeadowProjectedErrorSelector.Representation, Integer> entry
                    : renderable.candidateEntities.entrySet()) {
                int representation = nativeSemanticTier(entry.getKey());
                CardinalManager.putResident(payload, chunkId, entry.getValue(),
                    representation, nativeMaterialVariant(representation));
            }
        }
        payload.flip();
        require(cardinalManager.publishResidents(payload, count, true),
            "cardinal_resident_publish_failed");
        cardinalResidentsPublished = true;
        cardinalDecisionFingerprints = new long[projectedErrorRenderables.size()];
        cardinalDecisionPayload = ByteBuffer.allocateDirect(
            projectedErrorRenderables.size() * CardinalManager.DECISION_RECORD_BYTES)
            .order(ByteOrder.nativeOrder());
    }

    private void publishCardinalDecisions(boolean replace) {
        if (unifiedCardinalExternalOwner
                || !cardinalResidentsPublished || projectedErrorSelector == null) return;
        List<SolumMeadowProjectedErrorSelector.Group> groups =
            projectedErrorSelector.groups();
        long nextRevision = cardinalDecisionRevision + 1L;
        int changed = 0;
        long[] fingerprints = new long[projectedErrorRenderables.size()];
        for (int index = 0; index < projectedErrorRenderables.size(); index++) {
            fingerprints[index] = cardinalDecisionFingerprint(
                projectedErrorRenderables.get(index), groups.get(
                    projectedErrorRenderables.get(index).selectorIndex));
            if (replace || fingerprints[index] != cardinalDecisionFingerprints[index]) changed++;
        }
        if (changed == 0) return;
        require(cardinalDecisionPayload != null
                && cardinalDecisionPayload.capacity() >=
                    changed * CardinalManager.DECISION_RECORD_BYTES,
            "cardinal_decision_payload_missing");
        ByteBuffer payload = cardinalDecisionPayload;
        payload.clear();
        payload.limit(changed * CardinalManager.DECISION_RECORD_BYTES);
        for (int index = 0; index < projectedErrorRenderables.size(); index++) {
            if (!replace && fingerprints[index] == cardinalDecisionFingerprints[index]) continue;
            ProjectedErrorRenderable renderable = projectedErrorRenderables.get(index);
            SolumMeadowProjectedErrorSelector.Group group = groups.get(renderable.selectorIndex);
            putCardinalDecision(payload, renderable, group, nextRevision);
        }
        payload.flip();
        require(cardinalManager.publishDecisions(payload, changed, nextRevision, replace),
            "cardinal_decision_publish_failed");
        cardinalDecisionRevision = nextRevision;
        cardinalDecisionFingerprints = fingerprints;
        cardinalNativeStatus = "DECISION_GENERATION_PUBLISHED";
    }

    private void putCardinalDecision(ByteBuffer payload,
            ProjectedErrorRenderable renderable,
            SolumMeadowProjectedErrorSelector.Group group, long decisionRevision) {
        boolean contentEnabled = renderable.flower
            ? diagnosticFlowersVisible : diagnosticGrassVisible;
        boolean hidden = !contentEnabled
            || !projectedErrorSelector.renderVisible(renderable.selectorIndex);
        SolumMeadowProjectedErrorSelector.Representation selected =
            renderable.candidateInScene;
        int selectedRepresentation = hidden ? CardinalManager.REPRESENTATION_SKIP
            : renderable.sourceInScene ? CardinalManager.REPRESENTATION_SOURCE
            : nativeSemanticTier(selected);
        int source = renderable.sourceEntity;
        int midHq = representativeEntity(renderable,
            CardinalManager.REPRESENTATION_MID_HQ, selected);
        int mid = representativeEntity(renderable,
            CardinalManager.REPRESENTATION_MID, selected);
        int far = representativeEntity(renderable,
            CardinalManager.REPRESENTATION_FAR, selected);
        int selectedEntity = hidden ? 0 : renderable.sourceInScene ? source
            : renderable.candidateEntities.get(selected);
        int material = selectedRepresentation == CardinalManager.REPRESENTATION_FAR
            ? CardinalManager.MATERIAL_FAR
            : selectedRepresentation == CardinalManager.REPRESENTATION_MID
                ? CardinalManager.MATERIAL_MID
                : selectedRepresentation == CardinalManager.REPRESENTATION_MID_HQ
                    ? CardinalManager.MATERIAL_MID_HQ
                    : CardinalManager.MATERIAL_SOURCE;
        int visibility = hidden
            ? CardinalManager.VISIBILITY_PROVEN_OUTSIDE_FRUSTUM
            : CardinalManager.VISIBILITY_RENDER;
        SolumMeadowProjectedErrorSelector.SourceReason reason =
            projectedErrorSelector.sourceReason(renderable.selectorIndex);
        int flags = reason == SolumMeadowProjectedErrorSelector.SourceReason.INTERACTION
            ? CardinalManager.FLAG_INTERACTION_SAFE : 0;
        if (reason == SolumMeadowProjectedErrorSelector.SourceReason.IMPORTANCE
                || reason == SolumMeadowProjectedErrorSelector.SourceReason.SILHOUETTE) {
            flags |= CardinalManager.FLAG_IMPORTANT;
        }
        // All current precompiled meadow variants have no time-driven vertex displacement.
        // Character interaction is part of validityRevision, so a changed interaction input
        // invalidates Structure history before presentation.
        flags |= CardinalManager.FLAG_STRUCTURE_STATIC_SAFE;
        long validityRevision = cardinalValidityRevision();
        int sourceTriangles = group.logicalInstances * group.sourceTrianglesPerInstance;
        int selectedTriangles = hidden ? 0 : renderable.sourceInScene ? sourceTriangles
            : group.logicalInstances * selectedTrianglesPerInstance(group, selected);
        CardinalManager.putDecision(payload, renderable.selectorIndex + 1,
            source, midHq, mid, far, selectedEntity, selectedRepresentation, material,
            visibility, flags, validityRevision, decisionRevision, group.importanceScale,
            group.centerX, group.centerY, group.centerZ,
            group.halfExtentX, group.halfExtentY, group.halfExtentZ,
            0, sourceTriangles, selectedTriangles);
    }

    private int representativeEntity(ProjectedErrorRenderable renderable,
            int requestedTier, SolumMeadowProjectedErrorSelector.Representation selected) {
        if (selected != null && nativeSemanticTier(selected) == requestedTier) {
            return renderable.candidateEntities.get(selected);
        }
        for (Map.Entry<SolumMeadowProjectedErrorSelector.Representation, Integer> entry
                : renderable.candidateEntities.entrySet()) {
            if (nativeSemanticTier(entry.getKey()) == requestedTier) return entry.getValue();
        }
        return 0;
    }

    private static int nativeSemanticTier(
            SolumMeadowProjectedErrorSelector.Representation representation) {
        SolumSensusConductor.SemanticTier tier =
            SolumSensusConductor.semanticTier(representation);
        if (tier == SolumSensusConductor.SemanticTier.MID_HQ) {
            return CardinalManager.REPRESENTATION_MID_HQ;
        }
        if (tier == SolumSensusConductor.SemanticTier.MID) {
            return CardinalManager.REPRESENTATION_MID;
        }
        if (tier == SolumSensusConductor.SemanticTier.FAR) {
            return CardinalManager.REPRESENTATION_FAR;
        }
        return CardinalManager.REPRESENTATION_SOURCE;
    }

    private static int nativeMaterialVariant(int representation) {
        if (representation == CardinalManager.REPRESENTATION_MID_HQ) {
            return CardinalManager.MATERIAL_MID_HQ;
        }
        if (representation == CardinalManager.REPRESENTATION_MID) {
            return CardinalManager.MATERIAL_MID;
        }
        if (representation == CardinalManager.REPRESENTATION_FAR) {
            return CardinalManager.MATERIAL_FAR;
        }
        return CardinalManager.MATERIAL_SOURCE;
    }

    private static int selectedTrianglesPerInstance(
            SolumMeadowProjectedErrorSelector.Group group,
            SolumMeadowProjectedErrorSelector.Representation representation) {
        if (representation == null) return group.sourceTrianglesPerInstance;
        for (SolumMeadowProjectedErrorSelector.Candidate candidate : group.candidates) {
            if (candidate.representation == representation) return candidate.trianglesPerInstance;
        }
        return group.sourceTrianglesPerInstance;
    }

    private long cardinalValidityRevision() {
        long hash = 0xcbf29ce484222325L;
        hash = (hash ^ sensusGeometryRevision) * 0x100000001b3L;
        hash = (hash ^ sensusRepresentationRevision) * 0x100000001b3L;
        hash = (hash ^ sensusMaterialRevision) * 0x100000001b3L;
        return (hash ^ sensusInteractionRevision) * 0x100000001b3L;
    }

    private long cardinalDecisionFingerprint(ProjectedErrorRenderable renderable,
            SolumMeadowProjectedErrorSelector.Group group) {
        long hash = cardinalValidityRevision();
        hash = (hash ^ renderable.selectorIndex) * 0x100000001b3L;
        hash = (hash ^ (renderable.sourceInScene ? 1L : 0L)) * 0x100000001b3L;
        hash = (hash ^ (renderable.candidateInScene == null
            ? -1L : renderable.candidateInScene.ordinal())) * 0x100000001b3L;
        hash = (hash ^ (projectedErrorSelector.renderVisible(renderable.selectorIndex)
            ? 1L : 0L)) * 0x100000001b3L;
        return (hash ^ group.logicalInstances) * 0x100000001b3L;
    }

    private void applyProjectedErrorMembership() {
        if (projectedErrorSelector == null) return;
        long applyStartedNs = System.nanoTime();
        long frameAddNanos = 0L;
        long frameRemoveNanos = 0L;
        long frameAddMaxNanos = 0L;
        long frameRemoveMaxNanos = 0L;
        boolean projectedActual = projectedErrorProofReady
            && projectedErrorSelector.actualMode()
                == SolumMeadowProjectedErrorSelector.Mode
                    .MEADOW_REP_PROJECTED_ERROR_V1;
        projectedErrorForceMidDiagnosticActual =
            projectedErrorForceMidDiagnosticRequested && projectedActual;
        int forcedGroups = 0;
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            boolean contentEnabled = renderable.flower
                ? diagnosticFlowersVisible : diagnosticGrassVisible;
            SolumMeadowProjectedErrorSelector.Representation selected = null;
            if (projectedActual && contentEnabled) {
                selected = projectedErrorForceMidDiagnosticActual
                    ? SolumMeadowProjectedErrorSelector.Representation.CURRENT_MID_V1
                    : projectedErrorSelector.tier(renderable.selectorIndex)
                        == SolumMeadowProjectedErrorSelector.Tier.MID_CLUSTER
                        ? projectedErrorSelector.selectedRepresentation(
                            renderable.selectorIndex) : null;
                if (!renderable.candidateEntities.containsKey(selected)) selected = null;
            }
            if (projectedErrorForceMidDiagnosticActual && selected != null) forcedGroups++;
            boolean source = contentEnabled && selected == null;
            boolean transitionNeeded = renderable.sourceInScene != source
                || renderable.candidateInScene != selected;
            if (!transitionNeeded) continue;
            // Visibility is not representation membership. Cosmoforge changes only the native
            // decision visibility/selected handle; SOURCE/MID ownership stays fixed for A/B.
            boolean requiredNow = !projectedActual || source
                || contentEnabled && !renderable.sourceInScene
                    && renderable.candidateInScene == null;
            SolumSensusConductor.Admission admission = requiredNow
                ? SolumSensusConductor.Admission.REQUIRED_NOW
                : SolumSensusConductor.Admission.REFINABLE;
            if (!sensusConductor.admitTransition(admission)) continue;

            // R23 residency invariant: every prewarmed SOURCE/MID_HQ/MID/FAR entity remains in
            // Filament Scene.  Only this logical decision changes; the native Cardinal executor
            // removes all unselected residents before RenderableSoa / command generation.
            renderable.sourceInScene = source;
            renderable.candidateInScene = selected;
        }
        publishCardinalDecisions(false);
        projectedErrorForceMidGroupsInScene = forcedGroups;
        projectedErrorMembershipHash = computeProjectedErrorMembershipHash();
        projectedErrorLastSceneAddNanos = frameAddNanos;
        projectedErrorLastSceneRemoveNanos = frameRemoveNanos;
        projectedErrorLastSceneAddMaxNanos = frameAddMaxNanos;
        projectedErrorLastSceneRemoveMaxNanos = frameRemoveMaxNanos;
        projectedErrorLastMembershipApplyNanos = Math.max(
            0L, System.nanoTime() - applyStartedNs);
        projectedErrorMembershipApplyCalls++;
        projectedErrorMembershipApplyNanos += projectedErrorLastMembershipApplyNanos;
    }

    private long computeProjectedErrorMembershipHash() {
        long hash = 0xcbf29ce484222325L;
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            hash ^= renderable.selectorIndex;
            hash *= 0x100000001b3L;
            hash ^= renderable.sourceInScene ? 1L : 0L;
            hash *= 0x100000001b3L;
            hash ^= renderable.candidateInScene == null
                ? -1L : renderable.candidateInScene.ordinal();
            hash *= 0x100000001b3L;
        }
        return hash;
    }

    /** Actual post-admission Scene membership; selector intent is not execution evidence. */
    private void recordSensusActualMembership() {
        if (projectedErrorSelector == null) return;
        long source = 0L;
        long midHq = 0L;
        long mid = 0L;
        long far = 0L;
        int visibilitySkip = 0;
        long materialTiers = 0L;
        long frustumRemoved = 0L;
        long representationRemoved = 0L;
        long finalSubmitted = 0L;
        List<SolumMeadowProjectedErrorSelector.Group> groups =
            projectedErrorSelector.groups();
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            boolean contentVisible = renderable.flower
                ? diagnosticFlowersVisible : diagnosticGrassVisible;
            if (!contentVisible) continue;
            SolumMeadowProjectedErrorSelector.Group group =
                groups.get(renderable.selectorIndex);
            long before = (long)group.logicalInstances
                * group.sourceTrianglesPerInstance;
            if (!projectedErrorSelector.renderVisible(renderable.selectorIndex)) {
                visibilitySkip++;
                frustumRemoved += before;
                continue;
            }
            if (renderable.sourceInScene) {
                source++;
                finalSubmitted += before;
                continue;
            }
            SolumMeadowProjectedErrorSelector.Representation selected =
                renderable.candidateInScene;
            if (selected == null) {
                // Fail visible: a missing representation selection renders SOURCE.
                source++;
                finalSubmitted += before;
                continue;
            }
            SolumSensusConductor.SemanticTier tier =
                SolumSensusConductor.semanticTier(selected);
            if (tier == SolumSensusConductor.SemanticTier.MID_HQ) midHq++;
            else if (tier == SolumSensusConductor.SemanticTier.MID) mid++;
            else if (tier == SolumSensusConductor.SemanticTier.FAR) far++;
            ProjectedErrorRepresentationContract contract =
                projectedErrorFamilies.get(group.family).representations.get(selected);
            long after = (long)group.logicalInstances * contract.trianglesPerInstance;
            finalSubmitted += after;
            representationRemoved += Math.max(0L, before - after);
            if (tier == SolumSensusConductor.SemanticTier.MID
                    || tier == SolumSensusConductor.SemanticTier.FAR) {
                materialTiers++;
            }
        }
        sensusConductor.recordActualSelection(
            source, midHq, mid, far, visibilitySkip, materialTiers,
            frustumRemoved, representationRemoved, finalSubmitted);
    }

    /** On-demand proof of the entities/resources actually installed in the Filament Scene. */
    private JSONArray buildSensusActualChunkBindings() {
        JSONArray rows = new JSONArray();
        if (projectedErrorSelector == null) return rows;
        List<SolumMeadowProjectedErrorSelector.Group> groups =
            projectedErrorSelector.groups();
        for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
            SolumMeadowProjectedErrorSelector.Group group =
                groups.get(renderable.selectorIndex);
            SolumMeadowProjectedErrorSelector.Representation selected =
                renderable.candidateInScene;
            boolean contentEnabled = renderable.flower
                ? diagnosticFlowersVisible : diagnosticGrassVisible;
            boolean hidden = !contentEnabled
                || !projectedErrorSelector.renderVisible(renderable.selectorIndex);
            ProjectedErrorRepresentationContract contract = selected == null
                ? null : projectedErrorFamilies.get(group.family)
                    .representations.get(selected);
            long before = (long)group.logicalInstances
                * group.sourceTrianglesPerInstance;
            long after = hidden ? 0L : renderable.sourceInScene ? before
                : (long)group.logicalInstances * contract.trianglesPerInstance;
            JSONObject row = new JSONObject();
            try {
                int actualEntity = hidden ? 0 : renderable.sourceInScene
                    ? renderable.sourceEntity : renderable.candidateEntities.get(selected);
                int actualRenderable = actualEntity == 0 ? 0
                    : engine.getRenderableManager().getInstance(actualEntity);
                MaterialInstance actualMaterial = actualRenderable == 0 ? null
                    : engine.getRenderableManager().getMaterialInstanceAt(
                        actualRenderable, 0);
                boolean formaExactActual = false;
                String actualMaterialPackage = hidden ? "NONE"
                    : renderable.sourceInScene
                        ? renderable.sourceMaterialPackage
                        : sensusMaterialPackageId(selected, renderable.flower);
                int actualMaterialHandle = hidden ? 0
                    : renderable.sourceInScene ? renderable.sourceMaterialHandle
                    : renderable.candidateMaterialHandles.get(selected);
                if (!hidden && materionReadback.actual
                        && MATERION_TARGET_FAMILY.equals(renderable.family)) {
                    MaterialInstance expectedForma = renderable.sourceInScene
                        ? renderable.formaSourceMaterialInstance
                        : SolumSensusConductor.semanticTier(selected)
                            == SolumSensusConductor.SemanticTier.MID_HQ
                                ? renderable.formaCandidateMaterialInstances.get(selected)
                                : null;
                    formaExactActual = expectedForma != null && actualMaterial != null
                        && actualMaterial.getNativeObject()
                            == expectedForma.getNativeObject();
                    if (formaExactActual) {
                        actualMaterialPackage = renderable.sourceInScene
                            ? FORMA_PACKED_SOURCE_OPAQUE_V1_MATERIAL
                            : FORMA_PACKED_MID_HQ_OPAQUE_V1_MATERIAL;
                        actualMaterialHandle = System.identityHashCode(
                            renderable.sourceInScene
                                ? formaPackedSourceOpaqueMaterial
                                : formaPackedMidHqOpaqueMaterial);
                    }
                }
                row.put("chunkId", group.id);
                row.put("family", group.family);
                row.put("selectedRepresentation", hidden ? "HIDDEN"
                    : renderable.sourceInScene ? "SOURCE" : selected.name());
                row.put("semanticTier", hidden ? "FRUSTUM_SKIPPED"
                    : renderable.sourceInScene ? "SOURCE"
                    : SolumSensusConductor.semanticTier(selected).name());
                row.put("actualEntityId", actualEntity);
                row.put("actualGeometryId", hidden ? "NONE"
                    : renderable.sourceInScene ? renderable.sourceGeometryId
                    : contract.geometryName);
                row.put("actualMaterialPackage", actualMaterialPackage);
                row.put("actualMaterialHandle", actualMaterialHandle);
                row.put("actualMaterialInstanceHandle", actualMaterial == null
                    ? 0L : actualMaterial.getNativeObject());
                row.put("formaExactActual", formaExactActual);
                row.put("coverageMode", hidden ? "NONE"
                    : contract == null
                        ? renderable.flower ? "THIN_CUTOUT" : "OPAQUE_SOLID"
                        : contract.metadata.coverageStrategy.name());
                row.put("twoSidedPolicy", hidden ? "NONE"
                    : contract == null ? "SOURCE_TWO_SIDED"
                    : contract.metadata.thinSurfacePolicy.name());
                row.put("visibilityState", hidden ? "PROVEN_OUTSIDE_FRUSTUM"
                    : "VISIBLE_OR_CONSERVATIVE_UNCERTAIN");
                row.put("reason", projectedErrorSelector.sourceReason(
                    renderable.selectorIndex).name());
                row.put("workBefore", before);
                row.put("workAfter", after);
                row.put("workRemoved", before - after);
            } catch (Throwable error) {
                try { row.put("bindingError", safe(error)); }
                catch (Throwable ignored) { }
            }
            rows.put(row);
        }
        return rows;
    }

    private static String sensusMaterialPackageId(
            SolumMeadowProjectedErrorSelector.Representation representation,
            boolean flower) {
        SolumSensusConductor.SemanticTier tier =
            SolumSensusConductor.semanticTier(representation);
        if (tier == SolumSensusConductor.SemanticTier.MID_HQ) {
            return flower ? SENSUS_MID_HQ_MASKED_INSTANCE_V1_MATERIAL
                : SENSUS_MID_HQ_OPAQUE_INSTANCE_V1_MATERIAL;
        }
        if (tier == SolumSensusConductor.SemanticTier.FAR) {
            return flower ? SENSUS_FAR_MASKED_INSTANCE_V1_MATERIAL
                : SENSUS_FAR_OPAQUE_INSTANCE_V1_MATERIAL;
        }
        return flower ? SENSUS_MID_MASKED_INSTANCE_V1_MATERIAL
            : SENSUS_MID_OPAQUE_INSTANCE_V1_MATERIAL;
    }

    /** On-demand snapshot created at the freeze boundary, never on the measured render path. */
    private String buildProjectedErrorMembershipSnapshotJson() {
        JSONObject root = new JSONObject();
        JSONArray rows = new JSONArray();
        try {
            String materialFingerprint = getDiagnosticMaterialHandleFingerprint();
            List<SolumMeadowProjectedErrorSelector.Group> groups =
                projectedErrorSelector.groups();
            for (ProjectedErrorRenderable renderable : projectedErrorRenderables) {
                SolumMeadowProjectedErrorSelector.Group group =
                    groups.get(renderable.selectorIndex);
                JSONObject row = new JSONObject();
                row.put("chunkId", group.id);
                row.put("family", group.family);
                row.put("selected", renderable.sourceInScene ? "SOURCE"
                    : renderable.candidateInScene == null ? "HIDDEN"
                    : renderable.candidateInScene.name());
                row.put("renderVisible",
                    projectedErrorSelector.renderVisible(renderable.selectorIndex));
                row.put("sourceEntityId", renderable.sourceEntity);
                row.put("candidateEntityId", renderable.candidateInScene == null
                    ? 0 : renderable.candidateEntities.get(renderable.candidateInScene));
                row.put("sourceInScene", renderable.sourceInScene);
                row.put("candidateInScene", renderable.candidateInScene != null);
                row.put("materialFingerprint", materialFingerprint);
                row.put("instanceCount", group.logicalInstances);
                row.put("sourceTrianglesPerInstance",
                    group.sourceTrianglesPerInstance);
                int candidateTriangles = 0;
                if (renderable.candidateInScene != null) {
                    for (SolumMeadowProjectedErrorSelector.Candidate candidate
                            : group.candidates) {
                        if (candidate.representation == renderable.candidateInScene) {
                            candidateTriangles = candidate.trianglesPerInstance;
                            break;
                        }
                    }
                }
                row.put("actualTrianglesPerInstance",
                    renderable.sourceInScene
                        ? group.sourceTrianglesPerInstance : candidateTriangles);
                rows.put(row);
            }
            root.put("schema", "solum.sensus_frozen_membership/v1");
            root.put("chunkCount", rows.length());
            root.put("membershipSetHash", String.format(
                Locale.US, "%016x", projectedErrorMembershipHash));
            root.put("chunks", rows);
        } catch (Throwable error) {
            try {
                root.put("status", "SNAPSHOT_FAILED_" + safe(error));
            } catch (Throwable ignored) { }
        }
        return root.toString();
    }

    private void createNativeInstanceChunks(
            Material materialOwner,
            VertexBuffer vertices,
            IndexBuffer indices,
            Box staticBox,
            Box interactionBox,
            byte[] transforms,
            int baseInstance,
            int count,
            float interactionRadius,
            float interactionStrength,
            boolean flower,
            boolean opaqueCoverageSafe,
            boolean castShadows) {
        createNativeInstanceChunks(
            materialOwner, vertices, indices, staticBox, interactionBox,
            transforms, baseInstance, count, interactionRadius, interactionStrength,
            flower, opaqueCoverageSafe, castShadows, null, null, null, null, null);
    }

    private void createNativeInstanceChunks(
            Material materialOwner,
            VertexBuffer vertices,
            IndexBuffer indices,
            Box staticBox,
            Box interactionBox,
            byte[] transforms,
            int baseInstance,
            int count,
            float interactionRadius,
            float interactionStrength,
            boolean flower,
            boolean opaqueCoverageSafe,
            boolean castShadows,
            ProjectedErrorFamilyContract projectedContract,
            float[] sourceGeometryMinimum,
            float[] sourceGeometryMaximum,
            GeometryBuffers aetherGeometry,
            GeometryBuffers[] hybridClusterGeometries) {
        require(nativeInstanceBufferBackendActive,
            "native_instance_buffer_backend_inactive");
        require(materialOwner != null, "native_instance_material_missing");
        SurfaceTextures surface = currentSurfaceTextures();
        require(surface != null, "native_instance_surface_missing");
        TextureSampler sampler = surfaceSampler();
        int consumed = 0;
        while (consumed < count) {
            int chunkCount = Math.min(
                NATIVE_INSTANCE_BUFFER_GROUP_LIMIT, count - consumed);
            int chunkBase = baseInstance + consumed;
            MaterialInstance instance = null;
            Object instanceBuffer = null;
            int entity = 0;
            try {
                instance = materialOwner.createInstance();
                bindNativeInstanceSurfaceTextures(instance, surface, sampler);
                instance.setParameter("interactionRadius", interactionRadius);
                instance.setParameter("interactionStrength", interactionStrength);
                if (!opaqueCoverageSafe) instance.setMaskThreshold(MASK_THRESHOLD);
                instance.setDoubleSided(true);

                FloatBuffer matrices = SolumAffineInstanceTransformCodec
                    .toFilamentColumnMajor(transforms, chunkBase, chunkCount);
                instanceBuffer = instanceBufferBridge.create(
                    engine, matrices, chunkCount);
                RenderableManager.Builder builder = new RenderableManager.Builder(1)
                    .geometry(0, RenderableManager.PrimitiveType.TRIANGLES, vertices, indices)
                    .material(0, instance)
                    .boundingBox(staticBox);
                instanceBufferBridge.attach(builder, chunkCount, instanceBuffer);
                entity = EntityManager.get().create();
                builder.culling(true)
                    .castShadows(castShadows)
                    .receiveShadows(true)
                    .screenSpaceContactShadows(false)
                    .layerMask(0xff, 0x01)
                    .priority(4)
                    .build(engine, entity);
                scene.addEntity(entity);
                entities.add(entity);
                if (flower) flowerEntities.add(entity); else grassEntities.add(entity);
                tileMaterials.add(instance);
                sourceMaterialOwners.add(materialOwner);
                nativeInstanceBuffers.add(instanceBuffer);
                diagnosticBindings.add(new DiagnosticMaterialBinding(
                    null, interactionRadius, interactionStrength,
                    (float)chunkBase, opaqueCoverageSafe,
                    Math.max(0, indices.getIndexCount() / 3)));
                staticBounds.add(staticBox);
                interactionBounds.add(interactionBox);
                if (aetherGeometry != null) {
                    int fieldEntity = createAetherValueProofEntity(
                        aetherGeometry, hybridClusterGeometries,
                        instanceBuffer, chunkCount, staticBox,
                        flower, opaqueCoverageSafe, castShadows,
                        interactionRadius, interactionStrength,
                        entity, instance, Math.max(0, indices.getIndexCount() / 3),
                        SolumAffineInstanceTransformCodec.maximumLinearScale(
                            transforms, chunkBase, chunkCount));
                    int ordinal = unifiedFieldWorkUnits.size();
                    unifiedFieldWorkUnits.add(new SolumCanonicalWorkUnitV1(
                        0x0100000000000000L | (long)(ordinal + 1),
                        SolumCanonicalWorkUnitV1.Domain.VEGETATION,
                        entity, fieldEntity,
                        Math.max(0, indices.getIndexCount() / 3 * chunkCount),
                        Math.max(0, aetherGeometry.primitiveCount * chunkCount),
                        false, false,
                        opaqueCoverageSafe ? "OPAQUE" : "MASKED",
                        "SOURCE_DERIVED_VEGETATION_FIELD_V1", 1L,
                        staticBox));
                }
                knownUploadBytes += (long)chunkCount * 16L * Float.BYTES;
                activeLogicalPayloadBytes += (long)chunkCount * 16L * Float.BYTES;
                if (projectedContract != null && projectedErrorSelector != null) {
                    createProjectedErrorChunk(
                        projectedContract,
                        materialOwner,
                        staticBox,
                        transforms,
                        chunkBase,
                        chunkCount,
                        interactionRadius,
                        interactionStrength,
                        flower,
                        opaqueCoverageSafe,
                        castShadows,
                        entity,
                        sourceGeometryMinimum,
                        sourceGeometryMaximum);
                }
            } catch (Throwable error) {
                if (entity != 0) {
                    try { scene.removeEntity(entity); } catch (Throwable ignored) { }
                    try { engine.getRenderableManager().destroy(entity); }
                    catch (Throwable ignored) { }
                    try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
                }
                if (instanceBuffer != null) {
                    try { instanceBufferBridge.destroy(engine, instanceBuffer); }
                    catch (Throwable ignored) { }
                }
                if (instance != null) {
                    try { engine.destroyMaterialInstance(instance); }
                    catch (Throwable ignored) { }
                }
                throw new IllegalStateException(
                    "native_instance_chunk_create_failed_" + chunkBase + "_" + chunkCount,
                    error);
            }
            consumed += chunkCount;
        }
        require(consumed == count, "native_instance_chunk_total");
    }

    private int createAetherValueProofEntity(
            GeometryBuffers geometry,
            GeometryBuffers[] clusterGeometries,
            Object instanceBuffer,
            int instanceCount,
            Box bounds,
            boolean flower,
            boolean opaqueCoverageSafe,
            boolean castShadows,
            float interactionRadius,
            float interactionStrength,
            int sourceEntity,
            MaterialInstance exactSourceMaterial,
            int sourcePrimitivesPerInstance,
            float maximumUniformScale) {
        require(geometry != null && instanceBuffer != null,
            "aether_entity_dependencies");
        require(sourceEntity != 0 && exactSourceMaterial != null,
            "aether_exact_source_dependencies");
        MaterialInstance materialInstance = aetherFieldMaterialInstance(
            opaqueCoverageSafe, interactionRadius, interactionStrength);
        MaterialInstance compactMaterialInstance = fieldCompactMaterialInstance(
            opaqueCoverageSafe, interactionRadius, interactionStrength,
            geometry.normalVariance);
        require(materialInstance != null, "aether_material_instance_missing");
        require(compactMaterialInstance != null,
            "field_compact_material_instance_missing");
        int entity = EntityManager.get().create();
        try {
            RenderableManager.Builder builder = new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES,
                    geometry.vertices, geometry.indices)
                .material(0, materialInstance)
                .boundingBox(bounds);
            instanceBufferBridge.attach(builder, instanceCount, instanceBuffer);
            builder.culling(true)
                .castShadows(castShadows)
                .receiveShadows(true)
                .screenSpaceContactShadows(false)
                .layerMask(0xff, 0x00)
                .priority(4)
                .build(engine, entity);
            scene.addEntity(entity);
            if (flower) aetherFlowerEntities.add(entity);
            else aetherGrassEntities.add(entity);
            fieldAppearanceBindings.add(new FieldAppearanceBinding(
                entity, sourceEntity, materialInstance, compactMaterialInstance,
                exactSourceMaterial,
                interactionRadius, interactionStrength,
                flower, opaqueCoverageSafe, instanceCount,
                geometry.primitiveCount, sourcePrimitivesPerInstance,
                bounds, geometry.maximumApproximationErrorMeters,
                maximumUniformScale, geometry, clusterGeometries));
            aetherPrimitiveCount += (long)geometry.primitiveCount * instanceCount;
            return entity;
        } catch (Throwable error) {
            try { engine.getRenderableManager().destroy(entity); }
            catch (Throwable ignored) { }
            try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
            throw new IllegalStateException("aether_entity_create_failed", error);
        }
    }

    private void createTiles(JSONArray rows, byte[] instanceTransforms) throws JSONException {
        require(rows.length() == EXPECTED_TILES, "tile_rows");
        TextureSampler transformSampler = new TextureSampler(
            TextureSampler.MinFilter.NEAREST,
            TextureSampler.MagFilter.NEAREST,
            TextureSampler.WrapMode.CLAMP_TO_EDGE);
        TextureSampler surfaceSampler = surfaceSampler();
        SurfaceTextures surface = currentSurfaceTextures();
        require(surface != null, "surface_textures_missing");
        int accumulated = 0;
        for (int index = 0; index < rows.length(); index++) {
            JSONObject row = rows.getJSONObject(index);
            int baseInstance = row.getInt("baseInstance");
            int count = row.getInt("instanceCount");
            require(baseInstance == accumulated, "tile_base_" + index);
            require(count > 0 && count <= 32_767, "tile_count_" + index);
            accumulated += count;
            float[] boundsMin = vec3(row.getJSONArray("boundsMin"), "bounds_min_" + index);
            float[] boundsMax = vec3(row.getJSONArray("boundsMax"), "bounds_max_" + index);
            for (int axis = 0; axis < 3; axis++) {
                require(boundsMax[axis] >= boundsMin[axis], "tile_bounds_" + index);
            }
            // v1 cooker bounds already include the exact horizontal interaction strength.
            // Recover rest bounds once; do not expand the same envelope a second time.
            float restMinX = boundsMin[0] + INTERACTION_STRENGTH_M;
            float restMaxX = boundsMax[0] - INTERACTION_STRENGTH_M;
            float restMinZ = boundsMin[2] + INTERACTION_STRENGTH_M;
            float restMaxZ = boundsMax[2] - INTERACTION_STRENGTH_M;
            require(restMaxX >= restMinX && restMaxZ >= restMinZ,
                "tile_rest_bounds_" + index);
            float centerX = (restMinX + restMaxX) * 0.5f;
            float centerY = (boundsMin[1] + boundsMax[1]) * 0.5f;
            float centerZ = (restMinZ + restMaxZ) * 0.5f;
            float extentX = (restMaxX - restMinX) * 0.5f;
            float extentY = (boundsMax[1] - boundsMin[1]) * 0.5f;
            float extentZ = (restMaxZ - restMinZ) * 0.5f;

            Box staticBox = new Box(
                centerX, centerY, centerZ,
                extentX, extentY, extentZ);
            Box interactionBox = new Box(
                centerX, centerY, centerZ,
                extentX + INTERACTION_STRENGTH_M,
                extentY,
                extentZ + INTERACTION_STRENGTH_M);
            if (nativeInstanceBufferBackendActive) {
                createNativeInstanceChunks(
                    material, vertexBuffer, indexBuffer,
                    staticBox, interactionBox,
                    instanceTransforms, baseInstance, count,
                    INTERACTION_RADIUS_M, INTERACTION_STRENGTH_M,
                    false, true, false);
                continue;
            }

            MaterialInstance instance = material.createInstance();
            instance.setParameter("transformTexture", transformTexture, transformSampler);
            bindSurfaceTextures(instance, surface, surfaceSampler);
            instance.setParameter("interactionRadius", INTERACTION_RADIUS_M);
            instance.setParameter("interactionStrength", INTERACTION_STRENGTH_M);
            instance.setParameter("instanceBase", (float)baseInstance);
            instance.setMaskThreshold(MASK_THRESHOLD);
            instance.setDoubleSided(true);
            tileMaterials.add(instance);

            int entity = EntityManager.get().create();
            new RenderableManager.Builder(1)
                .geometry(
                    0,
                    RenderableManager.PrimitiveType.TRIANGLES,
                    vertexBuffer,
                    indexBuffer)
                .material(0, instance)
                .boundingBox(staticBox)
                .instances(count)
                .culling(true)
                .castShadows(false)
                .receiveShadows(true)
                .screenSpaceContactShadows(false)
                .layerMask(0xff, 0x01)
                .priority(4)
                .build(engine, entity);
            scene.addEntity(entity);
            entities.add(entity);
            grassEntities.add(entity);
            diagnosticBindings.add(new DiagnosticMaterialBinding(
                transformTexture,
                INTERACTION_RADIUS_M,
                INTERACTION_STRENGTH_M,
                (float)baseInstance,
                true,
                Math.max(0, indexBuffer.getIndexCount() / 3)));
            staticBounds.add(staticBox);
            interactionBounds.add(interactionBox);
        }
        require(accumulated == EXPECTED_INSTANCES, "tile_instance_total");
        grassRenderGroupCount = grassEntities.size();
    }

    private void initializeSourceVariety(
            byte[] flowerTransforms, int flowerWidth, int flowerHeight) throws Exception {
        JSONObject variety = new JSONObject(new String(readAsset(VARIETY_MANIFEST, 512 * 1024),
            java.nio.charset.StandardCharsets.UTF_8));
        recordInitializationStage("VARIETY_MANIFEST_OPEN_OK");
        require("solum.private-premium-meadow-reference/v1".equals(
                variety.getString("schema")),
            "variety_schema");
        require("SOURCE_MEADOW_REFERENCE_MIX_FIXED_BUDGET_V1".equals(
                variety.getString("policy")),
            "variety_policy");
        JSONObject runtime = variety.getJSONObject("runtime");
        require(runtime.getInt("groundFamilyCount") == 15,
            "variety_ground_family_count");
        require(runtime.getInt("flowerFamilyCount") == EXPECTED_FLOWER_SPECIES,
            "variety_flower_family_count");
        require(runtime.getInt("familyCount") == 25,
            "variety_reference_family_count");
        require(runtime.getInt("groundInstanceCount") == EXPECTED_INSTANCES,
            "variety_count");
        require(runtime.getInt("flowerInstanceCount") == EXPECTED_FLOWER_INSTANCES,
            "variety_flower_count");
        require(runtime.getInt("totalVegetationCount")
                == EXPECTED_INSTANCES + EXPECTED_FLOWER_INSTANCES,
            "variety_total_vegetation_count");
        require(variety.getJSONArray("referenceFamilies").length() == 25,
            "variety_reference_families");
        JSONObject transform = runtime.getJSONObject("transformTexture");
        byte[] bytes = verifiedVarietyAsset(transform, "path", "sha256", VARIETY_TRANSFORMS, 2 * 1024 * 1024);
        int width = transform.getInt("width");
        int height = transform.getInt("height");
        require(bytes.length == width * height * 16, "variety_transform_payload");
        if (!nativeInstanceBufferBackendActive) {
            createTransformTextures(
                bytes, width, height, flowerTransforms, flowerWidth, flowerHeight);
        }
        recordInitializationStage("VARIETY_TRANSFORM_OPEN_OK");
        JSONArray families = variety.getJSONArray("families");
        require(families.length() == 15, "variety_family_count");
        recordInitializationStage("FAMILY_RECORDS_PARSED_" + families.length());
        if (sensusCandidatesEnabled) prepareProjectedErrorProof();
        int total = 0;
        grassSourceTriangleCount = 0;
        for (int f = 0; f < families.length(); f++) {
            JSONObject family = families.getJSONObject(f);
            String familyName = family.getString("family");
            boolean opaqueCoverageSafe = verifiedOpaqueCoverage(family, f);
            String geometryName = family.getString("geometry");
            Geometry geometry = parseGeometry(verifiedVarietyAsset(
                family, "geometry", "geometrySha256",
                geometryName, 2 * 1024 * 1024));
            GeometryBuffers buffers = createGeometry(geometry);
            GeometryBuffers aetherBuffers = nativeInstanceBufferBackendActive
                    && fieldCandidatesEnabled
                ? createAetherSampleGeometry(geometry, false) : null;
            GeometryBuffers[] clusterBuffers = nativeInstanceBufferBackendActive
                    && fieldCandidatesEnabled
                ? createAdaptiveHybridClusterGeometries(geometry, false)
                : new GeometryBuffers[0];
            int selectedCount = family.getInt("selectedCount");
            require(family.getInt("sourceCount") >= selectedCount && selectedCount > 0,
                "variety_family_selected_count_" + f);
            JSONObject interaction = family.getJSONObject("interaction");
            float interactionRadius = finite(
                (float)interaction.getDouble("radiusMeters"));
            float interactionStrength = finite(
                (float)interaction.getDouble("strengthMeters"));
            require(interactionRadius > 0.0f && interactionStrength > 0.0f,
                "variety_family_interaction_" + f);
            ProjectedErrorFamilyContract projectedContract = sensusCandidatesEnabled
                ? projectedErrorFamilies.get(familyName) : null;
            if (projectedContract != null) {
                require(!projectedContract.flower
                        && geometryName.equals(projectedContract.sourceGeometry)
                        && family.getString("geometrySha256").equals(
                            projectedContract.sourceGeometrySha256)
                        && selectedCount == projectedContract.logicalInstances
                        && geometry.indexCount / 3
                            == projectedContract.sourceTrianglesPerInstance,
                    "projected_error_source_contract_" + familyName);
            }
            JSONArray groups = family.getJSONArray("runtimeGroups");
            require(groups.length() == family.getInt("runtimeGroupCount")
                    && groups.length() > 0,
                "variety_family_group_count_" + f);
            int familyAccumulated = 0;
            for (int i = 0; i < groups.length(); i++) {
                JSONObject row = groups.getJSONObject(i);
                int base = row.getInt("baseInstance");
                int count = row.getInt("instanceCount");
                total += count;
                familyAccumulated += count;
                float[] min = vec3(row.getJSONArray("boundsMin"), "variety_min");
                float[] max = vec3(row.getJSONArray("boundsMax"), "variety_max");
                Box box = box(min, max);
                if (nativeInstanceBufferBackendActive) {
                    createNativeInstanceChunks(
                        opaqueCoverageSafe
                            ? material : nativeInstanceBufferMaskedMaterial,
                        buffers.vertices, buffers.indices,
                        box, box, bytes, base, count,
                        interactionRadius, interactionStrength,
                        false, opaqueCoverageSafe, false,
                        projectedContract, geometry.minimum, geometry.maximum,
                        aetherBuffers, clusterBuffers);
                    continue;
                }
                MaterialInstance instance = material.createInstance();
                instance.setParameter("transformTexture", transformTexture,
                    new TextureSampler(
                        TextureSampler.MinFilter.NEAREST,
                        TextureSampler.MagFilter.NEAREST,
                        TextureSampler.WrapMode.CLAMP_TO_EDGE));
                bindSurfaceTextures(
                    instance, currentSurfaceTextures(), surfaceSampler());
                instance.setParameter("interactionRadius", interactionRadius);
                instance.setParameter("interactionStrength", interactionStrength);
                instance.setParameter("instanceBase", (float)base);
                instance.setMaskThreshold(MASK_THRESHOLD); instance.setDoubleSided(true);
                int entity = EntityManager.get().create();
                RenderableManager.Builder builder = new RenderableManager.Builder(1)
                    .geometry(0, RenderableManager.PrimitiveType.TRIANGLES,
                        buffers.vertices, buffers.indices)
                    .material(0, instance).boundingBox(box)
                    .instances(count);
                builder.culling(true).castShadows(false).receiveShadows(true)
                    .screenSpaceContactShadows(false).layerMask(0xff, 0x01).priority(4)
                    .build(engine, entity);
                scene.addEntity(entity); entities.add(entity); grassEntities.add(entity); tileMaterials.add(instance);
                diagnosticBindings.add(new DiagnosticMaterialBinding(
                    transformTexture,
                    interactionRadius,
                    interactionStrength, (float)base, opaqueCoverageSafe,
                    Math.max(0, geometry.indexCount / 3)));
                staticBounds.add(box); interactionBounds.add(box);
            }
            require(familyAccumulated == selectedCount,
                "variety_family_runtime_total_" + f);
            grassSourceTriangleCount = Math.addExact(
                grassSourceTriangleCount,
                Math.multiplyExact(selectedCount, geometry.indexCount / 3));
        }
        require(total == EXPECTED_INSTANCES, "variety_total");
        instanceCount = total; tileCount = grassEntities.size(); grassRenderGroupCount = tileCount;
        grassFamilyCount = families.length();
        actualGeometryMode = GeometryMode.SOURCE_MEADOW_REFERENCE_MIX_FIXED_BUDGET_V1;
        geometryReadbackStatus = "VERIFIED_SOURCE_MEADOW_REFERENCE_MIX_FIXED_BUDGET_V1";
        recordInitializationStage("GRASS_RENDER_GROUPS_CREATED_" + grassEntities.size());
        recordInitializationStage("GEOMETRY_MODE_INITIALIZED_" + actualGeometryMode.name());
    }

    private void createFlowers(
            JSONArray rows, JSONObject outputs, byte[] instanceTransforms) throws Exception {
        require(rows.length() == EXPECTED_FLOWER_SPECIES, "flower_rows");
        TextureSampler transformSampler = new TextureSampler(
            TextureSampler.MinFilter.NEAREST,
            TextureSampler.MagFilter.NEAREST,
            TextureSampler.WrapMode.CLAMP_TO_EDGE);
        TextureSampler surfaceSampler = surfaceSampler();
        SurfaceTextures surface = currentSurfaceTextures();
        require(surface != null, "flower_surface_textures_missing");
        Material flowerMaterialOwner = staticPatchBackendActive
            ? staticPatchFlowerMaterial
            : nativeInstanceBufferBackendActive
                ? nativeInstanceBufferMaskedMaterial : material;
        require(flowerMaterialOwner != null, "flower_material_owner_missing");
        int accumulated = 0;
        int createdGroups = 0;
        int expectedNativeGroups = 0;
        flowerSourceTriangleCount = 0;
        for (int index = 0; index < rows.length(); index++) {
            JSONObject row = rows.getJSONObject(index);
            int baseInstance = row.getInt("instanceBase");
            int count = row.getInt("instanceCount");
            require(baseInstance == accumulated, "flower_base_" + index);
            require(count > 0 && count <= 32_767, "flower_count_" + index);
            accumulated += count;
            String geometryName = row.getString("geometry");
            require(geometryName.matches("flower_SM_[A-Za-z0-9]+\\.sgb"),
                "flower_geometry_name_" + index);
            Geometry geometry = parseGeometry(
                verifiedAsset(outputs, geometryName, 2 * 1024 * 1024));
            require(geometry.vertexCount == row.getInt("vertexCount"),
                "flower_vertex_count_" + index);
            require(geometry.indexCount == row.getInt("indexCount"),
                "flower_index_count_" + index);
            String familyName = row.getString("name");
            ProjectedErrorFamilyContract projectedContract = sensusCandidatesEnabled
                ? projectedErrorFamilies.get(familyName) : null;
            if (projectedContract != null) {
                require(projectedContract.flower
                        && geometryName.equals(projectedContract.sourceGeometry)
                        && outputs.getJSONObject(geometryName).getString("sha256").equals(
                            projectedContract.sourceGeometrySha256)
                        && count == projectedContract.logicalInstances
                        && geometry.indexCount / 3
                            == projectedContract.sourceTrianglesPerInstance,
                    "projected_error_source_contract_" + familyName);
            }
            flowerSourceTriangleCount = Math.addExact(
                flowerSourceTriangleCount,
                Math.multiplyExact(count, geometry.indexCount / 3));
            GeometryBuffers buffers = createGeometry(geometry);
            GeometryBuffers aetherBuffers = nativeInstanceBufferBackendActive
                    && fieldCandidatesEnabled
                ? createAetherSampleGeometry(geometry, true) : null;
            GeometryBuffers[] clusterBuffers = nativeInstanceBufferBackendActive
                    && fieldCandidatesEnabled
                ? createAdaptiveHybridClusterGeometries(geometry, true)
                : new GeometryBuffers[0];
            float[] boundsMin = vec3(
                row.getJSONArray("boundsMin"), "flower_bounds_min_" + index);
            float[] boundsMax = vec3(
                row.getJSONArray("boundsMax"), "flower_bounds_max_" + index);
            for (int axis = 0; axis < 3; axis++) {
                require(boundsMax[axis] >= boundsMin[axis],
                    "flower_bounds_" + index);
            }
            JSONObject interaction = row.getJSONObject("interaction");
            float interactionRadius =
                finite((float)interaction.getDouble("radiusMeters"));
            float interactionStrength =
                finite((float)interaction.getDouble("strengthMeters"));
            require(interactionRadius > 0.0f && interactionStrength > 0.0f,
                "flower_interaction_" + index);
            JSONArray groups = row.getJSONArray("runtimeGroups");
            require(
                groups.length() == row.getInt("runtimeGroupCount"),
                "flower_group_rows_" + index);
            int groupAccumulated = baseInstance;
            for (int groupIndex = 0; groupIndex < groups.length(); groupIndex++) {
                JSONObject group = groups.getJSONObject(groupIndex);
                int groupBase = group.getInt("baseInstance");
                int groupCount = group.getInt("instanceCount");
                require(
                    groupBase == groupAccumulated,
                    "flower_group_base_" + index + "_" + groupIndex);
                require(
                    groupCount > 0 && groupCount <= count,
                    "flower_group_count_" + index + "_" + groupIndex);
                groupAccumulated += groupCount;
                float[] groupMin = vec3(
                    group.getJSONArray("boundsMin"),
                    "flower_group_bounds_min_" + index + "_" + groupIndex);
                float[] groupMax = vec3(
                    group.getJSONArray("boundsMax"),
                    "flower_group_bounds_max_" + index + "_" + groupIndex);
                for (int axis = 0; axis < 3; axis++) {
                    require(
                        groupMax[axis] >= groupMin[axis],
                        "flower_group_bounds_" + index + "_" + groupIndex);
                }

                float centerX = (groupMin[0] + groupMax[0]) * 0.5f;
                float centerY = (groupMin[1] + groupMax[1]) * 0.5f;
                float centerZ = (groupMin[2] + groupMax[2]) * 0.5f;
                float extentX = (groupMax[0] - groupMin[0]) * 0.5f;
                float extentY = (groupMax[1] - groupMin[1]) * 0.5f;
                float extentZ = (groupMax[2] - groupMin[2]) * 0.5f;
                Box staticBox = new Box(
                    centerX, centerY, centerZ,
                    extentX, extentY, extentZ);
                Box interactionBox = new Box(
                    centerX, centerY, centerZ,
                    extentX + interactionStrength,
                    extentY,
                    extentZ + interactionStrength);
                if (nativeInstanceBufferBackendActive) {
                    int chunks = (groupCount + NATIVE_INSTANCE_BUFFER_GROUP_LIMIT - 1)
                        / NATIVE_INSTANCE_BUFFER_GROUP_LIMIT;
                    expectedNativeGroups += chunks;
                    createNativeInstanceChunks(
                        flowerMaterialOwner, buffers.vertices, buffers.indices,
                        staticBox, interactionBox,
                        instanceTransforms, groupBase, groupCount,
                        interactionRadius, interactionStrength,
                        true, false, true,
                        projectedContract, geometry.minimum, geometry.maximum,
                        aetherBuffers, clusterBuffers);
                    createdGroups += chunks;
                    continue;
                }

                MaterialInstance instance = flowerMaterialOwner.createInstance();
                instance.setParameter(
                    "transformTexture", flowerTransformTexture, transformSampler);
                bindSurfaceTextures(instance, surface, surfaceSampler);
                instance.setParameter("interactionRadius", interactionRadius);
                instance.setParameter("interactionStrength", interactionStrength);
                instance.setParameter("instanceBase", (float)groupBase);
                instance.setMaskThreshold(MASK_THRESHOLD);
                instance.setDoubleSided(true);
                tileMaterials.add(instance);
                int entity = EntityManager.get().create();
                new RenderableManager.Builder(1)
                    .geometry(
                        0,
                        RenderableManager.PrimitiveType.TRIANGLES,
                        buffers.vertices,
                        buffers.indices)
                    .material(0, instance)
                    .boundingBox(staticBox)
                    .instances(groupCount)
                    .culling(true)
                    .castShadows(true)
                    .receiveShadows(true)
                    .screenSpaceContactShadows(false)
                    .layerMask(0xff, 0x01)
                    .priority(4)
                    .build(engine, entity);
                scene.addEntity(entity);
                entities.add(entity);
                flowerEntities.add(entity);
                diagnosticBindings.add(new DiagnosticMaterialBinding(
                    flowerTransformTexture,
                    interactionRadius,
                    interactionStrength,
                    (float)groupBase,
                    false,
                    Math.max(0, geometry.indexCount / 3)));
                staticBounds.add(staticBox);
                interactionBounds.add(interactionBox);
                createdGroups++;
            }
            require(
                groupAccumulated == baseInstance + count,
                "flower_group_instance_total_" + index);
        }
        require(accumulated == EXPECTED_FLOWER_INSTANCES, "flower_instance_total");
        require(createdGroups == (nativeInstanceBufferBackendActive
                ? expectedNativeGroups : flowerRenderGroupCount),
            "flower_render_group_total");
        flowerRenderGroupCount = createdGroups;
        require(
            flowerSourceTriangleCount == EXPECTED_FLOWER_SOURCE_TRIANGLES,
            "flower_source_triangle_count");
        initializedFlowerFamilyCount = EXPECTED_FLOWER_SPECIES;
    }

    private Geometry parseGeometry(byte[] payload) throws Exception {
        ByteBuffer source = ByteBuffer.wrap(payload).order(ByteOrder.LITTLE_ENDIAN);
        require(source.remaining() >= 24, "geometry_header");
        byte[] magic = new byte[4];
        source.get(magic);
        require(magic[0] == 'S' && magic[1] == 'G' && magic[2] == 'B' && magic[3] == '1',
            "geometry_magic");
        int version = source.getInt();
        int vertices = source.getInt();
        int indices = source.getInt();
        int stride = source.getInt();
        int vertexBytes = source.getInt();
        require(version == 1, "geometry_version");
        require(vertices > 0 && vertices <= 65_535, "geometry_vertices");
        require(indices > 0 && indices <= 65_535 && indices % 3 == 0,
            "geometry_indices");
        require(stride == SOURCE_VERTEX_STRIDE, "geometry_stride");
        require(vertexBytes == vertices * stride, "geometry_vertex_bytes");
        require(source.remaining() == vertexBytes + indices * 2, "geometry_size");
        byte[] vertexPayload = new byte[vertexBytes];
        byte[] indexPayload = new byte[indices * 2];
        source.get(vertexPayload);
        source.get(indexPayload);
        ByteBuffer vertexSource = ByteBuffer.wrap(vertexPayload)
            .order(ByteOrder.LITTLE_ENDIAN);
        float[] minimum = {
            Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY,
        };
        float[] maximum = {
            Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY,
        };
        for (int vertex = 0; vertex < vertices; vertex++) {
            int offset = vertex * SOURCE_VERTEX_STRIDE;
            for (int axis = 0; axis < 3; axis++) {
                float value = finite(vertexSource.getFloat(
                    offset + axis * Float.BYTES));
                minimum[axis] = Math.min(minimum[axis], value);
                maximum[axis] = Math.max(maximum[axis], value);
            }
        }
        return new Geometry(
            vertices,
            indices,
            direct(vertexPayload).order(ByteOrder.LITTLE_ENDIAN),
            direct(indexPayload).order(ByteOrder.LITTLE_ENDIAN),
            minimum,
            maximum,
            sha256(vertexPayload),
            sha256(indexPayload));
    }

    private boolean verifiedOpaqueCoverage(JSONObject family, int index) {
        JSONObject proof = family.optJSONObject("opaqueCoverage");
        if (proof == null || !proof.optBoolean("safe", false)) return false;
        require("OPAQUE_COVERAGE_SAFE_EXACT_UV_TRIANGLE_RASTER_V1".equals(
                proof.optString("classification")),
            "variety_opaque_classification_" + index);
        require(proof.optInt("maskThresholdByte", -1) == 85
                && proof.optInt("source4kMinimumAlpha", -1) >= 85
                && proof.optInt("runtime1kMinimumAlphaWith4TexelGuard", -1) >= 85
                && proof.optInt("runtime512MinimumAlphaWith4TexelGuard", -1) >= 85,
            "variety_opaque_threshold_" + index);
        require(family.optString("geometrySha256").equals(
                proof.optString("geometrySha256")),
            "variety_opaque_geometry_" + index);
        require(outputProofs != null
                && outputProofs.optJSONObject("grass_opacity_1k.png") != null
                && outputProofs.optJSONObject("grass_opacity_512.png") != null,
            "variety_opaque_runtime_masks_" + index);
        require(proof.optString("runtime1kOpacitySha256").equals(
                outputProofs.optJSONObject("grass_opacity_1k.png")
                    .optString("sha256"))
                && proof.optString("runtime512OpacitySha256").equals(
                outputProofs.optJSONObject("grass_opacity_512.png")
                    .optString("sha256")),
            "variety_opaque_runtime_mask_hash_" + index);
        return true;
    }

    private byte[] verifiedAsset(JSONObject outputs, String name, int maximumBytes)
            throws Exception {
        JSONObject proof = outputs.getJSONObject(name);
        int expectedSize = proof.getInt("size");
        String expectedHash = proof.getString("sha256");
        require(expectedSize > 0 && expectedSize <= maximumBytes, "proof_size_" + name);
        require(expectedHash.matches("[0-9a-f]{64}"), "proof_hash_" + name);
        byte[] payload = readAsset(ROOT + name, maximumBytes);
        require(payload.length == expectedSize, "asset_size_" + name);
        require(expectedHash.equals(sha256(payload)), "asset_hash_" + name);
        return payload;
    }

    private byte[] verifiedVarietyAsset(JSONObject proof, String pathKey, String hashKey,
            String name, int maximumBytes) throws Exception {
        require(name.equals(proof.getString(pathKey)), "variety_asset_name_" + name);
        String hash = proof.getString(hashKey);
        require(hash.matches("[0-9a-f]{64}"), "variety_asset_hash_" + name);
        byte[] payload = readAsset(ROOT + name, maximumBytes);
        require(hash.equals(sha256(payload)), "variety_asset_hash_mismatch_" + name);
        return payload;
    }

    private static String surfaceAssetName(String role, int resolution) {
        requireTextureResolution(resolution);
        return "grass_" + role + "_" + (resolution == 512 ? "512" : "1k") + ".png";
    }

    private static void verifyInstanceLinearBasis(JSONObject proof, String owner)
            throws JSONException {
        require(
            "VERIFIED_UNIFORM_SCALE_ORTHOGONAL_ROTATION".equals(
                proof.getString("status")),
            owner + "_instance_basis_status");
        double tolerance = proof.getDouble("verificationTolerance");
        require(tolerance > 0.0 && tolerance <= 1.0e-5,
            owner + "_instance_basis_tolerance");
        require(proof.getDouble("maximumAxisScaleDelta") <= tolerance,
            owner + "_instance_basis_scale");
        require(proof.getDouble("maximumNormalizedAxisDot") <= tolerance,
            owner + "_instance_basis_orthogonal");
    }

    private static void verifyRuntimeMaterialFamilies(JSONObject contract)
            throws JSONException {
        require(
            "solum.prism.runtime_material_families/v3".equals(
                contract.getString("schema")),
            "material_family_schema");
        require("SolumPremiumGrassRenderer".equals(contract.getString("owner")),
            "material_family_owner");
        require("Filament_matc_1_71".equals(contract.getString("compilerOwner")),
            "material_family_compiler_owner");
        require("SOURCE_SEMANTIC_FOLIAGE_V1".equals(
                    contract.getString("normalRuntimeTier"))
                && "MOBILE_COVERAGE_V1".equals(contract.getString("rollbackTier")),
            "material_family_tiers");
        JSONObject groups = contract.getJSONObject("groupContract");
        require(groups.getInt("grassGroups") == EXPECTED_TILES
                && groups.getInt("flowerGroups") == EXPECTED_FLOWER_RENDER_GROUPS
                && groups.getInt("totalGroups")
                    == EXPECTED_TILES + EXPECTED_FLOWER_RENDER_GROUPS
                && groups.getInt("newRenderableGroups") == 0,
            "material_family_groups");
        JSONObject architecture = contract.getJSONObject("architecture");
        require(!architecture.getBoolean("uberMaterial")
                && !architecture.getBoolean("secondMaterialCompiler")
                && architecture.getBoolean("oneMaterialInstancePerExistingRenderGroup")
                && architecture.getBoolean("sharedTransformAndSurfaceTextures"),
            "material_family_architecture");
        JSONArray families = contract.getJSONArray("families");
        require(families.length() == 5, "material_family_count");
        require("SOURCE_SEMANTIC_MASKED_FOLIAGE_V1".equals(
                    families.getJSONObject(0).getString("id"))
                && families.getJSONObject(0).getInt("groupCount") == 132
                && families.getJSONObject(0).getBoolean("normalRuntimeOwner"),
            "material_family_source_semantic");
        require("EXACT_MASKED_FOLIAGE".equals(
                    families.getJSONObject(1).getString("id"))
                && families.getJSONObject(1).getInt("groupCount") == 132,
            "material_family_exact");
        require("MOBILE_OPAQUE_GRASS".equals(
                    families.getJSONObject(2).getString("id"))
                && families.getJSONObject(2).getInt("groupCount") == EXPECTED_TILES,
            "material_family_grass");
        require("MOBILE_MASKED_FLOWERS".equals(
                    families.getJSONObject(3).getString("id"))
                && families.getJSONObject(3).getInt("groupCount")
                    == EXPECTED_FLOWER_RENDER_GROUPS,
            "material_family_flowers");
        require("V3_FAST_OPAQUE_GRASS".equals(
                    families.getJSONObject(4).getString("id"))
                && families.getJSONObject(4).getInt("groupCount") == EXPECTED_TILES
                && !families.getJSONObject(4).getBoolean("normalRuntimeOwner"),
            "material_family_v3_fast_response");
    }

    private String readyStatus() {
        return "ready_grass_instances=" + instanceCount + "_tiles=" + tileCount
            + "_flowers=" + flowerInstanceCount
            + "_species=" + flowerSpeciesCount
            + "_flower_groups=" + flowerRenderGroupCount
            + "_textures=" + surfaceTextureResolution
            + "_runtime_material=" + runtimeMaterialTier.name()
            + "_representation="
                + (staticPatchBackendActive
                    ? "STATIC_PATCH_V1"
                    : nativeInstanceBufferBackendActive
                        ? "NATIVE_INSTANCE_BUFFER_V1"
                        : "LEGACY_TRANSFORM_TEXTURE")
            + "_static_interaction_groups=" + staticPatchInteractionGroupCount
            + "_instance_rotated_normal_map_ready_wind_fail_closed";
    }

    private byte[] readAsset(String path, int maximumBytes) throws Exception {
        try (InputStream input = assets.open(path, AssetManager.ACCESS_STREAMING);
             ByteArrayOutputStream output = new ByteArrayOutputStream(
                 Math.min(maximumBytes, 256 * 1024))) {
            byte[] block = new byte[16 * 1024];
            int read;
            while ((read = input.read(block)) >= 0) {
                if (read > 0) output.write(block, 0, read);
                if (output.size() > maximumBytes) {
                    throw new IllegalArgumentException("asset_too_large_" + path);
                }
            }
            byte[] payload = output.toByteArray();
            require(payload.length > 0, "asset_empty_" + path);
            sourceBytesRead += payload.length;
            return payload;
        }
    }

    private void beginInitializationReceipt() {
        initializationTrace.setLength(0);
        initializationFailureTrace.setLength(0);
        initializationStage = "NOT_STARTED";
        initializationExceptionClass = "none";
        initializationExceptionMessage = "none";
        initializationRootCauseClass = "none";
        initializationRootCauseMessage = "none";
        initializationTextureActual = "NONE";
        surfaceTextureFallbackReason = "none";
        initializationEntityCount = 0;
        initializationGrassGroupCount = 0;
        initializationFlowerGroupCount = 0;
        initializationFamilyCount = 0;
    }

    private void recordInitializationStage(String stage) {
        initializationStage = stage == null ? "UNKNOWN" : stage;
        if (initializationTrace.length() > 0) initializationTrace.append(" -> ");
        initializationTrace.append(initializationStage);
        snapshotInitializationCounts();
    }

    private void recordInitializationFailure(Throwable error) {
        snapshotInitializationCounts();
        String failedStage = initializationStage;
        Throwable root = error;
        while (root != null && root.getCause() != null && root.getCause() != root) {
            root = root.getCause();
        }
        initializationExceptionClass = error == null
            ? "unknown" : error.getClass().getName();
        initializationExceptionMessage = error == null
            ? "none" : safe(error);
        initializationRootCauseClass = root == null
            ? "unknown" : root.getClass().getName();
        initializationRootCauseMessage = root == null
            ? "none" : safe(root);
        if (initializationFailureTrace.length() > 0) {
            initializationFailureTrace.append(" | ");
        }
        initializationFailureTrace.append(failedStage)
            .append(':').append(initializationExceptionClass)
            .append(':').append(initializationExceptionMessage)
            .append(":root=").append(initializationRootCauseClass)
            .append(':').append(initializationRootCauseMessage);
        recordInitializationStage("FAIL_AT_" + failedStage);
    }

    private void snapshotInitializationCounts() {
        initializationEntityCount = Math.max(initializationEntityCount, entities.size());
        initializationGrassGroupCount = Math.max(
            initializationGrassGroupCount, grassEntities.size());
        initializationFlowerGroupCount = Math.max(
            initializationFlowerGroupCount, flowerEntities.size());
        initializationFamilyCount = Math.max(
            initializationFamilyCount,
            grassFamilyCount + initializedFlowerFamilyCount);
    }

    private void releaseResources() {
        // initialize() also reaches this path after a partially built backend. Never expose an
        // already destroyed renderer as ready to the Activity fallback transaction.
        ready = false;
        if (cardinalManager != null) {
            try {
                cardinalManager.requestMode(CardinalManager.MODE_BASELINE_SOURCE,
                    ++sensusRepresentationRevision);
                cardinalManager.requestMainPassOrdering(
                    CardinalManager.MAIN_PASS_ORDER_R24_SOURCE,
                    ++cardinalMainPassOrderingRevision);
                cardinalManager.clearDecisions(++cardinalDecisionRevision);
                ByteBuffer empty = ByteBuffer.allocateDirect(0).order(ByteOrder.nativeOrder());
                cardinalManager.publishResidents(empty, 0, true);
            } catch (Throwable ignored) { }
        }
        cardinalResidentsPublished = false;
        cardinalDecisionFingerprints = new long[0];
        cardinalDecisionPayload = null;
        for (int entity : aetherGrassEntities) {
            try { scene.removeEntity(entity); } catch (Throwable ignored) { }
            try { engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
            try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
        }
        for (int entity : aetherFlowerEntities) {
            try { scene.removeEntity(entity); } catch (Throwable ignored) { }
            try { engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
            try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
        }
        aetherGrassEntities.clear();
        aetherFlowerEntities.clear();
        unifiedFieldWorkUnits.clear();
        destroyUnifiedFieldCanaryResources();
        for (int entity : entities) {
            try { scene.removeEntity(entity); } catch (Throwable ignored) { }
            try { engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
            try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
        }
        entities.clear();
        grassEntities.clear();
        flowerEntities.clear();
        for (int entity : projectedErrorEntities) {
            try { scene.removeEntity(entity); } catch (Throwable ignored) { }
            try { engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
            try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
        }
        projectedErrorEntities.clear();
        projectedErrorRenderables.clear();
        for (Object instanceBuffer : projectedErrorInstanceBuffers) {
            try { instanceBufferBridge.destroy(engine, instanceBuffer); }
            catch (Throwable ignored) { }
        }
        projectedErrorInstanceBuffers.clear();
        for (MaterialInstance instance : projectedErrorMaterials) {
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
        }
        projectedErrorMaterials.clear();
        for (MaterialInstance instance : materionSharedMaterials) {
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
        }
        materionSharedMaterials.clear();
        materionSharedPool.clear();
        for (MaterialInstance instance : mainPassSharedMaterials) {
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
        }
        mainPassSharedMaterials.clear();
        mainPassSharedPool.clear();
        mainPassSharedByEntity.clear();
        destroyMainColorBasisOpaqueGrassMaterials();
        destroyUnifiedFieldSourceBaseLitMaterials();
        mainColorBasisRequested = false;
        mainColorBasisActual = false;
        mainColorBasisFallbackReason = "SOURCE_IDLE";
        for (MaterialInstance instance : materionTournamentMaterialInstances.values()) {
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
        }
        materionTournamentMaterialInstances.clear();
        for (Map.Entry<MaterionTournamentMode, Material> entry
                : materionTournamentMaterialOwners.entrySet()) {
            if (entry.getKey() == MaterionTournamentMode.D4_FULL_SOURCE_SHARED) continue;
            try { engine.destroyMaterial(entry.getValue()); } catch (Throwable ignored) { }
        }
        materionTournamentMaterialOwners.clear();
        materionTournamentRequested = MaterionTournamentMode.SOURCE;
        materionTournamentActual = MaterionTournamentMode.SOURCE;
        materionTournamentEffectiveRecords = 0;
        materionTournamentFallbackRecords = 0;
        materionTournamentStatus = "SOURCE_IDLE";
        materionTournamentDoubleSidedActual = true;
        materionTournamentCullingModeActual = "NONE";
        materionTournamentTargetVisibleActual = true;
        materionTournamentApplyStage = "IDLE";
        materionTournamentFailureCode = "NONE";
        materionTournamentFailureDetail = "NONE";
        materionTournamentResourcePresent = true;
        materionTournamentMaterialPresent = true;
        materionTournamentSourceFallbackAvailable = true;
        materionAnalysis = null;
        materionReadback = SolumMaterionFormaV1.RuntimeReadback.idle();
        materionPreparationFailure = "NONE";
        mainPassFirstStrikeRequested = false;
        mainPassFirstStrikeActual = false;
        mainPassFirstStrikeEffective = false;
        mainPassFirstStrikeHealthy = true;
        mainPassFirstStrikeFallbackReason = "SOURCE_IDLE";
        mainPassFirstStrikePreparedRecords = 0;
        mainPassFirstStrikeEffectiveRecords = 0;
        mainPassFirstStrikeFallbackRecords = 0;
        for (Object instanceBuffer : nativeInstanceBuffers) {
            try { instanceBufferBridge.destroy(engine, instanceBuffer); }
            catch (Throwable ignored) { }
        }
        nativeInstanceBuffers.clear();
        sourceMaterialOwners.clear();
        diagnosticBindings.clear();
        staticBounds.clear();
        interactionBounds.clear();
        diagnosticGrassVisible = true;
        diagnosticFlowersVisible = true;
        aetherValueProofRequested = false;
        aetherValueProofActual = false;
        aetherValueProofPrepared = false;
        aetherValueProofStatus = "NOT_PREPARED";
        aetherGeometryLogicalBytes = 0L;
        aetherMaterialPackageBytes = 0L;
        aetherPrimitiveCount = 0L;
        aetherGrassSampleGeometryCount = 0;
        aetherFlowerSampleGeometryCount = 0;
        aetherCoverageScaleSum = 0.0;
        aetherCoverageScaleSampleCount = 0;
        aetherCoverageScaleMinimum = 1.0f;
        aetherCoverageScaleMaximum = 1.0f;
        fieldCompactResolveRequested = false;
        fieldCompactResolveActual = false;
        fieldCompactResolvePrepared = false;
        fieldCompactResolveStatus = "NOT_PREPARED";
        fieldExactOpaqueProbeRequested = false;
        fieldExactOpaqueProbeActual = false;
        fieldExactOpaqueProbeStatus = "SOURCE_IDLE";
        fieldCompactMaterialPackageBytes = 0L;
        fieldCompactOpaquePackageSha256 = "UNKNOWN";
        fieldCompactMaskedPackageSha256 = "UNKNOWN";
        fieldGeometryFingerprintInput.setLength(0);
        fieldNormalVarianceMinimum = Float.POSITIVE_INFINITY;
        fieldNormalVarianceMaximum = Float.NEGATIVE_INFINITY;
        fieldAppearanceRevision = 0L;
        fieldAppearanceBindings.clear();
        for (MaterialInstance instance : aetherFieldMaterialInstances) {
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
        }
        aetherFieldMaterialInstances.clear();
        aetherFieldMaterialPool.clear();
        for (MaterialInstance instance : fieldCompactMaterialInstances) {
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
        }
        fieldCompactMaterialInstances.clear();
        fieldCompactMaterialPool.clear();
        for (MaterialInstance instance : tileMaterials) {
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
        }
        tileMaterials.clear();
        for (MaterialInstance instance : staticPatchInteractiveGrassMaterials) {
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
        }
        staticPatchGrassMaterials.clear();
        staticPatchInteractiveGrassMaterials.clear();
        staticPatchContracts.clear();
        staticPatchInteractionActive.clear();
        for (List<MaterialInstance> instances : diagnosticMaterialInstances.values()) {
            for (MaterialInstance instance : instances) {
                try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
            }
        }
        diagnosticMaterialInstances.clear();
        for (Material diagnosticMaterial : diagnosticMaterials.values()) {
            try { engine.destroyMaterial(diagnosticMaterial); } catch (Throwable ignored) { }
        }
        diagnosticMaterials.clear();
        v3ShadowReceiverBaseline.clear();
        v3CostDiscriminator = V3CostDiscriminator.FULL_CURRENT;
        v3CostDiscriminatorStatus = "released";
        if (mobileCoverageFlowerMaterial != null) {
            try { engine.destroyMaterial(mobileCoverageFlowerMaterial); } catch (Throwable ignored) { }
            mobileCoverageFlowerMaterial = null;
        }
        if (staticPatchGrassMaterial != null) {
            try { engine.destroyMaterial(staticPatchGrassMaterial); } catch (Throwable ignored) { }
            staticPatchGrassMaterial = null;
        }
        if (staticPatchInteractiveGrassMaterial != null) {
            try {
                engine.destroyMaterial(staticPatchInteractiveGrassMaterial);
            } catch (Throwable ignored) { }
            staticPatchInteractiveGrassMaterial = null;
        }
        if (staticPatchFlowerMaterial != null) {
            try { engine.destroyMaterial(staticPatchFlowerMaterial); } catch (Throwable ignored) { }
            staticPatchFlowerMaterial = null;
        }
        if (material != null) {
            try { engine.destroyMaterial(material); } catch (Throwable ignored) { }
            material = null;
        }
        if (nativeInstanceBufferMaskedMaterial != null) {
            try { engine.destroyMaterial(nativeInstanceBufferMaskedMaterial); }
            catch (Throwable ignored) { }
            nativeInstanceBufferMaskedMaterial = null;
        }
        if (aetherOpaqueMaterialInstance != null) {
            try { engine.destroyMaterialInstance(aetherOpaqueMaterialInstance); }
            catch (Throwable ignored) { }
            aetherOpaqueMaterialInstance = null;
        }
        if (aetherMaskedMaterialInstance != null) {
            try { engine.destroyMaterialInstance(aetherMaskedMaterialInstance); }
            catch (Throwable ignored) { }
            aetherMaskedMaterialInstance = null;
        }
        if (fieldCompactOpaqueMaterialInstance != null) {
            try { engine.destroyMaterialInstance(fieldCompactOpaqueMaterialInstance); }
            catch (Throwable ignored) { }
            fieldCompactOpaqueMaterialInstance = null;
        }
        if (fieldCompactMaskedMaterialInstance != null) {
            try { engine.destroyMaterialInstance(fieldCompactMaskedMaterialInstance); }
            catch (Throwable ignored) { }
            fieldCompactMaskedMaterialInstance = null;
        }
        if (aetherOpaqueMaterial != null) {
            try { engine.destroyMaterial(aetherOpaqueMaterial); }
            catch (Throwable ignored) { }
            aetherOpaqueMaterial = null;
        }
        if (aetherMaskedMaterial != null) {
            try { engine.destroyMaterial(aetherMaskedMaterial); }
            catch (Throwable ignored) { }
            aetherMaskedMaterial = null;
        }
        if (fieldCompactOpaqueMaterial != null) {
            try { engine.destroyMaterial(fieldCompactOpaqueMaterial); }
            catch (Throwable ignored) { }
            fieldCompactOpaqueMaterial = null;
        }
        if (fieldCompactMaskedMaterial != null) {
            try { engine.destroyMaterial(fieldCompactMaskedMaterial); }
            catch (Throwable ignored) { }
            fieldCompactMaskedMaterial = null;
        }
        if (sensusMidMaskedMaterial != null) {
            try { engine.destroyMaterial(sensusMidMaskedMaterial); } catch (Throwable ignored) { }
            sensusMidMaskedMaterial = null;
        }
        if (sensusMidHqMaskedMaterial != null) {
            try { engine.destroyMaterial(sensusMidHqMaskedMaterial); } catch (Throwable ignored) { }
            sensusMidHqMaskedMaterial = null;
        }
        if (sensusMidHqOpaqueMaterial != null) {
            try { engine.destroyMaterial(sensusMidHqOpaqueMaterial); } catch (Throwable ignored) { }
            sensusMidHqOpaqueMaterial = null;
        }
        if (sensusMidOpaqueMaterial != null) {
            try { engine.destroyMaterial(sensusMidOpaqueMaterial); } catch (Throwable ignored) { }
            sensusMidOpaqueMaterial = null;
        }
        if (sensusFarMaskedMaterial != null) {
            try { engine.destroyMaterial(sensusFarMaskedMaterial); } catch (Throwable ignored) { }
            sensusFarMaskedMaterial = null;
        }
        if (sensusFarOpaqueMaterial != null) {
            try { engine.destroyMaterial(sensusFarOpaqueMaterial); } catch (Throwable ignored) { }
            sensusFarOpaqueMaterial = null;
        }
        if (formaPackedSourceOpaqueMaterial != null) {
            try { engine.destroyMaterial(formaPackedSourceOpaqueMaterial); }
            catch (Throwable ignored) { }
            formaPackedSourceOpaqueMaterial = null;
        }
        if (formaPackedMidHqOpaqueMaterial != null) {
            try { engine.destroyMaterial(formaPackedMidHqOpaqueMaterial); }
            catch (Throwable ignored) { }
            formaPackedMidHqOpaqueMaterial = null;
        }
        for (VertexBuffer buffer : vertexBuffers) {
            try { engine.destroyVertexBuffer(buffer); } catch (Throwable ignored) { }
        }
        vertexBuffers.clear();
        vertexBuffer = null;
        for (IndexBuffer buffer : indexBuffers) {
            try { engine.destroyIndexBuffer(buffer); } catch (Throwable ignored) { }
        }
        indexBuffers.clear();
        indexBuffer = null;
        for (Texture texture : textures) {
            try { engine.destroyTexture(texture); } catch (Throwable ignored) { }
        }
        textures.clear();
        transformTexture = flowerTransformTexture = baseColorAoTexture =
            normalOpacityTexture = sourceSpecularTexture = normalSpecularTexture = null;
        instanceCount = 0;
        tileCount = 0;
        flowerInstanceCount = 0;
        flowerSpeciesCount = 0;
        flowerRenderGroupCount = 0;
        grassFamilyCount = 0;
        initializedFlowerFamilyCount = 0;
        grassRenderGroupCount = 0;
        actualGeometryMode = GeometryMode.LEGACY_ONE_GRASS_FAMILY;
        geometryReadbackStatus = "NOT_INITIALIZED";
        grassSourceTriangleCount = 0;
        flowerSourceTriangleCount = 0;
        characterInteractionActive = false;
        characterInteractionX = 0.0f;
        characterInteractionY = -10_000.0f;
        characterInteractionZ = 0.0f;
        characterInteractionUpdates = 0L;
        characterInteractionGlobal[0] = 0.0f;
        characterInteractionGlobal[1] = 0.0f;
        characterInteractionGlobal[2] = 0.0f;
        characterInteractionGlobal[3] = 0.0f;
        characterInteractionGlobalUploaded = false;
        outputProofs = null;
        sourceBytesRead = 0L;
        knownUploadBytes = 0L;
        activeLogicalPayloadBytes = 0L;
        diagnosticMode = DiagnosticMode.CURRENT;
        diagnosticModeName = DiagnosticMode.CURRENT.name();
        diagnosticModeSwitches = 0L;
        diagnosticReadbackStatus = "CURRENT_NOT_VERIFIED";
        runtimeMaterialTier = RuntimeMaterialTier.EXACT;
        runtimeMaterialReadbackStatus = "EXACT_NOT_VERIFIED";
        tesseraImportanceExact.clear();
        tesseraImportanceCenters.clear();
        tesseraImportanceHalfExtents.clear();
        tesseraImportanceExactGroupCount = 0;
        tesseraImportanceMobileGroupCount = 0;
        tesseraImportanceMaskedGroupCount = 0;
        tesseraImportanceOpaqueGroupCount = 0;
        tesseraImportanceRevision = 0L;
        tesseraImportanceMaterialSwitches = 0L;
        tesseraImportanceStatus = "INACTIVE";
        resetTesseraImportanceInputs();
        staticPatchBackendActive = false;
        nativeInstanceBufferBackendActive = false;
        nativeInstanceBufferStatus = "INACTIVE";
        staticPatchInteractionGroupCount = 0;
        staticPatchLogicalBytes = 0L;
        staticPatchVisibilityDepthPolicy = "CURRENT_DEPTH_PATH";
        projectedErrorFamilies.clear();
        projectedErrorSelector = null;
        projectedErrorRequestedMode =
            SolumMeadowProjectedErrorSelector.Mode.MEADOW_REP_BASELINE_R22;
        projectedErrorProofReady = false;
        projectedErrorConstructionFailed = false;
        projectedErrorStatus = "NOT_PREPARED";
        projectedErrorClusterBufferBytes = 0L;
        projectedErrorClusterAtlasBytes = 0L;
        projectedErrorForceMidDiagnosticRequested = false;
        projectedErrorForceMidDiagnosticActual = false;
        projectedErrorForceMidGroupsInScene = 0;
    }

    private boolean setSceneMembership(
            List<Integer> targets, boolean currentVisible, boolean requestedVisible) {
        if (currentVisible == requestedVisible) return currentVisible;
        for (int entity : targets) {
            if (requestedVisible) scene.addEntity(entity);
            else scene.removeEntity(entity);
        }
        return requestedVisible;
    }

    private void applyInteractionBounds(boolean interactionActive) {
        if (staticBounds.size() != entities.size()
                || interactionBounds.size() != entities.size()) {
            throw new IllegalStateException("vegetation_bounds_contract_mismatch");
        }
        RenderableManager manager = engine.getRenderableManager();
        List<Box> selected = interactionActive ? interactionBounds : staticBounds;
        for (int index = 0; index < entities.size(); index++) {
            int instance = manager.getInstance(entities.get(index));
            if (instance == 0) {
                throw new IllegalStateException("vegetation_renderable_missing_" + index);
            }
            manager.setAxisAlignedBoundingBox(instance, selected.get(index));
        }
    }

    private void applyStaticPatchInteractionGroups(
            float x, float y, float z, boolean characterActive) {
        require(staticPatchContracts.size() == grassEntities.size(),
            "static_patch_contract_count");
        require(staticPatchGrassMaterials.size() == grassEntities.size()
                && staticPatchInteractiveGrassMaterials.size() == grassEntities.size()
                && staticPatchInteractionActive.size() == grassEntities.size(),
            "static_patch_material_count");
        RenderableManager manager = engine.getRenderableManager();
        int activeGroups = 0;
        for (int index = 0; index < grassEntities.size(); index++) {
            SolumStaticPatchAsset.Patch contract = staticPatchContracts.get(index);
            boolean selected = characterActive
                && contains(contract.activationBoundsMin, contract.activationBoundsMax, x, y, z);
            if (selected) activeGroups++;
            if (staticPatchInteractionActive.get(index) == selected) continue;
            int renderable = manager.getInstance(grassEntities.get(index));
            if (renderable == 0) {
                throw new IllegalStateException("static_patch_renderable_missing_" + index);
            }
            manager.setMaterialInstanceAt(
                renderable,
                0,
                selected
                    ? staticPatchInteractiveGrassMaterials.get(index)
                    : staticPatchGrassMaterials.get(index));
            manager.setAxisAlignedBoundingBox(
                renderable,
                selected ? interactionBounds.get(index) : staticBounds.get(index));
            staticPatchInteractionActive.set(index, selected);
        }
        // Flowers keep their current exact custom-vertex path. Their bounds still follow the
        // global interaction enable state while static Grass switches only intersecting groups.
        for (int index = grassEntities.size(); index < entities.size(); index++) {
            int renderable = manager.getInstance(entities.get(index));
            if (renderable == 0) {
                throw new IllegalStateException("flower_renderable_missing_" + index);
            }
            manager.setAxisAlignedBoundingBox(
                renderable,
                characterActive ? interactionBounds.get(index) : staticBounds.get(index));
        }
        staticPatchInteractionGroupCount = activeGroups;
    }

    private static boolean contains(
            float[] minimum, float[] maximum, float x, float y, float z) {
        return x >= minimum[0] && x <= maximum[0]
            && y >= minimum[1] && y <= maximum[1]
            && z >= minimum[2] && z <= maximum[2];
    }

    private static float[] vec3(JSONArray value, String name) throws JSONException {
        require(value.length() == 3, name);
        return new float[] {
            finite((float)value.getDouble(0)),
            finite((float)value.getDouble(1)),
            finite((float)value.getDouble(2)),
        };
    }

    private long textureLogicalBytes(
            int resolution,
            Texture.InternalFormat format) {
        int levels = Texture.isTextureFormatMipmappable(engine, format)
            ? Integer.numberOfTrailingZeros(resolution) + 1 : 1;
        long texels = 0L;
        int edge = resolution;
        for (int level = 0; level < levels; level++) {
            texels += (long)edge * edge;
            edge = Math.max(1, edge >> 1);
        }
        long bytesPerTexel = format == Texture.InternalFormat.R8 ? 1L : 4L;
        return texels * bytesPerTexel;
    }

    private static FloatBuffer directFloat(int count) {
        return ByteBuffer.allocateDirect(count * 4)
            .order(ByteOrder.nativeOrder())
            .asFloatBuffer();
    }

    private static ByteBuffer direct(byte[] payload) {
        ByteBuffer buffer = ByteBuffer.allocateDirect(payload.length)
            .order(ByteOrder.nativeOrder());
        buffer.put(payload).flip();
        return buffer;
    }

    private static String sha256(byte[] payload) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(payload);
        StringBuilder text = new StringBuilder(64);
        for (byte value : digest) text.append(String.format(Locale.US, "%02x", value & 0xff));
        return text.toString();
    }

    private static float finite(float value) {
        if (!Float.isFinite(value)) throw new IllegalArgumentException("nonfinite_value");
        return value;
    }

    private static void require(boolean condition, String reason) {
        if (!condition) throw new IllegalArgumentException(reason);
    }

    private static void requireTextureResolution(int resolution) {
        require(
            resolution == 512 || resolution == 1024,
            "surface_texture_resolution_" + resolution);
    }

    private static String safe(Throwable error) {
        String text = error == null ? "unknown" : String.valueOf(error.getMessage());
        return text.replaceAll("[^A-Za-z0-9_.-]", "_");
    }

    private static SolumSensusRenderRepresentation.Metadata
            parseSensusRepresentationMetadata(
                JSONObject row, String sourceGeometrySha256) throws JSONException {
        return new SolumSensusRenderRepresentation.Metadata(
            row.getString("id"),
            row.getString("geometrySha256"),
            sourceGeometrySha256,
            SolumSensusRenderRepresentation.GeometryStrategy.valueOf(
                row.getString("geometryStrategy")),
            SolumSensusRenderRepresentation.CoverageStrategy.valueOf(
                row.getString("coverageStrategy")),
            SolumSensusRenderRepresentation.ThinSurfacePolicy.valueOf(
                row.getString("thinSurfacePolicy")),
            SolumSensusRenderRepresentation.MaterialStrategy.valueOf(
                row.getString("materialStrategy")),
            SolumSensusRenderRepresentation.Support.valueOf(
                row.getString("lightingSupport")),
            SolumSensusRenderRepresentation.Support.valueOf(
                row.getString("shadowSupport")),
            SolumSensusRenderRepresentation.Support.valueOf(
                row.getString("windSupport")),
            SolumSensusRenderRepresentation.Support.valueOf(
                row.getString("interactionSupport")),
            row.getInt("triangleCount"),
            row.getInt("vertexCount"),
            row.getLong("logicalGeometryBytes"),
            finite((float)row.getDouble("estimatedCoverageAreaRatio")),
            finite((float)row.getDouble("estimatedOverlapProxyRatio")),
            row.getInt("materialTextureSamples"),
            finite((float)row.getDouble("maximumObjectSpaceErrorMeters")),
            finite((float)row.getDouble("maximumCoverageErrorMeters")),
            row.getBoolean("runtimeEligible"),
            row.getBoolean("sourceTransformsPreserved"),
            row.getBoolean("logicalPopulationPreserved"));
    }

    private static final class FieldAppearanceBinding {
        final int entity;
        final int sourceEntity;
        final MaterialInstance f0Material;
        final MaterialInstance compactMaterial;
        final MaterialInstance exactSourceMaterial;
        final float interactionRadius;
        final float interactionStrength;
        final boolean flower;
        final boolean opaqueCoverageSafe;
        final int instanceCount;
        final int primitivesPerInstance;
        final int sourcePrimitivesPerInstance;
        final float centerX;
        final float centerY;
        final float centerZ;
        final float extentX;
        final float extentY;
        final float extentZ;
        final float maximumWorldErrorMeters;
        final float maximumUniformScale;
        final GeometryBuffers surfaceGeometry;
        final GeometryBuffers[] clusterGeometries;
        boolean surfaceElementsActive;
        GeometryBuffers activeClusterGeometry;

        FieldAppearanceBinding(
                int entity,
                int sourceEntity,
                MaterialInstance f0Material,
                MaterialInstance compactMaterial,
                MaterialInstance exactSourceMaterial,
                float interactionRadius,
                float interactionStrength,
                boolean flower,
                boolean opaqueCoverageSafe,
                int instanceCount,
                int primitivesPerInstance,
                int sourcePrimitivesPerInstance,
                Box bounds,
                float maximumObjectErrorMeters,
                float maximumUniformScale,
                GeometryBuffers surfaceGeometry,
                GeometryBuffers[] clusterGeometries) {
            this.entity = entity;
            this.sourceEntity = sourceEntity;
            this.f0Material = f0Material;
            this.compactMaterial = compactMaterial;
            this.exactSourceMaterial = exactSourceMaterial;
            this.interactionRadius = interactionRadius;
            this.interactionStrength = interactionStrength;
            this.flower = flower;
            this.opaqueCoverageSafe = opaqueCoverageSafe;
            this.instanceCount = instanceCount;
            this.primitivesPerInstance = primitivesPerInstance;
            this.sourcePrimitivesPerInstance = sourcePrimitivesPerInstance;
            float[] center = bounds.getCenter();
            float[] extent = bounds.getHalfExtent();
            this.centerX = center[0];
            this.centerY = center[1];
            this.centerZ = center[2];
            this.extentX = extent[0];
            this.extentY = extent[1];
            this.extentZ = extent[2];
            this.maximumWorldErrorMeters = maximumObjectErrorMeters
                * maximumUniformScale;
            this.maximumUniformScale = maximumUniformScale;
            this.surfaceGeometry = surfaceGeometry;
            this.clusterGeometries = clusterGeometries == null
                ? new GeometryBuffers[0] : clusterGeometries;
        }
    }

    private static final class DiagnosticMaterialBinding {
        final Texture transformTexture;
        final float interactionRadius;
        final float interactionStrength;
        final float instanceBase;
        final boolean opaqueCoverageSafe;
        final int sourceTrianglesPerInstance;

        DiagnosticMaterialBinding(
                Texture transformTexture,
                float interactionRadius,
                float interactionStrength,
                float instanceBase,
                boolean opaqueCoverageSafe,
                int sourceTrianglesPerInstance) {
            this.transformTexture = transformTexture;
            this.interactionRadius = interactionRadius;
            this.interactionStrength = interactionStrength;
            this.instanceBase = instanceBase;
            this.opaqueCoverageSafe = opaqueCoverageSafe;
            this.sourceTrianglesPerInstance = Math.max(0, sourceTrianglesPerInstance);
        }
    }

    private static final class ProjectedErrorFamilyContract {
        final String family;
        final boolean flower;
        final String sourceGeometry;
        final String sourceGeometrySha256;
        final int logicalInstances;
        final int sourceTrianglesPerInstance;
        final int expectedNativeChunks;
        final float sourceRadiusMeters;
        final float maximumUniformScale;
        final float importanceScale;
        final float enterErrorPixels;
        final float exitErrorPixels;
        final float enterFootprintPixels;
        final float exitFootprintPixels;
        final float interactionPromotionMarginMeters;
        final EnumMap<SolumMeadowProjectedErrorSelector.Representation,
            ProjectedErrorRepresentationContract> representations;
        int createdInstances;
        int createdChunks;

        ProjectedErrorFamilyContract(
                String family, boolean flower,
                String sourceGeometry, String sourceGeometrySha256,
                int logicalInstances,
                int sourceTrianglesPerInstance,
                int expectedNativeChunks,
                float sourceRadiusMeters,
                float maximumUniformScale, float importanceScale,
                float enterErrorPixels, float exitErrorPixels,
                float enterFootprintPixels, float exitFootprintPixels,
                float interactionPromotionMarginMeters,
                EnumMap<SolumMeadowProjectedErrorSelector.Representation,
                    ProjectedErrorRepresentationContract> representations) {
            this.family = family;
            this.flower = flower;
            this.sourceGeometry = sourceGeometry;
            this.sourceGeometrySha256 = sourceGeometrySha256;
            this.logicalInstances = logicalInstances;
            this.sourceTrianglesPerInstance = sourceTrianglesPerInstance;
            this.expectedNativeChunks = expectedNativeChunks;
            this.sourceRadiusMeters = sourceRadiusMeters;
            this.maximumUniformScale = maximumUniformScale;
            this.importanceScale = importanceScale;
            this.enterErrorPixels = enterErrorPixels;
            this.exitErrorPixels = exitErrorPixels;
            this.enterFootprintPixels = enterFootprintPixels;
            this.exitFootprintPixels = exitFootprintPixels;
            this.interactionPromotionMarginMeters = interactionPromotionMarginMeters;
            this.representations = new EnumMap<>(representations);
        }
    }

    private static final class ProjectedErrorRepresentationContract {
        final SolumMeadowProjectedErrorSelector.Representation representation;
        final String geometryName;
        final String geometrySha256;
        final int trianglesPerInstance;
        final float maximumErrorMeters;
        final SolumSensusRenderRepresentation.Metadata metadata;
        final GeometryBuffers geometry;

        ProjectedErrorRepresentationContract(
                SolumMeadowProjectedErrorSelector.Representation representation,
                String geometryName, String geometrySha256,
                int trianglesPerInstance, float maximumErrorMeters,
                SolumSensusRenderRepresentation.Metadata metadata,
                GeometryBuffers geometry) {
            this.representation = representation;
            this.geometryName = geometryName;
            this.geometrySha256 = geometrySha256;
            this.trianglesPerInstance = trianglesPerInstance;
            this.maximumErrorMeters = maximumErrorMeters;
            this.metadata = metadata;
            this.geometry = geometry;
        }
    }

    private static final class ProjectedErrorRenderable {
        final int sourceEntity;
        final String family;
        final String sourceGeometryId;
        final String sourceMaterialPackage;
        final int sourceMaterialHandle;
        final MaterialInstance sourceMaterialInstance;
        final MaterialInstance formaSourceMaterialInstance;
        final EnumMap<SolumMeadowProjectedErrorSelector.Representation, Integer>
            candidateEntities;
        final EnumMap<SolumMeadowProjectedErrorSelector.Representation, Integer>
            candidateMaterialHandles;
        final EnumMap<SolumMeadowProjectedErrorSelector.Representation, MaterialInstance>
            sourceCandidateMaterialInstances;
        final EnumMap<SolumMeadowProjectedErrorSelector.Representation, MaterialInstance>
            formaCandidateMaterialInstances;
        final int selectorIndex;
        final boolean flower;
        boolean sourceInScene = true;
        SolumMeadowProjectedErrorSelector.Representation candidateInScene;

        ProjectedErrorRenderable(
                int sourceEntity,
                String family,
                String sourceGeometryId,
                String sourceMaterialPackage,
                int sourceMaterialHandle,
                MaterialInstance sourceMaterialInstance,
                MaterialInstance formaSourceMaterialInstance,
                EnumMap<SolumMeadowProjectedErrorSelector.Representation, Integer>
                    candidateEntities,
                EnumMap<SolumMeadowProjectedErrorSelector.Representation, Integer>
                    candidateMaterialHandles,
                EnumMap<SolumMeadowProjectedErrorSelector.Representation, MaterialInstance>
                    sourceCandidateMaterialInstances,
                EnumMap<SolumMeadowProjectedErrorSelector.Representation, MaterialInstance>
                    formaCandidateMaterialInstances,
                int selectorIndex, boolean flower) {
            this.sourceEntity = sourceEntity;
            this.family = family;
            this.sourceGeometryId = sourceGeometryId;
            this.sourceMaterialPackage = sourceMaterialPackage;
            this.sourceMaterialHandle = sourceMaterialHandle;
            this.sourceMaterialInstance = sourceMaterialInstance;
            this.formaSourceMaterialInstance = formaSourceMaterialInstance;
            this.candidateEntities = new EnumMap<>(candidateEntities);
            this.candidateMaterialHandles = new EnumMap<>(candidateMaterialHandles);
            this.sourceCandidateMaterialInstances =
                new EnumMap<>(sourceCandidateMaterialInstances);
            this.formaCandidateMaterialInstances =
                new EnumMap<>(formaCandidateMaterialInstances);
            this.selectorIndex = selectorIndex;
            this.flower = flower;
        }
    }

    /** Exact-equivalence key: same compiled owner, constants and texture set. */
    private static final class MaterionInstanceKey {
        final Material owner;
        final int interactionRadiusBits;
        final int interactionStrengthBits;

        MaterionInstanceKey(
                Material owner, float interactionRadius, float interactionStrength,
                SolumMeadowProjectedErrorSelector.Representation ignoredRepresentation) {
            this.owner = owner;
            this.interactionRadiusBits = Float.floatToIntBits(interactionRadius);
            this.interactionStrengthBits = Float.floatToIntBits(interactionStrength);
        }

        @Override
        public int hashCode() {
            int hash = System.identityHashCode(owner);
            hash = hash * 31 + interactionRadiusBits;
            return hash * 31 + interactionStrengthBits;
        }

        @Override
        public boolean equals(Object other) {
            if (!(other instanceof MaterionInstanceKey)) return false;
            MaterionInstanceKey value = (MaterionInstanceKey)other;
            return owner == value.owner
                && interactionRadiusBits == value.interactionRadiusBits
                && interactionStrengthBits == value.interactionStrengthBits;
        }
    }

    /** Exact immutable source-state identity used only by the Main-pass first strike. */
    private static final class ExactSourceMaterialStateKey {
        final Material owner;
        final int interactionRadiusBits;
        final int interactionStrengthBits;
        final boolean opaqueCoverageSafe;
        final int maskThresholdBits;

        ExactSourceMaterialStateKey(
                Material owner,
                float interactionRadius,
                float interactionStrength,
                boolean opaqueCoverageSafe,
                float maskThreshold) {
            this.owner = owner;
            this.interactionRadiusBits = Float.floatToIntBits(interactionRadius);
            this.interactionStrengthBits = Float.floatToIntBits(interactionStrength);
            this.opaqueCoverageSafe = opaqueCoverageSafe;
            this.maskThresholdBits = opaqueCoverageSafe
                ? 0 : Float.floatToIntBits(maskThreshold);
        }

        @Override
        public int hashCode() {
            int hash = System.identityHashCode(owner);
            hash = hash * 31 + interactionRadiusBits;
            hash = hash * 31 + interactionStrengthBits;
            hash = hash * 31 + (opaqueCoverageSafe ? 1 : 0);
            return hash * 31 + maskThresholdBits;
        }

        @Override
        public boolean equals(Object other) {
            if (!(other instanceof ExactSourceMaterialStateKey)) return false;
            ExactSourceMaterialStateKey value = (ExactSourceMaterialStateKey)other;
            return owner == value.owner
                && interactionRadiusBits == value.interactionRadiusBits
                && interactionStrengthBits == value.interactionStrengthBits
                && opaqueCoverageSafe == value.opaqueCoverageSafe
                && maskThresholdBits == value.maskThresholdBits;
        }
    }

    private static final class Geometry {
        final int vertexCount;
        final int indexCount;
        final ByteBuffer vertices;
        final ByteBuffer indices;
        final float[] minimum;
        final float[] maximum;
        final String vertexPayloadSha256;
        final String indexPayloadSha256;

        Geometry(
                int vertexCount,
                int indexCount,
                ByteBuffer vertices,
                ByteBuffer indices,
                float[] minimum,
                float[] maximum,
                String vertexPayloadSha256,
                String indexPayloadSha256) {
            this.vertexCount = vertexCount;
            this.indexCount = indexCount;
            this.vertices = vertices;
            this.indices = indices;
            this.minimum = minimum.clone();
            this.maximum = maximum.clone();
            this.vertexPayloadSha256 = vertexPayloadSha256;
            this.indexPayloadSha256 = indexPayloadSha256;
        }
    }

    private static final class GeometryBuffers {
        final VertexBuffer vertices;
        final IndexBuffer indices;
        final int primitiveCount;
        final long logicalBytes;
        final float normalVariance;
        final float maximumApproximationErrorMeters;

        GeometryBuffers(VertexBuffer vertices, IndexBuffer indices) {
            this(vertices, indices, 0, 0L, 0.0f, 0.0f);
        }

        GeometryBuffers(
                VertexBuffer vertices,
                IndexBuffer indices,
                int primitiveCount,
                long logicalBytes) {
            this(vertices, indices, primitiveCount, logicalBytes, 0.0f, 0.0f);
        }

        GeometryBuffers(
                VertexBuffer vertices,
                IndexBuffer indices,
                int primitiveCount,
                long logicalBytes,
                float normalVariance) {
            this(vertices, indices, primitiveCount, logicalBytes,
                normalVariance, 0.0f);
        }

        GeometryBuffers(
                VertexBuffer vertices,
                IndexBuffer indices,
                int primitiveCount,
                long logicalBytes,
                float normalVariance,
                float maximumApproximationErrorMeters) {
            this.vertices = vertices;
            this.indices = indices;
            this.primitiveCount = primitiveCount;
            this.logicalBytes = logicalBytes;
            this.normalVariance = normalVariance;
            this.maximumApproximationErrorMeters = maximumApproximationErrorMeters;
        }
    }

    private static final class CoverageAggregate {
        final float[] center;
        final float coverageScale;

        CoverageAggregate(float[] center, float coverageScale) {
            this.center = center.clone();
            this.coverageScale = coverageScale;
        }
    }

    private static final class SurfaceTextures {
        final int resolution;
        final Texture baseColorAo;
        final Texture normalOpacity;
        final Texture sourceSpecular;
        final Texture normalSpecular;
        final long logicalBytes;

        SurfaceTextures(
                int resolution,
                Texture baseColorAo,
                Texture normalOpacity,
                Texture sourceSpecular,
                Texture normalSpecular,
                long logicalBytes) {
            this.resolution = resolution;
            this.baseColorAo = baseColorAo;
            this.normalOpacity = normalOpacity;
            this.sourceSpecular = sourceSpecular;
            this.normalSpecular = normalSpecular;
            this.logicalBytes = logicalBytes;
        }

        List<Texture> asList() {
            List<Texture> values = new ArrayList<>(4);
            values.add(baseColorAo);
            values.add(normalOpacity);
            values.add(sourceSpecular);
            values.add(normalSpecular);
            return values;
        }
    }
}
