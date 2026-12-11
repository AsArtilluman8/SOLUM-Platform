package com.solum.engine.vfx;

import java.util.Locale;

/**
 * Immutable canonical VFX system shared by the editor, compiler, runtime and future adapters.
 *
 * <p>Presets are data factories. The physical runtime interprets layers and modules and does not
 * select a bespoke renderer from an archetype name.</p>
 */
public final class SolumVfxSystem {
    public static final String SCHEMA = "solum.vfx.system/v3";
    /** Single layer-capacity contract for compiler, execution and import staging. */
    public static final int MAX_LAYERS = 24;

    /** Canonical authoring order. The compiler keeps this order in the immutable plan. */
    public enum Stage { SPAWN, INITIALIZE, UPDATE, EVENT, OUTPUT }

    public enum Space { WORLD, ENTITY, SOCKET, PARENT, EVENT }
    public enum SpawnShape {
        POINT, LINE, BOX, SPHERE, SHELL, HEMISPHERE, CONE, RING, DISC,
        MESH_SURFACE, MESH_VOLUME_SDF, BRANCHED_LINE
    }
    public enum RendererType {
        SPRITE, FLIPBOOK, RIBBON, MESH, BEAM_LINE, LIGHT, DECAL_HOOK, VOLUME_HOOK
    }
    public enum CoverageMode { QUAD, CUTOUT_DIAMOND, AUTO }
    public enum ModuleType {
        INITIAL_VELOCITY, ACCELERATION, GRAVITY, DRAG, ANGULAR_VELOCITY,
        ORBIT, VORTEX, ATTRACTOR, REPULSOR, TURBULENCE, TARGET_INFLUENCE,
        ALIGN_TO_VELOCITY,
        /** One initialize-time offset in the layer's declared coordinate space. */
        POSITION_OFFSET,
        /**
         * Orients a mesh sheet in a real three-dimensional velocity frame. Module xyz is the
         * authored reference-up axis in layer space; value is the bounded roll sweep distributed
         * across the layer population. Unlike billboard velocity alignment this does not rotate
         * every sheet back into the camera plane; it is opt-in so existing mesh effects retain
         * their exact presentation.
         */
        MESH_VELOCITY_FRAME,
        /** Initial world/attachment-space mesh roll in radians; never a billboard rotation. */
        MESH_INITIAL_ROTATION,
        /** Packed source-derived clock flags; compile-time validated, not an art toggle. */
        PARTICLE_STATE_CLOCK,
        SCALE_OVER_LIFETIME, AXIS_SCALE_OVER_LIFETIME,
        /** Three UE-local scale channels for imported indexed mesh particles. */
        MESH_AXIS_SCALE_OVER_LIFETIME,
        MESH_INITIAL_AXIS_SCALE,
        COLOR_OVER_LIFETIME,
        /** Four independent per-particle material values, never a layer-wide uniform. */
        DYNAMIC_MATERIAL_0,
        OPACITY_OVER_LIFETIME, UV_ANIMATION, COLLISION, COHERENT_ADVECTION, BRANCH_SHAPE,
        ALIGN_TO_SURFACE, BEAM_DIRECTION, CONTINUOUS_EMISSION, SPAWN_RATE, SPRITE_PIVOT,
        /** Source-size full-width range in metres, applied per particle without extra art jitter. */
        SPRITE_SIZE_RANGE,
        /** Source full-width/height ranges in metres: x=minW, y=maxW, z=minH, value=maxH. */
        SPRITE_SIZE_RECT_RANGE,
        RADIAL_VELOCITY, RIBBON_LENGTH, RIBBON_FLOW,
        /** Links live particles in birth order into a bounded world-space tube. Value=faces. */
        LINKED_PARTICLE_TUBE,
        /**
         * Authorable path-domain profile for a line ribbon. Module x/y/z are sampled by
         * normalized distance along the path and control width, opacity and displacement
         * envelope respectively. This is the compact SOLUM equivalent of a Niagara beam
         * profile / Effekseer track node, not an effect-name renderer branch.
         */
        RIBBON_PROFILE,
        /**
         * Uses one bounded ribbon budget as a two/three-plane energy volume. The budget remains
         * the exact number of physical quads: longitudinal segments are divided between planes,
         * never multiplied behind the compiler's back. This is a generic renderer feature, not
         * a projectile-specific branch.
         */
        RIBBON_VOLUME,
        /**
         * Renders one sprite layer as three orthogonal cards in its canonical space basis.
         * This is a cheap reusable volume shell for soft energy/fire/smoke nuclei; it is not
         * a camera-facing duplicate emitter and remains one bounded layer/executor.
         */
        CROSS_PLANE_VOLUME,
        /** Seconds to hold a started layer before physical output begins. */
        LAYER_DELAY,
        /** Physical history window used to construct a velocity-aligned streak. */
        STREAK_SHUTTER,
        /** Bounded segment count used to preserve curvature across a streak history window. */
        STREAK_SEGMENTS,
        /** World-space distance that a surface-aligned layer is lifted off its receiver. */
        SURFACE_OFFSET,
        /**
         * Maps a canonical +Y hemisphere and its authored motion into the real impact-normal
         * basis. Module value is the minimum centre lift in particle radii. Cards remain
         * camera-facing; this changes receiver-safe volume placement, not billboard lighting.
         */
        RECEIVER_HEMISPHERE,
        /**
         * Bounded normalized birth window for the elements of one burst layer. A value of
         * 0.35 means that deterministic element births are distributed across 35% of the
         * authored particle lifetime instead of every card appearing on the event tick.
         */
        EMISSION_PHASE,
        /** All budgeted particles are born together once; no continuous rate or stagger. */
        INSTANT_BURST
    }
    public enum CollisionMode { NONE, GROUND, RAY_SEGMENT, SWEEP_HOOK }
    public enum CollisionResponse { KILL, BOUNCE, SLIDE, STICK, SPAWN_EVENT }
    public enum EventTrigger { ON_SPAWN, ON_AGE, ON_COLLISION, ON_DEATH, ON_DISTANCE, ON_SIGNAL }
    public enum EventActionType {
        SPAWN_CHILD, SET_PARAMETER, ENABLE_LAYER, DISABLE_LAYER, LIGHT_PULSE,
        WORLD_EFFECT_REQUEST, AUDIO_REQUEST_HOOK,
        /**
         * Starts the shared event-space trajectory clock. Layers remain ordinary event-driven
         * outputs; this marker only separates an authored anticipation phase from physical
         * travel without teaching the presenter about a projectile preset or layer name.
         */
        START_MOTION
    }
    public enum SurfaceFilter { ANY, STONE, METAL, WATER, UNKNOWN }
    public enum BlendMode { ADDITIVE, ALPHA, PREMULTIPLIED, MASKED, OPAQUE }
    public enum DepthBehavior { TEST_NO_WRITE, TEST_AND_WRITE, SOFT_PARTICLE_HOOK }
    public enum AtlasPlayback { STATIC, ANIMATED, VARIANT }
    /** Whether this material owns its light or receives the current Filament scene light. */
    public enum LightingMode { UNLIT, SCENE_LIT }
    /** SCALAR preserves legacy luminance modulation; DENSITY_RGB samples linear RGB. */
    public enum EmissionRampMode { SCALAR, DENSITY_RGB }

    /**
     * Independent texture inputs shared by every VFX family.  A value of {@code none} is an
     * explicit disabled slot, not an implicit lookup by effect name.  Strengths are bounded so
     * the compiler can reject broken content before the Filament presenter creates resources.
     */
    public static final class MaterialFeatureSet {
        public final String opacityId;
        public final String emissiveId;
        public final String alphaRemapId;
        public final String normalId;
        public final String flowId;
        public final float opacityStrength;
        public final float emissiveStrength;
        public final float alphaRemapStrength;
        public final float normalStrength;
        public final float flowStrength;
        public final float flowSpeedU;
        public final float flowSpeedV;
        public final EmissionRampMode emissionMode;

        private MaterialFeatureSet(String opacity, String emissive, String alphaRemap,
                String normal, String flow, float opacityWeight, float emissiveWeight,
                float alphaWeight, float normalWeight, float flowWeight,
                float speedU, float speedV) {
            this(opacity,emissive,alphaRemap,normal,flow,opacityWeight,emissiveWeight,
                alphaWeight,normalWeight,flowWeight,speedU,speedV,EmissionRampMode.SCALAR);
        }

        private MaterialFeatureSet(String opacity, String emissive, String alphaRemap,
                String normal, String flow, float opacityWeight, float emissiveWeight,
                float alphaWeight, float normalWeight, float flowWeight,
                float speedU, float speedV, EmissionRampMode mode) {
            opacityId = safeId(opacity, "none");
            emissiveId = safeId(emissive, "none");
            alphaRemapId = safeId(alphaRemap, "none");
            normalId = safeId(normal, "none");
            flowId = safeId(flow, "none");
            opacityStrength = opacityWeight;
            emissiveStrength = emissiveWeight;
            alphaRemapStrength = alphaWeight;
            normalStrength = normalWeight;
            flowStrength = flowWeight;
            flowSpeedU = speedU;
            flowSpeedV = speedV;
            emissionMode = mode;
        }

        public MaterialFeatureSet withEmissionMode(EmissionRampMode mode) {
            return new MaterialFeatureSet(opacityId,emissiveId,alphaRemapId,normalId,flowId,
                opacityStrength,emissiveStrength,alphaRemapStrength,normalStrength,
                flowStrength,flowSpeedU,flowSpeedV,mode);
        }

        public static MaterialFeatureSet none() {
            return new MaterialFeatureSet("none", "none", "none", "none", "none",
                0, 0, 0, 0, 0, 0, 0);
        }

        public static MaterialFeatureSet of(String opacity, String emissive, String alphaRemap,
                String normal, String flow, float opacityWeight, float emissiveWeight,
                float alphaWeight, float normalWeight, float flowWeight,
                float speedU, float speedV) {
            return new MaterialFeatureSet(opacity, emissive, alphaRemap, normal, flow,
                opacityWeight, emissiveWeight, alphaWeight, normalWeight, flowWeight,
                speedU, speedV);
        }

        boolean valid() {
            return emissionMode != null
                && (emissionMode == EmissionRampMode.SCALAR
                    || (!"none".equals(emissiveId) && emissiveStrength > 0))
                && bounded(opacityStrength, 0, 2) && bounded(emissiveStrength, 0, 4)
                && bounded(alphaRemapStrength, 0, 1) && bounded(normalStrength, 0, 1)
                && bounded(flowStrength, 0, 0.35f) && bounded(flowSpeedU, -8, 8)
                && bounded(flowSpeedV, -8, 8);
        }

        String toCanonicalJson() {
            return String.format(Locale.US,
                "{\"opacity\":\"%s\",\"emissive\":\"%s\",\"alphaRemap\":\"%s\","
                    + "\"normal\":\"%s\",\"flow\":\"%s\",%s"
                + "\"strength\":[%f,%f,%f,%f,%f],\"flowSpeed\":[%f,%f]}",
                opacityId, emissiveId, alphaRemapId, normalId, flowId,
                emissionMode == EmissionRampMode.SCALAR ? "" : "\"emissionMode\":\""+emissionMode+"\",",
                opacityStrength, emissiveStrength, alphaRemapStrength, normalStrength,
                flowStrength, flowSpeedU, flowSpeedV);
        }

        private static boolean bounded(float value, float lo, float hi) {
            return Float.isFinite(value) && value >= lo && value <= hi;
        }
    }

    /** Reusable material intent. Unsupported shader features remain explicit capability hooks. */
    public static final class MaterialDefinition {
        public final String id;
        public final long revision;
        public final SolumVfxColorSource color;
        public final SolumVfxParameterSource emissive;
        public final SolumVfxParameterSource opacity;
        public final BlendMode blendMode;
        public final DepthBehavior depthBehavior;
        public final String textureId;
        public final int flipbookColumns;
        public final int flipbookRows;
        public final SolumVfxParameterSource uvScroll;
        public final String dissolveMaskId;
        public final boolean fresnel;
        public final boolean meshPbrHook;
        public final boolean distortionHook;
        public final boolean castShadows;
        public final boolean receiveShadows;
        public final SolumVfxParameterSource dissolve;
        public final SolumVfxParameterSource edgeSoftness;
        public final AtlasPlayback atlasPlayback;
        public final String erosionMaskId;
        public final float maskScaleU, maskScaleV, maskScrollU, maskScrollV;
        public final boolean maskInvert;
        public final LightingMode lightingMode;
        public final float lightingEmission;
        public final MaterialFeatureSet features;

        public MaterialDefinition(
                String id, long revision, SolumVfxColorSource color,
                SolumVfxParameterSource emissive, SolumVfxParameterSource opacity,
                BlendMode blendMode, DepthBehavior depthBehavior, String textureId,
                int flipbookColumns, int flipbookRows, SolumVfxParameterSource uvScroll,
                String dissolveMaskId, boolean fresnel, boolean meshPbrHook,
                boolean distortionHook, boolean castShadows, boolean receiveShadows) {
            this(id, revision, color, emissive, opacity, blendMode, depthBehavior, textureId,
                flipbookColumns, flipbookRows, uvScroll, dissolveMaskId, fresnel,
                meshPbrHook, distortionHook, castShadows, receiveShadows,
                SolumVfxParameterSource.constant(0), SolumVfxParameterSource.constant(0.16f));
        }

        public MaterialDefinition(
                String id, long revision, SolumVfxColorSource color,
                SolumVfxParameterSource emissive, SolumVfxParameterSource opacity,
                BlendMode blendMode, DepthBehavior depthBehavior, String textureId,
                int flipbookColumns, int flipbookRows, SolumVfxParameterSource uvScroll,
                String dissolveMaskId, boolean fresnel, boolean meshPbrHook,
                boolean distortionHook, boolean castShadows, boolean receiveShadows,
                SolumVfxParameterSource dissolve, SolumVfxParameterSource edgeSoftness) {
            this(id, revision, color, emissive, opacity, blendMode, depthBehavior, textureId,
                flipbookColumns, flipbookRows, uvScroll, dissolveMaskId, fresnel, meshPbrHook,
                distortionHook, castShadows, receiveShadows, dissolve, edgeSoftness,
                flipbookColumns * flipbookRows > 1 ? AtlasPlayback.ANIMATED : AtlasPlayback.STATIC,
                "none", 1, 1, 0, 0, false, LightingMode.UNLIT, 0.0f);
        }

        private MaterialDefinition(
                String id, long revision, SolumVfxColorSource color,
                SolumVfxParameterSource emissive, SolumVfxParameterSource opacity,
                BlendMode blendMode, DepthBehavior depthBehavior, String textureId,
                int flipbookColumns, int flipbookRows, SolumVfxParameterSource uvScroll,
                String dissolveMaskId, boolean fresnel, boolean meshPbrHook,
                boolean distortionHook, boolean castShadows, boolean receiveShadows,
                SolumVfxParameterSource dissolve, SolumVfxParameterSource edgeSoftness,
                AtlasPlayback playback, String erosionMask, float su, float sv,
                float du, float dv, boolean invert, LightingMode lighting,
                float lightEmission) {
            this(id, revision, color, emissive, opacity, blendMode, depthBehavior, textureId,
                flipbookColumns, flipbookRows, uvScroll, dissolveMaskId, fresnel, meshPbrHook,
                distortionHook, castShadows, receiveShadows, dissolve, edgeSoftness, playback,
                erosionMask, su, sv, du, dv, invert, lighting, lightEmission,
                MaterialFeatureSet.none());
        }

        MaterialDefinition(
                String id, long revision, SolumVfxColorSource color,
                SolumVfxParameterSource emissive, SolumVfxParameterSource opacity,
                BlendMode blendMode, DepthBehavior depthBehavior, String textureId,
                int flipbookColumns, int flipbookRows, SolumVfxParameterSource uvScroll,
                String dissolveMaskId, boolean fresnel, boolean meshPbrHook,
                boolean distortionHook, boolean castShadows, boolean receiveShadows,
                SolumVfxParameterSource dissolve, SolumVfxParameterSource edgeSoftness,
                AtlasPlayback playback, String erosionMask, float su, float sv,
                float du, float dv, boolean invert, LightingMode lighting,
                float lightEmission, MaterialFeatureSet materialFeatures) {
            this.atlasPlayback = playback == null ? AtlasPlayback.STATIC : playback;
            this.erosionMaskId = safeId(erosionMask, "none");
            this.maskScaleU = su; this.maskScaleV = sv;
            this.maskScrollU = du; this.maskScrollV = dv; this.maskInvert = invert;
            this.lightingMode = lighting == null ? LightingMode.UNLIT : lighting;
            this.lightingEmission = Math.max(0.0f, Math.min(16.0f, lightEmission));
            this.features = materialFeatures == null ? MaterialFeatureSet.none() : materialFeatures;
            this.dissolve = dissolve == null ? SolumVfxParameterSource.constant(0) : dissolve;
            this.edgeSoftness = edgeSoftness == null
                ? SolumVfxParameterSource.constant(0.16f) : edgeSoftness;
            this.id = safeId(id, "material");
            this.revision = Math.max(1L, revision);
            this.color = color == null
                ? SolumVfxColorSource.constant(1, 1, 1, 1) : color;
            this.emissive = emissive == null
                ? SolumVfxParameterSource.constant(1) : emissive;
            this.opacity = opacity == null
                ? SolumVfxParameterSource.constant(1) : opacity;
            this.blendMode = blendMode == null ? BlendMode.ADDITIVE : blendMode;
            this.depthBehavior = depthBehavior == null
                ? DepthBehavior.TEST_NO_WRITE : depthBehavior;
            this.textureId = safeId(textureId, "hero_atlas");
            this.flipbookColumns = clampInt(flipbookColumns, 1, 16);
            this.flipbookRows = clampInt(flipbookRows, 1, 16);
            this.uvScroll = uvScroll == null
                ? SolumVfxParameterSource.constant(0) : uvScroll;
            this.dissolveMaskId = safeId(dissolveMaskId, "none");
            this.fresnel = fresnel;
            this.meshPbrHook = meshPbrHook;
            this.distortionHook = distortionHook;
            this.castShadows = castShadows;
            this.receiveShadows = receiveShadows;
        }

