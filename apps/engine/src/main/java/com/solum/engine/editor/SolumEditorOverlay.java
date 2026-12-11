package com.solum.engine.editor;

/** Android presentation lifecycle/DTO boundary. No Qt types or engine semantic owner here. */
public interface SolumEditorOverlay extends AutoCloseable {
    interface Callbacks {
        void ready();
        void command(String json);
        void receipt(String diagnostic);
        default void previewValue(String previewId,double value) { }
    }
    void open();
    void hide();
    void onResume();
    void onPause();
    void trimHiddenView();
    default void trimHiddenView(int level) { trimHiddenView(); }
    default void onConfigurationChanged() { }
    default void setPresentationBlocked(boolean blocked) { }
    void setSnapshot(String json);
    default void setTelemetry(String json) { }
    void navigateBack();
    boolean isVisible();
    @Override void close();
}
