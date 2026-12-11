package com.solum.engine.vfx;

/** Explicit current owner poses for attachment-relative VFX spaces. */
public final class SolumVfxSpaceBindings {
    public final SolumVfxSpacePose entity;
    public final SolumVfxSpacePose socket;
    public final SolumVfxSpacePose parent;

    public SolumVfxSpaceBindings(
            SolumVfxSpacePose entity, SolumVfxSpacePose socket, SolumVfxSpacePose parent) {
        this.entity = entity == null ? SolumVfxSpacePose.unavailable("entity_missing", 0L) : entity;
        this.socket = socket == null ? SolumVfxSpacePose.unavailable("socket_missing", 0L) : socket;
        this.parent = parent == null ? SolumVfxSpacePose.unavailable("parent_missing", 0L) : parent;
    }

    /** Legacy callers preserve their former shared translation-only behavior. */
    public static SolumVfxSpaceBindings legacy(
            String ownerId, long revision, float x, float y, float z) {
        SolumVfxSpacePose pose = SolumVfxSpacePose.identity(ownerId, revision, x, y, z);
        return new SolumVfxSpaceBindings(pose, pose, pose);
    }

    public SolumVfxSpacePose resolve(SolumVfxSystem.Space space) {
        if (space == SolumVfxSystem.Space.ENTITY) return entity;
        if (space == SolumVfxSystem.Space.SOCKET) return socket;
        if (space == SolumVfxSystem.Space.PARENT) return parent;
        return null;
    }
}
