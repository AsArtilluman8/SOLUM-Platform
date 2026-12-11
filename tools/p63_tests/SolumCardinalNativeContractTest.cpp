#include "details/CardinalManager.h"

#include <cassert>
#include <cstdint>

using filament::CardinalManager;
using filament::FCardinalManager;

static CardinalManager::Decision decision(uint32_t chunk, uint32_t selected,
        CardinalManager::Representation tier, CardinalManager::Visibility visibility,
        uint64_t revision) {
    CardinalManager::Decision out{};
    out.stableChunkId = chunk;
    out.sourceEntity = chunk * 10u + 1u;
    out.midHqEntity = chunk * 10u + 2u;
    out.midEntity = chunk * 10u + 3u;
    out.farEntity = chunk * 10u + 4u;
    out.selectedEntity = selected;
    out.selectedRepresentation = uint32_t(tier);
    out.selectedMaterialVariant = tier == CardinalManager::Representation::FAR
            ? uint32_t(CardinalManager::MaterialVariant::FAR)
            : tier == CardinalManager::Representation::MID
                ? uint32_t(CardinalManager::MaterialVariant::MID)
                : tier == CardinalManager::Representation::MID_HQ
                    ? uint32_t(CardinalManager::MaterialVariant::MID_HQ)
                : uint32_t(CardinalManager::MaterialVariant::SOURCE);
    out.visibility = uint32_t(visibility);
    out.flags = CardinalManager::STRUCTURE_STATIC_SAFE;
    out.validityRevision = revision;
    out.decisionRevision = revision;
    out.importance = 1.0f;
    out.boundsCenter[0] = float(chunk * 3u);
    out.boundsCenter[1] = 1.0f;
    out.boundsCenter[2] = float(chunk * 5u);
    out.boundsExtent[0] = 2.0f;
    out.boundsExtent[1] = 1.0f;
    out.boundsExtent[2] = 2.5f;
    out.sourcePrimitiveCount = 100;
    out.selectedPrimitiveCount = tier == CardinalManager::Representation::SKIP ? 0 : 40;
    return out;
}

