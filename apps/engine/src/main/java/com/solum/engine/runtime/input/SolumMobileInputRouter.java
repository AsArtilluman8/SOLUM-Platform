package com.solum.engine.runtime.input;

import java.util.Collections;
import java.util.ArrayList;
import java.util.List;
import java.util.LinkedHashMap;
import java.util.Map;

/** Stable pointerId ownership independent of Android view dispatch details. */
public final class SolumMobileInputRouter {
    public enum Owner { MOVEMENT, CAMERA, BUTTON, GIZMO }

    public boolean claimGizmo(int pointerId, float x, float y) {
        if (!validPointer(pointerId) || !pointers.isEmpty()) {
            lastReason = "gizmo_claim_rejected";
            return false;
        }
        pointers.put(pointerId, new PointerState(pointerId, Owner.GIZMO, "transform", x, y));
        lastReason = "gizmo_claimed";
        return true;
    }

    public static final class PointerState {
        public final int pointerId;
        public final Owner owner;
        public final String control;
        public final float x;
        public final float y;

        private PointerState(int pointerId, Owner owner, String control, float x, float y) {
            this.pointerId = pointerId;
            this.owner = owner;
            this.control = control;
            this.x = x;
            this.y = y;
        }
    }

    private final LinkedHashMap<Integer, PointerState> pointers = new LinkedHashMap<>();
    private int movementPointerId = -1;
    private String lastReason = "idle";

    public boolean claimMovement(int pointerId, float x, float y) {
        if (!validPointer(pointerId) || count(Owner.GIZMO) > 0 || movementPointerId >= 0 || pointers.containsKey(pointerId)) {
            lastReason = "movement_claim_rejected";
            return false;
        }
        movementPointerId = pointerId;
        pointers.put(pointerId, new PointerState(pointerId, Owner.MOVEMENT, "stick", x, y));
        lastReason = "movement_claimed";
        return true;
    }

    public boolean claimCamera(int pointerId, float x, float y) {
        if (!validPointer(pointerId) || count(Owner.GIZMO) > 0 || pointers.containsKey(pointerId)) {
            lastReason = "camera_claim_rejected";
            return false;
        }
        pointers.put(pointerId, new PointerState(pointerId, Owner.CAMERA, "look", x, y));
        lastReason = "camera_claimed";
        return true;
    }

    public boolean claimButton(int pointerId, String control, float x, float y) {
        if (!validPointer(pointerId) || pointers.containsKey(pointerId)) {
            lastReason = "button_claim_rejected";
            return false;
        }
        pointers.put(pointerId, new PointerState(
            pointerId, Owner.BUTTON,
            control == null || control.isEmpty() ? "button" : control, x, y));
        lastReason = "button_claimed";
        return true;
    }

    public boolean update(int pointerId, float x, float y) {
        PointerState current = pointers.get(pointerId);
        if (current == null) return false;
        pointers.put(pointerId, new PointerState(
            pointerId, current.owner, current.control, x, y));
        return true;
    }

    /** Releases only the indicated pointer. */
    public Owner release(int pointerId) {
        PointerState removed = pointers.remove(pointerId);
        if (pointerId == movementPointerId) movementPointerId = -1;
        lastReason = removed == null ? "release_unknown" : "released_" + removed.owner.name();
        return removed == null ? null : removed.owner;
    }

    public void cancelPointer(int pointerId) {
        release(pointerId);
        lastReason = "cancelled_pointer_" + pointerId;
    }

    /** Cancels a pointer only when the dispatching view still owns it. */
    public boolean cancelPointer(int pointerId, Owner expectedOwner) {
        if (!owns(pointerId, expectedOwner)) {
            lastReason = "cancel_ignored_" + pointerId;
            return false;
        }
        cancelPointer(pointerId);
        return true;
    }

    /** Releases a pointer only when the dispatching view still owns it. */
    public boolean release(int pointerId, Owner expectedOwner) {
        if (!owns(pointerId, expectedOwner)) {
            lastReason = "release_ignored_" + pointerId;
            return false;
        }
        release(pointerId);
        return true;
    }

    public void reset() {
        pointers.clear();
        movementPointerId = -1;
        lastReason = "reset";
    }

    public void cancelOwner(Owner owner) {
        Integer[] ids = pointers.keySet().toArray(new Integer[0]);
        for (int pointerId : ids) {
            if (owns(pointerId, owner)) release(pointerId);
        }
        lastReason = "cancelled_owner_" + owner.name();
    }

    public boolean owns(int pointerId, Owner owner) {
        PointerState state = pointers.get(pointerId);
        return state != null && state.owner == owner;
    }

    public int movementPointerId() { return movementPointerId; }
    public int cameraPointerCount() { return count(Owner.CAMERA); }
    public int buttonPointerCount() { return count(Owner.BUTTON); }
    public int activePointerCount() { return pointers.size(); }
    public String lastReason() { return lastReason; }

    /** Stable insertion-ordered camera ids. Movement and button ids never enter pinch. */
    public int[] cameraPointerIds() {
        List<Integer> ids = new ArrayList<>();
        for (PointerState state : pointers.values()) {
            if (state.owner == Owner.CAMERA) ids.add(state.pointerId);
        }
        int[] result = new int[ids.size()];
        for (int i = 0; i < ids.size(); i++) result[i] = ids.get(i);
        return result;
    }

    public boolean ownsControl(int pointerId, Owner owner, String control) {
        PointerState state = pointers.get(pointerId);
        return state != null && state.owner == owner
            && state.control.equals(control == null ? "" : control);
    }
    public Map<Integer, PointerState> snapshot() {
        return Collections.unmodifiableMap(new LinkedHashMap<>(pointers));
    }

    private int count(Owner owner) {
        int count = 0;
        for (PointerState state : pointers.values()) if (state.owner == owner) count++;
        return count;
    }

    private static boolean validPointer(int pointerId) {
        return pointerId >= 0;
    }
}