        boolean valid() {
            return Float.isFinite(maskScaleU) && Float.isFinite(maskScaleV)
                && Float.isFinite(maskScrollU) && Float.isFinite(maskScrollV)
                && Float.isFinite(lightingEmission)
                && features.valid()
                && color.isFiniteAndBounded() && emissive.isFiniteAndBounded()
                && opacity.isFiniteAndBounded() && uvScroll.isFiniteAndBounded()
                && dissolve.isFiniteAndBounded() && edgeSoftness.isFiniteAndBounded();
        }

        String toCanonicalJson() {
            return String.format(Locale.US,
                "{\"id\":\"%s\",\"revision\":%d,\"color\":%s,"
                    + "\"emissive\":%s,\"opacity\":%s,\"blend\":\"%s\","
                    + "\"depth\":\"%s\",\"texture\":\"%s\","
                    + "\"flipbook\":[%d,%d],\"uvScroll\":%s,\"mask\":\"%s\","
                    + "\"fresnel\":%s,\"meshPbrHook\":%s,\"distortionHook\":%s,"
                    + "\"castShadows\":%s,\"receiveShadows\":%s,\"dissolve\":%s,\"edgeSoftness\":%s,"
                    + "\"atlasPlayback\":\"%s\",\"erosionMask\":\"%s\",\"maskUv\":[%f,%f,%f,%f],\"maskInvert\":%s,\"lighting\":\"%s\",\"lightingEmission\":%f,\"features\":%s}",
                id, revision, color.toCanonicalJson(), emissive.toCanonicalJson(),
                opacity.toCanonicalJson(), blendMode.name(), depthBehavior.name(), textureId,
                flipbookColumns, flipbookRows, uvScroll.toCanonicalJson(), dissolveMaskId,
                fresnel, meshPbrHook, distortionHook, castShadows, receiveShadows,
                dissolve.toCanonicalJson(), edgeSoftness.toCanonicalJson(), atlasPlayback,
                erosionMaskId, maskScaleU, maskScaleV, maskScrollU, maskScrollV, maskInvert,
                lightingMode.name(), lightingEmission, features.toCanonicalJson());
        }

        public MaterialDefinition withContract(AtlasPlayback playback, String erosionMask,
                float su, float sv, float du, float dv, boolean invert) {
            return new MaterialDefinition(id, revision + 1, color, emissive, opacity, blendMode,
                depthBehavior, textureId, flipbookColumns, flipbookRows, uvScroll, dissolveMaskId,
                fresnel, meshPbrHook, distortionHook, castShadows, receiveShadows, dissolve,
                edgeSoftness, playback, erosionMask, su, sv, du, dv, invert, lightingMode,
                lightingEmission, features);
        }

        public MaterialDefinition withLightingMode(LightingMode mode) {
            return new MaterialDefinition(id, revision + 1, color, emissive, opacity, blendMode,
                depthBehavior, textureId, flipbookColumns, flipbookRows, uvScroll, dissolveMaskId,
                fresnel, meshPbrHook, distortionHook, castShadows, receiveShadows, dissolve,
                edgeSoftness, atlasPlayback, erosionMaskId, maskScaleU, maskScaleV,
                maskScrollU, maskScrollV, maskInvert, mode, lightingEmission, features);
        }

        public MaterialDefinition withLighting(LightingMode mode, float emission) {
            return new MaterialDefinition(id, revision + 1, color, emissive, opacity, blendMode,
                depthBehavior, textureId, flipbookColumns, flipbookRows, uvScroll, dissolveMaskId,
                fresnel, meshPbrHook, distortionHook, castShadows, receiveShadows, dissolve,
                edgeSoftness, atlasPlayback, erosionMaskId, maskScaleU, maskScaleV,
                maskScrollU, maskScrollV, maskInvert, mode, emission, features);
        }

        public MaterialDefinition withAtlasPlayback(AtlasPlayback playback) {
            return withContract(playback, erosionMaskId, maskScaleU, maskScaleV,
                maskScrollU, maskScrollV, maskInvert);
        }

        /** Import-time source renderer policy, not an age-driven animation.
         * The existing sprite source-state consumer owns SubImageIndex.
         * Reject grids outside this executor instead of constructor clamping. */
        public MaterialDefinition withSourceSpriteAtlas(double columns,double rows,boolean blend) {
            if(!Double.isFinite(columns) || !Double.isFinite(rows)
                    || columns!=Math.rint(columns) || rows!=Math.rint(rows)
                    || columns<1 || rows<1 || columns>16 || rows>16)
                throw new IllegalArgumentException("source_sprite_atlas_grid_executor_unsupported");
            AtlasPlayback policy=blend?AtlasPlayback.ANIMATED:AtlasPlayback.STATIC;
            if(flipbookColumns==(int)columns && flipbookRows==(int)rows && atlasPlayback==policy)
                return this;
            return new MaterialDefinition(id,revision+1,color,emissive,opacity,blendMode,
                depthBehavior,textureId,(int)columns,(int)rows,uvScroll,dissolveMaskId,
                fresnel,meshPbrHook,distortionHook,castShadows,receiveShadows,dissolve,
                edgeSoftness,policy,erosionMaskId,maskScaleU,maskScaleV,maskScrollU,
                maskScrollV,maskInvert,lightingMode,lightingEmission,features);
        }

        private MaterialDefinition preserveContract(MaterialDefinition next) {
            return new MaterialDefinition(next.id, next.revision, next.color, next.emissive,
                next.opacity, next.blendMode, next.depthBehavior, next.textureId,
                next.flipbookColumns, next.flipbookRows, next.uvScroll, next.dissolveMaskId,
                next.fresnel, next.meshPbrHook, next.distortionHook, next.castShadows,
                next.receiveShadows, next.dissolve, next.edgeSoftness, atlasPlayback,
                erosionMaskId, maskScaleU, maskScaleV, maskScrollU, maskScrollV, maskInvert,
                lightingMode, lightingEmission, features);
        }

        public MaterialDefinition withMaterialFeatures(MaterialFeatureSet materialFeatures) {
            return new MaterialDefinition(id, revision + 1, color, emissive, opacity, blendMode,
                depthBehavior, textureId, flipbookColumns, flipbookRows, uvScroll, dissolveMaskId,
                fresnel, meshPbrHook, distortionHook, castShadows, receiveShadows, dissolve,
                edgeSoftness, atlasPlayback, erosionMaskId, maskScaleU, maskScaleV,
                maskScrollU, maskScrollV, maskInvert, lightingMode, lightingEmission,
                materialFeatures);
        }

        /** Immutable program/instance identity; history owns replacement, not a second state store. */
        public MaterialDefinition withAuthoredProgram(String resourceId, BlendMode blend) {
            return withAuthoredProgram(resourceId,blend,1,1,false);
        }

        public MaterialDefinition withAuthoredProgram(String resourceId, BlendMode blend,
                int columns,int rows,boolean animatedAtlas) {
            return withAuthoredProgram(resourceId,blend,columns,rows,animatedAtlas,LightingMode.UNLIT);
        }

        /** Cold authored shader metadata; shader evaluation is native/GPU-owned. */
        public MaterialDefinition withAuthoredProgram(String resourceId, BlendMode blend,
                int columns,int rows,boolean animatedAtlas,LightingMode lighting) {
            if(columns<1 || columns>16 || rows<1 || rows>16 || (!animatedAtlas && (columns!=1 || rows!=1)))
                throw new IllegalArgumentException("vfx_authored_program_atlas_contract");
            SolumVfxResourceCatalog.Resource resource=SolumVfxResourceCatalog.find(resourceId);
            if(resource==null || resource.type!=SolumVfxResourceCatalog.Type.MATERIAL
                    || resource.materialPath!=SolumVfxResourceCatalog.MaterialPath.AUTHORED_FUNCTION)
                throw new IllegalArgumentException("vfx_authored_program_resource_required");
            return new MaterialDefinition(resourceId,revision+1,color,emissive,opacity,blend,
                blend==BlendMode.OPAQUE?DepthBehavior.TEST_AND_WRITE:DepthBehavior.TEST_NO_WRITE,
                textureId,columns,rows,SolumVfxParameterSource.constant(0),dissolveMaskId,
                fresnel,meshPbrHook,distortionHook,castShadows,receiveShadows,dissolve,edgeSoftness,
                animatedAtlas?AtlasPlayback.ANIMATED:AtlasPlayback.STATIC,erosionMaskId,maskScaleU,maskScaleV,maskScrollU,maskScrollV,maskInvert,
                lighting,lightingEmission,features);
        }

        /** Rebinds the canonical per-particle color while preserving the full material contract. */
        public MaterialDefinition withColorSource(SolumVfxColorSource source) {
            return new MaterialDefinition(id, revision + 1, source, emissive, opacity, blendMode,
                depthBehavior, textureId, flipbookColumns, flipbookRows, uvScroll, dissolveMaskId,
                fresnel, meshPbrHook, distortionHook, castShadows, receiveShadows, dissolve,
                edgeSoftness, atlasPlayback, erosionMaskId, maskScaleU, maskScaleV,
                maskScrollU, maskScrollV, maskInvert, lightingMode, lightingEmission, features);
        }

        public MaterialDefinition withSurfaceSources(SolumVfxParameterSource dissolve,
                SolumVfxParameterSource edgeSoftness) {
            return preserveContract(new MaterialDefinition(id, revision + 1, color, emissive, opacity, blendMode,
                depthBehavior, textureId, flipbookColumns, flipbookRows, uvScroll,
                dissolveMaskId, fresnel, meshPbrHook, distortionHook, castShadows,
                receiveShadows, dissolve, edgeSoftness));
        }

        public MaterialDefinition withTextureResource(
                String nextTextureId, int columns, int rows) {
            return preserveContract(new MaterialDefinition(id, revision + 1L, color, emissive, opacity, blendMode,
                depthBehavior, nextTextureId, columns, rows, uvScroll, dissolveMaskId, fresnel,
                meshPbrHook, distortionHook, castShadows, receiveShadows, dissolve, edgeSoftness));
        }

        /** Atomic cold authoring of coupled texture/blend/light contracts; compiler admits capabilities. */
        public MaterialDefinition withSurfaceBinding(String texture, int columns, int rows,
                BlendMode blend, LightingMode lighting, float emission) {
            if (columns<1 || columns>16 || rows<1 || rows>16 || blend==null || lighting==null
                    || !Float.isFinite(emission) || emission<0 || emission>64)
                throw new IllegalArgumentException("MATERIAL_SURFACE_INPUT_INVALID");
            return new MaterialDefinition(id, revision + 1, color, emissive, opacity, blend,
                depthBehavior, texture, columns, rows, uvScroll, dissolveMaskId, fresnel,
                meshPbrHook, distortionHook, castShadows, receiveShadows, dissolve, edgeSoftness,
                atlasPlayback, erosionMaskId, maskScaleU, maskScaleV, maskScrollU, maskScrollV,
                maskInvert, lighting, emission, features);
        }

        public MaterialDefinition withSource(String field, SolumVfxParameterSource source) {
            if (!("dissolve".equals(field) || "edgeSoftness".equals(field)
                    || "emissive".equals(field) || "opacity".equals(field)
                    || "uvScroll".equals(field))) throw new IllegalArgumentException("UNKNOWN_MATERIAL_SOURCE");
            return preserveContract(new MaterialDefinition(id, revision + 1, color,
                "emissive".equals(field) ? source : emissive,
                "opacity".equals(field) ? source : opacity, blendMode, depthBehavior, textureId,
                flipbookColumns, flipbookRows, "uvScroll".equals(field) ? source : uvScroll,
                dissolveMaskId, fresnel, meshPbrHook, distortionHook, castShadows, receiveShadows,
                "dissolve".equals(field) ? source : dissolve,
                "edgeSoftness".equals(field) ? source : edgeSoftness));
        }
    }

    /** Compact typed module. Vector and scalar sources are interpreted by module type. */
    public static final class Module {
        public final String id;
        public final Stage stage;
        public final ModuleType type;
        public final boolean enabled;
        public final SolumVfxParameterSource x;
        public final SolumVfxParameterSource y;
        public final SolumVfxParameterSource z;
        public final SolumVfxParameterSource value;
        public final CollisionMode collisionMode;
        public final CollisionResponse collisionResponse;

        public Module(
                String id, ModuleType type, boolean enabled,
                SolumVfxParameterSource x, SolumVfxParameterSource y,
                SolumVfxParameterSource z, SolumVfxParameterSource value,
                CollisionMode collisionMode, CollisionResponse collisionResponse) {
            this(id, defaultStage(type), type, enabled, x, y, z, value,
                collisionMode, collisionResponse);
        }

        public Module(
                String id, Stage stage, ModuleType type, boolean enabled,
                SolumVfxParameterSource x, SolumVfxParameterSource y,
                SolumVfxParameterSource z, SolumVfxParameterSource value,
                CollisionMode collisionMode, CollisionResponse collisionResponse) {
            this.id = safeId(id, "module");
            this.stage = stage == null ? defaultStage(type) : stage;
            this.type = type == null ? ModuleType.INITIAL_VELOCITY : type;
            this.enabled = enabled;
            this.x = x == null ? SolumVfxParameterSource.constant(0) : x;
            this.y = y == null ? SolumVfxParameterSource.constant(0) : y;
            this.z = z == null ? SolumVfxParameterSource.constant(0) : z;
            this.value = value == null ? SolumVfxParameterSource.constant(0) : value;
            this.collisionMode = collisionMode == null ? CollisionMode.NONE : collisionMode;
            this.collisionResponse = collisionResponse == null
                ? CollisionResponse.KILL : collisionResponse;
        }

        public static Module scalar(String id, ModuleType type, SolumVfxParameterSource value) {
            return new Module(id, type, true, null, null, null, value,
                CollisionMode.NONE, CollisionResponse.KILL);
        }

        public static Module vector(
                String id, ModuleType type, SolumVfxParameterSource x,
                SolumVfxParameterSource y, SolumVfxParameterSource z) {
            return new Module(id, type, true, x, y, z, null,
                CollisionMode.NONE, CollisionResponse.KILL);
        }

        public static Module dynamicMaterial0(String id, SolumVfxParameterSource x,
                SolumVfxParameterSource y, SolumVfxParameterSource z,
                SolumVfxParameterSource w) {
            return new Module(id, Stage.UPDATE, ModuleType.DYNAMIC_MATERIAL_0, true,
                x, y, z, w, CollisionMode.NONE, CollisionResponse.KILL);
        }

        public static Module collision(
                String id, CollisionMode mode, CollisionResponse response) {
            return new Module(id, ModuleType.COLLISION, true, null, null, null, null,
                mode, response);
        }

        boolean valid() {
            return x.isFiniteAndBounded() && y.isFiniteAndBounded()
                && z.isFiniteAndBounded() && value.isFiniteAndBounded();
        }

        String toCanonicalJson() {
            return "{\"id\":\"" + id + "\",\"stage\":\"" + stage.name()
                + "\",\"type\":\"" + type.name()
                + "\",\"enabled\":" + enabled + ",\"x\":" + x.toCanonicalJson()
                + ",\"y\":" + y.toCanonicalJson() + ",\"z\":" + z.toCanonicalJson()
                + ",\"value\":" + value.toCanonicalJson() + ",\"collision\":\""
                + collisionMode.name() + "\",\"response\":\""
                + collisionResponse.name() + "\"}";
        }

        private static Stage defaultStage(ModuleType type) {
            if (type == ModuleType.MESH_INITIAL_AXIS_SCALE) return Stage.INITIALIZE;
            ModuleType actual = type == null ? ModuleType.INITIAL_VELOCITY : type;
            if (actual == ModuleType.INITIAL_VELOCITY
                    || actual == ModuleType.RADIAL_VELOCITY
                    || actual == ModuleType.SPRITE_PIVOT
                    || actual == ModuleType.SPRITE_SIZE_RANGE
                    || actual == ModuleType.SPRITE_SIZE_RECT_RANGE
                    || actual == ModuleType.CONTINUOUS_EMISSION
                    || actual == ModuleType.SPAWN_RATE
                    || actual == ModuleType.INSTANT_BURST
                    || actual == ModuleType.EMISSION_PHASE
                    || actual == ModuleType.CROSS_PLANE_VOLUME
                    || actual == ModuleType.RIBBON_VOLUME
                    || actual == ModuleType.LAYER_DELAY
                    || actual == ModuleType.SURFACE_OFFSET
                    || actual == ModuleType.RECEIVER_HEMISPHERE
                    || actual == ModuleType.ALIGN_TO_VELOCITY
                    || actual == ModuleType.MESH_VELOCITY_FRAME
                    || actual == ModuleType.MESH_INITIAL_ROTATION
                    || actual == ModuleType.POSITION_OFFSET
                    || actual == ModuleType.ALIGN_TO_SURFACE
                    || actual == ModuleType.BEAM_DIRECTION) return Stage.INITIALIZE;
            if (actual == ModuleType.COLLISION) return Stage.EVENT;
            return Stage.UPDATE;
        }
    }

