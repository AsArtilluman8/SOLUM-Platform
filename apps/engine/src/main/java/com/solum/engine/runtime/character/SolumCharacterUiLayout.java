package com.solum.engine.runtime.character;

import java.util.EnumMap;
import java.util.Map;

/** Responsive, density-aware semantic-slot geometry; Android Views do not place themselves. */
public final class SolumCharacterUiLayout {
    public static final class Rect {
        public final int left, top, width, height;
        Rect(int left, int top, int width, int height) {
            this.left = left; this.top = top; this.width = width; this.height = height;
        }
        public boolean overlaps(Rect other) {
            return left < other.left + other.width && left + width > other.left
                && top < other.top + other.height && top + height > other.top;
        }
    }
    private SolumCharacterUiLayout() {}

    public static Map<SolumCharacterUiState.SemanticSlot, Rect> resolve(
            int viewportWidth, int viewportHeight,
            int insetLeft, int insetTop, int insetRight, int insetBottom,
            float density) {
        if (viewportWidth <= 0 || viewportHeight <= 0 || density <= 0.0f
                || insetLeft < 0 || insetTop < 0 || insetRight < 0 || insetBottom < 0) {
            throw new IllegalArgumentException("character_ui_viewport_invalid");
        }
        int gap = Math.max(4, Math.round(7.0f * density));
        int joystickReserve = Math.round(154.0f * density);
        int available = viewportWidth - insetLeft - insetRight - joystickReserve - gap * 2;
        int cell = clamp((available - gap * 2) / 3,
            Math.round(52.0f * density), Math.round(68.0f * density));
        int gridWidth = cell * 3 + gap * 2;
        int right = viewportWidth - insetRight - Math.round(16.0f * density);
        int bottom = viewportHeight - insetBottom - Math.round(24.0f * density);
        int x0 = Math.max(insetLeft + joystickReserve, right - gridWidth);
        int x1 = x0 + cell + gap;
        int x2 = x1 + cell + gap;
        int y2 = bottom - cell;
        int y1 = y2 - gap - cell;
        int y0 = y1 - gap - cell;
        if (y0 < insetTop + Math.round(52.0f * density)) {
            throw new IllegalStateException("character_ui_vertical_space_insufficient");
        }
        EnumMap<SolumCharacterUiState.SemanticSlot, Rect> out =
            new EnumMap<>(SolumCharacterUiState.SemanticSlot.class);
        out.put(SolumCharacterUiState.SemanticSlot.EQUIPMENT, new Rect(x0, y1, cell, cell));
        out.put(SolumCharacterUiState.SemanticSlot.CROUCH, new Rect(x0, y2, cell, cell));
        out.put(SolumCharacterUiState.SemanticSlot.GAIT, new Rect(x2, y1, cell, cell));
        out.put(SolumCharacterUiState.SemanticSlot.JUMP, new Rect(x2, y2, cell, cell));
        out.put(SolumCharacterUiState.SemanticSlot.PRIMARY, new Rect(x1, y2, cell, cell));
        out.put(SolumCharacterUiState.SemanticSlot.SECONDARY, new Rect(x1, y0, cell, cell));
        out.put(SolumCharacterUiState.SemanticSlot.CONTEXT, new Rect(x1, y1, cell, cell));
        validate(out, viewportWidth, viewportHeight);
        return out;
    }

    private static void validate(Map<SolumCharacterUiState.SemanticSlot, Rect> values,
            int width, int height) {
        Rect[] rects = values.values().toArray(new Rect[0]);
        for (int i = 0; i < rects.length; i++) {
            Rect value = rects[i];
            if (value.left < 0 || value.top < 0 || value.left + value.width > width
                    || value.top + value.height > height) {
                throw new IllegalStateException("character_ui_slot_out_of_bounds");
            }
            for (int j = i + 1; j < rects.length; j++) {
                if (value.overlaps(rects[j])) {
                    throw new IllegalStateException("character_ui_slot_overlap");
                }
            }
        }
    }

    private static int clamp(int value, int minimum, int maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }
}
