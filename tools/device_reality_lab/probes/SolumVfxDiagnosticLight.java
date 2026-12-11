package com.solum.engine.vfx;

/** Bounded scene-light control; never modifies donor particle/material data. */
final class SolumVfxDiagnosticLight {
    static float intensity(String input) {
        float lux=input==null?70000:Float.parseFloat(input);
        if(!Float.isFinite(lux) || lux<0 || lux>2000000)
            throw new IllegalArgumentException("diagnostic_scene_light_lux_out_of_range");
        return lux;
    }
    private SolumVfxDiagnosticLight() { }
}
