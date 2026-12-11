package com.google.android.filament;

import com.google.android.filament.ColorGrading;
import com.google.android.filament.Engine;

/** Finite source-view diagnostic. Constructor profile != effective author camera. */
public final class SolumSourceViewColorGrading {
    public static ColorGrading ue51ConstructorProfile(Engine engine) {
        // Pinned UE5.1 Scene.cpp FPostProcessSettings, not per-emitter tuning.
        float[] controls={.88f,.55f,.26f,0,.04f,.6f,1,1};
        long handle=nCreate(engine.getNativeObject(),controls);
        if(handle==0) throw new IllegalStateException("SOURCE_VIEW_COLOR_GRADING_CREATE_REJECTED");
        return new ColorGrading(handle);
    }
    private static native long nCreate(long engine,float[] controls);
}
