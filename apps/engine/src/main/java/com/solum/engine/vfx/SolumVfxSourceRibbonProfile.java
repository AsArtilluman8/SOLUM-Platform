package com.solum.engine.vfx;

/** Immutable renderer admission, not a simulation/cache/manager.
 * Values must come from the selected source renderer and current runtime config.
 * The presenter owns frame buffers and history; this value owns neither. */
final class SolumVfxSourceRibbonProfile {
    enum Tessellation { AUTOMATIC, CUSTOM, DISABLED }
    final String owner;
    final SolumVfxBirthProgram.Field sortKey;
    final boolean fullIds,hasTwist,needsSourceFrame,constantFactor,enabled;
    final Tessellation tessellation;
    final float curveTension,minimumSegmentCm,minimumAngle,screenPercentage,minimumDisplacementErrorCm;
    final int maximumFactor,uvDistribution;
    final float tilingLengthCm,scaleU,scaleV,offsetU,offsetV;
    final boolean leadingSmooth,trailingSmooth;

    SolumVfxSourceRibbonProfile(String owner,SolumVfxBirthProgram.Field sortKey,
            boolean fullIds,boolean hasTwist,boolean needsSourceFrame,
            Tessellation tessellation,float curveTension,float minimumSegmentCm,
            int maximumFactor,float minimumAngle,float screenPercentage,
            boolean constantFactor,boolean enabled,int uvDistribution,
            float tilingLengthCm,float scaleU,float scaleV,float offsetU,float offsetV,
            boolean leadingSmooth,boolean trailingSmooth,float minimumDisplacementErrorCm) {
        if(owner==null || owner.isEmpty() || tessellation==null || !fullIds
                || (sortKey!=SolumVfxBirthProgram.Field.RIBBON_LINK_ORDER
                    && sortKey!=SolumVfxBirthProgram.Field.NORMALIZED_AGE)
                || needsSourceFrame || uvDistribution<0 || uvDistribution>2)
            throw new IllegalArgumentException("vfx_source_ribbon_capability_profile_unsupported");
        if(!Float.isFinite(curveTension) || curveTension<0 || curveTension>1
                || !Float.isFinite(minimumSegmentCm) || minimumSegmentCm<=0
                || maximumFactor<1 || maximumFactor>16
                || !Float.isFinite(minimumAngle) || minimumAngle<0
                || !Float.isFinite(screenPercentage) || screenPercentage<0
                || !Float.isFinite(minimumDisplacementErrorCm) || minimumDisplacementErrorCm<0
                || !Float.isFinite(tilingLengthCm) || (uvDistribution==2 && tilingLengthCm<=0)
                || !Float.isFinite(scaleU) || !Float.isFinite(scaleV)
                || !Float.isFinite(offsetU) || !Float.isFinite(offsetV))
            throw new IllegalArgumentException("vfx_source_ribbon_profile_values_invalid");
        this.owner=owner;this.sortKey=sortKey;this.fullIds=fullIds;this.hasTwist=hasTwist;
        this.needsSourceFrame=needsSourceFrame;this.tessellation=tessellation;
        this.curveTension=curveTension;this.minimumSegmentCm=minimumSegmentCm;
        this.maximumFactor=tessellation==Tessellation.DISABLED?1:maximumFactor;
        this.minimumAngle=minimumAngle;this.screenPercentage=screenPercentage;
        this.minimumDisplacementErrorCm=minimumDisplacementErrorCm;
        this.constantFactor=constantFactor;this.enabled=enabled;this.uvDistribution=uvDistribution;
        this.tilingLengthCm=tilingLengthCm;this.scaleU=scaleU;this.scaleV=scaleV;
        this.offsetU=offsetU;this.offsetV=offsetV;
        this.leadingSmooth=leadingSmooth;this.trailingSmooth=trailingSmooth;
    }
    /** Conservative cold storage bound. Counts geometry, not an FPS claim. */
    long maximumQuads(int particles) {
        if(particles<0 || particles>4096)throw new IllegalArgumentException("vfx_source_ribbon_population_invalid");
        return (long)Math.max(0,particles-1)*maximumFactor;
    }
}
