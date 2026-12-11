import com.solum.engine.vfx.SolumVfxRecipe;
import com.solum.engine.vfx.SolumVfxRecipeCompiler;
import com.solum.engine.vfx.SolumVfxResourceCatalog;
import com.solum.engine.vfx.SolumVfxSystem;

/** Cheap structural gate for the donor-informed, SOLUM-authored whirlwind vertical slice. */
public final class SolumVfxWhirlwindContractTest {
    private static void require(boolean value, String reason) {
        if (!value) throw new IllegalStateException(reason);
    }

    public static void main(String[] args) {
        SolumVfxRecipe recipe = SolumVfxRecipe.fireWhirlwind();
        require(recipe.archetype == SolumVfxRecipe.Archetype.WHIRLWIND,
            "WHIRLWIND_ARCHETYPE_MISSING");
        SolumVfxRecipeCompiler.Result result = new SolumVfxRecipeCompiler().compile(recipe);
        require(result.accepted(), "WHIRLWIND_COMPILER_REJECTED_" + result.reason);
        require(recipe.system.layers.length == 5, "WHIRLWIND_LAYER_COUNT");

        int mesh = 0, streak = 0, light = 0, alignedMesh = 0, axisVortex = 0;
        int velocityFrameMesh = 0;
        for (SolumVfxSystem.Layer layer : recipe.system.layers) {
            if (layer.renderer == SolumVfxSystem.RendererType.MESH) mesh++;
            if (layer.renderer == SolumVfxSystem.RendererType.BEAM_LINE) streak++;
            if (layer.renderer == SolumVfxSystem.RendererType.LIGHT) light++;
            boolean continuous = false;
            boolean aligned = false;
            for (SolumVfxSystem.Module module : layer.modules) {
                if (module.type == SolumVfxSystem.ModuleType.CONTINUOUS_EMISSION)
                    continuous = true;
                if (module.type == SolumVfxSystem.ModuleType.ALIGN_TO_VELOCITY)
                    aligned = true;
                if (module.type == SolumVfxSystem.ModuleType.MESH_VELOCITY_FRAME
                        && module.y.a() == 1.0f
                        && module.value.a() > 6.28f) velocityFrameMesh++;
                if (module.type == SolumVfxSystem.ModuleType.VORTEX
                        && module.y.a() != 0.0f) axisVortex++;
            }
            require(continuous, "WHIRLWIND_LAYER_NOT_CONTINUOUS_" + layer.id);
            if (layer.renderer == SolumVfxSystem.RendererType.MESH) {
                require("imported.mesh.slash_v1".equals(layer.meshResourceId),
                    "WHIRLWIND_MESH_NOT_SLASH_" + layer.id);
                if (aligned) alignedMesh++;
            }
        }
        require(mesh == 3 && streak == 1 && light == 1,
            "WHIRLWIND_TYPED_LAYER_DISTRIBUTION");
        require(alignedMesh == 3, "WHIRLWIND_MESH_ALIGNMENT_NOT_AUTHORED");
        require(velocityFrameMesh == 3, "WHIRLWIND_MESH_3D_FRAME_NOT_AUTHORED");
        require(axisVortex == 4, "WHIRLWIND_AXIS_VORTEX_NOT_SHARED");
        require(SolumVfxResourceCatalog.executable(
            "imported.mesh.slash_v1", SolumVfxResourceCatalog.Type.MESH),
            "WHIRLWIND_SLASH_RESOURCE_NOT_EXECUTABLE");
        System.out.println("SOLUM_VFX_WHIRLWIND_CONTRACT=PASS"
            + " MESH=3 STREAK=1 LIGHT=1 AXIS_VORTEX=4 VELOCITY_FRAME=3");
    }
}
