package com.solum.engine.vfx;

/** Authoritative world owner decides whether a non-authoritative VFX request is accepted. */
public interface SolumVfxWorldEffectSink {
    enum Result { ACCEPTED, REJECTED, UNSUPPORTED }
    Result request(SolumVfxWorldEffectRequest request);
}
