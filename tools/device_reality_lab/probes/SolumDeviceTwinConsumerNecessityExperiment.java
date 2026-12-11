package com.solum.engine.runtime;

import com.google.android.filament.Box;
import com.google.android.filament.Camera;
import com.google.android.filament.CardinalManager;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.TransformManager;
import com.google.android.filament.View;
import com.solum.engine.render.field.SolumCanonicalWorkUnitV1;
import com.solum.engine.render.field.SolumUnifiedFieldRuntimeV1;
import org.json.JSONArray;
import org.json.JSONObject;
import java.lang.reflect.Method;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.Comparator;

/** Termux-only bounded correctness probe, using EXISTING scene casters and real Cardinal commands.
 * GLOBAL_SKIP is an explicitly destructive NEGATIVE CONTROL, never an optimization candidate.
 * A native command count alone does not prove a visible shadow; compare the negative image too.
 */
public final class SolumDeviceTwinConsumerNecessityExperiment implements SolumDeviceTwinExperiment {
    private final ArrayList<SolumCanonicalWorkUnitV1> candidates = new ArrayList<>();
    private CardinalManager cardinal;
    private String mode;
    private int ordinal;
    private long revision = 1000;
    private boolean searching, armed, presented, found;
    private long[] truth = new long[7];
    private long sourceMain, sourceShadow;
    private int searchFrames, observedFrames;
    private View proofView;
    private boolean originalShadowing;
    private Camera proofCamera;
    private final double[] originalCameraModel = new double[16];
    private JSONObject cameraFixture;
    private JSONObject receiverTruth = new JSONObject();

