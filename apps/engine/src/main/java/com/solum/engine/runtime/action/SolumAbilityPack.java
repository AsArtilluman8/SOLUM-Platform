package com.solum.engine.runtime.action;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Versioned collection of Action Graph nodes selected by a Character Descriptor. */
public final class SolumAbilityPack {
    public final String id;
    public final String schema;
    private final Map<String, SolumActionDefinition> actions;

    public SolumAbilityPack(
            String id, String schema, List<SolumActionDefinition> definitions) {
        this.id = text(id, "ability_pack_id");
        this.schema = text(schema, "ability_pack_schema");
        if (definitions == null || definitions.isEmpty()) {
            throw new IllegalArgumentException("ability_pack_actions_missing");
        }
        LinkedHashMap<String, SolumActionDefinition> copy = new LinkedHashMap<>();
        for (SolumActionDefinition definition : definitions) {
            if (definition == null) {
                throw new IllegalArgumentException("ability_pack_action_missing");
            }
            if (copy.put(definition.id, definition) != null) {
                throw new IllegalArgumentException("ability_pack_action_duplicate_" + definition.id);
            }
        }
        for (SolumActionDefinition definition : copy.values()) {
            if (!"none".equals(definition.comboNextId)
                    && !copy.containsKey(definition.comboNextId)) {
                throw new IllegalArgumentException(
                    "ability_pack_combo_target_missing_" + definition.comboNextId);
            }
        }
        this.actions = Collections.unmodifiableMap(copy);
    }

    public SolumActionDefinition action(String id) { return actions.get(id); }
    public Map<String, SolumActionDefinition> actions() { return actions; }
    public List<SolumActionDefinition> orderedActions() {
        return Collections.unmodifiableList(new ArrayList<>(actions.values()));
    }

    private static String text(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + "_missing");
        }
        return value;
    }
}
