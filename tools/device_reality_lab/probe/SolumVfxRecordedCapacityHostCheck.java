package com.solum.engine.vfx;

/** Cold admission proof only; no GPU allocation or performance assertion. */
public final class SolumVfxRecordedCapacityHostCheck {
    public static void main(String[] args) {
        int vertices=263703;
        SolumFilamentHeroVfxPresenter.Capacity capacity=
            new SolumFilamentHeroVfxPresenter.Capacity(1,vertices,vertices,true,true);
        // Legacy quad layout may evolve; the exact indexed-byte lower bound
        // and total 128MiB admission must still be checked independently.
        long indexed=2L*(vertices*SolumVfxIndexedMeshBatch.SOURCE_FLOATS_PER_VERTEX*4L+vertices*4L);
        if(capacity.uploadRingSize!=2 || new SolumFilamentHeroVfxPresenter.Capacity(1,3,3,false,false).uploadRingSize!=3)
            throw new AssertionError("recorded/live buffer policy mixed");
        if(capacity.uploadBytes<indexed || capacity.uploadBytes>=128L*1024*1024)
            throw new AssertionError("recorded geometry byte budget incorrect:"+capacity.uploadBytes);
        reject(vertices,true,false);
        reject(vertices,false,true);
        reject(393217,true,true);
        checkRecipeAdmission();
        System.out.println("RECORDED_CAPACITY_HOST_PASS BYTES="+capacity.uploadBytes+
            " LEGACY_GUARDS=3 GPU_ALLOCATIONS=0");
    }
    private static void checkRecipeAdmission() {
        String sha="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
        SolumVfxResourceCatalog.Resource mesh=new SolumVfxResourceCatalog.Resource(
            "fixture.recorded.mesh",SolumVfxResourceCatalog.Type.MESH,"fixture.svxm3",true,1,
            SolumVfxResourceCatalog.MaterialPath.NONE,SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA,
            SolumVfxResourceCatalog.AlphaSemantic.NONE,SolumVfxResourceCatalog.Wrap.CLAMP,0,0,72028,sha,1440,1440);
        SolumVfxResourceCatalog.ImportedScope scope=SolumVfxResourceCatalog.installImported(
            new SolumVfxResourceCatalog.Resource[]{mesh});
        try {
            SolumVfxRecipe base=SolumVfxRecipe.heroProjectile();
            SolumVfxSystem.Layer seed=base.system.layers[0];
            SolumVfxSystem.Layer layer=new SolumVfxSystem.Layer("_Game_Fixture.Fixture.mesh",1,true,
                SolumVfxSystem.Space.WORLD,SolumVfxSystem.SpawnShape.POINT,SolumVfxSystem.RendererType.MESH,
                SolumVfxSystem.SurfaceFilter.ANY,79,SolumVfxParameterSource.constant(1),
                SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(1),seed.material,
                new SolumVfxSystem.Module[0],new SolumVfxSystem.EventBinding[0],mesh.id,seed.maskResourceId);
            SolumVfxSystem system=new SolumVfxSystem("_Game_Fixture.Fixture",1,
                new SolumVfxSystem.Layer[]{layer},base.system.capabilityId,base.system.eventChannelId);
            SolumVfxRecipe recipe=SolumVfxRecipe.fromRecordedSourceSystem("/Game/Fixture.Fixture",sha,
                "5.1.1-23901901 ++UE5+Release-5.1",1,system,sha);
            SolumVfxCompiledRecipe compiled=new SolumVfxCompiledRecipe(recipe,1,1,system.capabilityId,null);
            SolumFilamentHeroVfxPresenter.Capacity actual=
                SolumFilamentHeroVfxPresenter.Capacity.forRecipe(compiled,true);
            if(actual.vertices!=113760 || actual.indices!=113760)
                throw new AssertionError("source mesh population clipped");
            try {
                SolumFilamentHeroVfxPresenter.Capacity.forRecipe(compiled,false);
                throw new AssertionError("legacy capacity bypassed");
            } catch(IllegalArgumentException expected) { }
        } finally {scope.close();}
    }
    private static void reject(int vertices,boolean stream,boolean recorded) {
        try {
            new SolumFilamentHeroVfxPresenter.Capacity(1,vertices,vertices,stream,recorded);
            throw new AssertionError("unbounded or non-recorded capacity admitted");
        } catch(IllegalArgumentException expected) { }
    }
}
