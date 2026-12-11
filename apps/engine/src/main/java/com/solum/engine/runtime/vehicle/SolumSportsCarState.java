package com.solum.engine.runtime.vehicle;

/** Possession admission/state for the ULS SportsCar SOLUM adapter. */
public final class SolumSportsCarState {
    public enum State { ON_FOOT, DRIVING }

    private State state = State.ON_FOOT;

    public State state() { return state; }
    public boolean isDriving() { return state == State.DRIVING; }
    public void reset() { state = State.ON_FOOT; }

    public boolean enter(
            boolean explicitRequest, boolean runtimeBound,
            float characterX, float characterZ, float carX, float carZ) {
        if (!explicitRequest || !runtimeBound || isDriving()) return false;
        if (!canEnter(characterX, characterZ, carX, carZ)) return false;
        state = State.DRIVING;
        return true;
    }

    public static boolean canEnter(
            float characterX, float characterZ, float carX, float carZ) {
        float dx = characterX - carX;
        float dz = characterZ - carZ;
        // SOLUM_ADAPTATION: source says SlotEnterRideL, but its inherited trigger transform is
        // unavailable. Admission is therefore fail-closed to the verified scaled mesh footprint
        // plus one Quinn capsule radius, rather than an invented free-space distance.
        float radius = SolumSportsCarProfile.HALF_LENGTH_METERS + 0.42f;
        if (dx * dx + dz * dz > radius * radius) return false;
        return true;
    }

    public boolean exit(boolean explicitRequest, boolean runtimeBound) {
        if (!explicitRequest || !runtimeBound || !isDriving()) return false;
        state = State.ON_FOOT;
        return true;
    }
}