    public static final class EventBinding {
        public final String id;
        public final EventTrigger trigger;
        public final EventActionType action;
        public final String targetId;
        public final SolumVfxParameterSource threshold;
        public final SolumVfxWorldEffectRequest.Type worldEffectType;

        public EventBinding(
                String id, EventTrigger trigger, EventActionType action, String targetId,
                SolumVfxParameterSource threshold,
                SolumVfxWorldEffectRequest.Type worldEffectType) {
            this.id = safeId(id, "event");
            this.trigger = trigger == null ? EventTrigger.ON_SPAWN : trigger;
            this.action = action == null ? EventActionType.SPAWN_CHILD : action;
            this.targetId = safeId(targetId, "none");
            this.threshold = threshold == null
                ? SolumVfxParameterSource.constant(0) : threshold;
            this.worldEffectType = worldEffectType == null
                ? SolumVfxWorldEffectRequest.Type.NONE : worldEffectType;
        }

        boolean valid() { return threshold.isFiniteAndBounded(); }

        String toCanonicalJson() {
            return "{\"id\":\"" + id + "\",\"trigger\":\"" + trigger.name()
                + "\",\"action\":\"" + action.name() + "\",\"target\":\""
                + targetId + "\",\"threshold\":" + threshold.toCanonicalJson()
                + ",\"worldEffect\":\"" + worldEffectType.name() + "\"}";
        }
    }

    public static final class Layer {
        public final String id;
        public final long revision;
        public final boolean enabled;
        public final Space space;
        public final SpawnShape spawnShape;
        public final RendererType renderer;
        public final SurfaceFilter surfaceFilter;
        public final int budget;
        public final SolumVfxParameterSource lifetime;
        public final SolumVfxParameterSource spawnRadius;
        public final SolumVfxParameterSource size;
        public final MaterialDefinition material;
        public final Module[] modules;
        public final EventBinding[] events;
        public final String meshResourceId;
        public final String maskResourceId;
        public final CoverageMode coverageMode;
        public final SolumVfxBirthProgram birthProgram;
        public final SolumVfxBirthProgram updateProgram;

        public Layer(
                String id, long revision, boolean enabled, Space space, SpawnShape spawnShape,
                RendererType renderer, SurfaceFilter surfaceFilter, int budget,
                SolumVfxParameterSource lifetime, SolumVfxParameterSource spawnRadius,
                SolumVfxParameterSource size, MaterialDefinition material,
                Module[] modules, EventBinding[] events, String meshResourceId,
                String maskResourceId) {
            this(id, revision, enabled, space, spawnShape, renderer, surfaceFilter, budget,
                lifetime, spawnRadius, size, material, modules, events, meshResourceId,
                maskResourceId, CoverageMode.AUTO);
        }

        public Layer(
                String id, long revision, boolean enabled, Space space, SpawnShape spawnShape,
                RendererType renderer, SurfaceFilter surfaceFilter, int budget,
                SolumVfxParameterSource lifetime, SolumVfxParameterSource spawnRadius,
                SolumVfxParameterSource size, MaterialDefinition material,
                Module[] modules, EventBinding[] events, String meshResourceId,
                String maskResourceId, CoverageMode coverageMode) {
            this(id, revision, enabled, space, spawnShape, renderer, surfaceFilter, budget,
                lifetime, spawnRadius, size, material, modules, events, meshResourceId,
                maskResourceId, coverageMode, null);
        }

        private Layer(String id, long revision, boolean enabled, Space space, SpawnShape spawnShape,
                RendererType renderer, SurfaceFilter surfaceFilter, int budget,
                SolumVfxParameterSource lifetime, SolumVfxParameterSource spawnRadius,
                SolumVfxParameterSource size, MaterialDefinition material,
                Module[] modules, EventBinding[] events, String meshResourceId,
                String maskResourceId, CoverageMode coverageMode, SolumVfxBirthProgram birthProgram) {
            this(id,revision,enabled,space,spawnShape,renderer,surfaceFilter,budget,lifetime,spawnRadius,
                size,material,modules,events,meshResourceId,maskResourceId,coverageMode,birthProgram,null);
        }

        private Layer(String id,long revision,boolean enabled,Space space,SpawnShape spawnShape,
                RendererType renderer,SurfaceFilter surfaceFilter,int budget,
                SolumVfxParameterSource lifetime,SolumVfxParameterSource spawnRadius,
                SolumVfxParameterSource size,MaterialDefinition material,Module[] modules,EventBinding[] events,
                String meshResourceId,String maskResourceId,CoverageMode coverageMode,
                SolumVfxBirthProgram birthProgram,SolumVfxBirthProgram updateProgram) {
            this.id = safeId(id, "layer");
            this.revision = Math.max(1L, revision);
            this.enabled = enabled;
            this.space = space == null ? Space.WORLD : space;
            this.spawnShape = spawnShape == null ? SpawnShape.POINT : spawnShape;
            this.renderer = renderer == null ? RendererType.SPRITE : renderer;
            this.surfaceFilter = surfaceFilter == null ? SurfaceFilter.ANY : surfaceFilter;
            this.budget = budget; // Compiler owns admission; never silently truncate author intent.
            this.lifetime = lifetime == null ? SolumVfxParameterSource.constant(1) : lifetime;
            this.spawnRadius = spawnRadius == null
                ? SolumVfxParameterSource.constant(0) : spawnRadius;
            this.size = size == null ? SolumVfxParameterSource.constant(0.1f) : size;
            this.material = material == null ? defaultMaterial(id) : material;
            this.modules = modules == null ? new Module[0] : modules.clone();
            this.events = events == null ? new EventBinding[0] : events.clone();
            this.meshResourceId = safeId(meshResourceId, "none");
            this.maskResourceId = safeId(maskResourceId, "none");
            this.coverageMode = coverageMode == null ? CoverageMode.AUTO : coverageMode;
            this.birthProgram = birthProgram;
            this.updateProgram=updateProgram;
        }

        public Layer withBirthProgram(SolumVfxBirthProgram program) {
            if(program==null || program.updateProgram) throw new IllegalArgumentException("vfx_birth_program_missing_or_wrong_stage");
            if(updateProgram!=null)requireSourcePair(program,updateProgram);
            return new Layer(id, revision, enabled, space, spawnShape, renderer, surfaceFilter,
                budget, SolumVfxParameterSource.constant(program.maximumLifetime), spawnRadius,
                size, material, modules, events, meshResourceId, maskResourceId, coverageMode, program,updateProgram);
        }

        Layer copyForAuthoring() {
            return new Layer(id, revision, enabled, space, spawnShape, renderer,
                surfaceFilter, budget, lifetime, spawnRadius, size, material,
                modules, events, meshResourceId, maskResourceId, coverageMode,
                birthProgram, updateProgram);
        }

        public Layer withMaterialDefinition(MaterialDefinition next) {
            if(next==null)throw new IllegalArgumentException("vfx_layer_material_missing");
            if(next==material)return this;
            return new Layer(id,revision+1,enabled,space,spawnShape,renderer,surfaceFilter,
                budget,lifetime,spawnRadius,size,next,modules,events,meshResourceId,
                maskResourceId,coverageMode,birthProgram,updateProgram);
        }

        public Layer withSourceUpdateProgram(SolumVfxBirthProgram program) {
            requireSourcePair(birthProgram,program);
            return new Layer(id,revision,enabled,space,spawnShape,renderer,surfaceFilter,budget,lifetime,
                spawnRadius,size,material,modules,events,meshResourceId,maskResourceId,coverageMode,birthProgram,program);
        }

        private static void requireSourcePair(SolumVfxBirthProgram birth,SolumVfxBirthProgram update) {
            if(birth==null || update==null || birth.updateProgram || !update.updateProgram
                    || !birth.sourceSha256.equals(update.sourceSha256) || birth.gpu!=update.gpu
                    || birth.localSpace!=update.localSpace || birth.sourceIdentity==null
                    || update.sourceIdentity==null
                    || !birth.sourceIdentity.endsWith(".SpawnScript")
                    || !update.sourceIdentity.equals(birth.sourceIdentity.substring(0,
                        birth.sourceIdentity.length()-".SpawnScript".length())+".UpdateScript"))
                throw new IllegalArgumentException("vfx_source_update_spawn_pair_unverified");
        }

        boolean valid() {
            if (!lifetime.isFiniteAndBounded() || !spawnRadius.isFiniteAndBounded()
                    || !size.isFiniteAndBounded() || !material.valid()) return false;
            for (Module module : modules) if (module == null || !module.valid()) return false;
            for (EventBinding event : events) if (event == null || !event.valid()) return false;
            return true;
        }

        boolean hasTrigger(EventTrigger trigger) {
            if (events.length == 0) return trigger == EventTrigger.ON_SPAWN;
            for (EventBinding event : events) if (event.trigger == trigger) return true;
            return false;
        }

        String toCanonicalJson() {
            StringBuilder json = new StringBuilder(384);
            json.append("{\"id\":\"").append(id).append("\",\"revision\":")
                .append(revision).append(",\"enabled\":").append(enabled)
                .append(",\"space\":\"").append(space.name()).append("\",\"shape\":\"")
                .append(spawnShape.name()).append("\",\"renderer\":\"")
                .append(renderer.name()).append("\",\"surface\":\"")
                .append(surfaceFilter.name()).append("\",\"budget\":").append(budget)
                .append(",\"lifetime\":").append(lifetime.toCanonicalJson())
                .append(",\"radius\":").append(spawnRadius.toCanonicalJson())
                .append(",\"size\":").append(size.toCanonicalJson())
                .append(",\"material\":").append(material.toCanonicalJson())
                .append(",\"mesh\":\"").append(meshResourceId)
                .append("\",\"mask\":\"").append(maskResourceId)
                .append("\",\"coverage\":\"").append(coverageMode.name())
                .append("\",\"modules\":[");
            for (int i = 0; i < modules.length; i++) {
                if (i > 0) json.append(',');
                json.append(modules[i].toCanonicalJson());
            }
            json.append("],\"events\":[");
            for (int i = 0; i < events.length; i++) {
                if (i > 0) json.append(',');
                json.append(events[i].toCanonicalJson());
            }
            json.append(']');
            if(birthProgram!=null) json.append(",\"birthProgram\":").append(birthProgram.canonicalJson());
            if(updateProgram!=null)json.append(",\"updateProgram\":").append(updateProgram.canonicalJson());
            return json.append('}').toString();
        }
    }

    public final String id;
    public final long revision;
    public final Layer[] layers;
    public final String capabilityId;
    public final String eventChannelId;

    /** Cold-path snapshot: detach every public mutable container. */
    SolumVfxSystem copyForAuthoring() {
        Layer[] copy = new Layer[layers.length];
        for (int i = 0; i < copy.length; i++) {
            copy[i] = layers[i] == null ? null : layers[i].copyForAuthoring();
        }
        return new SolumVfxSystem(id, revision, copy, capabilityId, eventChannelId);
    }

    public SolumVfxSystem(String id, long revision, Layer[] layers, String capabilityId) {
        this(id, revision, layers, capabilityId, "none");
    }

    public SolumVfxSystem(
            String id, long revision, Layer[] layers, String capabilityId,
            String eventChannelId) {
        this.id = safeId(id, "system");
        this.revision = Math.max(1L, revision);
        this.layers = layers == null ? new Layer[0] : layers.clone();
        this.capabilityId = safeId(capabilityId, "solum.vfx.system.v2");
        this.eventChannelId = safeId(eventChannelId, "none");
    }

    public SolumVfxSystem withLayers(Layer[] nextLayers) {
        return new SolumVfxSystem(
            id, revision + 1L, nextLayers, capabilityId, eventChannelId);
    }

    /** Generic authoring seed. It is ordinary canonical data, never a preset execution branch. */
    public static Layer authoringLayer(String id) {
        MaterialDefinition material = material(
            safeId(id, "layer") + "_material",
            0.22f, 0.76f, 1.0f, 0.95f,
            0.74f, 0.28f, 1.0f, 0.0f,
            1.0f, true, 2, 2);
        return new Layer(id, 1L, true, Space.WORLD, SpawnShape.SPHERE,
            RendererType.FLIPBOOK, SurfaceFilter.ANY, 12,
            SolumVfxParameterSource.constant(1.4f),
            SolumVfxParameterSource.constant(0.75f),
            SolumVfxParameterSource.curve(0.04f, 0.12f, 0.10f, 0.0f),
            material,
            new Module[] {
                Module.vector("rise", ModuleType.INITIAL_VELOCITY,
                    SolumVfxParameterSource.constant(0.0f),
                    SolumVfxParameterSource.randomRange(0.15f, 0.65f),
                    SolumVfxParameterSource.constant(0.0f)),
                Module.scalar("drift", ModuleType.TURBULENCE,
                    SolumVfxParameterSource.noise(-0.06f, 0.06f, 3.0f)),
                Module.scalar("fade", ModuleType.OPACITY_OVER_LIFETIME,
                    SolumVfxParameterSource.curve(0.0f, 1.0f, 0.55f, 0.0f))
            },
            new EventBinding[] {event("spawn", EventTrigger.ON_SPAWN,
                EventActionType.ENABLE_LAYER)},
            "none", "hero_atlas");
    }

    public boolean valid() {
        if (layers.length == 0 || layers.length > MAX_LAYERS) return false;
        int totalBudget = 0;
        for (Layer layer : layers) {
            if (layer == null || !layer.valid()) return false;
            totalBudget += layer.budget;
        }
        return totalBudget <= 256;
    }

    public int maximumQuads() {
        int peak = 0;
        for (SurfaceFilter surface : SurfaceFilter.values()) {
            if (surface == SurfaceFilter.ANY) continue;
            int total = 0;
            for (Layer layer : layers) if (layer.enabled && layer.renderer != RendererType.LIGHT
                    && (layer.surfaceFilter == SurfaceFilter.ANY || layer.surfaceFilter == surface)) {
                total += outputQuadBudget(layer);
            }
            peak = Math.max(peak, total);
        }
        return peak;
    }

    /** Particle slots and emitted tube quads are distinct budgets. */
    public static int outputQuadBudget(Layer layer) {
        for (Module module : layer.modules) {
            if (module.enabled && module.type == ModuleType.LINKED_PARTICLE_TUBE) {
                if (module.value.kind != SolumVfxParameterSource.Kind.CONSTANT
                        || module.value.a() < 3 || module.value.a() > 8
                        || module.value.a() != (int)module.value.a()) return 513;
                return Math.max(0, layer.budget - 1) * (int)module.value.a();
            }
        }
        return layer.budget;
    }

    public String toCanonicalJson() {
        StringBuilder json = new StringBuilder(1024);
        json.append("{\"schema\":\"").append(SCHEMA).append("\",\"id\":\"")
            .append(id).append("\",\"revision\":").append(revision)
            .append(",\"capability\":\"").append(capabilityId)
            .append("\",\"eventChannel\":\"").append(eventChannelId)
            .append("\",\"layers\":[");
        for (int i = 0; i < layers.length; i++) {
            if (i > 0) json.append(',');
            json.append(layers[i].toCanonicalJson());
        }
        return json.append("]}").toString();
    }

    static SolumVfxSystem preset(
            SolumVfxRecipe.Archetype archetype, long revision,
            float pr, float pg, float pb, float ar, float ag, float ab,
            float intensity, float size, float speed, float duration,
            float ribbonWidth, int sparkBudget, float lightIntensity) {
        if (archetype == SolumVfxRecipe.Archetype.PROJECTILE) {
            return projectile(revision, pr, pg, pb, ar, ag, ab, intensity, size, speed,
                duration, ribbonWidth, sparkBudget, lightIntensity);
        }
        if (archetype == SolumVfxRecipe.Archetype.AREA) {
            return groundSummon(revision, pr, pg, pb, ar, ag, ab, intensity, size,
                duration, lightIntensity);
        }
        if (archetype == SolumVfxRecipe.Archetype.SURFACE_REACTION) {
            return reactiveImpact(revision, pr, pg, pb, ar, ag, ab, intensity, size,
                duration, sparkBudget, lightIntensity);
        }
        if (archetype == SolumVfxRecipe.Archetype.WEATHER_FIELD) {
            return reactiveEnvironmental(revision, pr, pg, pb, ar, ag, ab,
                intensity, size, duration, lightIntensity);
        }
        if (archetype == SolumVfxRecipe.Archetype.SMOKE) {
            return smoke(revision, pr, pg, pb, ar, ag, ab, size, duration);
        }
        if (archetype == SolumVfxRecipe.Archetype.FIRE) {
            return fire(revision, pr, pg, pb, ar, ag, ab,
                intensity, size, duration, sparkBudget, lightIntensity);
        }
        if (archetype == SolumVfxRecipe.Archetype.SPARKS) {
            return sparks(revision, pr, pg, pb, ar, ag, ab,
                intensity, size, duration, sparkBudget, lightIntensity);
        }
        if (archetype == SolumVfxRecipe.Archetype.LIGHTNING) {
            return lightning(revision, size, duration, lightIntensity);
        }
        if (archetype == SolumVfxRecipe.Archetype.WHIRLWIND) {
            return whirlwind(revision, pr, pg, pb, ar, ag, ab,
                intensity, size, duration, sparkBudget, lightIntensity);
        }
        return null;
    }

