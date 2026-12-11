package com.solum.engine.matter;

/** Cold DTO/JNI boundary. C++ is the only owner of Matter validation/catalogue/mass rules. */
public final class SolumMatterNative {
    private static final boolean LOADED;
    private static final String LOAD_REASON;
    static {
        boolean loaded=false; String reason="LOADED";
        try { System.loadLibrary("solum_matter"); loaded=true; }
        catch (UnsatisfiedLinkError | SecurityException error) { reason=error.getClass().getSimpleName(); }
        LOADED=loaded; LOAD_REASON=reason;
    }
    private SolumMatterNative() { }
    public static void requireReady() {
        if(!LOADED) throw new IllegalStateException("OWNER=MatterNative;REASON_CODE=NATIVE_UNAVAILABLE_"
            +LOAD_REASON+";INPUT_STATE=library_load;EXPECTED=solum_matter;ACTUAL=unavailable;ACTION_TAKEN=KEEP_SOURCE_NO_JAVA_SOLVER");
    }
    public static double mass(SolumMatterProfile p,double value,boolean solid,boolean certified) {
        requireReady();
        if(p==null)throw new IllegalArgumentException("SolumMatterNative:PROFILE_REQUIRED");
        return bindMass(p.id,p.revision,p.densityKgM3,p.friction,p.restitution,p.provenance,value,solid,certified);
    }
    public static void requireSolidMass(SolumMatterProfile p,double volume,double kg) {
        requireReady();validateSolidMass(p.id,p.revision,p.densityKgM3,p.friction,p.restitution,p.provenance,volume,kg);
    }
    public static native void validateProfile(String id,long revision,double density,float friction,float restitution,String provenance);
    public static native long nextRevision(long revision);
    private static native double bindMass(String id,long revision,double density,float friction,float restitution,String provenance,double value,boolean solid,boolean certified);
    public static native double boxVolume(float x,float y,float z);
    /** mass,outer volume,material volume,cavity volume,three principal inertias; C++ owns formulas. */
    public static native double[] boxConstruction(float hx,float hy,float hz,double density,
        float wallM,boolean full,double contentsDensity);
    public static native void validateFluidPlane(double surfaceY,double density,float linearDrag,float angularDrag);
    private static native void validateSolidMass(String id,long revision,double density,float friction,float restitution,String provenance,double volume,double kg);
    public static native void requireEditable(boolean running);
    static native int catalogueCount();
    static native String[] catalogueRow(int index);
}
