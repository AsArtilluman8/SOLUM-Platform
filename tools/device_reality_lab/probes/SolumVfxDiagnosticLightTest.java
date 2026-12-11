package com.solum.engine.vfx;

public final class SolumVfxDiagnosticLightTest {
    public static void main(String[] args) {
        if(SolumVfxDiagnosticLight.intensity(null)!=70000
                || SolumVfxDiagnosticLight.intensity("5")!=5
                || SolumVfxDiagnosticLight.intensity("0")!=0)
            throw new AssertionError("diagnostic_light_intensity_contract");
        for(String input:new String[]{"NaN","Infinity","-1","2000001","invalid"}) {
            try {SolumVfxDiagnosticLight.intensity(input);throw new AssertionError("invalid_light_admitted_"+input);}
            catch(IllegalArgumentException expected) { }
        }
        System.out.println("DIAGNOSTIC_LIGHT_CONTRACT=PASS DEFAULT_70000 SOURCE_TAG_5 ZERO_CONTROL FINITE_BOUNDS");
    }
}