    @Override public void prepare(SolumDeviceTwinExperimentContext context) throws Exception {
        cardinal = context.getViewer().getEngine().getCardinalManager();
        if (cardinal.getConsumerReadback()[0] != 1) {
            throw new IllegalStateException("CONSUMER_NATIVE_EXTENSION_UNAVAILABLE");
        }
        // The exported user context may have shadows OFF. This correctness fixture needs a
        // shadow consumer in ALL arms, including SOURCE. Never edit the user's saved context.
        proofView = context.getViewer().getView();
        originalShadowing = shadowingEnabled(proofView);
        proofView.setShadowingEnabled(true);
        System.out.println("CONSUMER_FIXTURE_SHADOWS=ON,original=" + originalShadowing);
        JSONObject config = context.getConfig();
        mode = config.optString("mode", "SOURCE");
        if (!mode.equals("SOURCE") && !mode.equals("SCOPED_SKIP")
                && !mode.equals("GLOBAL_SKIP") && !mode.equals("CAMERA_RETURN")) {
            throw new IllegalArgumentException("CONSUMER_PROOF_MODE_UNKNOWN");
        }
        Camera camera = context.getViewer().getCamera();
        proofCamera = camera;
        camera.getModelMatrix(originalCameraModel);
        cameraFixture = config.optJSONObject("cameraReceiverFixture");
        if (cameraFixture != null) {
            JSONArray eye = cameraFixture.getJSONArray("eye");
            JSONArray target = cameraFixture.getJSONArray("target");
            JSONArray up = cameraFixture.getJSONArray("up");
            camera.lookAt(eye.getDouble(0),eye.getDouble(1),eye.getDouble(2),
                target.getDouble(0),target.getDouble(1),target.getDouble(2),
                up.getDouble(0),up.getDouble(1),up.getDouble(2));
        }
        double[] projection = new double[16], view = new double[16], vp = new double[16];
        camera.getCullingProjectionMatrix(projection); camera.getViewMatrix(view);
        for (int c = 0; c < 4; c++) for (int r = 0; r < 4; r++)
            for (int k = 0; k < 4; k++) vp[c*4+r] += projection[k*4+r] * view[c*4+k];
        // Reuse the current evaluator, do not implement another culling policy in the harness.
        Method outside = SolumUnifiedFieldRuntimeV1.class.getDeclaredMethod(
            "outsideFrustum", SolumCanonicalWorkUnitV1.class, double[].class);
        outside.setAccessible(true);
        RenderableManager rm = context.getViewer().getEngine().getRenderableManager();
        TransformManager tm = context.getViewer().getEngine().getTransformManager();
        float[] matrix = new float[16];
        for (int entity : context.getViewer().getScene().getEntities()) {
            int ri = rm.getInstance(entity), ti = tm.getInstance(entity);
            if (ri == 0 || ti == 0) continue;
            Box local = rm.getAxisAlignedBoundingBox(ri, null);
            tm.getWorldTransform(ti, matrix);
            float[] lc = local.getCenter(), le = local.getHalfExtent();
            float[] wc = new float[3], we = new float[3];
            for (int a = 0; a < 3; a++) {
                wc[a] = matrix[12+a];
                for (int k = 0; k < 3; k++) {
                    wc[a] += matrix[k*4+a] * lc[k];
                    we[a] += Math.abs(matrix[k*4+a]) * le[k];
                }
            }
            SolumCanonicalWorkUnitV1 unit = new SolumCanonicalWorkUnitV1(
                entity, SolumCanonicalWorkUnitV1.Domain.SOURCE_ONLY, entity, 0,
                rm.getPrimitiveCount(ri), 0, false, false, "SOURCE", "DIAGNOSTIC_ONLY", 1,
                new Box(wc[0], wc[1], wc[2], we[0], we[1], we[2]));
            if (cameraFixture != null && nearCenter(unit,
                    cameraFixture.getJSONArray("receiverCenter"))) {
                receiverTruth.put("isShadowReceiver",rm.isShadowReceiver(ri))
                    .put("boundsCenter",new JSONArray(wc)).put("boundsExtent",new JSONArray(we))
                    .put("mainFrustumIntersects",!(Boolean)outside.invoke(null,unit,vp))
                    .put("shadingModel",rm.getMaterialInstanceAt(ri,0).getMaterial()
                        .getShading().name());
            }
            if (rm.isShadowCaster(ri) && unit.boundsValid()
                    && (Boolean)outside.invoke(null, unit, vp)) candidates.add(unit);
        }
        // Stable world-bounds ordering, never an asset-name or hardcoded entity-id rule.
        candidates.sort(new Comparator<SolumCanonicalWorkUnitV1>() {
            @Override public int compare(SolumCanonicalWorkUnitV1 a, SolumCanonicalWorkUnitV1 b) {
                for (int axis : new int[]{0, 2, 1}) {
                    int c = Float.compare(a.center(axis), b.center(axis));
                    if (c != 0) return c;
                }
                int c = Float.compare(a.extent(0), b.extent(0));
                return c != 0 ? c : Long.compare(a.stableId, b.stableId);
            }
        });
        ordinal = config.optInt("candidateOrdinal", -1);
        searching = ordinal < 0 && mode.equals("SOURCE");
        if (cameraFixture != null) {
            if (!receiverTruth.optBoolean("isShadowReceiver")
                    || !receiverTruth.optBoolean("mainFrustumIntersects")
                    || "UNLIT".equals(receiverTruth.optString("shadingModel","UNLIT"))) {
                throw new IllegalStateException("FIXTURE_LIT_RECEIVER_NOT_CERTIFIED:"+receiverTruth);
            }
            int selected = -1;
            for (int i=0;i<candidates.size();i++) {
                if (nearCenter(candidates.get(i),cameraFixture.getJSONArray("casterCenter"))) {
                    if (selected >= 0) throw new IllegalStateException("FIXTURE_CASTER_AMBIGUOUS");
                    selected=i;
                }
            }
            if (selected<0) throw new IllegalStateException("FIXTURE_CASTER_NOT_OUTSIDE_MAIN");
            ordinal=selected; searching=false;
            System.out.println("CONSUMER_CAMERA_RECEIVER_FIXTURE="+cameraFixture
                +",receiverTruth="+receiverTruth+",ordinal="+ordinal);
        }
        if (config.optBoolean("selectNearestEdge", false)) {
            // One bounded alternative after ordinal0 had no visible shadow contribution.
            // Ranking is only a test-fixture heuristic, never visibility/performance proof.
            double best = Double.POSITIVE_INFINITY;
            int selected = -1;
            for (int i = 1; i < candidates.size(); ++i) {
                double gap = viewportGap(candidates.get(i), vp);
                System.out.println("CONSUMER_EDGE ordinal=" + i + ",gap=" + gap);
                if (gap < best) { best = gap; selected = i; }
            }
            if (selected < 0) throw new IllegalStateException("NO_ALTERNATIVE_EDGE_CASTER");
            ordinal = selected;
            searching = false; // No unbounded caster tournament if this fixture fails.
        }
        if (ordinal < 0) ordinal = 0;
        if (candidates.isEmpty() || ordinal >= candidates.size()) {
            throw new IllegalStateException("NO_EXISTING_OFF_CAMERA_CASTER_ordinal=" + ordinal);
        }
        context.getVegetation().setUnifiedCardinalExternalOwner(true);
        publish();
        armed = true;
    }