int main() {
    FCardinalManager manager;
    CardinalManager::Resident residents[] = {
        { 1, 11, uint32_t(CardinalManager::Representation::SOURCE),
            uint32_t(CardinalManager::MaterialVariant::SOURCE) },
        { 1, 12, uint32_t(CardinalManager::Representation::MID_HQ),
            uint32_t(CardinalManager::MaterialVariant::MID_HQ) },
        { 1, 13, uint32_t(CardinalManager::Representation::MID),
            uint32_t(CardinalManager::MaterialVariant::MID) },
        { 1, 14, uint32_t(CardinalManager::Representation::FAR),
            uint32_t(CardinalManager::MaterialVariant::FAR) },
        { 2, 21, uint32_t(CardinalManager::Representation::SOURCE),
            uint32_t(CardinalManager::MaterialVariant::SOURCE) },
        { 2, 23, uint32_t(CardinalManager::Representation::MID),
            uint32_t(CardinalManager::MaterialVariant::MID) },
    };
    assert(manager.publishResidents(residents, 6, true));

    CardinalManager::Decision records[] = {
        decision(1, 13, CardinalManager::Representation::MID,
            CardinalManager::Visibility::RENDER, 1),
        decision(2, 0, CardinalManager::Representation::SKIP,
            CardinalManager::Visibility::PROVEN_OUTSIDE_FRUSTUM, 1),
    };
    records[1].midHqEntity = 0;
    records[1].farEntity = 0;
    assert(manager.publishDecisions(records, 2, 1, true));

    manager.requestMode(CardinalManager::Mode::BASELINE_SOURCE, 1);
    manager.beginFrame(1);
    assert(manager.resolveEntity(11).emit);
    assert(!manager.resolveEntity(13).emit);
    assert(manager.resolveEntity(21).emit);
    manager.markPresented();
    auto baseline = manager.getReadback();
    assert(baseline.actualMode == CardinalManager::Mode::BASELINE_SOURCE);
    assert(baseline.presentedModeRevision == baseline.modeRevision);
    assert(baseline.mainPassOrderingActual ==
            CardinalManager::MainPassOrderingMode::R24_SOURCE);

    // R25 is independent from representation admission. With BASELINE_SOURCE it consumes the
    // exact immutable bounds of the matching SOURCE WorkUnit and becomes presented only after a
    // real frame boundary.
    manager.requestMainPassOrdering(
            CardinalManager::MainPassOrderingMode::R25_CAMERA_CURRENT, 1);
    manager.beginFrame(2);
    auto r25Source = manager.resolveEntity(11);
    assert(r25Source.emit && r25Source.mainPassOrderingRequested);
    assert(r25Source.mainPassOrderingBoundsValid);
    assert(r25Source.mainPassOrderingCenter[0] == records[0].boundsCenter[0]);
    manager.recordMainPassOrdering(1, 1, 0, 100,
            true, CardinalManager::MainPassOrderingFallbackReason::NONE);
    manager.markPresented();
    auto r25 = manager.getReadback();
    assert(r25.mainPassOrderingRequested ==
            CardinalManager::MainPassOrderingMode::R25_CAMERA_CURRENT);
    assert(r25.mainPassOrderingActual ==
            CardinalManager::MainPassOrderingMode::R25_CAMERA_CURRENT);
    assert(r25.mainPassOrderingPresentedModeRevision >= r25.mainPassOrderingModeRevision);
    assert(r25.mainPassOrderingPresentedGeneration == r25.mainPassOrderingGeneration);
    assert(r25.mainPassOrderingOrderedWorkCount == 1);
    assert(r25.mainPassOrderingBuildSampleCount == 1);
    assert(r25.mainPassOrderingBuildP50Nanos == 100);
    assert(r25.mainPassOrderingBuildP95Nanos == 100);

    manager.requestMainPassOrdering(
            CardinalManager::MainPassOrderingMode::R24_SOURCE, 2);

    manager.requestMode(CardinalManager::Mode::CARDINAL_NATIVE, 2);
    manager.beginFrame(3);
    assert(!manager.resolveEntity(11).emit);
    assert(manager.resolveEntity(13).emit);
    assert(!manager.resolveEntity(21).emit);
    manager.observeResident(11, 2, 100);
    manager.observeResident(21, 1, 50);
    manager.recordPassCommands(FCardinalManager::PassKind::MAIN, 1, 40);
    manager.markPresented();
    auto cardinal = manager.getReadback();
    assert(cardinal.actualMode == CardinalManager::Mode::CARDINAL_NATIVE);
    assert(cardinal.sourceClusters == 0 && cardinal.midClusters == 1);
    assert(cardinal.skippedClusters == 1);
    assert(cardinal.candidateCommands == 3 && cardinal.emittedCommands == 1);
    assert(cardinal.commandsRemoved == 2);
    assert(cardinal.candidatePrimitives == 150 && cardinal.emittedPrimitives == 40);

    // Invalid generation must be SOURCE + RENDER, never missing content.
    records[0].selectedEntity = 14;
    assert(!manager.publishDecisions(records, 2, 2, true));
    manager.requestMode(CardinalManager::Mode::CARDINAL_NATIVE, 3);
    manager.beginFrame(4);
    assert(manager.getReadback().actualMode == CardinalManager::Mode::BASELINE_SOURCE);
    assert(manager.resolveEntity(11).emit && !manager.resolveEntity(13).emit);

    // Restore a valid immutable generation and prove Structure mode/frozen generation identity.
    records[0] = decision(1, 13, CardinalManager::Representation::MID,
        CardinalManager::Visibility::RENDER, 3);
    assert(manager.publishDecisions(records, 2, 3, true));
    manager.requestMode(CardinalManager::Mode::CARDINAL_FULL_V1, 4);
    manager.beginFrame(5);
    assert(manager.structureReuseRequested());
    assert(manager.structureDecisionSafe());
    assert(manager.resolveEntity(13).structureStaticSafe);
    assert(manager.resolveEntity(13).validityRevision == 3);
    manager.recordPassCommands(FCardinalManager::PassKind::STRUCTURE_STATIC, 1, 40);
    manager.recordPassCommands(FCardinalManager::PassKind::STRUCTURE_BASELINE, 2, 80);
    manager.recordStructureReuse(1, 40);
    manager.recordMaterialCommands(0, 0, 1, 0, 0);
    auto full = manager.getReadback();
    assert(full.structureReuseActual);
    assert(full.structureReusedCommands == 1 && full.structureAvoidedPrimitives == 40);
    assert(full.structureBaselineCommands == 2 && full.structureBaselinePrimitives == 80);
    assert(full.materialMidCommands == 1);
    assert(full.materialVariantFallbackCommands == 0);
    assert(full.actualMaterialVariantMask ==
            (1u << uint32_t(CardinalManager::MaterialVariant::MID)));
    uint64_t const frozenRevision = manager.getReadback().decisionBufferRevision;
    manager.beginFrame(6);
    assert(manager.getReadback().decisionBufferRevision == frozenRevision);

    // Structure history lifecycle: first eligible frame seeds, the next compatible frame reads
    // the same real generation, and a correctness-key mismatch remains an explicit baseline.
    manager.beginFrame(7);
    manager.recordStructureHistoryInspection(false, false, false, 0, 0, 0,
            CardinalManager::FallbackReason::STRUCTURE_HISTORY_MISSING);
    auto seedMissing = manager.getReadback();
    assert(!seedMissing.structureHistoryAllocated && !seedMissing.structureHistoryValid);
    assert(seedMissing.structureHistoryReadGeneration == 0);
    manager.recordStructureHistoryPublication(true, true, 6, 6);
    auto seeded = manager.getReadback();
    assert(seeded.structureHistoryAllocated && seeded.structureHistoryValid);
    assert(seeded.structureHistoryGeneration == 6);
    assert(seeded.structureHistoryWriteGeneration == 6);

    manager.beginFrame(8);
    manager.recordStructureHistoryInspection(true, true, true, 6, 6, 1,
            CardinalManager::FallbackReason::NONE);
    manager.recordStructureReuse(1, 40);
    manager.recordStructureHistoryPublication(true, true, 6, 6);
    auto reusedHistory = manager.getReadback();
    assert(reusedHistory.structureHistoryReadGeneration == 6);
    assert(reusedHistory.structureHistoryWriteGeneration == 6);
    assert(reusedHistory.structureHistorySourceFrame == 6);
    assert(reusedHistory.structureHistoryAgePresentedFrames == 1);
    assert(reusedHistory.structureReuseActual);

    manager.beginFrame(9);
    manager.recordStructureHistoryInspection(true, true, false, 6, 6, 2,
            CardinalManager::FallbackReason::STRUCTURE_CAMERA_MISMATCH);
    auto cameraInvalidated = manager.getReadback();
    assert(cameraInvalidated.structureHistoryValid);
    assert(cameraInvalidated.structureHistoryReadGeneration == 0);
    assert(cameraInvalidated.structureHistoryInvalidationReason ==
            CardinalManager::FallbackReason::STRUCTURE_CAMERA_MISMATCH);

    manager.requestMode(CardinalManager::Mode::BASELINE_SOURCE, 9);
    manager.beginFrame(10);
    assert(!manager.structureReuseRequested());

    // Missing generation fails the independent R25 request closed to the untouched R24 key.
    FCardinalManager missing;
    missing.requestMainPassOrdering(
            CardinalManager::MainPassOrderingMode::R25_CAMERA_CURRENT, 1);
    missing.beginFrame(1);
    auto missingReadback = missing.getReadback();
    assert(missingReadback.mainPassOrderingActual ==
            CardinalManager::MainPassOrderingMode::R24_SOURCE);
    assert(missingReadback.mainPassOrderingFallbackReason ==
            CardinalManager::MainPassOrderingFallbackReason::MISSING_DECISION_BUFFER);

    // SOURCE and R25 measure the same command-build window so the device bracket can subtract
    // adjacent SOURCE anchors instead of misreporting the full B command build as R25 overhead.
    missing.requestMainPassOrdering(
            CardinalManager::MainPassOrderingMode::R24_SOURCE, 2);
    missing.beginFrame(2);
    missing.recordMainPassOrdering(0, 0, 0, 90,
            true, CardinalManager::MainPassOrderingFallbackReason::NONE);
    auto sourceTiming = missing.getReadback();
    assert(sourceTiming.mainPassOrderingBuildSampleCount == 1);
    assert(sourceTiming.mainPassOrderingBuildP50Nanos == 90);

    // Invalid exact bounds stay a local R24-order fallback while the generation remains usable.
    records[0].boundsExtent[0] = -1.0f;
    assert(manager.publishDecisions(records, 2, 11, true));
    manager.requestMainPassOrdering(
            CardinalManager::MainPassOrderingMode::R25_CAMERA_CURRENT, 11);
    manager.beginFrame(11);
    auto invalidBounds = manager.resolveEntity(11);
    assert(invalidBounds.emit && invalidBounds.mainPassOrderingRequested);
    assert(!invalidBounds.mainPassOrderingBoundsValid);
    manager.recordMainPassOrdering(1, 0, 1, 80,
            true, CardinalManager::MainPassOrderingFallbackReason::INVALID_BOUNDS);
    auto invalidBoundsReadback = manager.getReadback();
    assert(invalidBoundsReadback.mainPassOrderingActual ==
            CardinalManager::MainPassOrderingMode::R25_CAMERA_CURRENT);
    assert(!invalidBoundsReadback.mainPassOrderingHealthy);
    assert(invalidBoundsReadback.mainPassOrderingFallbackWorkCount == 1);
    assert(invalidBoundsReadback.mainPassOrderingFallbackReason ==
            CardinalManager::MainPassOrderingFallbackReason::INVALID_BOUNDS);
    records[0].boundsExtent[0] = 2.0f;

    // Repeated atomic toggles do not allocate decision generations.
    uint64_t const generations = manager.getReadback().generationCount;
    for (uint64_t i = 0; i < 32; ++i) {
        manager.requestMode(i & 1u ? CardinalManager::Mode::CARDINAL_NATIVE
                                  : CardinalManager::Mode::BASELINE_SOURCE, 20 + i);
        manager.beginFrame(20 + i);
    }
    assert(manager.getReadback().generationCount == generations);
    // A consumer decision must not delete the entity from the common Scene if Shadow needs it.
    FCardinalManager scoped;
    assert(scoped.publishResidents(residents, 6, true));
    auto mainHidden = decision(1, 0, CardinalManager::Representation::SKIP,
            CardinalManager::Visibility::PROVEN_OUTSIDE_FRUSTUM, 1);
    mainHidden.flags |= CardinalManager::MAIN_CONSUMER_SCOPED;
    assert(scoped.publishDecisions(&mainHidden, 1, 1, true));
    scoped.requestMode(CardinalManager::Mode::CARDINAL_NATIVE, 1);
    scoped.beginFrame(1);
    auto shadowOnly = scoped.resolveEntity(11);
    assert(shadowOnly.emit && shadowOnly.consumerMask == FCardinalManager::SHADOW);
    assert(!scoped.resolveEntity(13).emit);
    assert(scoped.getReadback().consumerScopedUnits == 1);
    scoped.recordPassCommands(FCardinalManager::PassKind::SHADOW, 1, 100);
    assert(scoped.getReadback().consumerShadowCommands == 1);

    auto mainField = decision(1, 13, CardinalManager::Representation::MID,
            CardinalManager::Visibility::RENDER, 2);
    mainField.flags |= CardinalManager::MAIN_CONSUMER_SCOPED;
    assert(scoped.publishDecisions(&mainField, 1, 2, true));
    // Publication cannot mutate an in-flight consumer snapshot.
    assert(scoped.resolveEntity(11).consumerMask == FCardinalManager::SHADOW);
    scoped.beginFrame(2);
    assert(scoped.resolveEntity(11).consumerMask == FCardinalManager::SHADOW);
    assert(scoped.resolveEntity(13).consumerMask == FCardinalManager::MAIN_VIEW);
    assert(!scoped.resolveEntity(12).emit && !scoped.resolveEntity(14).emit);
    assert(!scoped.publishDecisions(&mainHidden, 1, 1, true)); // stale generation rejected
    scoped.beginFrame(3);
    assert(scoped.resolveEntity(13).consumerMask == FCardinalManager::MAIN_VIEW);

    // Camera return/current SOURCE. Unknown necessity and invalid bounds never select FIELD.
    for (uint64_t revision = 3; revision <= 5; ++revision) {
        auto current = decision(1, revision == 3 ? 11 : 13,
            revision == 3 ? CardinalManager::Representation::SOURCE
                          : CardinalManager::Representation::MID,
            revision == 4 ? CardinalManager::Visibility::UNCERTAIN
                          : CardinalManager::Visibility::RENDER, revision);
        current.flags |= CardinalManager::MAIN_CONSUMER_SCOPED;
        if (revision == 5) current.boundsExtent[0] = -1.0f;
        assert(scoped.publishDecisions(&current, 1, revision, true));
        scoped.beginFrame(revision + 1);
        assert(scoped.resolveEntity(11).consumerMask == FCardinalManager::ALL_CONSUMERS);
        assert(!scoped.resolveEntity(13).emit);
        assert(scoped.getReadback().consumerSafetyFallbacks == (revision == 3 ? 0u : 1u));
    }
    scoped.requestMode(CardinalManager::Mode::BASELINE_SOURCE, 6);
    scoped.beginFrame(7);
    assert(scoped.resolveEntity(11).consumerMask == FCardinalManager::ALL_CONSUMERS);
    assert(!scoped.resolveEntity(13).emit);
    return 0;
}
