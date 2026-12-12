package com.solum.engine.creator;

/** Editor action bridge. The native session owns the recipe and undo/redo history;
 * Java only holds its handle. Use readRecipe() for preview or saving the recipe.
 */
public final class SolumAnvilRecipeEditor implements AutoCloseable {
    static { System.loadLibrary("solum_creator_core"); }

    private long handle;

    public SolumAnvilRecipeEditor(byte[] recipeUtf8) {
        handle = nOpen(recipeUtf8);
    }

    /** Same action JSON as anvil.mesh.edit, applied to this live recipe. */
    public synchronized void apply(byte[] actionUtf8) { nApply(handle, actionUtf8); }

    public synchronized byte[] readRecipe() { return nRead(handle); }
    /** Native count of accepted edits, undo and redo; equals anvil.mesh.step `revision` for the same actions. */
    public synchronized long revision() { return nRevision(handle); }
    private static native long nRevision(long handle);
    public synchronized byte[] evaluateMesh() { return nEvaluate(handle); }
    private static native byte[] nEvaluate(long handle);

    @Override public synchronized void close() {
        if (handle != 0) {
            nClose(handle);
            handle = 0;
        }
    }

    private static native long nOpen(byte[] recipe);
    private static native void nApply(long handle, byte[] action);
    private static native byte[] nRead(long handle);
    private static native void nClose(long handle);
}
