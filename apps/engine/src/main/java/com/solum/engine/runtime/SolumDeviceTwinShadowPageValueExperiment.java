package com.solum.engine.runtime;

import com.google.android.filament.CardinalManager;
import com.solum.engine.render.vegetation.SolumPremiumGrassRenderer;

import org.json.JSONObject;

import java.lang.reflect.Field;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.List;

/**
 * Diagnostic-only gate for the native Shadow page value instrumentation.
 *
 * <p>The instrumentation is deliberately keyed by the existing R25 native switch so SOURCE
 * processes never pay for it.  Unlike the R25 performance experiment, this probe must also run
 * when the projected-error representation is not prepared.  It therefore publishes one exact
 * SOURCE-to-SOURCE Cardinal record: no entity, material, geometry or membership changes, while
 * the native manager receives a valid immutable generation and can latch the diagnostic gate.</p>
 */
public final class SolumDeviceTwinShadowPageValueExperiment
        implements SolumDeviceTwinExperiment {
    private static final int DIAGNOSTIC_CHUNK_ID = 0x53485056; // "SHPV"
    private static final long REVISION = 0x5348505601L;

    private CardinalManager cardinal;
    private boolean armed;
    private boolean presented;

    @Override
    public void prepare(SolumDeviceTwinExperimentContext context) throws Exception {
        SolumPremiumGrassRenderer vegetation = context.getVegetation();
        if (vegetation == null || !vegetation.isReady()) {
            throw new IllegalStateException("shadow_page_value_vegetation_not_ready");
        }

        Field cardinalField = SolumPremiumGrassRenderer.class
            .getDeclaredField("cardinalManager");
        cardinalField.setAccessible(true);
        cardinal = (CardinalManager) cardinalField.get(vegetation);

        Field entitiesField = SolumPremiumGrassRenderer.class.getDeclaredField("entities");
        entitiesField.setAccessible(true);
        @SuppressWarnings("unchecked")
        List<Integer> entities = (List<Integer>) entitiesField.get(vegetation);
        if (cardinal == null || entities == null || entities.isEmpty()) {
            throw new IllegalStateException("shadow_page_value_cardinal_owner_missing");
        }
        int sourceEntity = entities.get(0);

        ByteBuffer resident = ByteBuffer.allocateDirect(CardinalManager.RESIDENT_RECORD_BYTES)
            .order(ByteOrder.nativeOrder());
        CardinalManager.putResident(resident, DIAGNOSTIC_CHUNK_ID, sourceEntity,
            CardinalManager.REPRESENTATION_SOURCE, CardinalManager.MATERIAL_SOURCE);
        resident.flip();
        if (!cardinal.publishResidents(resident, 1, true)) {
            throw new IllegalStateException("shadow_page_value_resident_rejected");
        }

        ByteBuffer decision = ByteBuffer.allocateDirect(CardinalManager.DECISION_RECORD_BYTES)
            .order(ByteOrder.nativeOrder());
        CardinalManager.putDecision(decision,
            DIAGNOSTIC_CHUNK_ID,
            sourceEntity, 0, 0, 0,
            sourceEntity,
            CardinalManager.REPRESENTATION_SOURCE,
            CardinalManager.MATERIAL_SOURCE,
            CardinalManager.VISIBILITY_RENDER,
            0,
            REVISION, REVISION,
            1.0f,
            0.0f, 0.0f, 0.0f,
            100000.0f, 100000.0f, 100000.0f,
            0, 1, 1);
        decision.flip();
        if (!cardinal.publishDecisions(decision, 1, REVISION, true)) {
            throw new IllegalStateException("shadow_page_value_decision_rejected");
        }

        cardinal.requestMode(CardinalManager.MODE_BASELINE_SOURCE, REVISION);
        cardinal.requestMainPassOrdering(
            CardinalManager.MAIN_PASS_ORDER_R25_CAMERA_CURRENT, REVISION);
        armed = true;
    }

    @Override
    public void afterFrame(SolumDeviceTwinExperimentContext context, Phase phase,
            int frameIndex, SolumSceneRuntimeCore.FrameResult result) {
        if (result != null && result.presented) presented = true;
    }

    @Override
    public boolean isEffective() {
        if (!armed || !presented) return armed;
        try {
            CardinalManager.Readback readback = cardinal.getReadback();
            return readback.mainPassOrderingRequested
                    == CardinalManager.MAIN_PASS_ORDER_R25_CAMERA_CURRENT
                && readback.mainPassOrderingActual
                    == CardinalManager.MAIN_PASS_ORDER_R25_CAMERA_CURRENT;
        } catch (Throwable ignored) {
            return false;
        }
    }

    @Override
    public JSONObject readback() throws Exception {
        CardinalManager.Readback value = cardinal == null ? null : cardinal.getReadback();
        boolean requested = value != null && value.mainPassOrderingRequested
            == CardinalManager.MAIN_PASS_ORDER_R25_CAMERA_CURRENT;
        boolean actual = value != null && value.mainPassOrderingActual
            == CardinalManager.MAIN_PASS_ORDER_R25_CAMERA_CURRENT;
        boolean orderingHealthy = value != null && value.mainPassOrderingHealthy;
        // R25 ordering health includes whether every admitted Main command could be reordered.
        // That is deliberately not the health contract of this diagnostic: the Shadow scratch
        // gate is latched as soon as native requested/actual are R25, and its GPU pass records are
        // independent of a Main command that stays fail-closed in SOURCE order.
        boolean gateHealthy = requested && actual;
        boolean effective = presented && gateHealthy;
        return new JSONObject()
            .put("schema", "solum.shadow_page_value_instrument/v1")
            .put("owner", "FILAMENT_SHADOW_PAGE_VALUE_INSTRUMENTATION")
            .put("requested", requested)
            .put("actual", actual)
            .put("effective", effective)
            .put("healthy", gateHealthy)
            .put("r25OrderingHealthy", orderingHealthy)
            .put("fallback", !effective)
            .put("fallbackReason", effective ? "NONE"
                : value == null ? "CARDINAL_READBACK_MISSING"
                : "NATIVE_GATE_NOT_LATCHED_" + value.mainPassOrderingFallbackReason)
            .put("sourceToSourceDecision", true)
            .put("geometryChanged", false)
            .put("materialChanged", false)
            .put("populationChanged", false)
            .put("duplicateExecution", 0)
            .put("diagnosticScratchAffectsFinalImage", false);
    }

    @Override
    public void release(SolumDeviceTwinExperimentContext context) {
        try {
            if (cardinal != null) {
                cardinal.requestMainPassOrdering(
                    CardinalManager.MAIN_PASS_ORDER_R24_SOURCE, REVISION + 1L);
                cardinal.requestMode(CardinalManager.MODE_BASELINE_SOURCE, REVISION + 1L);
            }
        } catch (Throwable ignored) { }
        armed = false;
        presented = false;
    }
}
