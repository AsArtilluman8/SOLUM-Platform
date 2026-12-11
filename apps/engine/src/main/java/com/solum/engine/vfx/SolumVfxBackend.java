package com.solum.engine.vfx;

/**
 * Backend boundary owned by SOLUM.
 *
 * <p>Niagara extraction and optional Effekseer adapters feed this interface; neither may create a
 * second Vulkan renderer beside Filament.</p>
 */
public interface SolumVfxBackend {
    /** Backend-owned fixed-recipe resources. Not proof of source Actor admission. */
    interface HeroComponent extends AutoCloseable {
        boolean supports(SolumVfxCompiledRecipe recipe) throws Exception;
        SolumVfxDispatchResult dispatch(SolumVfxHeroRequest request) throws Exception;
        void deactivate(String reason) throws Exception;
        void close();
    }
    default boolean ownsHeroComponent(HeroComponent component) { return false; }
    String getName();

    default String diagnosticStatus() { return getName(); }
    default int uploadRingCapacity() { return 0; }
    default int uploadRingsBusy() { return 0; }
    default long uploadSubmissions() { return 0L; }
    default long uploadFenceReleases() { return 0L; }
    default long uploadFenceQueries() { return 0L; }
    default long uploadBackpressureFrames() { return 0L; }
    default long uploadFenceErrors() { return 0L; }
    default long visibilityStateWrites() { return 0L; }
    default long visibilityStateSkips() { return 0L; }
    default long materialParameterWrites() { return 0L; }
    default long materialParameterSkips() { return 0L; }
    default long geometryRangeWrites() { return 0L; }
    default long geometryRangeSkips() { return 0L; }
    default long boundsWrites() { return 0L; }
    default long boundsSkips() { return 0L; }
    boolean supports(SolumVfxContract.SystemDefinition definition) throws Exception;
    void beginFrame(SolumVfxFrameContext context) throws Exception;
    SolumVfxDispatchResult dispatchParticle(
        SolumVfxContract.SystemDefinition definition,
        SolumVfxParticleRequest request) throws Exception;
    default boolean supportsHero(SolumVfxCompiledRecipe recipe) throws Exception {
        return false;
    }
    default SolumVfxDispatchResult dispatchHero(SolumVfxHeroRequest request) throws Exception {
        return SolumVfxDispatchResult.noVisibleOutput("HERO_UNSUPPORTED");
    }
    default boolean supportsSharedEvents(SolumVfxCompiledRecipe recipe) throws Exception {
        return false;
    }
    default SolumVfxDispatchResult dispatchSharedEvents(
            SolumVfxCompiledRecipe recipe, SolumVfxEventChannel.Record[] events,
            int eventCount) throws Exception {
        return SolumVfxDispatchResult.noVisibleOutput("SHARED_EVENTS_UNSUPPORTED");
    }
    default void deactivateHero(String reason) throws Exception { }
    void endFrame() throws Exception;
    void abortFrame(String reason) throws Exception;
    void deactivate(String reason) throws Exception;
    void release() throws Exception;
}
