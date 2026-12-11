package com.solum.engine.runtime.character;

/** Immutable gameplay-control table. Android Views consume this state; they do not own it. */
public final class SolumCharacterUiState {
    public static final String LAYOUT_OWNER = "SolumCharacterUiState";

    public enum Mode {
        ON_FOOT_UNARMED, ON_FOOT_MELEE, ON_FOOT_RIFLE,
        MOUNTED, CAR, WATER_SURFACE, WATER_DIVE
    }

    public enum SemanticAction { GEAR, CROUCH, GAIT, JUMP, PRIMARY, RELOAD, BRAKE,
        CONTEXT }
    public enum SemanticSlot {
        EQUIPMENT, CROUCH, GAIT, JUMP, PRIMARY, SECONDARY, CONTEXT
    }

    public static final class SlotAssignment {
        public final SemanticAction action;
        public final SemanticSlot slot;
        public SlotAssignment(SemanticAction action, SemanticSlot slot) {
            if (action == null || slot == null) {
                throw new IllegalArgumentException("ui_semantic_assignment_missing");
            }
            this.action = action;
            this.slot = slot;
        }
    }

    public final Mode mode;
    public final boolean gear;
    public final boolean crouch;
    public final boolean sprintOrGait;
    public final boolean jump;
    public final boolean attack;
    public final boolean reload;
    public final boolean brake;

    private SolumCharacterUiState(Mode mode, boolean gear, boolean crouch,
            boolean sprintOrGait, boolean jump, boolean attack,
            boolean reload, boolean brake) {
        this.mode=mode; this.gear=gear; this.crouch=crouch;
        this.sprintOrGait=sprintOrGait; this.jump=jump;
        this.attack=attack; this.reload=reload; this.brake=brake;
    }

    public static SolumCharacterUiState resolve(boolean driving, boolean mounted,
            boolean waterSurface, boolean waterDive, String equipment,
            boolean meleeActionAvailable, boolean rifleActionsAvailable,
            boolean crouchAvailable) {
        SolumPoseStateInvariant.validate(driving, mounted, waterSurface || waterDive);
        if (driving) return new SolumCharacterUiState(
            Mode.CAR, false, false, false, false, false, false, true);
        if (mounted) return new SolumCharacterUiState(
            Mode.MOUNTED, false, false, true, true, false, false, false);
        if (waterDive) return new SolumCharacterUiState(
            Mode.WATER_DIVE, false, false, false, false, false, false, false);
        if (waterSurface) return new SolumCharacterUiState(
            Mode.WATER_SURFACE, false, false, false, false, false, false, false);
        boolean rifle = "RIFLE".equals(equipment);
        boolean melee = "SWORD".equals(equipment) || "AXE".equals(equipment);
        Mode mode = rifle ? Mode.ON_FOOT_RIFLE
            : (melee ? Mode.ON_FOOT_MELEE : Mode.ON_FOOT_UNARMED);
        return new SolumCharacterUiState(
            mode, true, crouchAvailable, true, true,
            meleeActionAvailable || (rifle && rifleActionsAvailable),
            rifle && rifleActionsAvailable, false);
    }

    /** One visible semantic action per responsive slot; no Android View may bypass this. */
    public static void validateSlotAssignments(SlotAssignment... assignments) {
        java.util.EnumSet<SemanticAction> actions = java.util.EnumSet.noneOf(
            SemanticAction.class);
        java.util.EnumSet<SemanticSlot> slots = java.util.EnumSet.noneOf(
            SemanticSlot.class);
        for (SlotAssignment assignment : assignments) {
            if (assignment == null) {
                throw new IllegalArgumentException("ui_semantic_assignment_missing");
            }
            if (!actions.add(assignment.action)) {
                throw new IllegalStateException("duplicate_ui_semantic_action:"
                    + assignment.action);
            }
            if (!slots.add(assignment.slot)) {
                throw new IllegalStateException("ui_semantic_slot_collision:"
                    + assignment.slot);
            }
        }
    }

    /** Complete visible-control table consumed by the single Android layout writer. */
    public SlotAssignment[] assignments(boolean contextReady) {
        java.util.ArrayList<SlotAssignment> result = new java.util.ArrayList<>();
        if (gear) result.add(slot(SemanticAction.GEAR, SemanticSlot.EQUIPMENT));
        if (crouch) result.add(slot(SemanticAction.CROUCH, SemanticSlot.CROUCH));
        if (sprintOrGait) result.add(slot(SemanticAction.GAIT, SemanticSlot.GAIT));
        if (jump) result.add(slot(SemanticAction.JUMP, SemanticSlot.JUMP));
        if (attack) result.add(slot(SemanticAction.PRIMARY, SemanticSlot.PRIMARY));
        if (reload) result.add(slot(SemanticAction.RELOAD, SemanticSlot.SECONDARY));
        if (brake) result.add(slot(SemanticAction.BRAKE, SemanticSlot.PRIMARY));
        boolean ownedContext = contextReady || mode == Mode.CAR || mode == Mode.MOUNTED
            || mode == Mode.WATER_SURFACE || mode == Mode.WATER_DIVE;
        if (ownedContext) {
            result.add(slot(SemanticAction.CONTEXT, SemanticSlot.CONTEXT));
        }
        SlotAssignment[] assignments = result.toArray(new SlotAssignment[0]);
        validateSlotAssignments(assignments);
        return assignments;
    }

    private static SlotAssignment slot(SemanticAction action, SemanticSlot slot) {
        return new SlotAssignment(action, slot);
    }

    private static final class SolumPoseStateInvariant {
        static void validate(boolean vehicle, boolean mounted, boolean swimming) {
            int active = (vehicle ? 1 : 0) + (mounted ? 1 : 0)
                + (swimming ? 1 : 0);
            if (active > 1) {
                throw new IllegalStateException("conflicting_character_ui_mode_owners");
            }
        }
    }
}