    private void publish() {
        SolumCanonicalWorkUnitV1 u = candidates.get(ordinal);
        ByteBuffer residents = ByteBuffer.allocateDirect(16).order(ByteOrder.nativeOrder());
        CardinalManager.putResident(residents, 1, u.sourceEntity,
            CardinalManager.REPRESENTATION_SOURCE, CardinalManager.MATERIAL_SOURCE);
        residents.flip();
        if (!cardinal.publishResidents(residents, 1, true))
            throw new IllegalStateException("CONSUMER_RESIDENT_REJECTED");
        publishDecision(mode.equals("SCOPED_SKIP") || mode.equals("GLOBAL_SKIP"));
    }

    private void publishDecision(boolean skip) {
        SolumCanonicalWorkUnitV1 u = candidates.get(ordinal);
        long next = ++revision;
        ByteBuffer records = ByteBuffer.allocateDirect(96).order(ByteOrder.nativeOrder());
        CardinalManager.putDecision(records, 1, u.sourceEntity, 0, 0, 0,
            skip ? 0 : u.sourceEntity,
            skip ? CardinalManager.REPRESENTATION_SKIP : CardinalManager.REPRESENTATION_SOURCE,
            CardinalManager.MATERIAL_SOURCE,
            skip ? CardinalManager.VISIBILITY_PROVEN_OUTSIDE_FRUSTUM
                 : CardinalManager.VISIBILITY_RENDER,
            mode.equals("GLOBAL_SKIP") ? 0 : CardinalManager.FLAG_MAIN_CONSUMER_SCOPED,
            1, next, 1, u.center(0), u.center(1), u.center(2),
            u.extent(0), u.extent(1), u.extent(2), 0, u.sourcePrimitiveCount,
            skip ? 0 : u.sourcePrimitiveCount);
        records.flip();
        if (!cardinal.publishDecisions(records, 1, next, true))
            throw new IllegalStateException("CONSUMER_DECISION_REJECTED_revision=" + next);
        cardinal.requestMode(mode.equals("SOURCE") ? CardinalManager.MODE_BASELINE_SOURCE
            : CardinalManager.MODE_CARDINAL_NATIVE, next);
    }

    @Override public void beforeFrame(SolumDeviceTwinExperimentContext context,
            Phase phase, int frameIndex) {
        if (mode.equals("CAMERA_RETURN")) {
            SolumCanonicalWorkUnitV1 u = candidates.get(ordinal);
            Camera camera = context.getViewer().getCamera();
            if (phase == Phase.WARMUP && frameIndex < 3) {
                if (frameIndex == 0) publishDecision(true);
            } else {
                // Same existing caster comes into view; no actor/resource recreation.
                double distance = Math.max(5.0, 3.0 * Math.max(u.extent(0), u.extent(2)));
                camera.lookAt(u.center(0), u.center(1) + distance * 0.2,
                    u.center(2) + distance, u.center(0), u.center(1), u.center(2), 0, 1, 0);
                if (phase == Phase.WARMUP && frameIndex == 3) publishDecision(false);
            }
        }
    }

    @Override public void afterFrame(SolumDeviceTwinExperimentContext context, Phase phase,
            int frameIndex, SolumSceneRuntimeCore.FrameResult result) {
        if (result == null || !result.presented) return;
        presented = true;
        truth = cardinal.getConsumerReadback();
        if (searching) {
            searchFrames++;
            System.out.println("CONSUMER_SEARCH ordinal=" + ordinal + ",main=" + truth[2]
                + ",shadow=" + truth[3] + ",generation=" + truth[6]);
            if (truth[2] == 0 && truth[3] > 0) {
                found = true; searching = false; sourceMain = truth[2]; sourceShadow = truth[3];
            } else if (phase == Phase.WARMUP && searchFrames < 24 && ordinal + 1 < candidates.size()) {
                ordinal++; publish();
            } else {
                searching = false;
                throw new IllegalStateException("OFF_CAMERA_VISIBLE_SHADOW_CASTER_NOT_FOUND_SEARCHED="
                    + searchFrames + ",candidateCount=" + candidates.size());
            }
        } else if (phase == Phase.MEASURED || phase == Phase.READBACK) {
            boolean expected = mode.equals("GLOBAL_SKIP") ? truth[2] == 0 && truth[3] == 0
                : mode.equals("CAMERA_RETURN") ? truth[2] > 0
                : truth[2] == 0 && truth[3] > 0;
            if (!expected || truth[5] != 0 || truth[6] != revision) {
                throw new IllegalStateException("CONSUMER_EXECUTION_MISMATCH_mode=" + mode
                    + ",main=" + truth[2] + ",shadow=" + truth[3] + ",generation=" + truth[6]);
            }
            found = true; observedFrames++;
        }
    }

