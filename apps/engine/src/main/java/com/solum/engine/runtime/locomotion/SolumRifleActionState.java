package com.solum.engine.runtime.locomotion;

/** Single owner for the exact ULS rifle body actions packaged by the offline bridge. */
public final class SolumRifleActionState {
    public enum State { IDLE, FIRING, RELOADING }

    public static final String FIRE_ANIMATION = "Rifle_Fire";
    public static final String RELOAD_ANIMATION = "Rifle_Reload";

    private State state = State.IDLE;
    private String lastReason = "idle";

    public State state() { return state; }
    public boolean isActive() { return state != State.IDLE; }
    public String lastReason() { return lastReason; }
    public String animationName() {
        if (state == State.FIRING) return FIRE_ANIMATION;
        if (state == State.RELOADING) return RELOAD_ANIMATION;
        return "none";
    }

    public boolean requestFire(boolean rifleEquipped, boolean animationBound,
            boolean grounded, boolean blocked) {
        return request(State.FIRING, rifleEquipped, animationBound, grounded, blocked);
    }

    public boolean requestReload(boolean rifleEquipped, boolean animationBound,
            boolean grounded, boolean blocked) {
        return request(State.RELOADING, rifleEquipped, animationBound, grounded, blocked);
    }

    private boolean request(State requested, boolean rifleEquipped,
            boolean animationBound, boolean grounded, boolean blocked) {
        if (isActive()) { lastReason = "action_already_active"; return false; }
        if (!rifleEquipped) { lastReason = "rifle_not_equipped"; return false; }
        if (!animationBound) { lastReason = "exact_animation_missing"; return false; }
        if (!grounded) { lastReason = "grounded_required"; return false; }
        if (blocked) { lastReason = "locomotion_state_blocked"; return false; }
        state = requested;
        lastReason = "started_" + requested.name().toLowerCase(java.util.Locale.US);
        return true;
    }

    public boolean finish(boolean animationFinished) {
        if (!isActive() || !animationFinished) return false;
        state = State.IDLE;
        lastReason = "completed";
        return true;
    }

    public void reset() {
        state = State.IDLE;
        lastReason = "reset";
    }
}
