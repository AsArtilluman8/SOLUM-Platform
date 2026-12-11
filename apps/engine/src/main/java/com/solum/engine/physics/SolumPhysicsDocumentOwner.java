package com.solum.engine.physics;

/** Cold authoring transaction participant. No solver pointers or render handles in payload. */
public interface SolumPhysicsDocumentOwner {
    byte[] captureAuthoring() throws Exception;
    PreparedRestore prepareRestore(byte[] payload) throws Exception;
    void setAuthoringChangedListener(Runnable listener);

    interface PreparedRestore {
        /** Swap a fully prepared candidate; retain old resources until finish. */
        void commit() throws Exception;
        /** Restore old owner and discard candidate, including after commit. */
        void rollback();
        /** Release old resources only after the enclosing document transaction succeeds. */
        void finish();
    }
}
