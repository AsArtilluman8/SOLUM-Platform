// PROBE member implementation inside VulkanOracle. Reuses its device/queue/timestamps.
// No production renderer state, no temporal reuse, no hidden forward+resolve double work.
ImageResource lateAttributes_{};
std::array<VkRenderPass,2> latePass_{};
std::array<VkFramebuffer,2> lateFramebuffer_{};
std::array<VkPipeline,5> latePipeline_{};
VkDescriptorSetLayout lateSetLayout_{};
VkDescriptorPool latePool_{};
VkDescriptorSet lateSet_{};
VkPipelineLayout lateLayout_{};
VkBuffer lateReadback_{};
VkDeviceMemory lateReadbackMemory_{};
std::string lateProof_ = "null";

void destroyLateResources() {
    for (auto p : latePipeline_) if(p) vkDestroyPipeline(device_,p,nullptr);
    for (auto f : lateFramebuffer_) if(f) vkDestroyFramebuffer(device_,f,nullptr);
    for (auto p : latePass_) if(p) vkDestroyRenderPass(device_,p,nullptr);
    if(lateLayout_) vkDestroyPipelineLayout(device_,lateLayout_,nullptr);
    if(latePool_) vkDestroyDescriptorPool(device_,latePool_,nullptr);
    if(lateSetLayout_) vkDestroyDescriptorSetLayout(device_,lateSetLayout_,nullptr);
    if(lateReadback_) vkDestroyBuffer(device_,lateReadback_,nullptr);
    if(lateReadbackMemory_) vkFreeMemory(device_,lateReadbackMemory_,nullptr);
    destroyAttachment(lateAttributes_);
    // rasterColor_/Depth_ are released by the shared destructor after GPU idle.
}

