// Isolated PROBE: motion-aware/interleaved Tessera semantic decomposition.
// Persistent records are world-space basis data, never prior-frame RGB.
struct TesseraTiming {
    double totalMs = 0.0;
    double stableUpdateMs = 0.0;
    double currentResolveMs = 0.0;
};

struct TesseraPush {
    uint32_t frame;
    uint32_t scenario;
    uint32_t parity;
    uint32_t generation;
};

static constexpr uint32_t kTesseraPixels = 512u * 512u;
static constexpr uint32_t kTesseraSurfaces = 256u * 256u;
static constexpr uint32_t kTesseraSourceOutput = 1048576u;
static constexpr uint32_t kTesseraCandidateOutput = kTesseraSourceOutput + kTesseraPixels;
static constexpr uint32_t kTesseraSourceReceipt = kTesseraCandidateOutput + kTesseraPixels;
static constexpr uint32_t kTesseraCandidateReceipt = kTesseraSourceReceipt + kTesseraPixels;
static constexpr uint32_t kTesseraUpdateReceipt = kTesseraCandidateReceipt + kTesseraPixels;

std::string tesseraProof_ = "null";

TesseraTiming executeTessera(uint32_t frame, uint32_t scenario, bool candidate,
        bool initialize = false) {
    requireVk(vkResetFences(device_, 1, &fence_), "tessera.reset_fence");
    requireVk(vkResetCommandBuffer(command_, 0), "tessera.reset_command");
    VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    requireVk(vkBeginCommandBuffer(command_, &begin), "tessera.begin");
    vkCmdResetQueryPool(command_, queryPool_, 0, 3);
    vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, queryPool_, 0);
    vkCmdBindDescriptorSets(command_, VK_PIPELINE_BIND_POINT_COMPUTE, pipelineLayout_,
        0, 1, &descriptorSet_, 0, nullptr);
    TesseraPush push{frame, scenario, frame & 1u, 1u};
    vkCmdPushConstants(command_, pipelineLayout_, VK_SHADER_STAGE_COMPUTE_BIT,
        0, sizeof(push), &push);
    if (initialize) {
        vkCmdBindPipeline(command_, VK_PIPELINE_BIND_POINT_COMPUTE, pipelines_[23]);
        vkCmdDispatch(command_, (kTesseraSurfaces + 63u) / 64u, 1, 1);
        vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, queryPool_, 1);
    } else if (candidate) {
        vkCmdBindPipeline(command_, VK_PIPELINE_BIND_POINT_COMPUTE, pipelines_[24]);
        vkCmdDispatch(command_, (kTesseraSurfaces + 63u) / 64u, 1, 1);
        VkMemoryBarrier barrier{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        barrier.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
        barrier.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
            VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 1, &barrier,
            0, nullptr, 0, nullptr);
        vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, queryPool_, 1);
        vkCmdBindPipeline(command_, VK_PIPELINE_BIND_POINT_COMPUTE, pipelines_[25]);
        vkCmdDispatch(command_, (kTesseraPixels + 63u) / 64u, 1, 1);
    } else {
        vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, queryPool_, 1);
        vkCmdBindPipeline(command_, VK_PIPELINE_BIND_POINT_COMPUTE, pipelines_[22]);
        vkCmdDispatch(command_, (kTesseraPixels + 63u) / 64u, 1, 1);
    }
    vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, queryPool_, 2);
    VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
    host.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
    host.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
    vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
        VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &host, 0, nullptr, 0, nullptr);
    requireVk(vkEndCommandBuffer(command_), "tessera.end");
    VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
    submit.commandBufferCount = 1;
    submit.pCommandBuffers = &command_;
    requireVk(vkQueueSubmit(queue_, 1, &submit, fence_), "tessera.submit");
    requireVk(vkWaitForFences(device_, 1, &fence_, VK_TRUE, UINT64_MAX),
        "tessera.wait");
    uint64_t times[3]{};
    requireVk(vkGetQueryPoolResults(device_, queryPool_, 0, 3, sizeof(times), times,
        sizeof(uint64_t), VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT),
        "tessera.timestamps");
    auto elapsed = [&](uint64_t a, uint64_t b) {
        uint64_t ticks = b - a;
        if (timestampValidBits_ < 64) ticks &= (uint64_t(1) << timestampValidBits_) - 1u;
        return double(ticks) * double(properties_.limits.timestampPeriod) / 1.0e6;
    };
    TesseraTiming result;
    result.totalMs = elapsed(times[0], times[2]);
    if (candidate || initialize) result.stableUpdateMs = elapsed(times[0], times[1]);
    if (!initialize) result.currentResolveMs = elapsed(times[1], times[2]);
    return result;
}