    @Override public boolean isEffective() { return armed && (!presented || searching || found); }

    @Override public JSONObject readback() throws Exception {
        SolumCanonicalWorkUnitV1 u = candidates.get(ordinal);
        return new JSONObject().put("schema", "solum.consumer_necessity_proof/v1")
            .put("mode", mode).put("requested", armed).put("actual", found)
            .put("effective", found && !searching).put("healthy", found && truth[5] == 0)
            .put("fallback", !found).put("fallbackReason", found ? "NONE" : "CASTER_SEARCH_PENDING")
            .put("consumerNativeVersion", truth[0]).put("candidateOrdinal", ordinal)
            .put("candidateCount", candidates.size()).put("searchFrames", searchFrames)
            .put("observedFrames", observedFrames).put("mainCommands", truth[2])
            .put("shadowCommands", truth[3]).put("shadowPrimitives", truth[4])
            .put("sourceSearchMain", sourceMain).put("sourceSearchShadow", sourceShadow)
            .put("scopedUnits", truth[1]).put("generation", truth[6])
            .put("fixtureShadowingEnabled", shadowingEnabled(proofView))
            .put("originalContextShadowingEnabled", originalShadowing)
            .put("cameraReceiverFixture",cameraFixture == null ? JSONObject.NULL : cameraFixture)
            .put("receiverTruth",receiverTruth)
            .put("boundsCenter", new JSONArray(new float[]{u.center(0),u.center(1),u.center(2)}))
            .put("boundsExtent", new JSONArray(new float[]{u.extent(0),u.extent(1),u.extent(2)}))
            .put("visualValidity", "REQUIRES_SOURCE_SCOPED_AND_NEGATIVE_IMAGE_COMPARISON")
            .put("duplicateExecution", JSONObject.NULL);
    }

    private static boolean shadowingEnabled(View view) throws Exception {
        Method getter = View.class.getDeclaredMethod("isShadowingEnabled");
        getter.setAccessible(true);
        return (Boolean)getter.invoke(view);
    }

    private static boolean nearCenter(SolumCanonicalWorkUnitV1 unit, JSONArray expected)
            throws Exception {
        for (int axis=0;axis<3;axis++)
            if (Math.abs(unit.center(axis)-expected.getDouble(axis))>.03) return false;
        return true;
    }

    private static double viewportGap(SolumCanonicalWorkUnitV1 u, double[] vp) {
        double minX = Double.POSITIVE_INFINITY, minY = minX;
        double maxX = Double.NEGATIVE_INFINITY, maxY = maxX;
        for (int corner = 0; corner < 8; ++corner) {
            double x = u.center(0) + ((corner & 1) == 0 ? -1 : 1) * u.extent(0);
            double y = u.center(1) + ((corner & 2) == 0 ? -1 : 1) * u.extent(1);
            double z = u.center(2) + ((corner & 4) == 0 ? -1 : 1) * u.extent(2);
            double w = vp[3]*x + vp[7]*y + vp[11]*z + vp[15];
            if (!(w > 0.0)) return Double.POSITIVE_INFINITY;
            double sx = (vp[0]*x + vp[4]*y + vp[8]*z + vp[12])/w;
            double sy = (vp[1]*x + vp[5]*y + vp[9]*z + vp[13])/w;
            minX = Math.min(minX,sx); maxX = Math.max(maxX,sx);
            minY = Math.min(minY,sy); maxY = Math.max(maxY,sy);
        }
        return Math.max(0.0, Math.max(Math.max(minX-1, -1-maxX),
                                    Math.max(minY-1, -1-maxY)));
    }

    @Override public void release(SolumDeviceTwinExperimentContext context) {
        if (cardinal != null) {
            cardinal.requestMode(CardinalManager.MODE_BASELINE_SOURCE, ++revision);
            cardinal.clearDecisions(++revision);
        }
        context.getVegetation().setUnifiedCardinalExternalOwner(false);
        if (proofView != null) proofView.setShadowingEnabled(originalShadowing);
        if (proofCamera != null) proofCamera.setModelMatrix(originalCameraModel);
    }
}