    /**
     * Donor-informed but SOLUM-authored translation of a layered fire whirlwind.
     * Three typed mesh sheets and one velocity streak layer share the same intrinsic vortex
     * field.  The presenter consumes only canonical modules and resource capabilities.
     */
    private static SolumVfxSystem whirlwind(
            long revision, float pr, float pg, float pb, float ar, float ag, float ab,
            float intensity, float size, float duration, int sparkBudget,
            float lightIntensity) {
        EventBinding spawn = event(
            "whirlwind_start", EventTrigger.ON_SPAWN, EventActionType.ENABLE_LAYER);
        MaterialDefinition hot = additiveTextureMaterial(
            "whirlwind_hot_slash", 1.0f, Math.max(pg, .32f), Math.max(pb, .025f), 1.0f,
            Math.max(pr, .78f), Math.max(pg, .08f), Math.max(pb, .01f), 0.0f,
            intensity * 1.85f, "solum.plasma_wake", 1, 1)
            .withSource("opacity", SolumVfxParameterSource.curve(0.0f, 1.0f, .72f, 0.0f))
            .withSource("dissolve", SolumVfxParameterSource.curve(.18f, .04f, .24f, .92f))
            .withSource("uvScroll", SolumVfxParameterSource.constant(1.55f))
            .withContract(AtlasPlayback.STATIC, "effekseer_cc0.noise03",
                1.9f, 1.15f, .52f, -.08f, false)
            .withMaterialFeatures(MaterialFeatureSet.of(
                "effekseer_cc0.trail03.alpha", "effekseer_cc0.gradient01",
                "effekseer_cc0.alpha_remap01", "none", "effekseer_cc0.flow03",
                1.0f, .92f, .30f, 0.0f, .07f, -1.4f, .18f));
        MaterialDefinition warm = additiveTextureMaterial(
            "whirlwind_warm_slash", 1.0f, .58f, .08f, .92f,
            Math.max(pr, .70f), Math.max(pg, .055f), Math.max(pb, .008f), 0.0f,
            intensity * 1.42f, "solum.plasma_wake", 1, 1)
            .withSource("opacity", SolumVfxParameterSource.curve(0.0f, .88f, .58f, 0.0f))
            .withSource("dissolve", SolumVfxParameterSource.curve(.30f, .08f, .32f, .96f))
            .withSource("uvScroll", SolumVfxParameterSource.constant(-1.15f))
            .withContract(AtlasPlayback.STATIC, "effekseer_cc0.noise03",
                1.55f, 1.32f, -.40f, .12f, false);
        MaterialDefinition dark = new MaterialDefinition(
            "whirlwind_dark_sheath", 1L,
            SolumVfxColorSource.gradient(.15f, .032f, .012f, .72f,
                .025f, .010f, .008f, 0.0f),
            SolumVfxParameterSource.constant(.78f),
            SolumVfxParameterSource.curve(0.0f, .72f, .42f, 0.0f),
            BlendMode.ALPHA, DepthBehavior.TEST_NO_WRITE,
            "effekseer_cc0.trail03", 1, 1,
            SolumVfxParameterSource.constant(.38f), "effekseer_cc0.trail03.alpha",
            false, false, false, false, false)
            .withSurfaceSources(SolumVfxParameterSource.curve(.12f, .04f, .46f, .98f),
                SolumVfxParameterSource.constant(.08f));
        MaterialDefinition spark = additiveTextureMaterial(
            "whirlwind_sparks", 1.0f, .82f, .30f, 1.0f,
            1.0f, .18f, .025f, 0.0f, intensity * 1.65f,
            "effekseer_cc0.fire_flipbook", 4, 4);

        Layer[] layers = {
            whirlwindSlashLayer("whirlwind_fire_a", 1L, 3, .60f,
                .78f * size, .58f * size, hot, 7.4f, 2.20f, .26f, spawn),
            whirlwindSlashLayer("whirlwind_fire_b", 1L, 3, .60f,
                .54f * size, .48f * size, warm, -8.2f, 2.80f, -.18f, spawn),
            whirlwindSlashLayer("whirlwind_dark", 1L, 2, .62f,
                .91f * size, .70f * size, dark, 5.8f, 1.65f, .42f, spawn),
            layerWithResources("whirlwind_sparks", Space.WORLD, SpawnShape.SHELL,
                RendererType.BEAM_LINE, SurfaceFilter.ANY,
                Math.max(14, Math.min(28, sparkBudget)), .72f,
                .72f * size, .018f * size, spark,
                new Module[] {
                    Module.scalar("continuous", ModuleType.CONTINUOUS_EMISSION,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("velocity_alignment", ModuleType.ALIGN_TO_VELOCITY,
                        SolumVfxParameterSource.constant(1)),
                    Module.vector("spark_radial", ModuleType.RADIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(.42f, 1.28f),
                        SolumVfxParameterSource.randomRange(-.18f, .56f),
                        SolumVfxParameterSource.constant(0)),
                    vortexModule("spark_vortex", 8.4f, 0.0f, 1.0f, .10f),
                    Module.scalar("spark_drag", ModuleType.DRAG,
                        SolumVfxParameterSource.constant(.22f)),
                    Module.scalar("spark_turbulence", ModuleType.TURBULENCE,
                        SolumVfxParameterSource.noise(-.055f, .055f, 9)),
                    Module.scalar("spark_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.18f, 1.0f, .68f, 0.0f))
                }, new EventBinding[] {spawn}, "effekseer_cc0.fire_flipbook",
                "effekseer_cc0.fire_flipbook.alpha"),
            layerWithResources("whirlwind_light", Space.WORLD, SpawnShape.POINT,
                RendererType.LIGHT, SurfaceFilter.ANY, 1, duration,
                3.2f * size, 1.0f, hot,
                new Module[] {
                    Module.scalar("continuous_light", ModuleType.CONTINUOUS_EMISSION,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("light_pulse", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.68f, 1.0f, .74f, .68f))
                }, new EventBinding[] {spawn}, hot.textureId,
                hot.dissolveMaskId)
        };
        return new SolumVfxSystem(
            "solum_fire_whirlwind_v1", revision, layers,
            "FILAMENT_VFX_LAYERED_V3", "WhirlwindChannel");
    }

    private static Layer whirlwindSlashLayer(
            String id, long revision, int budget, float lifetime, float radius, float size,
            MaterialDefinition material, float angularSpeed, float rise, float phase,
            EventBinding spawn) {
        return new Layer(id, revision, true, Space.WORLD, SpawnShape.RING,
            RendererType.MESH, SurfaceFilter.ANY, budget,
            SolumVfxParameterSource.constant(lifetime),
            SolumVfxParameterSource.constant(radius),
            SolumVfxParameterSource.constant(size), material,
            new Module[] {
                Module.scalar("continuous", ModuleType.CONTINUOUS_EMISSION,
                    SolumVfxParameterSource.constant(1)),
                Module.vector("rise", ModuleType.INITIAL_VELOCITY,
                    SolumVfxParameterSource.constant(0),
                    SolumVfxParameterSource.constant(rise),
                    SolumVfxParameterSource.constant(0)),
                Module.scalar("align", ModuleType.ALIGN_TO_VELOCITY,
                    SolumVfxParameterSource.constant(1)),
                new Module("mesh_velocity_frame", ModuleType.MESH_VELOCITY_FRAME, true,
                    SolumVfxParameterSource.constant(0),
                    SolumVfxParameterSource.constant(1),
                    SolumVfxParameterSource.constant(0),
                    SolumVfxParameterSource.constant((float)(Math.PI * 2.0)),
                    CollisionMode.NONE, CollisionResponse.KILL),
                vortexModule("vortex", angularSpeed, 0.0f, 1.0f, .10f),
                Module.scalar("repel", ModuleType.REPULSOR,
                    SolumVfxParameterSource.constant(.20f)),
                Module.scalar("phase", ModuleType.ANGULAR_VELOCITY,
                    SolumVfxParameterSource.constant(phase)),
                Module.scalar("grow", ModuleType.SCALE_OVER_LIFETIME,
                    SolumVfxParameterSource.curve(.42f, 1.0f, 1.18f, .72f)),
                Module.scalar("fade", ModuleType.OPACITY_OVER_LIFETIME,
                    SolumVfxParameterSource.curve(0.0f, 1.0f, .62f, 0.0f))
            }, new EventBinding[] {spawn}, "imported.mesh.slash_v1",
            material.dissolveMaskId, CoverageMode.QUAD);
    }

    /** VORTEX value is radians/second; xyz is the normalized local-space axis. */
    private static Module vortexModule(
            String id, float radiansPerSecond, float axisX, float axisY, float axisZ) {
        return new Module(id, ModuleType.VORTEX, true,
            SolumVfxParameterSource.constant(axisX),
            SolumVfxParameterSource.constant(axisY),
            SolumVfxParameterSource.constant(axisZ),
            SolumVfxParameterSource.constant(radiansPerSecond),
            CollisionMode.NONE, CollisionResponse.KILL);
    }

    private static SolumVfxSystem projectile(
            long revision, float pr, float pg, float pb, float ar, float ag, float ab,
            float intensity, float size, float speed, float duration, float ribbonWidth,
            int sparks, float lightIntensity) {
        float releaseDelay = Math.max(0.42f, Math.min(0.78f, duration * 0.34f));
        MaterialDefinition core = additiveTextureMaterial("energy_core", 1.0f, .60f, 1.0f, 1.0f,
            pr, pg, pb, 0.10f, intensity * 3.0f, "solum.plasma_core",1,1)
            .withSource("opacity", SolumVfxParameterSource.curve(0.72f, 1.0f, 0.92f, 0.0f))
            .withSource("uvScroll",SolumVfxParameterSource.constant(.85f))
            .withContract(AtlasPlayback.STATIC,"smoke_density",1.6f,1.4f,.25f,-.32f,false)
            .withMaterialFeatures(MaterialFeatureSet.of("solum.plasma_core.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", 1.0f, .72f, .26f, 0, .045f, .18f, -.11f));
        MaterialDefinition accent = additiveTextureMaterial("energy_accent", ar, ag, ab, 0.82f,
            pr, pg, pb, 0.0f, intensity * 2.2f, "effekseer_cc0.trail03",1,1)
            .withSource("opacity", SolumVfxParameterSource.curve(0.0f, 0.86f, 0.64f, 0.0f))
            .withSource("uvScroll",SolumVfxParameterSource.constant(2.2f))
            .withContract(AtlasPlayback.STATIC,"effekseer_cc0.noise03",1.8f,1.35f,.4f,0,false)
            .withMaterialFeatures(MaterialFeatureSet.of("effekseer_cc0.trail03.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", 1.0f, .82f, .34f, 0, .075f, -.75f, .13f));
        MaterialDefinition trailCore = additiveTextureMaterial(
            "energy_trail_core", 1.0f, 0.86f, 1.0f, 0.94f,
            ar, ag, ab, 0.0f, intensity * 2.7f, "effekseer_cc0.trail03", 1, 1)
            .withSource("opacity", SolumVfxParameterSource.curve(0.18f, 0.96f, 0.82f, 0.0f))
            .withSource("uvScroll", SolumVfxParameterSource.constant(3.1f))
            .withContract(AtlasPlayback.STATIC, "effekseer_cc0.noise03", 1.8f, 1.35f,
                0.72f, -0.08f, false)
            .withMaterialFeatures(MaterialFeatureSet.of("effekseer_cc0.trail03.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", 1.0f, .96f, .24f, 0, .055f, -.92f, .08f));
        MaterialDefinition charge = additiveTextureMaterial("energy_charge", ar, ag, ab, 0.72f,
            pr, pg, pb, 0.0f, intensity * 1.8f,"solum.plasma_wake",1,1)
            .withSource("opacity", SolumVfxParameterSource.curve(0.0f, 0.48f, 0.92f, 0.0f))
            .withMaterialFeatures(MaterialFeatureSet.of("solum.plasma_wake.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", .82f, .52f, .18f, 0, .035f, .12f, -.08f));
        MaterialDefinition chargeRing = additiveTextureMaterial(
            "energy_charge_ring", ar, ag, ab, 0.84f,
            pr, pg, pb, 0.0f, intensity * 1.18f,
            "effekseer_cc0.shockring02", 1, 1);
        MaterialDefinition contactBloom = additiveTextureMaterial(
            "energy_contact_bloom", 1.0f, .82f, 1.0f, 1.0f,
            .78f, .08f, .62f, 0.0f, intensity * 3.4f,
            "solum.plasma_hit", 1, 1)
            .withSource("opacity", SolumVfxParameterSource.curve(1.0f, .94f, .46f, 0.0f))
            .withMaterialFeatures(MaterialFeatureSet.of("solum.plasma_hit.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", 1.0f, 1.0f, .24f, 0, .045f, .15f, -.09f));
        MaterialDefinition contactWave = additiveTextureMaterial(
            "energy_contact_wave", 1.0f, .42f, .92f, .92f,
            .36f, .035f, .28f, 0.0f, intensity * 1.32f,
            "effekseer_cc0.shockring02", 1, 1)
            .withMaterialFeatures(MaterialFeatureSet.of("effekseer_cc0.shockring02.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", .88f, .78f, .18f, 0, .024f, .08f, -.04f));
        MaterialDefinition aftermath = new MaterialDefinition(
            "energy_aftermath", 1L,
            SolumVfxColorSource.gradient(.88f,.30f,.76f,1.0f,
                .24f,.10f,.28f,0.0f),
            SolumVfxParameterSource.constant(1.0f),
            SolumVfxParameterSource.curve(0.0f, 0.76f, 0.48f, 0.0f),
            BlendMode.PREMULTIPLIED, DepthBehavior.TEST_NO_WRITE,
            "solum.plasma_dust", 1, 1, SolumVfxParameterSource.constant(0.08f),
            "solum.plasma_dust.alpha", false, false, false, false, false)
            .withLighting(LightingMode.SCENE_LIT, .10f)
            .withMaterialFeatures(MaterialFeatureSet.of("solum.plasma_dust.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01",
                "effekseer_cc0.normal03", "effekseer_cc0.flow03",
                .74f, .24f, .20f, .46f, .055f, .08f, -.12f));
        MaterialDefinition residualCore = smokeMaterial(
            "energy_residual_core", .98f, .38f, .88f, .96f,
            .24f, .07f, .28f, 0.0f, "solum.plasma_dust")
            .withSource("opacity", SolumVfxParameterSource.curve(.82f, .94f, .56f, 0.0f))
            .withSource("uvScroll", SolumVfxParameterSource.constant(.28f))
            .withContract(AtlasPlayback.STATIC, "smoke_density", 1.45f, 1.25f,
                .22f, -.18f, false)
            .withLighting(LightingMode.SCENE_LIT, .62f)
            .withMaterialFeatures(MaterialFeatureSet.of("solum.plasma_dust.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01",
                "effekseer_cc0.normal03", "effekseer_cc0.flow03",
                .82f, .32f, .22f, .58f, .050f, .14f, -.10f));
        MaterialDefinition residualVapor = smokeMaterial(
            "energy_residual_vapor", .62f, .20f, .54f, .92f,
            .12f, .035f, .16f, 0.0f, "smoke_atlas")
            .withSource("opacity", SolumVfxParameterSource.curve(.0f, .74f, .42f, 0.0f))
            .withSource("uvScroll", SolumVfxParameterSource.constant(.12f))
            .withLighting(LightingMode.SCENE_LIT, .18f)
            .withMaterialFeatures(MaterialFeatureSet.of("smoke_atlas.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01",
                "effekseer_cc0.normal03", "effekseer_cc0.flow03",
                .62f, .16f, .14f, .42f, .040f, .05f, -.09f));

        EventBinding motion = new EventBinding("release_motion", EventTrigger.ON_AGE,
            EventActionType.START_MOTION, "self", SolumVfxParameterSource.constant(releaseDelay),
            SolumVfxWorldEffectRequest.Type.NONE);
        EventBinding startCore = new EventBinding("release_core", EventTrigger.ON_AGE,
            EventActionType.ENABLE_LAYER, "projectile_core",
            SolumVfxParameterSource.constant(releaseDelay), SolumVfxWorldEffectRequest.Type.NONE);
        EventBinding startTrail = new EventBinding("release_trail", EventTrigger.ON_AGE,
            EventActionType.ENABLE_LAYER, "projectile_trail",
            SolumVfxParameterSource.constant(releaseDelay), SolumVfxWorldEffectRequest.Type.NONE);
        EventBinding startGlow = new EventBinding("release_glow", EventTrigger.ON_AGE,
            EventActionType.ENABLE_LAYER, "projectile_glow",
            SolumVfxParameterSource.constant(releaseDelay), SolumVfxWorldEffectRequest.Type.NONE);
        EventBinding startOrbit = new EventBinding("release_filaments", EventTrigger.ON_AGE,
            EventActionType.ENABLE_LAYER, "projectile_filaments",
            SolumVfxParameterSource.constant(releaseDelay), SolumVfxWorldEffectRequest.Type.NONE);
        EventBinding startLight = new EventBinding("release_light", EventTrigger.ON_AGE,
            EventActionType.ENABLE_LAYER,"flight_light",SolumVfxParameterSource.constant(releaseDelay),
            SolumVfxWorldEffectRequest.Type.NONE);
        EventBinding stopChargeCore = new EventBinding("release_charge_core", EventTrigger.ON_AGE,
            EventActionType.DISABLE_LAYER, "charge_core",
            SolumVfxParameterSource.constant(releaseDelay + .10f), SolumVfxWorldEffectRequest.Type.NONE);
        EventBinding stopChargeWisps = new EventBinding("release_charge_wisps", EventTrigger.ON_AGE,
            EventActionType.DISABLE_LAYER, "charge_wisps",
            SolumVfxParameterSource.constant(releaseDelay + .10f), SolumVfxWorldEffectRequest.Type.NONE);
        EventBinding stopChargeRing = new EventBinding("release_charge_ring", EventTrigger.ON_AGE,
            EventActionType.DISABLE_LAYER, "charge_ring",
            SolumVfxParameterSource.constant(releaseDelay + .08f), SolumVfxWorldEffectRequest.Type.NONE);
        EventBinding collision = event("impact", EventTrigger.ON_COLLISION,
            EventActionType.SPAWN_CHILD);
        Layer[] layers = {
            layer("charge_core", Space.WORLD, SpawnShape.POINT, RendererType.SPRITE,
                SurfaceFilter.ANY, 3, releaseDelay + 0.16f, 0.01f, 0.23f * size,
                core,
                new Module[] {
                    Module.scalar("charge_volume", ModuleType.CROSS_PLANE_VOLUME,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("charge_roll", ModuleType.ANGULAR_VELOCITY,
                        SolumVfxParameterSource.constant(0.72f)),
                    Module.scalar("charge_grow", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.16f, 0.72f, 1.34f, 0.24f)),
                    Module.scalar("charge_pulse", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.34f, 0.62f, 0.88f, 1.0f))
                }, new EventBinding[] {motion, startCore, startTrail, startGlow, startOrbit,startLight,
                    stopChargeWisps, stopChargeRing, stopChargeCore}),
            // Energy gathering is a converging field of textured packets, not nine straight
            // streaks pretending to be ribbons. ATTRACTOR provides the reusable convergence;
            // ORBIT and non-linear scale retain readable circulation before release.
            layer("charge_wisps", Space.WORLD, SpawnShape.SPHERE, RendererType.SPRITE,
                SurfaceFilter.ANY, 12, releaseDelay + 0.16f, 0.70f * size, 0.060f * size,
                charge, new Module[] {
                    Module.scalar("charge_orbit", ModuleType.ORBIT,
                        SolumVfxParameterSource.constant(4.8f)),
                    Module.scalar("charge_pull", ModuleType.ATTRACTOR,
                        SolumVfxParameterSource.constant(0.96f)),
                    Module.scalar("charge_packet_roll", ModuleType.ANGULAR_VELOCITY,
                        SolumVfxParameterSource.constant(-1.7f)),
                    Module.scalar("charge_packet_contract", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.38f, 0.74f, 1.08f, 0.18f)),
                    Module.scalar("charge_stream_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 0.64f, 1.0f, 0.18f))
                }, new EventBinding[0]),
            layerWithResources("charge_ring", Space.WORLD, SpawnShape.POINT,
                RendererType.SPRITE, SurfaceFilter.ANY, 1, releaseDelay + 0.08f,
                0.0f, 0.33f * size, chargeRing,
                new Module[] {
                    Module.scalar("charge_ring_grow", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.34f, 1.06f, 0.62f, 0.10f)),
                    Module.scalar("charge_ring_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.10f, 0.56f, 0.94f, 0.0f))
                }, new EventBinding[0], "effekseer_cc0.shockring02",
                "effekseer_cc0.shockring02.alpha"),
            layer("projectile_core", Space.EVENT, SpawnShape.POINT, RendererType.SPRITE,
                SurfaceFilter.ANY, 3, duration * 0.52f, 0.02f, 0.22f * size, core,
                new Module[] {
                    Module.scalar("head_volume", ModuleType.CROSS_PLANE_VOLUME,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("align", ModuleType.ALIGN_TO_VELOCITY,
                        SolumVfxParameterSource.constant(1)),
                    Module.vector("core_shape", ModuleType.AXIS_SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.constant(1.28f),
                        SolumVfxParameterSource.constant(0.82f),
                        SolumVfxParameterSource.constant(1.0f))
                }, new EventBinding[0]),
            // A second physical ribbon is an authored core sheath, not another renderer path.
            // The old full-size glow sprite hid the moving head inside a white plasma blob.
            layer("projectile_glow", Space.EVENT, SpawnShape.LINE, RendererType.RIBBON,
                SurfaceFilter.ANY, 21, duration * 0.52f, 0.0f,
                ribbonWidth * size * 0.74f, trailCore,
                new Module[] {
                    Module.scalar("core_volume", ModuleType.RIBBON_VOLUME,
                        SolumVfxParameterSource.constant(3)),
                    Module.scalar("core_flow_surface", ModuleType.RIBBON_FLOW,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("core_trail_length", ModuleType.RIBBON_LENGTH,
                        SolumVfxParameterSource.constant(4.4f)),
                    new Module("core_path_profile", ModuleType.RIBBON_PROFILE, true,
                        SolumVfxParameterSource.curve(.14f,.66f,1.0f,.82f),
                        SolumVfxParameterSource.curve(.24f,.76f,1.0f,.70f),
                        SolumVfxParameterSource.curve(0.0f,.82f,.82f,0.0f),
                        SolumVfxParameterSource.constant(0), null, null),
                    new Module("core_path_advection", ModuleType.COHERENT_ADVECTION, true,
                        SolumVfxParameterSource.constant(.008f),
                        SolumVfxParameterSource.constant(.006f),
                        SolumVfxParameterSource.constant(2.6f),
                        SolumVfxParameterSource.constant(1.4f), null, null),
                    Module.scalar("core_trail_noise", ModuleType.TURBULENCE,
                        SolumVfxParameterSource.noise(-0.018f, 0.018f, 8)),
                    Module.scalar("glow_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.38f, 0.92f, 0.80f, 0.0f))
                }, new EventBinding[0]),
            layer("projectile_trail", Space.EVENT, SpawnShape.LINE, RendererType.RIBBON,
                SurfaceFilter.ANY, 24, duration * 0.52f, 0, ribbonWidth * size * 1.42f, accent,
                new Module[] {
                    Module.scalar("trail_volume", ModuleType.RIBBON_VOLUME,
                        SolumVfxParameterSource.constant(2)),
                    Module.scalar("flow_surface",ModuleType.RIBBON_FLOW,SolumVfxParameterSource.constant(1)),
                    Module.scalar("trail_length",ModuleType.RIBBON_LENGTH,SolumVfxParameterSource.constant(4.6f)),
                    new Module("trail_path_profile", ModuleType.RIBBON_PROFILE, true,
                        SolumVfxParameterSource.curve(.12f,.72f,1.16f,.88f),
                        SolumVfxParameterSource.curve(.28f,.82f,1.0f,.76f),
                        SolumVfxParameterSource.curve(0.0f,.94f,.88f,0.0f),
                        SolumVfxParameterSource.constant(0), null, null),
                    new Module("trail_path_advection", ModuleType.COHERENT_ADVECTION, true,
                        SolumVfxParameterSource.constant(.024f),
                        SolumVfxParameterSource.constant(.018f),
                        SolumVfxParameterSource.constant(3.4f),
                        SolumVfxParameterSource.constant(1.8f), null, null),
                    Module.scalar("trail_noise", ModuleType.TURBULENCE,
                        SolumVfxParameterSource.noise(-0.025f, 0.025f, 5)),
                    Module.scalar("trail_taper", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.54f, 0.92f, 0.76f, 0.0f))
                }, new EventBinding[0]),
            // A compact tri-planar aura makes the projectile head readable from every view.
            // The previous four orbiting dots looked like detached debug particles.
            layer("projectile_filaments", Space.EVENT, SpawnShape.POINT,
                RendererType.SPRITE, SurfaceFilter.ANY, 3, duration * 0.52f,
                0.01f * size, 0.31f * size, charge,
                new Module[] {
                    Module.scalar("head_aura_volume", ModuleType.CROSS_PLANE_VOLUME,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("head_aura_roll", ModuleType.ANGULAR_VELOCITY,
                        SolumVfxParameterSource.constant(1.9f)),
                    Module.scalar("head_aura_pulse", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.72f, 1.08f, .86f, .52f)),
                    Module.scalar("head_aura_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.82f, 1.0f, .74f, 0.0f))
                }, new EventBinding[0]),
            // Compact contact nucleus. The previous large explosion bitmap produced a
            // symmetric cloud flower; the previous duplicate ring left a hollow impact.
            // This keeps one physical layer; residual volume and surface damage follow later.
            layer("impact_flash", Space.EVENT, SpawnShape.HEMISPHERE,
                RendererType.SPRITE, SurfaceFilter.ANY, 3, duration * 0.085f,
                0.0f, 0.58f * size, contactBloom,
                new Module[] {
                    Module.scalar("flash_receiver_front", ModuleType.RECEIVER_HEMISPHERE,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("flash_volume", ModuleType.CROSS_PLANE_VOLUME,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("flash_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.18f, 0.88f, 1.36f, 0.34f)),
                    Module.scalar("flash_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.96f, 0.48f, 0.0f))
                }, new EventBinding[] {collision,
                    new EventBinding("end_flight_core",EventTrigger.ON_COLLISION,EventActionType.DISABLE_LAYER,
                        "projectile_core",SolumVfxParameterSource.constant(0),SolumVfxWorldEffectRequest.Type.NONE),
                    new EventBinding("end_flight_glow",EventTrigger.ON_COLLISION,EventActionType.DISABLE_LAYER,
                        "projectile_glow",SolumVfxParameterSource.constant(0),SolumVfxWorldEffectRequest.Type.NONE),
                    new EventBinding("end_flight_filaments",EventTrigger.ON_COLLISION,EventActionType.DISABLE_LAYER,
                        "projectile_filaments",SolumVfxParameterSource.constant(0),SolumVfxWorldEffectRequest.Type.NONE),
                    new EventBinding("end_flight_light",EventTrigger.ON_COLLISION,EventActionType.DISABLE_LAYER,
                        "flight_light",SolumVfxParameterSource.constant(0),SolumVfxWorldEffectRequest.Type.NONE)
                }),
            layerWithResources("impact_energy_wave", Space.EVENT, SpawnShape.POINT,
                RendererType.SPRITE, SurfaceFilter.ANY, 1, duration * .18f,
                0.0f, .72f * size, contactWave,
                new Module[] {
                    Module.scalar("wave_surface", ModuleType.ALIGN_TO_SURFACE,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("wave_offset", ModuleType.SURFACE_OFFSET,
                        SolumVfxParameterSource.constant(.025f * size)),
                    Module.scalar("wave_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.12f, .72f, 1.42f, 2.05f)),
                    Module.scalar("wave_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, .84f, .28f, 0.0f))
                }, new EventBinding[] {collision}, "effekseer_cc0.shockring02",
                "effekseer_cc0.shockring02.alpha"),
            layerWithResources("impact_residual_mass", Space.EVENT, SpawnShape.HEMISPHERE,
                RendererType.SPRITE, SurfaceFilter.ANY, 3, duration * 0.46f,
                0.0f, 0.76f * size, residualCore,
                new Module[] {
                    Module.scalar("mass_receiver_front", ModuleType.RECEIVER_HEMISPHERE,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("mass_volume", ModuleType.CROSS_PLANE_VOLUME,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("mass_delay", ModuleType.LAYER_DELAY,
                        SolumVfxParameterSource.constant(0.032f)),
                    Module.scalar("mass_roll", ModuleType.ANGULAR_VELOCITY,
                        SolumVfxParameterSource.constant(-0.34f)),
                    new Module("mass_flow", ModuleType.COHERENT_ADVECTION, true,
                        SolumVfxParameterSource.constant(0.78f),
                        SolumVfxParameterSource.constant(0.46f), null,
                        SolumVfxParameterSource.constant(0.065f), null, null),
                    Module.vector("mass_deform", ModuleType.AXIS_SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.64f, 0.92f, 1.28f, 1.62f),
                        SolumVfxParameterSource.curve(0.48f, 0.88f, 1.18f, 1.42f),
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("mass_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.24f, 0.82f, 1.08f, 1.36f)),
                    Module.scalar("mass_dissolve", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 0.72f, 0.38f, 0.0f))
                }, new EventBinding[] {collision}, "solum.plasma_dust",
                "solum.plasma_dust.alpha"),
            layer("impact_sparks", Space.EVENT, SpawnShape.HEMISPHERE,
                RendererType.BEAM_LINE, SurfaceFilter.ANY, Math.min(36, sparks),
                duration * 0.28f, 0.072f * size, 0.022f * size, accent,
                new Module[] {
                    Module.scalar("spark_delay", ModuleType.LAYER_DELAY,
                        SolumVfxParameterSource.constant(0.018f)),
                    Module.vector("spark_velocity", ModuleType.RADIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(4.5f, 9.0f),
                        SolumVfxParameterSource.randomRange(0.08f, 0.92f),
                        SolumVfxParameterSource.constant(0)),
                    Module.scalar("spark_align", ModuleType.ALIGN_TO_VELOCITY,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("spark_birth_window", ModuleType.EMISSION_PHASE,
                        SolumVfxParameterSource.constant(0.08f)),
                    Module.scalar("spark_gravity", ModuleType.GRAVITY,
                        SolumVfxParameterSource.constant(7.5f)),
                    Module.scalar("spark_drag", ModuleType.DRAG,
                        SolumVfxParameterSource.constant(0.16f)),
                    Module.scalar("spark_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.82f, 0.32f, 0.0f)),
                    Module.collision("spark_contact", CollisionMode.GROUND,
                        CollisionResponse.BOUNCE)
                }, new EventBinding[] {collision}),
            layerWithResources("impact_aftermath", Space.EVENT, SpawnShape.HEMISPHERE,
                RendererType.SPRITE, SurfaceFilter.ANY, 13, duration * 0.82f,
                0.24f * size, 0.52f * size, residualVapor,
                new Module[] {
                    Module.scalar("aftermath_receiver_volume", ModuleType.RECEIVER_HEMISPHERE,
                        SolumVfxParameterSource.constant(0.32f)),
                    Module.scalar("aftermath_delay", ModuleType.LAYER_DELAY,
                        SolumVfxParameterSource.constant(0.11f)),
                    Module.scalar("aftermath_birth_window", ModuleType.EMISSION_PHASE,
                        SolumVfxParameterSource.constant(0.32f)),
                    Module.vector("aftermath_drift", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(-0.18f, 0.18f),
                        SolumVfxParameterSource.randomRange(0.08f, 0.34f),
                        SolumVfxParameterSource.randomRange(-0.18f, 0.18f)),
                    Module.scalar("aftermath_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.22f, 0.62f, 1.05f, 1.34f)),
                    Module.scalar("aftermath_drift_noise", ModuleType.TURBULENCE,
                        SolumVfxParameterSource.noise(-0.025f, 0.025f, 1.8f)),
                    Module.scalar("aftermath_dissolve", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 0.82f, 0.44f, 0.0f))
                }, new EventBinding[] {collision}, "smoke_atlas",
                "smoke_atlas.alpha"),
            layer("impact_light", Space.EVENT, SpawnShape.POINT, RendererType.LIGHT,
                SurfaceFilter.ANY, 1, duration * 0.10f, 5 * size, lightIntensity, core,
                new Module[] {
                    Module.scalar("impact_light_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.58f, 0.12f, 0.0f))
                }, new EventBinding[] {collision}),
            layer("charge_light",Space.WORLD,SpawnShape.POINT,RendererType.LIGHT,
                SurfaceFilter.ANY,1,releaseDelay,3,1,core,
                new Module[]{Module.scalar("charge_light_curve",ModuleType.OPACITY_OVER_LIFETIME,
                    SolumVfxParameterSource.curve(0,.25f,.7f,1))},new EventBinding[0]),
            layer("flight_light",Space.EVENT,SpawnShape.POINT,RendererType.LIGHT,
                SurfaceFilter.ANY,1,duration*.52f,3,1,core,new Module[0],new EventBinding[0]),
            layerWithResources("impact_scar",Space.EVENT,SpawnShape.POINT,RendererType.DECAL_HOOK,
                SurfaceFilter.STONE,1,duration*1.4f,0,.50f*size,
                smokeMaterial("energy_scar",.13f,.08f,.12f,1,.12f,.10f,.12f,1),
                new Module[]{Module.scalar("scar_delay",ModuleType.LAYER_DELAY,
                    SolumVfxParameterSource.constant(0.028f)),
                    Module.scalar("scar_hold",ModuleType.OPACITY_OVER_LIFETIME,
                    SolumVfxParameterSource.curve(.9f,1,1,.4f))},new EventBinding[]{collision},
                "smoke_atlas","smoke_atlas.alpha"),
            layerWithResources("impact_hot_fragments",Space.EVENT,SpawnShape.HEMISPHERE,RendererType.MESH,
                SurfaceFilter.STONE,4,duration*.9f,.03f,.055f*size,
                additiveTextureMaterial("cooling_fragments",1,.45f,.80f,1,.3f,.16f,.25f,0,
                    .9f,"effekseer_cc0.debris",1,1),
                new Module[]{Module.scalar("fragment_delay",ModuleType.LAYER_DELAY,
                    SolumVfxParameterSource.constant(0.045f)),
                    Module.vector("fragment_launch",ModuleType.RADIAL_VELOCITY,
                    SolumVfxParameterSource.randomRange(1.4f,4.5f),
                    SolumVfxParameterSource.randomRange(.15f,.9f),SolumVfxParameterSource.constant(0)),
                    Module.scalar("fragment_gravity",ModuleType.GRAVITY,SolumVfxParameterSource.constant(9.8f)),
                    Module.scalar("fragment_spin",ModuleType.ANGULAR_VELOCITY,SolumVfxParameterSource.randomRange(-4,4))},
                new EventBinding[]{collision},"effekseer_cc0.debris","effekseer_cc0.debris.alpha")
        };
        return new SolumVfxSystem("charged_energy_projectile_v3", revision, layers,
            "FILAMENT_VFX_LAYERED_V3");
    }

    private static SolumVfxSystem groundSummon(
            long revision, float pr, float pg, float pb, float ar, float ag, float ab,
            float intensity, float size, float duration, float lightIntensity) {
        MaterialDefinition rune = material("sigil_rune", pr, pg, pb, 0.92f,
            ar, ag, ab, 0.2f, intensity, true, 2, 2)
            .withMaterialFeatures(MaterialFeatureSet.of("hero_atlas.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", .64f, .72f, .18f, 0, .028f, .08f, -.05f));
        MaterialDefinition mote = material("sigil_mote", ar, ag, ab, 0.8f,
            pr, pg, pb, 0, intensity, false, 2, 2)
            .withMaterialFeatures(MaterialFeatureSet.of("hero_atlas.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", .72f, .52f, .14f, 0, .035f, .06f, -.08f));
        MaterialDefinition authoredCircle = additiveTextureMaterial(
            "sigil_authored_circle", pr, pg, pb, 0.94f,
            ar, ag, ab, 0.05f, intensity * 1.35f,
            "effekseer_cc0.magiccircle", 1, 1)
            .withMaterialFeatures(MaterialFeatureSet.of("effekseer_cc0.magiccircle.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", .88f, .82f, .16f, 0, .018f, .03f, -.02f));
        MaterialDefinition surge = additiveTextureMaterial(
            "sigil_energy_surge", .92f, .86f, 1.0f, .98f,
            pr, pg, pb, 0.0f, intensity * 2.4f, "solum.plasma_core", 1, 1)
            .withSource("opacity", SolumVfxParameterSource.curve(0.0f, .92f, .72f, 0.0f))
            .withMaterialFeatures(MaterialFeatureSet.of("solum.plasma_core.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", .96f, .92f, .22f, 0, .045f, .08f, -.14f));
        MaterialDefinition releaseWave = additiveTextureMaterial(
            "sigil_release_wave", .78f, .72f, 1.0f, .94f,
            ar, ag, ab, 0.0f, intensity * 1.5f, "effekseer_cc0.shockring", 1, 1)
            .withMaterialFeatures(MaterialFeatureSet.of("effekseer_cc0.shockring.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", .90f, .82f, .16f, 0, .022f, .06f, -.03f));
        MaterialDefinition skillFragments = additiveTextureMaterial(
            "sigil_hot_fragments", 1.0f, .66f, .24f, 1.0f,
            .62f, .18f, 1.0f, 0.0f, intensity * 1.08f,
            "effekseer_cc0.debris", 1, 1);
        EventBinding spawn = event("summon", EventTrigger.ON_SPAWN,
            EventActionType.ENABLE_LAYER);
        Layer[] layers = {
            layerWithResources("sigil_surface", Space.WORLD, SpawnShape.POINT,
                RendererType.SPRITE, SurfaceFilter.ANY, 1, duration, 0.0f,
                2.1f * size, authoredCircle,
                new Module[] {
                    Module.scalar("surface_orientation", ModuleType.ALIGN_TO_SURFACE,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("spin", ModuleType.ANGULAR_VELOCITY,
                    SolumVfxParameterSource.constant(0.72f)),
                    Module.scalar("pulse", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.2f, 1, 0.92f, 0.15f)) },
                new EventBinding[] {spawn}, "effekseer_cc0.magiccircle",
                "effekseer_cc0.magiccircle.alpha"),
            layer("sigil_inner", Space.WORLD, SpawnShape.DISC, RendererType.FLIPBOOK,
                SurfaceFilter.ANY, 14, duration, 1.1f * size, 0.13f * size, mote,
                new Module[] { Module.vector("rise", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.constant(0),
                        SolumVfxParameterSource.constant(0.7f),
                        SolumVfxParameterSource.constant(0)),
                    Module.scalar("orbit", ModuleType.ORBIT,
                        SolumVfxParameterSource.constant(-1.15f)) },
                new EventBinding[] {spawn}),
            layer("sigil_beam", Space.WORLD, SpawnShape.LINE, RendererType.BEAM_LINE,
                SurfaceFilter.ANY, 4, duration, 2.8f * size, 0.12f * size, rune,
                new Module[] {
                    Module.scalar("beam_delay", ModuleType.LAYER_DELAY,
                        SolumVfxParameterSource.constant(.16f)),
                    Module.scalar("noise", ModuleType.TURBULENCE,
                        SolumVfxParameterSource.noise(-0.08f, 0.08f, 5)),
                    Module.scalar("beam_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, .92f, .46f, 0.0f)) },
                new EventBinding[] {spawn}),
            // One compact tri-planar surge bridges the floor gather into the release.
            // The previous composition jumped directly from a circle to unrelated smoke.
            layer("sigil_energy_column", Space.WORLD, SpawnShape.POINT,
                RendererType.SPRITE, SurfaceFilter.ANY, 3, duration * .38f,
                0.0f, .68f * size, surge,
                new Module[] {
                    Module.scalar("column_delay", ModuleType.LAYER_DELAY,
                        SolumVfxParameterSource.constant(.18f)),
                    Module.scalar("column_volume", ModuleType.CROSS_PLANE_VOLUME,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.vector("column_shape", ModuleType.AXIS_SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.46f, .58f, .74f, .92f),
                        SolumVfxParameterSource.curve(.28f, .82f, 1.72f, 2.42f),
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("column_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.18f, .82f, 1.18f, 1.42f)),
                    Module.scalar("column_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 1.0f, .64f, 0.0f))
                }, new EventBinding[] {spawn}),
            layerWithResources("sigil_release_wave", Space.WORLD, SpawnShape.RING,
                RendererType.RIBBON, SurfaceFilter.ANY, 36, duration * .28f,
                .72f * size, .10f * size, releaseWave,
                new Module[] {
                    Module.scalar("release_delay", ModuleType.LAYER_DELAY,
                        SolumVfxParameterSource.constant(.46f)),
                    Module.scalar("release_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.18f, .82f, 1.72f, 2.74f)),
                    Module.scalar("release_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, .88f, .34f, 0.0f))
                }, new EventBinding[] {spawn}, "effekseer_cc0.shockring",
                "effekseer_cc0.shockring.alpha"),
            layerWithResources("sigil_release_fragments", Space.WORLD,
                SpawnShape.HEMISPHERE, RendererType.MESH, SurfaceFilter.ANY, 18,
                duration * .52f, .18f * size, .050f * size, skillFragments,
                new Module[] {
                    Module.scalar("fragment_delay", ModuleType.LAYER_DELAY,
                        SolumVfxParameterSource.constant(.44f)),
                    Module.scalar("fragment_birth", ModuleType.EMISSION_PHASE,
                        SolumVfxParameterSource.constant(.12f)),
                    Module.vector("fragment_launch", ModuleType.RADIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(1.4f, 4.6f),
                        SolumVfxParameterSource.randomRange(.22f, .92f),
                        SolumVfxParameterSource.constant(0.0f)),
                    Module.scalar("fragment_gravity", ModuleType.GRAVITY,
                        SolumVfxParameterSource.constant(8.4f)),
                    Module.scalar("fragment_spin", ModuleType.ANGULAR_VELOCITY,
                        SolumVfxParameterSource.randomRange(-5.5f, 5.5f)),
                    Module.scalar("fragment_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, .92f, .54f, 0.0f))
                }, new EventBinding[] {spawn}, "effekseer_cc0.debris",
                "effekseer_cc0.debris.alpha"),
            layer("sigil_light", Space.WORLD, SpawnShape.POINT, RendererType.LIGHT,
                SurfaceFilter.ANY, 1, duration, 4.5f * size, lightIntensity * 0.65f,
                rune, new Module[0], new EventBinding[] {spawn})
        };
        return new SolumVfxSystem("ground_summon_sigil_v2", revision, layers,
            "FILAMENT_VFX_LAYERED_V2");
    }

    private static SolumVfxSystem reactiveImpact(
            long revision, float pr, float pg, float pb, float ar, float ag, float ab,
            float intensity, float size, float duration, int sparks, float lightIntensity) {
        EventBinding collision = event("surface_hit", EventTrigger.ON_COLLISION,
            EventActionType.SPAWN_CHILD);
        EventBinding world = new EventBinding("surface_world_request",
            EventTrigger.ON_COLLISION, EventActionType.WORLD_EFFECT_REQUEST,
            "authoritative_world", SolumVfxParameterSource.eventValue("energy", 1, 0),
            SolumVfxWorldEffectRequest.Type.SURFACE_REACTION);
        MaterialDefinition stone = additiveTextureMaterial("stone_fragments",
            0.30f, 0.27f, 0.23f, 1, 0.18f, 0.16f, 0.14f, 0,
            intensity * 0.36f, "effekseer_cc0.debris", 1, 1);
        MaterialDefinition metal = material("metal_sparks", 1, 0.72f, 0.18f, 1,
            1, 0.95f, 0.68f, 0, intensity * 1.35f, true, 2, 2);
        MaterialDefinition water = material("water_splash", 0.08f, 0.62f, 1, 0.82f,
            0.38f, 0.9f, 1, 0, intensity, false, 2, 2);
        MaterialDefinition flash = additiveTextureMaterial("impact_flash",
            1.0f, 0.76f, 0.28f, 1.0f, 1.0f, 0.30f, 0.04f, 0.0f,
            intensity * 2.2f, "effekseer_cc0.hit", 1, 1)
            .withSurfaceSources(SolumVfxParameterSource.constant(0.025f),
                SolumVfxParameterSource.constant(0.035f))
            .withMaterialFeatures(MaterialFeatureSet.of("effekseer_cc0.hit.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", .92f, 1.0f, .18f, 0, .035f, .16f, -.10f));
        MaterialDefinition shock = additiveTextureMaterial("impact_shockwave",
            1.0f, 0.48f, 0.08f, 0.82f, 0.42f, 0.10f, 0.015f, 0.0f,
            intensity * 0.45f, "effekseer_cc0.shockring02", 1, 1)
            .withMaterialFeatures(MaterialFeatureSet.of("effekseer_cc0.shockring02.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", .80f, .52f, .12f, 0, .025f, .08f, -.04f));
        MaterialDefinition ignition = additiveTextureMaterial("impact_ignition_volume",
            1.0f, .92f, .62f, 1.0f, 1.0f, .12f, .015f, 0.0f,
            intensity * 2.85f, "solum.ignition_rgba", 4, 4)
            .withSource("opacity", SolumVfxParameterSource.curve(.72f, 1.0f, .86f, 0.0f))
            .withContract(AtlasPlayback.ANIMATED, "effekseer_cc0.noise03",
                1.32f, 1.18f, .14f, -.08f, false)
            .withMaterialFeatures(MaterialFeatureSet.of("solum.ignition_rgba.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", .94f, .92f, .18f, 0, .028f, .04f, -.10f));
        MaterialDefinition hotLobes = additiveTextureMaterial("impact_hot_lobes",
            1.0f, .56f, .08f, .96f, .64f, .06f, .01f, 0.0f,
            intensity * 1.7f, "effekseer_cc0.fire_flipbook", 4, 4)
            .withContract(AtlasPlayback.ANIMATED, "effekseer_cc0.noise03",
                1.6f, 1.35f, .24f, -.12f, false)
            .withMaterialFeatures(MaterialFeatureSet.of("effekseer_cc0.fire_flipbook.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01", "none",
                "effekseer_cc0.flow03", .90f, .72f, .16f, 0, .035f, .06f, -.12f));
        MaterialDefinition dust = smokeMaterial("impact_dust",
            0.38f, 0.30f, 0.22f, 0.76f, 0.12f, 0.105f, 0.095f, 0.0f,
            "effekseer_cc0.smoke02")
            .withSource("opacity", SolumVfxParameterSource.curve(0.0f, .92f, .58f, 0.0f))
            .withLighting(LightingMode.SCENE_LIT, .035f)
            .withMaterialFeatures(MaterialFeatureSet.of("effekseer_cc0.smoke02.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01",
                "effekseer_cc0.normal03", "effekseer_cc0.flow03",
                .72f, .12f, .14f, .64f, .065f, .07f, -.12f));
        MaterialDefinition scar = smokeMaterial("surface_damage_lit",
            0.22f,0.18f,0.13f,1.0f,0.18f,0.14f,0.10f,1.0f)
            .withMaterialFeatures(MaterialFeatureSet.of("smoke_atlas.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01",
                "effekseer_cc0.normal03", "effekseer_cc0.flow03",
                .48f, .16f, .10f, .72f, .018f, 0, 0));
        Layer[] layers = {
            layerWithResources("impact_surface_decal", Space.EVENT, SpawnShape.POINT,
                RendererType.DECAL_HOOK, SurfaceFilter.STONE, 1, duration*3.0f,
                0.0f, 0.85f*size, scar,
                new Module[] { Module.scalar("scar_reveal", ModuleType.OPACITY_OVER_LIFETIME,
                    SolumVfxParameterSource.curve(0.7f,1.0f,1.0f,0.0f)) },
                new EventBinding[] {collision,world}, "smoke_atlas", "smoke_atlas.alpha"),
            layerWithResources("impact_contact_flash", Space.EVENT, SpawnShape.POINT,
                RendererType.SPRITE, SurfaceFilter.ANY, 1, duration * 0.16f,
                0.0f, 1.42f * size, flash,
                new Module[] {
                    Module.scalar("surface_orientation", ModuleType.ALIGN_TO_SURFACE,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("flash_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.18f, 0.82f, 1.25f, 1.55f)),
                    Module.scalar("flash_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.82f, 0.28f, 0.0f))
                }, new EventBinding[] {collision, world}, "effekseer_cc0.hit",
                "effekseer_cc0.hit.alpha"),
            layerWithResources("impact_surface_wave", Space.EVENT, SpawnShape.POINT,
                RendererType.SPRITE, SurfaceFilter.ANY, 1, duration * 0.25f,
                0.0f, 0.82f * size, shock,
                new Module[] {
                    Module.scalar("surface_orientation", ModuleType.ALIGN_TO_SURFACE,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("wave_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.08f, 0.72f, 1.62f, 2.45f)),
                    Module.scalar("wave_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.72f, 0.20f, 0.0f))
                }, new EventBinding[] {collision, world}, "effekseer_cc0.shockring02",
                "effekseer_cc0.shockring02.alpha"),
            // The contact flash now hands its visible mass to an animated hot volume before
            // smoke takes over.  This is a data-authored phase bridge, not a preset branch.
            layerWithResources("impact_ignition_volume", Space.EVENT, SpawnShape.HEMISPHERE,
                RendererType.FLIPBOOK, SurfaceFilter.ANY, 3, duration * .44f,
                0.0f, .68f * size, ignition,
                new Module[] {
                    Module.scalar("ignition_receiver_front", ModuleType.RECEIVER_HEMISPHERE,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("ignition_volume", ModuleType.CROSS_PLANE_VOLUME,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("ignition_animation", ModuleType.UV_ANIMATION,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("ignition_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.18f, .72f, 1.08f, 1.34f)),
                    Module.vector("ignition_shape", ModuleType.AXIS_SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.82f, 1.02f, 1.16f, 1.28f),
                        SolumVfxParameterSource.curve(.72f, .94f, 1.18f, 1.42f),
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("ignition_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.82f, 1.0f, .72f, 0.0f))
                }, new EventBinding[] {collision, world}, "solum.ignition_rgba",
                "solum.ignition_rgba.alpha"),
            layerWithResources("impact_hot_lobes", Space.EVENT, SpawnShape.HEMISPHERE,
                RendererType.FLIPBOOK, SurfaceFilter.ANY, 7, duration * .52f,
                .18f * size, .34f * size, hotLobes,
                new Module[] {
                    Module.scalar("hot_delay", ModuleType.LAYER_DELAY,
                        SolumVfxParameterSource.constant(.045f)),
                    Module.scalar("hot_birth", ModuleType.EMISSION_PHASE,
                        SolumVfxParameterSource.constant(.12f)),
                    Module.vector("hot_outward", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(-.62f, .62f),
                        SolumVfxParameterSource.randomRange(.24f, 1.08f),
                        SolumVfxParameterSource.randomRange(-.62f, .62f)),
                    Module.scalar("hot_animation", ModuleType.UV_ANIMATION,
                        SolumVfxParameterSource.constant(1.0f)),
                    new Module("hot_flow", ModuleType.COHERENT_ADVECTION, true,
                        SolumVfxParameterSource.constant(.52f),
                        SolumVfxParameterSource.constant(.34f), null,
                        SolumVfxParameterSource.constant(.08f), null, null),
                    Module.scalar("hot_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(.34f, .78f, 1.08f, 1.36f)),
                    Module.scalar("hot_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 1.0f, .54f, 0.0f))
                }, new EventBinding[] {collision, world}, "effekseer_cc0.fire_flipbook",
                "effekseer_cc0.fire_flipbook.alpha"),
            layerWithResources("impact_dust", Space.EVENT, SpawnShape.HEMISPHERE,
                RendererType.SPRITE, SurfaceFilter.ANY, 13, duration * 1.18f,
                0.18f * size, 0.58f * size, dust,
                new Module[] {
                    Module.scalar("dust_delay", ModuleType.LAYER_DELAY,
                        SolumVfxParameterSource.constant(.10f)),
                    Module.scalar("dust_birth", ModuleType.EMISSION_PHASE,
                        SolumVfxParameterSource.constant(.22f)),
                    Module.vector("dust_outward", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(-1.45f, 1.45f),
                        SolumVfxParameterSource.randomRange(0.42f, 1.65f),
                        SolumVfxParameterSource.randomRange(-1.45f, 1.45f)),
                    new Module("dust_flow", ModuleType.COHERENT_ADVECTION, true,
                        SolumVfxParameterSource.constant(.72f),
                        SolumVfxParameterSource.constant(.44f), null,
                        SolumVfxParameterSource.constant(.12f), null, null),
                    Module.scalar("dust_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.22f, 0.94f, 1.62f, 2.15f)),
                    Module.scalar("dust_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 0.82f, 0.46f, 0.0f))
                }, new EventBinding[] {collision, world}, "effekseer_cc0.smoke02",
                "effekseer_cc0.smoke02.alpha"),
            layerWithResources("stone_chips", Space.EVENT, SpawnShape.HEMISPHERE,
                RendererType.MESH,
                SurfaceFilter.STONE, 24, duration * 1.15f, 0.12f * size, 0.065f * size, stone,
                new Module[] {
                    Module.vector("debris_launch", ModuleType.RADIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(0.8f,3.5f),
                        SolumVfxParameterSource.randomRange(0.15f,0.85f),
                        SolumVfxParameterSource.constant(0)),
                    Module.scalar("gravity", ModuleType.GRAVITY,
                    SolumVfxParameterSource.constant(9.8f)),
                    Module.scalar("angular", ModuleType.ANGULAR_VELOCITY,
                        SolumVfxParameterSource.randomRange(-5, 5)),
                    Module.collision("stick", CollisionMode.GROUND, CollisionResponse.STICK) },
                new EventBinding[] {collision, world}, "effekseer_cc0.debris",
                "effekseer_cc0.debris.alpha"),
            layer("metal_sparks", Space.EVENT, SpawnShape.HEMISPHERE, RendererType.BEAM_LINE,
                SurfaceFilter.METAL, Math.min(44, sparks + 8), duration * 0.75f,
                0.055f * size, 0.026f * size, metal,
                new Module[] {
                    Module.vector("impact_velocity", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(-4.8f, 4.8f),
                        SolumVfxParameterSource.randomRange(1.5f, 7.0f),
                        SolumVfxParameterSource.randomRange(-4.8f, 4.8f)),
                    Module.scalar("impact_alignment", ModuleType.ALIGN_TO_VELOCITY,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("gravity", ModuleType.GRAVITY,
                    SolumVfxParameterSource.constant(9.8f)),
                    Module.scalar("drag", ModuleType.DRAG,
                        SolumVfxParameterSource.constant(0.25f)),
                    Module.collision("bounce", CollisionMode.RAY_SEGMENT,
                        CollisionResponse.BOUNCE) }, new EventBinding[] {collision, world}),
            layer("water_ripple", Space.WORLD, SpawnShape.RING, RendererType.RIBBON,
                SurfaceFilter.WATER, 28, duration * 1.2f, 2.4f * size,
                0.065f * size, water,
                new Module[] { Module.scalar("spread", ModuleType.SCALE_OVER_LIFETIME,
                    SolumVfxParameterSource.curve(0.1f, 0.9f, 1.8f, 2.4f)),
                    Module.scalar("fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1, 0.82f, 0.42f, 0)) },
                new EventBinding[] {collision, world}),
            layer("water_droplets", Space.EVENT, SpawnShape.HEMISPHERE,
                RendererType.FLIPBOOK, SurfaceFilter.WATER, Math.min(36, sparks), duration,
                1.2f * size, 0.055f * size, water,
                new Module[] { Module.scalar("gravity", ModuleType.GRAVITY,
                    SolumVfxParameterSource.constant(3.4f)),
                    Module.collision("splash_child", CollisionMode.GROUND,
                        CollisionResponse.SPAWN_EVENT) }, new EventBinding[] {collision, world}),
            layer("impact_light", Space.EVENT, SpawnShape.POINT, RendererType.LIGHT,
                SurfaceFilter.ANY, 1, duration * 0.55f, 4 * size, lightIntensity * 0.8f,
                metal, new Module[0], new EventBinding[] {collision})
        };
        return new SolumVfxSystem("reactive_surface_impact_v3", revision, layers,
            "FILAMENT_VFX_LAYERED_V3");
    }

    private static SolumVfxSystem reactiveEnvironmental(
            long revision, float pr, float pg, float pb, float ar, float ag, float ab,
            float intensity, float size, float duration, float lightIntensity) {
        EventBinding signal = event(
            "shared_signal", EventTrigger.ON_SIGNAL, EventActionType.ENABLE_LAYER);
        MaterialDefinition dust = material(
            "shared_dust_energy", pr, pg, pb, 0.82f,
            ar, ag, ab, 0.0f, intensity * 0.82f, true, 2, 2);
        Layer[] layers = {
            layer("shared_motes", Space.EVENT, SpawnShape.HEMISPHERE,
                RendererType.FLIPBOOK, SurfaceFilter.ANY, 6, duration,
                0.72f * size, 0.075f * size, dust,
                new Module[] {
                    Module.vector("event_normal_velocity", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.constant(0.0f),
                        SolumVfxParameterSource.eventValue("energy", 0.32f, 0.12f),
                        SolumVfxParameterSource.constant(0.0f)),
                    Module.scalar("world_wind", ModuleType.TURBULENCE,
                        SolumVfxParameterSource.worldValue("wind", 0.08f, 0.015f)),
                    Module.scalar("fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 1.0f, 0.62f, 0.0f))
                }, new EventBinding[] {signal}),
            layer("shared_ground_wave", Space.WORLD, SpawnShape.RING,
                RendererType.RIBBON, SurfaceFilter.ANY, 6, duration * 0.72f,
                1.35f * size, 0.055f * size, dust,
                new Module[] { Module.scalar("wave", ModuleType.SCALE_OVER_LIFETIME,
                    SolumVfxParameterSource.curve(0.12f, 0.72f, 1.35f, 1.8f)) },
                new EventBinding[] {signal}),
            layer("shared_normal_streak", Space.EVENT, SpawnShape.CONE,
                RendererType.BEAM_LINE, SurfaceFilter.ANY, 2, duration * 0.52f,
                0.88f * size, 0.026f * size, dust,
                new Module[] { Module.scalar("drag", ModuleType.DRAG,
                    SolumVfxParameterSource.constant(0.22f)) },
                new EventBinding[] {signal})
        };
        return new SolumVfxSystem(
            "reactive_environmental_field_v3", revision, layers,
            "FILAMENT_VFX_LAYERED_V3", "ImpactChannel");
    }

    private static SolumVfxSystem smoke(
            long revision, float pr, float pg, float pb, float ar, float ag, float ab,
            float size, float duration) {
        EventBinding signal = event(
            "smoke_emit", EventTrigger.ON_SIGNAL, EventActionType.ENABLE_LAYER);
        MaterialDefinition body = smokeMaterial(
            "smoke_body_material", pr, pg, pb, 0.62f,
            ar, ag, ab, 0.72f, "smoke_atlas")
            .withLighting(LightingMode.SCENE_LIT, .02f)
            .withMaterialFeatures(MaterialFeatureSet.of("smoke_atlas.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01",
                // Decorative spiral normals are not coherent with this smoke density.
                // Artists can still author an explicit density-matched normal channel.
                "none", "effekseer_cc0.flow03",
                .65f, .08f, .12f, 0.0f, .055f, .06f, -.11f));
        MaterialDefinition wisp = smokeMaterial(
            "smoke_wisp_material", ar, ag, ab, 0.70f,
            pr, pg, pb, 0.52f, "smoke_atlas")
            .withLighting(LightingMode.SCENE_LIT, .012f)
            .withMaterialFeatures(MaterialFeatureSet.of("smoke_atlas.alpha",
                "effekseer_cc0.gradient01", "effekseer_cc0.alpha_remap01",
                "none", "effekseer_cc0.flow03",
                .58f, .06f, .10f, 0.0f, .045f, .04f, -.09f));
        Layer[] layers = {
            layerWithResources("smoke_body", Space.WORLD, SpawnShape.CONE,
                RendererType.FLIPBOOK, SurfaceFilter.ANY, 6, duration,
                0.46f * size, 0.48f * size, body,
                new Module[] {
                    Module.vector("buoyancy", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(-0.26f, 0.26f),
                        SolumVfxParameterSource.randomRange(0.38f, 1.08f),
                        SolumVfxParameterSource.randomRange(-0.26f, 0.26f)),
                    new Module("curl", ModuleType.COHERENT_ADVECTION, true,
                        SolumVfxParameterSource.constant(1.2f),
                        SolumVfxParameterSource.constant(0.65f), null,
                        SolumVfxParameterSource.constant(0.22f), null, null),
                    Module.vector("body_aspect", ModuleType.AXIS_SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.72f, 1.05f, 1.38f, 1.65f),
                        SolumVfxParameterSource.curve(0.88f, 1.05f, 1.18f, 1.28f),
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("grow", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.72f, 1.18f, 1.72f, 2.15f)),
                    Module.scalar("fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 1.0f, 0.82f, 0.0f)),
                    Module.scalar("roll", ModuleType.ANGULAR_VELOCITY,
                        SolumVfxParameterSource.randomRange(-0.38f, 0.38f))
                }, new EventBinding[] {signal}, "smoke_atlas", "smoke_atlas.alpha"),
            layerWithResources("smoke_wisps", Space.WORLD, SpawnShape.HEMISPHERE,
                RendererType.FLIPBOOK, SurfaceFilter.ANY, 4, duration,
                0.22f * size, 0.30f * size, wisp,
                new Module[] {
                    Module.vector("wisp_buoyancy", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(-0.12f, 0.12f),
                        SolumVfxParameterSource.randomRange(0.68f, 1.38f),
                        SolumVfxParameterSource.randomRange(-0.12f, 0.12f)),
                    new Module("wisp_flow", ModuleType.COHERENT_ADVECTION, true,
                        SolumVfxParameterSource.constant(1.2f),
                        SolumVfxParameterSource.constant(0.65f), null,
                        SolumVfxParameterSource.constant(0.22f), null, null),
                    Module.vector("wisp_aspect", ModuleType.AXIS_SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.62f, 0.72f, 0.88f, 1.02f),
                        SolumVfxParameterSource.curve(1.28f, 1.48f, 1.76f, 1.92f),
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("wisp_grow", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.58f, 1.0f, 1.48f, 1.85f)),
                    Module.scalar("wisp_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 0.82f, 0.62f, 0.0f))
                }, new EventBinding[] {signal}, "smoke_atlas", "smoke_atlas.alpha"),
            layerWithResources("smoke_veil", Space.WORLD, SpawnShape.SPHERE,
                RendererType.FLIPBOOK, SurfaceFilter.ANY, 2, duration * 1.12f,
                0.30f * size, 0.46f * size, body,
                new Module[] {
                    Module.vector("veil_buoyancy", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(-0.05f, 0.05f),
                        SolumVfxParameterSource.randomRange(0.28f, 0.48f),
                        SolumVfxParameterSource.randomRange(-0.05f, 0.05f)),
                    new Module("veil_flow", ModuleType.COHERENT_ADVECTION, true,
                        SolumVfxParameterSource.constant(0.82f),
                        SolumVfxParameterSource.constant(0.54f), null,
                        SolumVfxParameterSource.constant(0.16f), null, null),
                    Module.scalar("veil_grow", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.55f, 1.15f, 1.72f, 2.05f)),
                    Module.scalar("veil_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 0.58f, 0.36f, 0.0f)),
                    Module.scalar("veil_roll", ModuleType.ANGULAR_VELOCITY,
                        SolumVfxParameterSource.randomRange(-0.18f, 0.18f))
                }, new EventBinding[] {signal}, "smoke_atlas", "smoke_atlas.alpha")
        };
        return new SolumVfxSystem(
            "calm_smoke_plume_v3", revision, layers,
            "FILAMENT_VFX_LAYERED_V3", "SmokeChannel");
    }

    private static SolumVfxSystem fire(
            long revision, float pr, float pg, float pb, float ar, float ag, float ab,
            float intensity, float size, float duration, int sparkBudget,
            float lightIntensity) {
        EventBinding spawn = event(
            "ignite", EventTrigger.ON_SPAWN, EventActionType.ENABLE_LAYER);
        MaterialDefinition flame = additiveTextureMaterial(
            "fire_authored_flame", 1.0f, Math.max(pg, 0.30f), Math.max(pb, 0.025f),
            0.96f, Math.max(pr, 0.82f), Math.max(pg, 0.10f), Math.max(pb, 0.01f),
            0.0f, intensity * 1.3f, "effekseer_cc0.fire_sparks", 4, 4)
            .withSurfaceSources(SolumVfxParameterSource.constant(0.045f),
                SolumVfxParameterSource.constant(0.06f));
        MaterialDefinition hot = additiveTextureMaterial(
            "fire_authored_hot_core", 1.0f, 0.82f, 0.34f, 1.0f,
            1.0f, Math.max(pg, 0.34f), Math.max(pb, 0.04f), 0.0f,
            intensity * 0.85f, "effekseer_cc0.fire_flipbook", 4, 4);
        MaterialDefinition smoke = smokeMaterial(
            "fire_warm_smoke", 0.17f, 0.13f, 0.10f, 0.48f,
            0.055f, 0.050f, 0.048f, 0.0f, "effekseer_cc0.smoke01");
        int embers = Math.max(8, Math.min(28, sparkBudget / 2));
        Layer[] layers = {
            layerWithResources("fire_body", Space.WORLD, SpawnShape.DISC,
                RendererType.FLIPBOOK, SurfaceFilter.ANY, 11, duration * 0.42f,
                0.35f * size, 0.72f * size, flame,
                new Module[] {
                    Module.scalar("continuous", ModuleType.CONTINUOUS_EMISSION,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("root_anchor", ModuleType.SPRITE_PIVOT,
                        SolumVfxParameterSource.constant(0.68f)),
                    Module.vector("fire_lift", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(-0.08f, 0.08f),
                        SolumVfxParameterSource.randomRange(0.0f, 0.03f),
                        SolumVfxParameterSource.randomRange(-0.08f, 0.08f)),
                    new Module("fire_flow", ModuleType.COHERENT_ADVECTION, true,
                        SolumVfxParameterSource.constant(1.55f),
                        SolumVfxParameterSource.constant(0.52f), null,
                        SolumVfxParameterSource.constant(0.045f), null, null),
                    Module.vector("flame_aspect", ModuleType.AXIS_SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.82f, 0.85f, 0.64f, 0.38f),
                        SolumVfxParameterSource.curve(0.85f, 1.12f, 1.30f, 1.38f),
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("fire_taper", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.74f, 1.0f, 0.96f, 0.82f)),
                    Module.scalar("fire_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 0.75f, 0.52f, 0.0f)),
                    Module.scalar("fire_flipbook", ModuleType.UV_ANIMATION,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("fire_roll", ModuleType.ANGULAR_VELOCITY,
                        SolumVfxParameterSource.randomRange(-0.10f, 0.10f))
                }, new EventBinding[] {spawn}, "effekseer_cc0.fire_sparks",
                "effekseer_cc0.fire_sparks.alpha"),
            layerWithResources("fire_core", Space.WORLD, SpawnShape.DISC,
                RendererType.FLIPBOOK, SurfaceFilter.ANY, 7, duration * 0.34f,
                0.24f * size, 0.36f * size, hot,
                new Module[] {
                    Module.scalar("continuous", ModuleType.CONTINUOUS_EMISSION,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("root_anchor", ModuleType.SPRITE_PIVOT,
                        SolumVfxParameterSource.constant(0.72f)),
                    Module.vector("core_lift", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(-0.03f, 0.03f),
                        SolumVfxParameterSource.randomRange(0.0f, 0.02f),
                        SolumVfxParameterSource.randomRange(-0.03f, 0.03f)),
                    Module.scalar("core_taper", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.72f, 0.90f, 0.86f, 0.75f)),
                    Module.vector("core_aspect", ModuleType.AXIS_SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.90f, 0.72f, 0.45f, 0.20f),
                        SolumVfxParameterSource.curve(1.0f, 1.24f, 1.48f, 1.68f),
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("core_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 1.0f, 0.48f, 0.0f)),
                    Module.scalar("core_flipbook", ModuleType.UV_ANIMATION,
                        SolumVfxParameterSource.constant(1.0f))
                }, new EventBinding[] {spawn}, "effekseer_cc0.fire_flipbook",
                "effekseer_cc0.fire_flipbook.alpha"),
            layerWithResources("fire_smoke_mantle", Space.WORLD, SpawnShape.HEMISPHERE,
                RendererType.FLIPBOOK, SurfaceFilter.ANY, 3, duration * 1.24f,
                0.32f * size, 0.72f * size, smoke,
                new Module[] {
                    Module.scalar("continuous", ModuleType.CONTINUOUS_EMISSION,
                        SolumVfxParameterSource.constant(1)),
                    Module.vector("smoke_lift", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(-0.04f, 0.04f),
                        SolumVfxParameterSource.randomRange(0.28f, 0.52f),
                        SolumVfxParameterSource.randomRange(-0.04f, 0.04f)),
                    new Module("smoke_flow", ModuleType.COHERENT_ADVECTION, true,
                        SolumVfxParameterSource.constant(0.74f),
                        SolumVfxParameterSource.constant(0.43f), null,
                        SolumVfxParameterSource.constant(0.12f), null, null),
                    Module.scalar("smoke_grow", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.42f, 0.86f, 1.28f, 1.62f)),
                    Module.scalar("smoke_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.0f, 0.42f, 0.30f, 0.0f))
                }, new EventBinding[] {spawn}, "effekseer_cc0.smoke01",
                "effekseer_cc0.smoke01.alpha"),
            layerWithResources("fire_embers", Space.WORLD, SpawnShape.CONE,
                RendererType.BEAM_LINE, SurfaceFilter.ANY, embers, duration * 0.72f,
                0.25f * size, 0.014f * size, hot,
                new Module[] {
                    Module.scalar("continuous", ModuleType.CONTINUOUS_EMISSION,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("travel_alignment", ModuleType.ALIGN_TO_VELOCITY,
                        SolumVfxParameterSource.constant(1)),
                    Module.vector("ember_lift", ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(-0.38f, 0.38f),
                        SolumVfxParameterSource.randomRange(0.65f, 1.65f),
                        SolumVfxParameterSource.randomRange(-0.38f, 0.38f)),
                    Module.scalar("ember_drag", ModuleType.DRAG,
                        SolumVfxParameterSource.constant(0.22f)),
                    Module.scalar("ember_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.15f, 1.0f, 0.58f, 0.0f))
                }, new EventBinding[] {spawn}, "effekseer_cc0.fire_flipbook",
                "effekseer_cc0.fire_flipbook.alpha"),
            layerWithResources("fire_light", Space.WORLD, SpawnShape.POINT,
                RendererType.LIGHT, SurfaceFilter.ANY, 1, duration,
                4.2f * size, 1.0f, hot,
                new Module[] {
                    Module.scalar("continuous_light", ModuleType.CONTINUOUS_EMISSION,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("heat_flicker", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.85f, 1.0f, 0.92f, 0.85f))
                }, new EventBinding[] {spawn}, "effekseer_cc0.fire_flipbook",
                "effekseer_cc0.fire_flipbook.alpha")
        };
        return new SolumVfxSystem(
            "layered_fire_plume_v2", revision, layers,
            "FILAMENT_VFX_LAYERED_V3", "none");
    }

    private static SolumVfxSystem sparks(
            long revision, float pr, float pg, float pb, float ar, float ag, float ab,
            float intensity, float size, float duration, int sparkBudget,
            float lightIntensity) {
        EventBinding spawn = event(
            "spark_burst", EventTrigger.ON_SPAWN, EventActionType.ENABLE_LAYER);
        MaterialDefinition hot = material(
            "spark_hot_metal", pr, pg, pb, 1.0f, ar, ag, ab, 0.0f,
            intensity * 1.65f, true, 2, 2);
        int streaks = Math.max(14, Math.min(42, sparkBudget));
        int motes = Math.max(6, Math.min(18, sparkBudget / 2));
        Layer[] layers = {
            layer("spark_streaks", Space.WORLD, SpawnShape.HEMISPHERE,
                RendererType.BEAM_LINE, SurfaceFilter.ANY, streaks, duration,
                0.045f * size, 0.028f * size, hot,
                new Module[] {
                    Module.vector("spark_velocity", ModuleType.RADIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(2.8f, 6.5f),
                        SolumVfxParameterSource.randomRange(0.15f, 0.92f),
                        SolumVfxParameterSource.constant(0)),
                    Module.scalar("spark_alignment", ModuleType.ALIGN_TO_VELOCITY,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("spark_gravity", ModuleType.GRAVITY,
                        SolumVfxParameterSource.constant(9.8f)),
                    Module.scalar("spark_drag", ModuleType.DRAG,
                        SolumVfxParameterSource.constant(0.18f)),
                    Module.scalar("spark_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.88f, 0.42f, 0.0f))
                }, new EventBinding[] {spawn}),
            layer("spark_motes", Space.WORLD, SpawnShape.HEMISPHERE,
                RendererType.BEAM_LINE, SurfaceFilter.ANY, motes, duration * 0.86f,
                0.06f * size, 0.017f * size, hot,
                new Module[] {
                    Module.vector("mote_velocity", ModuleType.RADIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(1.0f, 4.8f),
                        SolumVfxParameterSource.randomRange(0.12f, 0.85f),
                        SolumVfxParameterSource.constant(0)),
                    Module.scalar("mote_alignment", ModuleType.ALIGN_TO_VELOCITY,
                        SolumVfxParameterSource.constant(1.0f)),
                    Module.scalar("mote_gravity", ModuleType.GRAVITY,
                        SolumVfxParameterSource.constant(9.8f)),
                    Module.scalar("mote_scale", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.72f, 1.0f, 0.62f, 0.08f)),
                    Module.scalar("mote_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.82f, 0.32f, 0.0f))
                }, new EventBinding[] {spawn}),
            layer("spark_light", Space.WORLD, SpawnShape.POINT,
                RendererType.LIGHT, SurfaceFilter.ANY, 1, duration * 0.34f,
                3.0f * size, 1.0f, hot,
                new Module[] {
                    Module.scalar("spark_flash", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.72f, 0.18f, 0.0f))
                }, new EventBinding[] {spawn})
        };
        return new SolumVfxSystem(
            "metal_energy_spark_burst_v1", revision, layers,
            "FILAMENT_VFX_LAYERED_V3", "none");
    }

    private static SolumVfxSystem lightning(
            long revision, float size, float duration, float lightIntensity) {
        // A lightning event is a short coherent strike, not a continuously dancing beam.
        // Its authored direction is a generic beam capability consumed by the physical path.
        float strikeDuration = Math.max(0.22f, Math.min(0.52f, duration * 0.32f));
        EventBinding spawn = event(
            "strike", EventTrigger.ON_SPAWN, EventActionType.ENABLE_LAYER);
        EventBinding impact = event(
            "strike_impact", EventTrigger.ON_COLLISION, EventActionType.SPAWN_CHILD);
        MaterialDefinition bolt = material(
            "uds_lightning_bolt", 0.72f, 0.84f, 1.0f, 1.0f,
            0.92f, 0.96f, 1.0f, 0.0f, 4.8f, true, 2, 2);
        MaterialDefinition glow = material(
            "uds_lightning_glow", 0.18f, 0.42f, 1.0f, 0.42f,
            0.52f, 0.72f, 1.0f, 0.0f, 1.8f, true, 2, 2);
        MaterialDefinition strikeFlash = additiveTextureMaterial(
            "lightning_contact_flash", 0.82f, 0.92f, 1.0f, 1.0f,
            0.18f, 0.52f, 1.0f, 0.0f, 3.4f,
            "effekseer_cc0.hit", 1, 1);
        MaterialDefinition contactRing = additiveTextureMaterial(
            "lightning_contact_wave", 0.44f, 0.74f, 1.0f, 0.86f,
            0.12f, 0.28f, 1.0f, 0.0f, 1.9f,
            "effekseer_cc0.shockring02", 1, 1);
        Layer[] layers = {
            layer("lightning_branches", Space.WORLD, SpawnShape.BRANCHED_LINE,
                RendererType.BEAM_LINE, SurfaceFilter.ANY, 80, strikeDuration,
                14.0f * size, 0.026f * size, bolt,
                new Module[] {
                    Module.vector("strike_down", ModuleType.BEAM_DIRECTION,
                        SolumVfxParameterSource.constant(0.0f),
                        SolumVfxParameterSource.constant(-1.0f),
                        SolumVfxParameterSource.constant(0.0f)),
                    branchShape(0.40f),
                    Module.scalar("flash_envelope", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.18f, 0.72f, 0.0f))
                }, new EventBinding[] {spawn}),
            layer("lightning_glow", Space.WORLD, SpawnShape.BRANCHED_LINE,
                RendererType.BEAM_LINE, SurfaceFilter.ANY, 32, strikeDuration,
                14.0f * size, 0.065f * size, glow,
                new Module[] {
                    Module.vector("strike_down", ModuleType.BEAM_DIRECTION,
                        SolumVfxParameterSource.constant(0.0f),
                        SolumVfxParameterSource.constant(-1.0f),
                        SolumVfxParameterSource.constant(0.0f)),
                    branchShape(1.0f),
                    Module.scalar("glow_pulse", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.18f, 0.35f, 0.0f))
                }, new EventBinding[] {spawn}),
            layerWithResources("lightning_impact_flash", Space.EVENT, SpawnShape.POINT,
                RendererType.SPRITE, SurfaceFilter.ANY, 1, duration * 0.34f,
                0.0f, 1.20f * size, strikeFlash,
                new Module[] {
                    Module.scalar("surface_orientation", ModuleType.ALIGN_TO_SURFACE,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("flash_expand", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.22f, 1.0f, 1.8f, 2.2f)),
                    Module.scalar("flash_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.62f, 0.18f, 0.0f))
                }, new EventBinding[] {impact}, "effekseer_cc0.hit",
                "effekseer_cc0.hit.alpha"),
            layer("lightning_contact_sparks", Space.EVENT, SpawnShape.HEMISPHERE,
                RendererType.BEAM_LINE, SurfaceFilter.ANY, 12, duration * 0.46f,
                1.35f * size, 0.028f * size, bolt,
                new Module[] {
                    Module.scalar("contact_gravity", ModuleType.GRAVITY,
                        SolumVfxParameterSource.constant(2.2f)),
                    Module.scalar("contact_drag", ModuleType.DRAG,
                        SolumVfxParameterSource.constant(0.20f)),
                    Module.scalar("contact_spark_fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.78f, 0.26f, 0.0f))
                }, new EventBinding[] {impact}),
            layerWithResources("contact_wave", Space.EVENT, SpawnShape.POINT,
                RendererType.SPRITE, SurfaceFilter.ANY, 1, duration * 0.52f,
                0.0f, 0.28f * size, contactRing,
                new Module[] {
                    Module.scalar("surface_orientation", ModuleType.ALIGN_TO_SURFACE,
                        SolumVfxParameterSource.constant(1)),
                    Module.scalar("spread", ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.1f, 0.7f, 1.2f, 1.7f)),
                    Module.scalar("fade", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1, 0.8f, 0.25f, 0))
                }, new EventBinding[] {impact}, "effekseer_cc0.shockring02",
                "effekseer_cc0.shockring02.alpha"),
            layer("lightning_light", Space.WORLD, SpawnShape.POINT,
                RendererType.LIGHT, SurfaceFilter.ANY, 1, strikeDuration,
                28.0f, 1.0f, bolt,
                new Module[] {
                    Module.scalar("light_flash", ModuleType.OPACITY_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(1.0f, 0.04f, 0.28f, 0.0f))
                }, new EventBinding[] {spawn})
        };
        return new SolumVfxSystem(
            "uds_visible_lightning_v4", revision, layers,
            "FILAMENT_VFX_LAYERED_V3");
    }

    public static Module branchShape() {
        return branchShape(0.65f);
    }

    private static Module branchShape(float trunkRatio) {
        // x=trunk budget ratio; y=branch length ratio; z=forward slope; value=roughness.
        return new Module("branch_shape", ModuleType.BRANCH_SHAPE, true,
            SolumVfxParameterSource.constant(trunkRatio), SolumVfxParameterSource.constant(0.46f),
            SolumVfxParameterSource.constant(0.85f), SolumVfxParameterSource.constant(0.095f),
            CollisionMode.NONE, CollisionResponse.KILL);
    }

    private static MaterialDefinition smokeMaterial(
            String id, float r0, float g0, float b0, float a0,
            float r1, float g1, float b1, float a1) {
        return smokeMaterial(id, r0, g0, b0, a0, r1, g1, b1, a1, "smoke_atlas");
    }

    private static MaterialDefinition smokeMaterial(
            String id, float r0, float g0, float b0, float a0,
            float r1, float g1, float b1, float a1, String textureId) {
        return new MaterialDefinition(id, 1L,
            SolumVfxColorSource.gradient(r0, g0, b0, a0, r1, g1, b1, a1),
            SolumVfxParameterSource.constant(1.0f),
            SolumVfxParameterSource.constant(1.0f),
            BlendMode.ALPHA, DepthBehavior.TEST_NO_WRITE, textureId,
            "smoke_atlas".equals(textureId) ? 2 : 1,
            "smoke_atlas".equals(textureId) ? 2 : 1,
            SolumVfxParameterSource.constant(0.03f),
            SolumVfxResourceCatalog.defaultMaskId(textureId),
            false, false, false, false, false).withAtlasPlayback(AtlasPlayback.VARIANT);
    }

    private static MaterialDefinition additiveTextureMaterial(
            String id, float r0, float g0, float b0, float a0,
            float r1, float g1, float b1, float a1, float emissive,
            String textureId, int columns, int rows) {
        return new MaterialDefinition(id, 1L,
            SolumVfxColorSource.gradient(r0, g0, b0, a0, r1, g1, b1, a1),
            SolumVfxParameterSource.constant(emissive),
            SolumVfxParameterSource.curve(1.0f, 0.92f, 0.52f, 0.0f),
            BlendMode.ADDITIVE, DepthBehavior.TEST_NO_WRITE, textureId,
            columns, rows, SolumVfxParameterSource.constant(0.0f),
            SolumVfxResourceCatalog.defaultMaskId(textureId),
            false, false, false, false, false);
    }

    private static Layer layerWithResources(
            String id, Space space, SpawnShape shape, RendererType renderer,
            SurfaceFilter filter, int budget, float lifetime, float radius, float size,
            MaterialDefinition material, Module[] modules, EventBinding[] events,
            String textureId, String maskId) {
        return new Layer(id, 1L, true, space, shape, renderer, filter, budget,
            SolumVfxParameterSource.constant(lifetime),
            SolumVfxParameterSource.constant(radius), SolumVfxParameterSource.constant(size),
            material, modules, events, "none", maskId, CoverageMode.QUAD);
    }

    private static Layer layer(
            String id, Space space, SpawnShape shape, RendererType renderer,
            SurfaceFilter filter, int budget, float lifetime, float radius, float size,
            MaterialDefinition material, Module[] modules, EventBinding[] events) {
        String meshResource = "none";
        if (renderer == RendererType.MESH) {
            meshResource = shape == SpawnShape.RING || shape == SpawnShape.DISC
                ? "procedural.mesh.ring" : "procedural.mesh.shard";
        } else if (renderer == RendererType.RIBBON) {
            meshResource = "procedural.ribbon.energy";
        }
        return new Layer(id, 1L, true, space, shape, renderer, filter, budget,
            SolumVfxParameterSource.constant(lifetime),
            SolumVfxParameterSource.constant(radius), SolumVfxParameterSource.constant(size),
            material, modules, events, meshResource, material.dissolveMaskId, CoverageMode.AUTO);
    }

    private static MaterialDefinition material(
            String id, float r0, float g0, float b0, float a0,
            float r1, float g1, float b1, float a1,
            float emissive, boolean fresnel, int columns, int rows) {
        return new MaterialDefinition(id, 1L,
            SolumVfxColorSource.gradient(r0, g0, b0, a0, r1, g1, b1, a1),
            SolumVfxParameterSource.constant(emissive),
            SolumVfxParameterSource.curve(1, 0.9f, 0.5f, 0),
            BlendMode.ADDITIVE, DepthBehavior.TEST_NO_WRITE, "hero_atlas",
            columns, rows, SolumVfxParameterSource.constant(0), "atlas_alpha",
            fresnel, false, false, false, false);
    }

    private static EventBinding event(
            String id, EventTrigger trigger, EventActionType action) {
        return new EventBinding(id, trigger, action, "self",
            SolumVfxParameterSource.constant(0), SolumVfxWorldEffectRequest.Type.NONE);
    }

    private static MaterialDefinition defaultMaterial(String id) {
        return material(id + "_material", 1, 1, 1, 1, 1, 1, 1, 0, 1, false, 1, 1);
    }

    private static String safeId(String value, String fallback) {
        if (value == null || value.trim().isEmpty()) return fallback;
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }

    private static int clampInt(int value, int minimum, int maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }
}