std::vector<uint32_t> readTesseraWords(uint32_t offset, uint32_t count) {
    void* mapped = nullptr;
    requireVk(vkMapMemory(device_, bufferMemory_, 0, bufferBytes_, 0, &mapped),
        "tessera.map");
    uint32_t const* words = static_cast<uint32_t const*>(mapped);
    std::vector<uint32_t> result(words + offset, words + offset + count);
    vkUnmapMemory(device_, bufferMemory_);
    return result;
}

void writeTesseraPpm(std::string const& name, std::vector<uint32_t> const& pixels) {
    char const* root = std::getenv("SOLUM_TESSERA_CAPTURE_DIR");
    if (!root) return;
    std::ofstream out(std::string(root) + "/" + name + ".ppm", std::ios::binary);
    if (!out) throw std::runtime_error("tessera.capture_open_failed");
    out << "P6\n512 512\n255\n";
    for (uint32_t packed : pixels) {
        char rgb[3]{char(packed & 255u), char((packed >> 8u) & 255u),
            char((packed >> 16u) & 255u)};
        out.write(rgb, 3);
    }
}

struct TesseraQuality {
    uint64_t mismatchedPixels = 0;
    uint64_t maximumChannelError = 0;
    uint64_t changedFromPriorCurrent = 0;
    double meanAbsoluteRgb = 0.0;
    double lumaSsim = 0.0;
};

TesseraQuality compareTessera(std::vector<uint32_t> const& source,
        std::vector<uint32_t> const& candidate,
        std::vector<uint32_t> const* priorCurrent) {
    TesseraQuality q;
    double sumAbs = 0.0, meanA = 0.0, meanB = 0.0;
    std::vector<double> a(source.size()), b(source.size());
    for (size_t i = 0; i < source.size(); ++i) {
        if (source[i] != candidate[i]) ++q.mismatchedPixels;
        if (priorCurrent && source[i] != (*priorCurrent)[i]) ++q.changedFromPriorCurrent;
        for (uint32_t c = 0; c < 3; ++c) {
            uint32_t av = (source[i] >> (c*8u)) & 255u;
            uint32_t bv = (candidate[i] >> (c*8u)) & 255u;
            uint32_t d = av > bv ? av-bv : bv-av;
            q.maximumChannelError = std::max<uint64_t>(q.maximumChannelError, d);
            sumAbs += d;
        }
        a[i] = (0.2126*double(source[i]&255u) + 0.7152*double((source[i]>>8u)&255u)
            + 0.0722*double((source[i]>>16u)&255u)) / 255.0;
        b[i] = (0.2126*double(candidate[i]&255u) + 0.7152*double((candidate[i]>>8u)&255u)
            + 0.0722*double((candidate[i]>>16u)&255u)) / 255.0;
        meanA += a[i]; meanB += b[i];
    }
    q.meanAbsoluteRgb = sumAbs / double(source.size()*3u*255u);
    meanA /= double(source.size()); meanB /= double(source.size());
    double varA=0.0, varB=0.0, covariance=0.0;
    for (size_t i=0; i<a.size(); ++i) {
        double da=a[i]-meanA, db=b[i]-meanB;
        varA += da*da; varB += db*db; covariance += da*db;
    }
    double denom = double(std::max<size_t>(1, a.size()-1));
    varA/=denom; varB/=denom; covariance/=denom;
    constexpr double c1=0.0001, c2=0.0009;
    q.lumaSsim=((2.0*meanA*meanB+c1)*(2.0*covariance+c2))
        / ((meanA*meanA+meanB*meanB+c1)*(varA+varB+c2));
    return q;
}

