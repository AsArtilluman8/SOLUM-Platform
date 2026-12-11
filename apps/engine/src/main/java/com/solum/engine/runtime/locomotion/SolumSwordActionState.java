package com.solum.engine.runtime.locomotion;

import com.solum.engine.runtime.equipment.SolumWeaponDescriptor;
import com.solum.engine.runtime.action.SolumActionDefinition;
import com.solum.engine.runtime.action.SolumActionGraph;
import com.solum.engine.runtime.action.SolumAbilityPack;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.LinkedHashSet;
import java.util.Set;

/** Sword vertical slice backed by the reusable SOLUM Action Graph. */
public final class SolumSwordActionState {
    public enum State { IDLE, ATTACKING }

    // Device QA rejected Primary A: its authored right upper-arm track rotates about 147 degrees
    // during the first 10 source frames, producing the visible wrist/sword wind-up twist. Keep
    // the source clip packaged for diagnostics, but do not retime or deform it at runtime. The
    // accepted B/C clips remain the production combo until replacement content is source-proven.
    private static final Set<String> REQUIRED = set(
        "sword_equipped", "animations_bound", "grounded");
    private static final Set<String> FORBIDDEN = set(
        "mounted", "crouched", "traversing", "swimming");

    private final SolumAbilityPack pack;
    private final List<SolumActionDefinition> combo;
    private final SolumActionGraph graph = new SolumActionGraph();
    private State state = State.IDLE;
    private int activeIndex = -1;
    private int nextIndex;
    private Set<String> lastTags = Collections.emptySet();

    public SolumSwordActionState() {
        this(defaultAbilityPack());
    }

    public SolumSwordActionState(SolumAbilityPack pack) {
        if (pack == null || !"sword_v1".equals(pack.id)) {
            throw new IllegalArgumentException("sword_ability_pack_invalid");
        }
        this.pack = pack;
        this.combo = Collections.unmodifiableList(
            new ArrayList<>(pack.orderedActions()));
        if (combo.size() != 2
                || !"sword_b".equals(combo.get(0).id)
                || !"sword_c".equals(combo.get(1).id)) {
            throw new IllegalArgumentException("sword_combo_order_invalid");
        }
        for (SolumActionDefinition definition : combo) {
            if (!definition.requiredTags.equals(REQUIRED)
                    || !definition.forbiddenTags.equals(FORBIDDEN)) {
                throw new IllegalArgumentException(
                    "sword_action_state_contract_invalid_" + definition.id);
            }
            graph.register(definition);
        }
    }

    public State state() { return state; }
    public boolean isAttacking() { return state == State.ATTACKING; }
    public int nextIndex() { return nextIndex; }
    public String phase() { return graph.phase().name(); }
    public String bufferedAction() { return graph.bufferedId(); }
    public String lastReason() { return graph.lastReason(); }
    public boolean canCancelToMovement() {
        return isAttacking() && graph.phase() == SolumActionGraph.Phase.RECOVERY;
    }

    public boolean cancelToMovement(String reason) {
        if (!canCancelToMovement() || !graph.cancel(reason)) return false;
        state = State.IDLE;
        activeIndex = -1;
        nextIndex = 0;
        return true;
    }

    /** Profile-authorized world contact is a hard interruption, not a timing-window cancel. */
    public boolean interruptByWorldContact(
            SolumWeaponDescriptor.ContactResponse response, String colliderId) {
        if (!isAttacking() || response == null
                || response == SolumWeaponDescriptor.ContactResponse.IGNORE_MINOR) {
            return false;
        }
        if (!graph.cancel("world_contact_" + clean(colliderId))) return false;
        state = State.IDLE;
        activeIndex = -1;
        nextIndex = 0;
        return true;
    }

    public void reset() {
        graph.reset();
        state = State.IDLE;
        activeIndex = -1;
        nextIndex = 0;
        lastTags = Collections.emptySet();
    }

