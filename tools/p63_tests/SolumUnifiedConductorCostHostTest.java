package com.solum.engine.render.field;

import static com.solum.engine.render.field.SolumUnifiedTypedWorkV1.*;
import com.solum.engine.runtime.renderexperiments.SolumSensusConductor;

/** Synthetic costs below test algebra ONLY. They are not a calibration or device FPS evidence. */
public final class SolumUnifiedConductorCostHostTest {
    private static int checks;
    private static void check(boolean value,String reason) {
        if (!value) throw new AssertionError(reason);
        checks++;
    }
    private static RevisionVector rev(long camera,long material) {
        return new RevisionVector(1,2,material,4,5,6,7,8,9,10,11,camera,13);
    }
    private static PhysicalCost cost(double prepare,double current,long lifetime) {
        return new PhysicalCost(prepare,0,0,current,0,0,0,.1,lifetime,80,
            "SYNTHETIC_ONLY_MAIN_SAME_DEVICE_QUALITY","HOST_ALGEBRA_NOT_DEVICE_CAPTURE");
    }
    private static WorkUnitDecision decide(Consumer consumer,SensusState need,PhysicalCost source,
            PhysicalCost alternate,PhysicalCost reuseCost,boolean executor,long lifetime,
            long proofCamera,RevisionVector candidateRevisions) {
        RevisionVector revisions=rev(12,3);
        WorkUnitInput unit=new WorkUnitInput(1001,1,2,3,4,10,20,50,80,7,"OPAQUE",false,
            revisions,consumer,source);
        SensusEvaluation sensus=new SensusEvaluation(41,1001,need,4,proofCamera,lifetime,
            "CURRENT_FRUSTUM",ReasonCode.NONE,consumer);
        FieldCandidate field=new FieldCandidate(FieldState.AVAILABLE_EQUIVALENT,20,80,
            STABLE_SURFACE_MATERIAL_TRUTH,candidateRevisions,ReasonCode.NONE,alternate);
        TesseraEvaluation tessera=new TesseraEvaluation(41,1001,TesseraState.VALID_REUSE,
            STABLE_SURFACE_MATERIAL_TRUTH,candidateRevisions,123,128,0,ReasonCode.NONE,
            consumer,reuseCost,executor,20);
        SolumSensusConductor conductor=new SolumSensusConductor();
        DecisionGeneration decision=conductor.buildAndPublishUnifiedDecision(
            new InputSnapshot(41,new WorkUnitInput[]{unit}),new EvaluationBundle(41,
                new SensusEvaluation[]{sensus},new FieldEvaluation[]{new FieldEvaluation(
                    41,1001,new FieldCandidate[]{field},ReasonCode.NONE,consumer)},
                new TesseraEvaluation[]{tessera}),RequestedMode.UNIFIED_TYPED);
        check(conductor.consumeUnifiedDecision()==decision,"NOT_SINGLE_PUBLICATION");
        check(conductor.recordUnifiedPresented(decision.publishedGeneration,decision.actualMode),
            "PRESENTATION_NOT_CONVERGED");
        return decision.get(0);
    }
    public static void main(String[] args) {
        PhysicalCost unknown=PhysicalCost.UNKNOWN,source=cost(0,10,100);
        RevisionVector stable=rev(12,3);
        check(!unknown.known(),"UNKNOWN_IS_FREE");
        check(!cost(1,Double.NaN,100).known(),"NAN_ACCEPTED");
        check(!cost(0,1,0).known(),"ZERO_LIFETIME_ACCEPTED");
        check(Math.abs(cost(30,4,100).breakEvenFrames(source)-5)<1e-9,"BREAK_EVEN_WRONG");
        check(decide(Consumer.MAIN_VIEW,SensusState.NEED,unknown,cost(0,1,100),unknown,
            false,1,12,stable).representation==Representation.SOURCE,"UNKNOWN_SOURCE_COST_FIELD");
        check(decide(Consumer.MAIN_VIEW,SensusState.NEED,source,cost(0,12,100),unknown,
            false,1,12,stable).representation==Representation.SOURCE,"EXPENSIVE_FIELD_SELECTED");
        check(decide(Consumer.MAIN_VIEW,SensusState.NEED,source,cost(0,4,100),unknown,
            false,1,12,stable).representation==Representation.FIELD,"CHEAPER_FIELD_REJECTED_FOR_MORE_TRIANGLES");
        WorkUnitDecision validNotCheap=decide(Consumer.MAIN_VIEW,SensusState.NEED,source,
            cost(0,12,100),cost(0,11,100),true,1,12,stable);
        check(validNotCheap.reuse==Reuse.CURRENT,"VALID_FORCED_EXPENSIVE_REUSE");
        check(decide(Consumer.MAIN_VIEW,SensusState.NEED,source,cost(0,12,100),cost(100,1,5),
            true,1,12,stable).reuse==Reuse.CURRENT,"PREPARE_LIFETIME_IGNORED");
        WorkUnitDecision cheap=decide(Consumer.MAIN_VIEW,SensusState.NEED,source,
            cost(0,12,100),cost(10,1,100),true,1,12,stable);
        check(cheap.reuse==Reuse.REUSE && cheap.resultHandle==123
            && cheap.selectedHandle==20,"CHEAP_FIELD_REUSE_LOST_TO_SOURCE_CURRENT");
        check(decide(Consumer.MAIN_VIEW,SensusState.NEED,source,cost(0,12,100),cost(0,1,100),
            false,1,12,stable).reuse==Reuse.CURRENT,"NO_EXECUTOR_FAKE_REUSE");
        check(decide(Consumer.MAIN_VIEW,SensusState.NEED,source,cost(0,1,100),cost(0,.5,100),
            true,1,12,rev(12,999)).representation==Representation.SOURCE,"STALE_MATERIAL_SELECTED");
        check(decide(Consumer.MAIN_VIEW,SensusState.NEED,source,cost(0,1,100),unknown,
            false,1,12,rev(999,3)).representation==Representation.FIELD,"CAMERA_INVALIDATES_INTRINSIC");
        check(decide(Consumer.MAIN_VIEW,SensusState.PROVEN_SKIP,unknown,unknown,unknown,
            false,1,12,stable).admission==Admission.PROVEN_SKIP,"MAIN_SKIP_REJECTED");
        check(decide(Consumer.SHADOW,SensusState.PROVEN_SKIP,source,cost(0,1,100),cost(0,.1,100),
            true,1,12,stable).admission==Admission.ADMIT,"MAIN_SKIP_LEAKED_TO_SHADOW");
        check(decide(Consumer.MAIN_VIEW,SensusState.PROVEN_SKIP,unknown,unknown,unknown,
            false,1,999,stable).representation==Representation.SOURCE,"STALE_CAMERA_SKIP");
        check(decide(Consumer.MAIN_VIEW,SensusState.PROVEN_SKIP,unknown,unknown,unknown,
            false,0,12,stable).representation==Representation.SOURCE,"EXPIRED_SKIP");
        WorkUnitInput main=new WorkUnitInput(1,0,0,0,0,10,0,1,0,0,"OPAQUE",false,
            stable,Consumer.MAIN_VIEW,unknown);
        WorkUnitInput shadow=new WorkUnitInput(1,0,0,0,0,10,0,1,0,0,"OPAQUE",false,
            stable,Consumer.SHADOW,unknown);
        check(new InputSnapshot(50,new WorkUnitInput[]{main,shadow}).size()==2,"PAIR_ID_REJECTED");
        boolean rejected=false;
        try { new InputSnapshot(51,new WorkUnitInput[]{main,main}); }
        catch(IllegalArgumentException expected) { rejected=true; }
        check(rejected,"DUPLICATE_PAIR_ACCEPTED");
        SolumSensusConductor conductor=new SolumSensusConductor();
        conductor.buildAndPublishUnifiedDecision(new InputSnapshot(50,new WorkUnitInput[]{main}),
            null,RequestedMode.BASELINE_SOURCE);
        check(!conductor.buildAndPublishUnifiedDecision(
            new InputSnapshot(49,new WorkUnitInput[]{main}),null,RequestedMode.BASELINE_SOURCE).healthy,
            "OLDER_INPUT_ACCEPTED");
        DecisionGeneration owned=conductor.consumeUnifiedDecision();
        check(!conductor.releaseUnifiedDecision(owned.publishedGeneration-1),"RELEASE_FOREIGN_GENERATION");
        check(conductor.consumeUnifiedDecision()==owned,"FAILED_RELEASE_DROPPED_OWNER");
        check(conductor.releaseUnifiedDecision(owned.publishedGeneration),"OWNED_RELEASE_FAILED");
        check(conductor.consumeUnifiedDecision()==null,"SOURCE_RESTORE_RETAINED_UNIFIED");
        check(conductor.unifiedReadbackJson().contains("\"publishedGeneration\":0"),"RESTORE_STALE_READBACK");
        DecisionGeneration reactivated=conductor.buildAndPublishUnifiedDecision(
            new InputSnapshot(51,new WorkUnitInput[]{main}),null,RequestedMode.BASELINE_SOURCE);
        check(reactivated.publishedGeneration>owned.publishedGeneration,"RELEASE_REWINDS_GENERATION");
        System.out.println("UNIFIED_CONDUCTOR_COST_HOST=PASS CHECKS="+checks);
        System.out.println("COST_FIXTURES=SYNTHETIC_NOT_DEVICE_CALIBRATION");
    }
}