void runMotionAwareTessera() {
    TesseraTiming initial = executeTessera(0, 0, true, true);
    for (uint32_t warmup=0; warmup<2; ++warmup) {
        uint32_t frame=warmup+1u;
        executeTessera(frame, 3, false);
        executeTessera(frame, 3, true);
        executeTessera(frame, 3, false);
    }
    std::vector<double> a0, candidate, a1, interpolated, delta, deltaPercent,
        sourceDrift, updates, resolves;
    uint32_t candidateWins=0;
    std::ostringstream brackets;
    brackets << std::setprecision(10) << '[';
    for (uint32_t round=0; round<12; ++round) {
        uint32_t frame=round+4u;
        TesseraTiming before=executeTessera(frame, 3, false);
        TesseraTiming test=executeTessera(frame, 3, true);
        TesseraTiming after=executeTessera(frame, 3, false);
        double source=(before.totalMs+after.totalMs)*0.5;
        double saving=source-test.totalMs;
        if (saving>0.0) ++candidateWins;
        a0.push_back(before.totalMs); candidate.push_back(test.totalMs);
        a1.push_back(after.totalMs); interpolated.push_back(source); delta.push_back(saving);
        deltaPercent.push_back(source>0.0 ? saving/source*100.0 : 0.0);
        sourceDrift.push_back(source>0.0 ? std::abs(after.totalMs-before.totalMs)/source*100.0 : 0.0);
        updates.push_back(test.stableUpdateMs); resolves.push_back(test.currentResolveMs);
        if (round) brackets << ',';
        brackets << '[' << before.totalMs << ',' << test.totalMs << ',' << after.totalMs << ']';
    }
    brackets << ']';

    struct QualityFrame { uint32_t frame, scenario; char const* name; };
    constexpr std::array<QualityFrame, 6> qualityFrames{{
        {0,0,"static"}, {3,1,"pan_a"}, {4,1,"pan_b"},
        {7,2,"reversal_a"}, {10,2,"reversal_b"}, {11,3,"dynamic"}}};
    uint64_t mismatches=0, maxError=0, temporalChanged=0;
    double maxMae=0.0, minSsim=1.0;
    std::vector<uint32_t> prior;
    std::ostringstream quality;
    quality << std::setprecision(10) << '[';
    for (size_t i=0; i<qualityFrames.size(); ++i) {
        auto const& frame=qualityFrames[i];
        executeTessera(frame.frame, frame.scenario, false);
        executeTessera(frame.frame, frame.scenario, true);
        auto source=readTesseraWords(kTesseraSourceOutput, kTesseraPixels);
        auto test=readTesseraWords(kTesseraCandidateOutput, kTesseraPixels);
        TesseraQuality q=compareTessera(source, test, prior.empty()?nullptr:&prior);
        mismatches+=q.mismatchedPixels; maxError=std::max(maxError,q.maximumChannelError);
        maxMae=std::max(maxMae,q.meanAbsoluteRgb); minSsim=std::min(minSsim,q.lumaSsim);
        if (i>0) temporalChanged+=q.changedFromPriorCurrent;
        writeTesseraPpm(std::string(frame.name)+"_source",source);
        writeTesseraPpm(std::string(frame.name)+"_candidate",test);
        if (i) quality << ',';
        quality << "{\"name\":\"" << frame.name << "\",\"frame\":" << frame.frame
            << ",\"scenario\":" << frame.scenario
            << ",\"mismatchedPixels\":" << q.mismatchedPixels
            << ",\"maxChannelError\":" << q.maximumChannelError
            << ",\"meanAbsoluteRgb\":" << q.meanAbsoluteRgb
            << ",\"lumaSsim\":" << q.lumaSsim
            << ",\"changedFromPriorCurrent\":" << q.changedFromPriorCurrent << '}';
        prior=std::move(source);
    }
    quality << ']';

    auto candidateReceipts=readTesseraWords(kTesseraCandidateReceipt,kTesseraPixels);
    auto updateReceipts=readTesseraWords(kTesseraUpdateReceipt,kTesseraSurfaces);
    uint64_t cached=0,dynamic=0,fallback=0,other=0,updated=0;
    uint32_t lastFrame=qualityFrames.back().frame;
    for (uint32_t receipt:candidateReceipts) {
        if (receipt==4u) ++cached;
        else if (receipt==2u) ++dynamic;
        else if (receipt==8u) ++fallback;
        else ++other;
    }
    for (uint32_t receipt:updateReceipts) if (receipt==lastFrame+1u) ++updated;

    Distribution sourceDist=distribution(interpolated);
    Distribution candidateDist=distribution(candidate);
    Distribution savingDist=distribution(delta);
    Distribution savingPercentDist=distribution(deltaPercent);
    Distribution driftDist=distribution(sourceDrift);
    bool qualityPass=mismatches==0 && maxError==0 && minSsim>=0.99
        && temporalChanged>0 && fallback==0 && other==0;
    bool mechanicsPass=cached>0 && dynamic>0 && updated==kTesseraSurfaces/2u;
    bool performancePass=savingPercentDist.p50>=25.0 && candidateWins>=10
        && driftDist.p50<=5.0;
    char const* verdict=qualityPass && mechanicsPass && performancePass
        ? "PROVEN_HARDWARE_PRIMITIVE_ONLY" : "REJECTED_VALUE_OR_QUALITY_GATE";

    std::ostringstream out;
    out << std::setprecision(10)
        << "{\"schema\":\"solum.motion_aware_interleaved_tessera/v1\""
        << ",\"verdict\":\"" << verdict << "\""
        << ",\"fullScene\":false,\"productionTessera\":false"
        << ",\"screenRgbHistory\":false,\"persistentPayload\":\"WORLD_STABLE_BASIS_FLOAT48\""
        << ",\"currentViewEveryFrame\":true,\"dynamicDeltaEveryFrame\":true"
        << ",\"logicalExtent\":{\"width\":512,\"height\":512}"
        << ",\"visibleSamples\":" << kTesseraPixels
        << ",\"stableSurfaceRecords\":" << kTesseraSurfaces
        << ",\"interleavedStableUpdatesPerFrame\":" << kTesseraSurfaces/2u
        << ",\"residentStableBytes\":" << uint64_t(kTesseraSurfaces)*48u
        << ",\"initialPopulationMs\":" << initial.totalMs
        << ",\"sourceA0Ms\":" << distributionJson(distribution(a0),"ms")
        << ",\"candidateTotalMs\":" << distributionJson(candidateDist,"ms")
        << ",\"sourceA1Ms\":" << distributionJson(distribution(a1),"ms")
        << ",\"interpolatedSourceMs\":" << distributionJson(sourceDist,"ms")
        << ",\"candidateStableUpdateMs\":" << distributionJson(distribution(updates),"ms")
        << ",\"candidateCurrentResolveMs\":" << distributionJson(distribution(resolves),"ms")
        << ",\"pairedSavingMs\":" << distributionJson(savingDist,"ms")
        << ",\"pairedSavingPercent\":" << distributionJson(savingPercentDist,"percent")
        << ",\"sourcePairDriftPercent\":" << distributionJson(driftDist,"percent")
        << ",\"candidateWins\":" << candidateWins << ",\"pairCount\":12"
        << ",\"rawA0BA1Ms\":" << brackets.str()
        << ",\"receipts\":{\"cachedStablePixels\":" << cached
        << ",\"dynamicCurrentPixels\":" << dynamic
        << ",\"fallbackCurrentPixels\":" << fallback
        << ",\"unknownPixels\":" << other
        << ",\"stableRecordsUpdatedOnLastFrame\":" << updated << '}'
        << ",\"quality\":{\"class\":\"" << (qualityPass?"A_IDENTICAL":"FAIL") << "\""
        << ",\"totalMismatchedPixels\":" << mismatches
        << ",\"maximumChannelError\":" << maxError
        << ",\"maximumMeanAbsoluteRgb\":" << maxMae
        << ",\"minimumLumaSsim\":" << minSsim
        << ",\"currentFrameChangesObserved\":" << temporalChanged
        << ",\"frames\":" << quality.str() << '}'
        << ",\"gates\":{\"mechanicsPass\":" << (mechanicsPass?"true":"false")
        << ",\"qualityPass\":" << (qualityPass?"true":"false")
        << ",\"performancePass\":" << (performancePass?"true":"false")
        << ",\"minimumNetPercent\":25.0,\"minimumWins\":10,\"maximumDriftPercent\":5.0}}";
    tesseraProof_=out.str();
}
