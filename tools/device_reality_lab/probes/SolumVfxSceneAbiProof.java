package com.solum.engine.vfx;

/** Load control only: no engine, assets, particles, renderer or performance claim. */
public final class SolumVfxSceneAbiProof {
    public static void main(String[] args) throws Exception {
        Class.forName("com.google.android.filament.Filament").getMethod("init").invoke(null);
        Class.forName("com.google.android.filament.utils.Utils").getMethod("init").invoke(null);
        Class.forName("com.google.android.filament.gltfio.Gltfio").getMethod("init").invoke(null);
        System.out.println("VFX_SCENE_COMPANION_LOAD=PASS ENGINE_CREATED=NO RENDER_PROOF=NO");
    }
}
