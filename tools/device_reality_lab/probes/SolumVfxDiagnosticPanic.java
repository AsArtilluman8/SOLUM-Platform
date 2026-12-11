package com.google.android.filament;

/** Diagnostic overlay only; existing JNI export namespace, no production API. */
public final class SolumVfxDiagnosticPanic {
    private SolumVfxDiagnosticPanic() {}
    public static void install(String path) { nInstallReceipt(path); }
    private static native void nInstallReceipt(String path);
}
