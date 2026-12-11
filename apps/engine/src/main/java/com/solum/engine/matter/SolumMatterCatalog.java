package com.solum.engine.matter;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Shared authored defaults, independent of rendering, Jolt, and body construction.
 * Density is representative, not a certified measurement. Contact coefficients are
 * gameplay starting points: a real contact depends on both surfaces and their state.
 */
public final class SolumMatterCatalog {

    public static final class Entry {
        public final String label, family;
        public final SolumMatterProfile profile;
        private Entry(String[] row) {
            this.label = row[1]; this.family = row[2];
            profile = new SolumMatterProfile(row[0], 1L, Double.parseDouble(row[3]),
                Float.parseFloat(row[4]), Float.parseFloat(row[5]), row[6]);
        }
    }

    // Preserve the existing P3 Stone/Rubber values and cycle order before extending it.
    private static final List<Entry> ENTRIES = loadNative();
    private static List<Entry> loadNative() {
        SolumMatterNative.requireReady();
        List<Entry> entries = new ArrayList<>();
        for(int index=0;index<SolumMatterNative.catalogueCount();index++)
            entries.add(new Entry(SolumMatterNative.catalogueRow(index)));
        return Collections.unmodifiableList(entries);
    }

    private SolumMatterCatalog() { }
    public static List<Entry> entries() { return ENTRIES; }
    public static Entry require(String id) {
        for (Entry entry : ENTRIES) if (entry.profile.id.equals(id)) return entry;
        throw new IllegalArgumentException("SolumMatterCatalog:PROFILE_ID_NOT_FOUND");
    }
}
