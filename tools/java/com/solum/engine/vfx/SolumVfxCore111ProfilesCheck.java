package com.solum.engine.vfx;

/** Actual current canonical compiler/profile challenges. No renderer emulation,
 * default-removal hack, world creation, or feature acceptance from these checks. */
public final class SolumVfxCore111ProfilesCheck {
    static void row(String id,String group,boolean accepted,String reason) {
        System.out.println(id+"\t"+group+"\t"+(accepted?"ADMITTED":"REJECTED")+"\t"+reason.replace('\n',' ').replace('\t',' '));
    }
    static SolumVfxSystem.Layer layer(SolumVfxSystem.RendererType renderer,SolumVfxSystem.SpawnShape spawn,
            SolumVfxSystem.EventBinding[] events) {
        // Use a real executable catalog-backed stock material. A bare
        // authoring seed has no selected texture and is not a valid baseline.
        SolumVfxSystem.Layer base=SolumVfxRecipe.smokePlume().system.layers[0];
        return new SolumVfxSystem.Layer("probe",1,true,SolumVfxSystem.Space.WORLD,spawn,renderer,
            SolumVfxSystem.SurfaceFilter.ANY,1,base.lifetime,base.spawnRadius,base.size,base.material,
            new SolumVfxSystem.Module[0],events,base.meshResourceId,base.maskResourceId);
    }
    static void compile(String id,String group,SolumVfxSystem.RendererType renderer,
            SolumVfxSystem.SpawnShape spawn,SolumVfxSystem.EventBinding[] events) {
        try {
            SolumVfxSystem system=new SolumVfxSystem("diagnostic",1,
                new SolumVfxSystem.Layer[]{layer(renderer,spawn,events)},SolumVfxRecipeCompiler.CAPABILITY_ID);
            SolumVfxRecipe recipe=SolumVfxRecipe.authoredConstruction("diagnostic",2,system);
            SolumVfxRecipeCompiler.Result result=new SolumVfxRecipeCompiler().compile(recipe);
            row(id,group,result.accepted(),result.accepted()?"CURRENT_RECIPE_COMPILER_ADMITTED":result.reason);
        }catch(RuntimeException error){row(id,group,false,error.getClass().getSimpleName()+":"+error.getMessage());}
    }
    static void ribbon(String id,boolean frame,int distribution) {
        try {
            new SolumVfxSourceRibbonProfile("source.profile",SolumVfxBirthProgram.Field.RIBBON_LINK_ORDER,
                true,false,frame,SolumVfxSourceRibbonProfile.Tessellation.DISABLED,0,.1f,1,0,.1f,
                false,true,distribution,100,1,1,0,0,false,false,1);
            row(id,distribution==3?"VFX_RIBBON_UV":"VFX_RIBBON_GEOMETRY",true,"SOURCE_PROFILE_ADMITTED");
        }catch(RuntimeException error){row(id,distribution==3?"VFX_RIBBON_UV":"VFX_RIBBON_GEOMETRY",false,error.getMessage());}
    }
    public static void main(String[] args) {
        SolumVfxRecipeCompiler.Result stock=new SolumVfxRecipeCompiler().compile(SolumVfxRecipe.smokePlume());
        row("baseline_stock_smoke","VFX_RENDER_SPRITE",stock.accepted(),stock.accepted()?"STOCK_RECIPE_ADMITTED":stock.reason);
        SolumVfxSystem.RendererType sprite=SolumVfxSystem.RendererType.SPRITE;
        SolumVfxSystem.SpawnShape point=SolumVfxSystem.SpawnShape.POINT;
        compile("baseline_sprite","VFX_RENDER_SPRITE",sprite,point,null);
        compile("required_volume_renderer","VFX_VOLUME_CACHE",SolumVfxSystem.RendererType.VOLUME_HOOK,point,null);
        compile("required_mesh_surface_spawn","VFX_SPAWN_SHAPES",sprite,SolumVfxSystem.SpawnShape.MESH_SURFACE,null);
        compile("required_mesh_volume_spawn","VFX_SPAWN_SHAPES",sprite,SolumVfxSystem.SpawnShape.MESH_VOLUME_SDF,null);
        for(SolumVfxSystem.EventActionType action:new SolumVfxSystem.EventActionType[]{
                SolumVfxSystem.EventActionType.SET_PARAMETER,SolumVfxSystem.EventActionType.LIGHT_PULSE,
                SolumVfxSystem.EventActionType.AUDIO_REQUEST_HOOK}) {
            SolumVfxSystem.EventBinding event=new SolumVfxSystem.EventBinding("event",SolumVfxSystem.EventTrigger.ON_SPAWN,
                action,"self",SolumVfxParameterSource.constant(0),SolumVfxWorldEffectRequest.Type.NONE);
            compile("required_event_"+action.name(),action==SolumVfxSystem.EventActionType.AUDIO_REQUEST_HOOK?"VFX_AUDIO_OUTPUT":"VFX_EVENTS",
                sprite,point,new SolumVfxSystem.EventBinding[]{event});
        }
        ribbon("baseline_ribbon_plane",false,0);
        ribbon("required_ribbon_source_frame",true,0);
        // Pinned UE5.1.1 NiagaraRibbonRendererProperties.h105-115 defines four
        // values. Mode3 depends on the real Particles.RibbonUVDistance input;
        // this test never substitutes index/age or merely loosens an enum.
        ribbon("required_ribbon_particle_uv_distance",false,3);
    }
}