    public boolean request(
            boolean explicitRequest,
            boolean swordEquipped,
            boolean animationSetBound,
            boolean grounded,
            boolean mounted,
            boolean crouched,
            boolean traversing,
            boolean swimming) {
        if (!explicitRequest) return false;
        lastTags = tags(
            swordEquipped, animationSetBound, grounded,
            mounted, crouched, traversing, swimming);
        int requestedIndex = isAttacking()
            ? (activeIndex + 1) % combo.size() : nextIndex;
        SolumActionGraph.Result result = graph.request(
            combo.get(requestedIndex).id, lastTags);
        if (result == SolumActionGraph.Result.STARTED
                || result == SolumActionGraph.Result.CANCELLED_INTO) {
            activeIndex = requestedIndex;
            nextIndex = (activeIndex + 1) % combo.size();
            state = State.ATTACKING;
            return true;
        }
        return result == SolumActionGraph.Result.BUFFERED;
    }

    /** Called from the actual active clip, so buffer/cancel windows follow authored playback. */
    public void updateNormalizedProgress(float normalizedProgress) {
        graph.updateNormalized(normalizedProgress);
    }

    /** Completes the active clip and atomically consumes a buffered combo action. */
    public boolean finish(boolean animationFinished) {
        if (!animationFinished || !isAttacking()) return false;
        if (!graph.finish(lastTags)) return false;
        int chained = indexOf(graph.activeId());
        if (chained >= 0) {
            activeIndex = chained;
            nextIndex = (activeIndex + 1) % combo.size();
            state = State.ATTACKING;
        } else {
            activeIndex = -1;
            state = State.IDLE;
        }
        return true;
    }

    public String animationName() {
        return isAttacking() ? combo.get(activeIndex).animation : "none";
    }

    public float durationSeconds() {
        return isAttacking() ? combo.get(activeIndex).durationSeconds : 0.0f;
    }

    public String[] requiredAnimations() {
        String[] result = new String[combo.size()];
        for (int i = 0; i < combo.size(); i++) result[i] = combo.get(i).animation;
        return result;
    }

    public String abilityPackId() { return pack.id; }

    public static SolumAbilityPack defaultAbilityPack() {
        ArrayList<SolumActionDefinition> actions = new ArrayList<>();
        actions.add(swordAction(
            "sword_b", "Sword_Attack_B", 1.399999976158142f, "sword_c"));
        actions.add(swordAction(
            "sword_c", "Sword_Attack_C", 1.8666666746139526f, "sword_b"));
        return new SolumAbilityPack(
            "sword_v1", "solum.ability-pack.v1", actions);
    }

    private static SolumActionDefinition swordAction(
            String id, String animation, float duration, String comboNext) {
        return new SolumActionDefinition(
            id, set("combat", "light_attack", "one_hand_sword"),
            "attack_primary", animation, duration,
            0.18f, 0.58f, 0.36f, 0.88f, 0.72f,
            10, true, true, REQUIRED, FORBIDDEN, comboNext,
            "force_root_lock_world_movement_owner",
            "inherit_current_ground_momentum",
            "lower_body_locomotion_upper_body_action",
            "controller_desired_combat_strafe",
            "grounded_only", "none", "quinn_sword_natural_v1",
            "locomotion", "swept_blade_recoil",
            "sword_equipped", "sword_bc_clip_windows_v1",
            "recover_to_locomotion",
            Collections.<String>emptySet(), Collections.<String>emptySet(),
            set("active_window_swept_blade"));
    }

    private static Set<String> tags(
            boolean swordEquipped, boolean animationSetBound, boolean grounded,
            boolean mounted, boolean crouched, boolean traversing, boolean swimming) {
        LinkedHashSet<String> result = new LinkedHashSet<>();
        if (swordEquipped) result.add("sword_equipped");
        if (animationSetBound) result.add("animations_bound");
        if (grounded) result.add("grounded");
        if (mounted) result.add("mounted");
        if (crouched) result.add("crouched");
        if (traversing) result.add("traversing");
        if (swimming) result.add("swimming");
        return Collections.unmodifiableSet(result);
    }

    private static Set<String> set(String... values) {
        LinkedHashSet<String> result = new LinkedHashSet<>();
        Collections.addAll(result, values);
        return Collections.unmodifiableSet(result);
    }

    private static int indexOf(String id) {
        if ("sword_b".equals(id)) return 0;
        if ("sword_c".equals(id)) return 1;
        return -1;
    }

    private static String clean(String value) {
        if (value == null || value.trim().isEmpty()) return "unknown";
        return value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
