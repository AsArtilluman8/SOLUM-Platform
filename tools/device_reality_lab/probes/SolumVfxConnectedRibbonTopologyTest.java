import com.solum.engine.vfx.SolumVfxConnectedRibbonTopology;

public final class SolumVfxConnectedRibbonTopologyTest {
    private static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }

    public static void main(String[] args) {
        float[] order = {0.9f, 0.2f, 0.6f, 0.1f, 0.4f};
        long[] ids = {4, 4, 4, 8, 8};
        boolean[] alive = {true, true, true, true, true};
        int[] sorted = new int[5], merge = new int[5], pairs = new int[8];
        int segments = SolumVfxConnectedRibbonTopology.build(order, ids, alive, 5,
            sorted, merge, pairs);
        check(segments == 3, "two independent ribbons must have three segments");
        check(pairs[0] == 1 && pairs[1] == 2 && pairs[2] == 2 && pairs[3] == 0,
            "link order must sort within RibbonID");
        check(pairs[4] == 3 && pairs[5] == 4, "must not connect across RibbonID");

        alive[2] = false;
        segments = SolumVfxConnectedRibbonTopology.build(order, ids, alive, 5,
            sorted, merge, pairs);
        check(segments == 2 && pairs[0] == 1 && pairs[1] == 0,
            "dead particles do not generate ribbon vertices");

        float[] normalizedAge = {0.9f, 0.2f, 0.6f};
        segments = SolumVfxConnectedRibbonTopology.build(normalizedAge, null,
            new boolean[]{true, true, true}, 3, sorted, merge, pairs);
        check(segments == 2 && pairs[0] == 1 && pairs[1] == 2,
            "caller may supply source-certified NormalizedAge fallback");

        check(SolumVfxConnectedRibbonTopology.build(new float[]{0.2f, 0.2f}, null,
                new boolean[]{true, true}, 2, sorted, merge, pairs)
                == SolumVfxConnectedRibbonTopology.AMBIGUOUS_ORDER,
            "same order key in one ribbon cannot be guessed");
        check(SolumVfxConnectedRibbonTopology.build(new float[]{0.2f, Float.NaN}, null,
                new boolean[]{true, true}, 2, sorted, merge, pairs)
                == SolumVfxConnectedRibbonTopology.INVALID_INPUT,
            "non-finite order must fail closed");
        System.out.println("SOLUM_CONNECTED_RIBBON_TOPOLOGY_PASS");
    }
}