void createLateResources(std::string const& vertPath, std::string const& fragPath) {
    VkFormatProperties props{};
    vkGetPhysicalDeviceFormatProperties(physical_,VK_FORMAT_R32G32_UINT,&props);
    if(!(props.optimalTilingFeatures&VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT))
        throw std::runtime_error("LATE_ATTRIBUTES_FORMAT_NOT_COLOR_RENDERABLE");
    createAttachment(rasterColor_,VK_FORMAT_R16G16B16A16_SFLOAT,
        VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
        VK_IMAGE_ASPECT_COLOR_BIT);
    createAttachment(rasterDepth_,VK_FORMAT_D32_SFLOAT,
        VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT,VK_IMAGE_ASPECT_DEPTH_BIT);
    createAttachment(lateAttributes_,VK_FORMAT_R32G32_UINT,
        VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_INPUT_ATTACHMENT_BIT,
        VK_IMAGE_ASPECT_COLOR_BIT);

    VkDescriptorSetLayoutBinding binding{};
    binding.binding=0; binding.descriptorType=VK_DESCRIPTOR_TYPE_INPUT_ATTACHMENT;
    binding.descriptorCount=1; binding.stageFlags=VK_SHADER_STAGE_FRAGMENT_BIT;
    VkDescriptorSetLayoutCreateInfo setInfo{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    setInfo.bindingCount=1; setInfo.pBindings=&binding;
    requireVk(vkCreateDescriptorSetLayout(device_,&setInfo,nullptr,&lateSetLayout_),"late.set_layout");
    VkDescriptorPoolSize poolSize{VK_DESCRIPTOR_TYPE_INPUT_ATTACHMENT,1};
    VkDescriptorPoolCreateInfo poolInfo{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    poolInfo.maxSets=1; poolInfo.poolSizeCount=1; poolInfo.pPoolSizes=&poolSize;
    requireVk(vkCreateDescriptorPool(device_,&poolInfo,nullptr,&latePool_),"late.pool");
    VkDescriptorSetAllocateInfo setAlloc{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    setAlloc.descriptorPool=latePool_; setAlloc.descriptorSetCount=1;
    setAlloc.pSetLayouts=&lateSetLayout_;
    requireVk(vkAllocateDescriptorSets(device_,&setAlloc,&lateSet_),"late.set");
    VkDescriptorImageInfo imageInfo{};
    imageInfo.imageView=lateAttributes_.view; imageInfo.imageLayout=VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
    VkWriteDescriptorSet write{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};
    write.dstSet=lateSet_; write.dstBinding=0; write.descriptorCount=1;
    write.descriptorType=VK_DESCRIPTOR_TYPE_INPUT_ATTACHMENT; write.pImageInfo=&imageInfo;
    vkUpdateDescriptorSets(device_,1,&write,0,nullptr);
    VkPushConstantRange push{VK_SHADER_STAGE_VERTEX_BIT,0,8};
    VkPipelineLayoutCreateInfo layout{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    layout.setLayoutCount=1; layout.pSetLayouts=&lateSetLayout_;
    layout.pushConstantRangeCount=1; layout.pPushConstantRanges=&push;
    requireVk(vkCreatePipelineLayout(device_,&layout,nullptr,&lateLayout_),"late.layout");

    for(uint32_t candidate=0;candidate<2;++candidate) {
        std::array<VkAttachmentDescription,3> a{};
        for(auto& d:a) {
            d.samples=VK_SAMPLE_COUNT_1_BIT;
            d.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR;
            d.storeOp=VK_ATTACHMENT_STORE_OP_DONT_CARE;
            d.stencilLoadOp=VK_ATTACHMENT_LOAD_OP_DONT_CARE;
            d.stencilStoreOp=VK_ATTACHMENT_STORE_OP_DONT_CARE;
            d.initialLayout=VK_IMAGE_LAYOUT_UNDEFINED;
        }
        a[0].format=rasterColor_.format; a[0].storeOp=VK_ATTACHMENT_STORE_OP_STORE;
        a[0].finalLayout=VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
        a[1].format=rasterDepth_.format; a[1].finalLayout=VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
        a[2].format=lateAttributes_.format; a[2].finalLayout=VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
        VkAttachmentReference color{0,VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
        VkAttachmentReference depth{1,VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL};
        VkAttachmentReference attr{2,VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
        VkAttachmentReference input{2,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
        std::array<VkSubpassDescription,2> sub{};
        sub[0].pipelineBindPoint=VK_PIPELINE_BIND_POINT_GRAPHICS;
        sub[0].colorAttachmentCount=1; sub[0].pColorAttachments=candidate?&attr:&color;
        sub[0].pDepthStencilAttachment=&depth;
        sub[1].pipelineBindPoint=VK_PIPELINE_BIND_POINT_GRAPHICS;
        sub[1].colorAttachmentCount=1; sub[1].pColorAttachments=&color;
        sub[1].inputAttachmentCount=1; sub[1].pInputAttachments=&input;
        std::array<VkSubpassDependency,3> dep{};
        dep[0].srcSubpass=VK_SUBPASS_EXTERNAL; dep[0].dstSubpass=0;
        dep[0].srcStageMask=VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT;
        dep[0].dstStageMask=VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT
            |VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT|VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT;
        dep[0].dstAccessMask=VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT|VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
        dep[1].srcSubpass=0; dep[1].dstSubpass=1;
        dep[1].srcStageMask=VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
        dep[1].dstStageMask=VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT;
        dep[1].srcAccessMask=VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
        dep[1].dstAccessMask=VK_ACCESS_INPUT_ATTACHMENT_READ_BIT;
        dep[1].dependencyFlags=VK_DEPENDENCY_BY_REGION_BIT;
        dep[2].srcSubpass=candidate?1:0; dep[2].dstSubpass=VK_SUBPASS_EXTERNAL;
        dep[2].srcStageMask=VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
        dep[2].dstStageMask=VK_PIPELINE_STAGE_TRANSFER_BIT;
        dep[2].srcAccessMask=VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
        dep[2].dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT;
        if(!candidate) dep[1]=dep[2];
        VkRenderPassCreateInfo pass{VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO};
        pass.attachmentCount=candidate?3:2; pass.pAttachments=a.data();
        pass.subpassCount=candidate?2:1; pass.pSubpasses=sub.data();
        pass.dependencyCount=candidate?3:2; pass.pDependencies=dep.data();
        requireVk(vkCreateRenderPass(device_,&pass,nullptr,&latePass_[candidate]),"late.renderpass");
        std::array<VkImageView,3> views{rasterColor_.view,rasterDepth_.view,lateAttributes_.view};
        VkFramebufferCreateInfo fb{VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO};
        fb.renderPass=latePass_[candidate]; fb.attachmentCount=pass.attachmentCount;
        fb.pAttachments=views.data(); fb.width=rasterWidth_; fb.height=rasterHeight_; fb.layers=1;
        requireVk(vkCreateFramebuffer(device_,&fb,nullptr,&lateFramebuffer_[candidate]),"late.framebuffer");
    }
    auto shader=[&](std::string const& path) {
        auto code=readSpirv(path);
        VkShaderModuleCreateInfo info{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        info.codeSize=code.size()*4; info.pCode=code.data(); VkShaderModule module{};
        requireVk(vkCreateShaderModule(device_,&info,nullptr,&module),"late.shader"); return module;
    };
    VkShaderModule vertex=shader(vertPath);
    for(uint32_t mode=0;mode<5;++mode) {
        bool resolve=mode==2||mode==4;
        bool candidate=mode==1||resolve;
        VkShaderModule fragment=shader(fragPath+"."+std::to_string(mode));
        std::array<VkPipelineShaderStageCreateInfo,2> stages{};
        for(auto& stage:stages) { stage.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO; stage.pName="main"; }
        stages[0].stage=VK_SHADER_STAGE_VERTEX_BIT; stages[0].module=vertex;
        stages[1].stage=VK_SHADER_STAGE_FRAGMENT_BIT; stages[1].module=fragment;
        VkPipelineVertexInputStateCreateInfo vi{VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
        VkPipelineInputAssemblyStateCreateInfo ia{VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
        ia.topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
        VkViewport vp{0,0,float(rasterWidth_),float(rasterHeight_),0,1};
        VkRect2D scissor{{0,0},{rasterWidth_,rasterHeight_}};
        VkPipelineViewportStateCreateInfo viewport{VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
        viewport.viewportCount=1; viewport.pViewports=&vp; viewport.scissorCount=1; viewport.pScissors=&scissor;
        VkPipelineRasterizationStateCreateInfo raster{VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
        raster.polygonMode=VK_POLYGON_MODE_FILL; raster.cullMode=VK_CULL_MODE_NONE;
        raster.frontFace=VK_FRONT_FACE_CLOCKWISE; raster.lineWidth=1;
        VkPipelineMultisampleStateCreateInfo ms{VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
        ms.rasterizationSamples=VK_SAMPLE_COUNT_1_BIT;
        VkPipelineDepthStencilStateCreateInfo depth{VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO};
        depth.depthTestEnable=!resolve; depth.depthWriteEnable=!resolve; depth.depthCompareOp=VK_COMPARE_OP_LESS;
        VkPipelineColorBlendAttachmentState attachment{}; attachment.colorWriteMask=15;
        VkPipelineColorBlendStateCreateInfo blend{VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
        blend.attachmentCount=1; blend.pAttachments=&attachment;
        VkGraphicsPipelineCreateInfo info{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
        info.stageCount=2; info.pStages=stages.data(); info.pVertexInputState=&vi;
        info.pInputAssemblyState=&ia; info.pViewportState=&viewport; info.pRasterizationState=&raster;
        info.pMultisampleState=&ms; info.pDepthStencilState=&depth; info.pColorBlendState=&blend;
        info.layout=lateLayout_; info.renderPass=latePass_[candidate]; info.subpass=resolve?1:0;
        requireVk(vkCreateGraphicsPipelines(device_,VK_NULL_HANDLE,1,&info,nullptr,&latePipeline_[mode]),"late.pipeline");
        vkDestroyShaderModule(device_,fragment,nullptr);
    }
    vkDestroyShaderModule(device_,vertex,nullptr);
    VkBufferCreateInfo buf{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    buf.size=VkDeviceSize(rasterWidth_)*rasterHeight_*8;
    buf.usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT; buf.sharingMode=VK_SHARING_MODE_EXCLUSIVE;
    requireVk(vkCreateBuffer(device_,&buf,nullptr,&lateReadback_),"late.readback_buffer");
    VkMemoryRequirements req{}; vkGetBufferMemoryRequirements(device_,lateReadback_,&req);
    VkMemoryAllocateInfo alloc{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; alloc.allocationSize=req.size;
    alloc.memoryTypeIndex=findMemoryType(memoryProperties_,req.memoryTypeBits,
        VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    requireVk(vkAllocateMemory(device_,&alloc,nullptr,&lateReadbackMemory_),"late.readback_memory");
    requireVk(vkBindBufferMemory(device_,lateReadback_,lateReadbackMemory_,0),"late.readback_bind");
}

double executeLate(bool dense, bool candidate, bool transportOnly,
        std::vector<uint16_t>* output=nullptr) {
    requireVk(vkResetFences(device_,1,&fence_),"late.reset_fence");
    requireVk(vkResetCommandBuffer(command_,0),"late.reset_command");
    VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    begin.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    requireVk(vkBeginCommandBuffer(command_,&begin),"late.begin");
    vkCmdResetQueryPool(command_,queryPool_,0,2);
    vkCmdWriteTimestamp(command_,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,queryPool_,0);
    std::array<VkClearValue,3> clears{}; clears[1].depthStencil={1.0f,0};
    VkRenderPassBeginInfo rp{VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO};
    rp.renderPass=latePass_[candidate]; rp.framebuffer=lateFramebuffer_[candidate];
    rp.renderArea.extent={rasterWidth_,rasterHeight_}; rp.clearValueCount=candidate?3:2;
    rp.pClearValues=clears.data();
    vkCmdBeginRenderPass(command_,&rp,VK_SUBPASS_CONTENTS_INLINE);
    vkCmdBindPipeline(command_,VK_PIPELINE_BIND_POINT_GRAPHICS,
        latePipeline_[candidate?1:(transportOnly?3:0)]);
    std::array<uint32_t,2> push{dense?1u:0u,0u};
    vkCmdPushConstants(command_,lateLayout_,VK_SHADER_STAGE_VERTEX_BIT,0,8,push.data());
    vkCmdDraw(command_,dense?360u*196u*2u*3u:3u,1,0,0);
    if(candidate) {
        vkCmdNextSubpass(command_,VK_SUBPASS_CONTENTS_INLINE);
        vkCmdBindPipeline(command_,VK_PIPELINE_BIND_POINT_GRAPHICS,latePipeline_[transportOnly?4:2]);
        vkCmdBindDescriptorSets(command_,VK_PIPELINE_BIND_POINT_GRAPHICS,lateLayout_,0,1,&lateSet_,0,nullptr);
        push[1]=1;
        vkCmdPushConstants(command_,lateLayout_,VK_SHADER_STAGE_VERTEX_BIT,0,8,push.data());
        vkCmdDraw(command_,3,1,0,0);
    }
    vkCmdEndRenderPass(command_);
    // Full geometry + attachment traffic + transitions + resolve + final store.
    vkCmdWriteTimestamp(command_,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,queryPool_,1);
    if(output) {
        // Keep diagnostic transfers after the endpoint timestamp, not overlapped
        // with timed work on a different pipeline stage.
        vkCmdPipelineBarrier(command_,VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,
            VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,nullptr,0,nullptr,0,nullptr);
        VkBufferImageCopy copy{}; copy.imageSubresource.aspectMask=VK_IMAGE_ASPECT_COLOR_BIT;
        copy.imageSubresource.layerCount=1; copy.imageExtent={rasterWidth_,rasterHeight_,1};
        vkCmdCopyImageToBuffer(command_,rasterColor_.image,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
            lateReadback_,1,&copy);
        VkBufferMemoryBarrier barrier{VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER};
        barrier.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT; barrier.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
        barrier.srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED; barrier.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED;
        barrier.buffer=lateReadback_; barrier.size=VK_WHOLE_SIZE;
        vkCmdPipelineBarrier(command_,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,
            0,nullptr,1,&barrier,0,nullptr);
    }
    requireVk(vkEndCommandBuffer(command_),"late.end");
    VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO}; submit.commandBufferCount=1; submit.pCommandBuffers=&command_;
    requireVk(vkQueueSubmit(queue_,1,&submit,fence_),"late.submit");
    requireVk(vkWaitForFences(device_,1,&fence_,VK_TRUE,UINT64_MAX),"late.wait");
    uint64_t stamps[2]{};
    requireVk(vkGetQueryPoolResults(device_,queryPool_,0,2,sizeof(stamps),stamps,sizeof(uint64_t),
        VK_QUERY_RESULT_64_BIT|VK_QUERY_RESULT_WAIT_BIT),"late.timestamps");
    uint64_t delta=stamps[1]-stamps[0];
    if(timestampValidBits_<64) delta&=(uint64_t(1)<<timestampValidBits_)-1;
    if(output) {
        output->resize(size_t(rasterWidth_)*rasterHeight_*4);
        void* mapped=nullptr;
        requireVk(vkMapMemory(device_,lateReadbackMemory_,0,VK_WHOLE_SIZE,0,&mapped),"late.readback_map");
        std::memcpy(output->data(),mapped,output->size()*2);
        vkUnmapMemory(device_,lateReadbackMemory_);
    }
    return double(delta)*properties_.limits.timestampPeriod/1e6;
}

void runLateLighting() {
    std::array<std::array<std::vector<double>,2>,2> samples;
    for(uint32_t warm=0;warm<2;++warm)
        for(uint32_t fixture=0;fixture<2;++fixture)
            for(uint32_t path=0;path<2;++path) executeLate(fixture==0,path!=0,false);
    // Round-robin fixture order and alternating AB/BA; exactly12 pairs per fixture.
    for(uint32_t round=0;round<12;++round) {
        for(uint32_t slot=0;slot<2;++slot) {
            uint32_t fixture=(round+slot)%2;
            for(uint32_t s=0;s<2;++s) {
                uint32_t path=s^(round&1u);
                samples[fixture][path].push_back(executeLate(fixture==0,path!=0,false));
            }
        }
    }
    std::ostringstream out;
    out << std::fixed << std::setprecision(6)
        << "{\"testId\":\"LATE_LIGHTING_QUAD_AB_V1\",\"fullScene\":false,"
        << "\"warmupRounds\":2,\"pairsPerFixture\":12,\"transport\":\"2_SUBPASS_INPUT_ATTACHMENT\","
        << "\"mergeStatus\":\"UNPROVEN\",\"attributesBytesPerSample\":8,"
        << "\"attributeAllocationPayloadBytes\":" << uint64_t(rasterWidth_)*rasterHeight_*8
        << ",\"outputFormat\":\"RGBA16F\",\"samples\":1,\"lighting\":\"SHARED_GGX_24_LIGHT_FIXTURE\","
        << "\"qualityReadbackOutsideTiming\":true,\"fixtures\":[";
    bool quality=true; std::array<double,2> percent{}; std::array<uint32_t,2> wins{};
    for(uint32_t f=0;f<2;++f) {
        std::vector<double> pairedDelta, pairedPercent;
        for(size_t i=0;i<12;++i) {
            double d=samples[f][0][i]-samples[f][1][i];
            pairedDelta.push_back(d); pairedPercent.push_back(100*d/samples[f][0][i]);
            if(d>0) ++wins[f];
        }
        percent[f]=distribution(pairedPercent).p50;
        // Extra narrow controls isolate incremental attribute+resolve transport
        // without contaminating or changing any primary A/B shader/sample.
        std::array<std::vector<double>,2> transport;
        for(uint32_t round=0;round<4;++round) for(uint32_t slot=0;slot<2;++slot) {
            uint32_t path=slot^(round&1u);
            double ms=executeLate(f==0,path!=0,true);
            if(round) transport[path].push_back(ms);
        }
        std::vector<uint16_t> a,b;
        executeLate(f==0,false,false,&a); executeLate(f==0,true,false,&b);
        uint64_t different=0, coverageDifference=0, covered=0, invalid=0;
        uint64_t hashA=1469598103934665603ull, hashB=hashA;
        for(size_t i=0;i<a.size();++i) {
            hashA=(hashA^a[i])*1099511628211ull; hashB=(hashB^b[i])*1099511628211ull;
            if(a[i]!=b[i]) ++different;
            if((a[i]&0x7c00u)==0x7c00u||(b[i]&0x7c00u)==0x7c00u) ++invalid;
            if(i%4==3) { if(a[i]!=b[i]) ++coverageDifference; if(a[i]==0x3c00u) ++covered; }
        }
        bool equal=different==0&&coverageDifference==0&&invalid==0&&covered>0;
        quality&=equal;
        if(f) out << ',';
        out << "{\"fixture\":\"" << (f==0?"DENSE":"CONTROL") << "\",\"triangles\":"
            << (f==0?360*196*2:1) << ",\"A\":" << distributionJson(distribution(samples[f][0]),"ms")
            << ",\"B\":" << distributionJson(distribution(samples[f][1]),"ms")
            << ",\"pairedSavingMs\":" << distributionJson(distribution(pairedDelta),"ms")
            << ",\"pairedSavingPercent\":" << distributionJson(distribution(pairedPercent),"percent")
            << ",\"candidateWins\":" << wins[f]
            << ",\"transportOnlyA\":" << distributionJson(distribution(transport[0]),"ms")
            << ",\"transportOnlyB\":" << distributionJson(distribution(transport[1]),"ms")
            << ",\"newAttachmentResolveIncrementMs\":" << distribution(transport[1]).p50-distribution(transport[0]).p50
            << ",\"coveredSamples\":" << covered << ",\"coverageDifferentSamples\":" << coverageDifference
            << ",\"differentHdrHalfComponents\":" << different << ",\"nonfiniteComponents\":" << invalid
            << ",\"hdrFnvA\":\"" << hashA << "\",\"hdrFnvB\":\"" << hashB
            << "\",\"quality\":\"" << (equal?"A_IDENTICAL":"FAIL") << "\",\"rawPairs\":[";
        for(size_t i=0;i<12;++i) { if(i) out<<','; out<<'['<<samples[f][0][i]<<','<<samples[f][1][i]<<']'; }
        out << "]}";
    }
    bool pass=quality&&percent[0]>=25.0&&wins[0]>=10&&percent[1]>=-15.0;
    out << "],\"quality\":\"" << (quality?"A_IDENTICAL":"FAIL")
        << "\",\"gateA\":\"" << (pass?"PASS_PREREQUISITE_ONLY":"KILL") << "\"}";
    lateProof_=out.str();
}
