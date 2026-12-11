// Isolated PROBE: Vulkan Fragment Density Map physical value on the current Mali.
// SOURCE shades the full logical target. Candidate shades a SUBSAMPLED attachment
// under a constant 2x2 density map, then pays a full-resolution sampled composite.
// This is not production renderer code and never runs outside FRAGMENT_DENSITY suite.
struct FdmTiming {
    double totalMs = 0.0;
    double shadingMs = 0.0;
    double compositionMs = 0.0;
};

struct FdmQuality {
    double meanAbsoluteRgb = 0.0;
    double maximumAbsoluteRgb = 0.0;
    double lumaSsim = 0.0;
    uint64_t changedPixels = 0;
    uint64_t alphaMismatchPixels = 0;
};

ImageResource fdmSourceColor_{};
ImageResource fdmSubsampledColor_{};
ImageResource fdmResolvedColor_{};
ImageResource fdmDensityMap_{};
std::array<VkRenderPass, 3> fdmPass_{};
std::array<VkFramebuffer, 3> fdmFramebuffer_{};
std::array<VkPipeline, 3> fdmPipeline_{};
VkDescriptorSetLayout fdmSetLayout_ = VK_NULL_HANDLE;
VkDescriptorPool fdmDescriptorPool_ = VK_NULL_HANDLE;
VkDescriptorSet fdmDescriptorSet_ = VK_NULL_HANDLE;
VkPipelineLayout fdmPipelineLayout_ = VK_NULL_HANDLE;
VkSampler fdmSampler_ = VK_NULL_HANDLE;
VkBuffer fdmReadback_ = VK_NULL_HANDLE;
VkDeviceMemory fdmReadbackMemory_ = VK_NULL_HANDLE;
VkDeviceSize fdmReadbackBytes_ = 0;
VkDeviceSize fdmSourceAllocationBytes_ = 0;
VkDeviceSize fdmSubsampledAllocationBytes_ = 0;
VkDeviceSize fdmResolvedAllocationBytes_ = 0;
VkDeviceSize fdmDensityAllocationBytes_ = 0;
VkExtent2D fdmDensityExtent_{};
VkPhysicalDeviceFragmentDensityMapPropertiesEXT fdmProperties_{
    VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FRAGMENT_DENSITY_MAP_PROPERTIES_EXT};
std::string fdmProof_ = "null";

void destroyFdmResources() {
    for (VkPipeline pipeline : fdmPipeline_) {
        if (pipeline) vkDestroyPipeline(device_, pipeline, nullptr);
    }
    for (VkFramebuffer framebuffer : fdmFramebuffer_) {
        if (framebuffer) vkDestroyFramebuffer(device_, framebuffer, nullptr);
    }
    for (VkRenderPass pass : fdmPass_) {
        if (pass) vkDestroyRenderPass(device_, pass, nullptr);
    }
    if (fdmPipelineLayout_) vkDestroyPipelineLayout(device_, fdmPipelineLayout_, nullptr);
    if (fdmDescriptorPool_) {
        vkDestroyDescriptorPool(device_, fdmDescriptorPool_, nullptr);
    }
    if (fdmSetLayout_) vkDestroyDescriptorSetLayout(device_, fdmSetLayout_, nullptr);
    if (fdmSampler_) vkDestroySampler(device_, fdmSampler_, nullptr);
    if (fdmReadback_) vkDestroyBuffer(device_, fdmReadback_, nullptr);
    if (fdmReadbackMemory_) vkFreeMemory(device_, fdmReadbackMemory_, nullptr);
    destroyAttachment(fdmDensityMap_);
    destroyAttachment(fdmResolvedColor_);
    destroyAttachment(fdmSubsampledColor_);
    destroyAttachment(fdmSourceColor_);
}

void createFdmImage(ImageResource& resource, VkFormat format, VkExtent3D extent,
        VkImageUsageFlags usage, VkImageCreateFlags flags, VkImageAspectFlags aspect,
        VkDeviceSize& allocationBytes) {
    resource.format = format;
    resource.extent = extent;
    VkImageCreateInfo image{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
    image.flags = flags;
    image.imageType = VK_IMAGE_TYPE_2D;
    image.format = format;
    image.extent = extent;
    image.mipLevels = 1;
    image.arrayLayers = 1;
    image.samples = VK_SAMPLE_COUNT_1_BIT;
    image.tiling = VK_IMAGE_TILING_OPTIMAL;
    image.usage = usage;
    image.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
    image.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    requireVk(vkCreateImage(device_, &image, nullptr, &resource.image), "fdm.create_image");
    VkMemoryRequirements requirements{};
    vkGetImageMemoryRequirements(device_, resource.image, &requirements);
    allocationBytes = requirements.size;
    VkMemoryAllocateInfo allocation{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    allocation.allocationSize = requirements.size;
    allocation.memoryTypeIndex = findMemoryType(memoryProperties_, requirements.memoryTypeBits,
        VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    requireVk(vkAllocateMemory(device_, &allocation, nullptr, &resource.memory),
        "fdm.allocate_image");
    requireVk(vkBindImageMemory(device_, resource.image, resource.memory, 0),
        "fdm.bind_image");
    VkImageViewCreateInfo view{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
    if ((usage & VK_IMAGE_USAGE_FRAGMENT_DENSITY_MAP_BIT_EXT) != 0u) {
        view.flags = VK_IMAGE_VIEW_CREATE_FRAGMENT_DENSITY_MAP_DYNAMIC_BIT_EXT;
    }
    view.image = resource.image;
    view.viewType = VK_IMAGE_VIEW_TYPE_2D;
    view.format = format;
    view.subresourceRange.aspectMask = aspect;
    view.subresourceRange.levelCount = 1;
    view.subresourceRange.layerCount = 1;
    requireVk(vkCreateImageView(device_, &view, nullptr, &resource.view),
        "fdm.create_image_view");
}

void initializeFdmDensityMap() {
    requireVk(vkResetCommandBuffer(command_, 0), "fdm.density.reset_command");
    VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    requireVk(vkBeginCommandBuffer(command_, &begin), "fdm.density.begin");
    VkImageMemoryBarrier toClear{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
    toClear.srcAccessMask = 0;
    toClear.dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
    toClear.oldLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    toClear.newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
    toClear.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
    toClear.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
    toClear.image = fdmDensityMap_.image;
    toClear.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    toClear.subresourceRange.levelCount = 1;
    toClear.subresourceRange.layerCount = 1;
    vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
        VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, nullptr, 0, nullptr, 1, &toClear);
    VkClearColorValue density{{0.5f, 0.5f, 0.0f, 0.0f}};
    vkCmdClearColorImage(command_, fdmDensityMap_.image,
        VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &density, 1, &toClear.subresourceRange);
    VkImageMemoryBarrier toDensity = toClear;
    toDensity.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
    toDensity.dstAccessMask = VK_ACCESS_FRAGMENT_DENSITY_MAP_READ_BIT_EXT;
    toDensity.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
    toDensity.newLayout = VK_IMAGE_LAYOUT_FRAGMENT_DENSITY_MAP_OPTIMAL_EXT;
    vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_TRANSFER_BIT,
        VK_PIPELINE_STAGE_FRAGMENT_DENSITY_PROCESS_BIT_EXT, 0,
        0, nullptr, 0, nullptr, 1, &toDensity);
    requireVk(vkEndCommandBuffer(command_), "fdm.density.end");
    VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
    submit.commandBufferCount = 1;
    submit.pCommandBuffers = &command_;
    requireVk(vkQueueSubmit(queue_, 1, &submit, VK_NULL_HANDLE), "fdm.density.submit");
    requireVk(vkQueueWaitIdle(queue_), "fdm.density.wait");
}

VkRenderPass createFdmColorPass(VkFormat format, bool density, bool sampledFinal) {
    std::array<VkAttachmentDescription, 2> attachments{};
    attachments[0].format = format;
    attachments[0].samples = VK_SAMPLE_COUNT_1_BIT;
    attachments[0].loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
    attachments[0].storeOp = VK_ATTACHMENT_STORE_OP_STORE;
    attachments[0].stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
    attachments[0].stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    attachments[0].initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    attachments[0].finalLayout = sampledFinal
        ? VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL : VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
    attachments[1].format = fdmDensityMap_.format;
    attachments[1].samples = VK_SAMPLE_COUNT_1_BIT;
    attachments[1].loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
    attachments[1].storeOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    attachments[1].stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
    attachments[1].stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    attachments[1].initialLayout = VK_IMAGE_LAYOUT_FRAGMENT_DENSITY_MAP_OPTIMAL_EXT;
    attachments[1].finalLayout = VK_IMAGE_LAYOUT_FRAGMENT_DENSITY_MAP_OPTIMAL_EXT;
    VkAttachmentReference color{0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkSubpassDescription subpass{};
    subpass.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS;
    subpass.colorAttachmentCount = 1;
    subpass.pColorAttachments = &color;
    VkAttachmentReference densityReference{1,
        VK_IMAGE_LAYOUT_FRAGMENT_DENSITY_MAP_OPTIMAL_EXT};
    VkRenderPassFragmentDensityMapCreateInfoEXT densityInfo{
        VK_STRUCTURE_TYPE_RENDER_PASS_FRAGMENT_DENSITY_MAP_CREATE_INFO_EXT};
    densityInfo.fragmentDensityMapAttachment = densityReference;
    VkSubpassDependency begin{};
    begin.srcSubpass = VK_SUBPASS_EXTERNAL;
    begin.dstSubpass = 0;
    begin.srcStageMask = VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT;
    begin.dstStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT
        | (density ? VK_PIPELINE_STAGE_FRAGMENT_DENSITY_PROCESS_BIT_EXT : 0u);
    begin.dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT
        | (density ? VK_ACCESS_FRAGMENT_DENSITY_MAP_READ_BIT_EXT : 0u);
    VkSubpassDependency end{};
    end.srcSubpass = 0;
    end.dstSubpass = VK_SUBPASS_EXTERNAL;
    end.srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    end.dstStageMask = sampledFinal ? VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT
                                    : VK_PIPELINE_STAGE_TRANSFER_BIT;
    end.srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
    end.dstAccessMask = sampledFinal ? VK_ACCESS_SHADER_READ_BIT
                                     : VK_ACCESS_TRANSFER_READ_BIT;
    end.dependencyFlags = sampledFinal ? VK_DEPENDENCY_BY_REGION_BIT : 0u;
    std::array<VkSubpassDependency, 2> dependencies{{begin, end}};
    VkRenderPassCreateInfo pass{VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO};
    pass.pNext = density ? &densityInfo : nullptr;
    pass.attachmentCount = density ? 2u : 1u;
    pass.pAttachments = attachments.data();
    pass.subpassCount = 1;
    pass.pSubpasses = &subpass;
    pass.dependencyCount = uint32_t(dependencies.size());
    pass.pDependencies = dependencies.data();
    VkRenderPass result = VK_NULL_HANDLE;
    requireVk(vkCreateRenderPass(device_, &pass, nullptr, &result),
        density ? "fdm.create_density_pass" : "fdm.create_color_pass");
    return result;
}

VkPipeline createFdmPipeline(VkShaderModule vertex, VkShaderModule fragment,
        VkRenderPass pass) {
    std::array<VkPipelineShaderStageCreateInfo, 2> stages{};
    for (auto& stage : stages) {
        stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        stage.pName = "main";
    }
    stages[0].stage = VK_SHADER_STAGE_VERTEX_BIT;
    stages[0].module = vertex;
    stages[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT;
    stages[1].module = fragment;
    VkPipelineVertexInputStateCreateInfo vertexInput{
        VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo assembly{
        VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
    assembly.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    VkViewport viewport{0.0f, 0.0f, float(rasterWidth_), float(rasterHeight_), 0.0f, 1.0f};
    VkRect2D scissor{{0, 0}, {rasterWidth_, rasterHeight_}};
    VkPipelineViewportStateCreateInfo viewportState{
        VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
    viewportState.viewportCount = 1;
    viewportState.pViewports = &viewport;
    viewportState.scissorCount = 1;
    viewportState.pScissors = &scissor;
    VkPipelineRasterizationStateCreateInfo raster{
        VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
    raster.polygonMode = VK_POLYGON_MODE_FILL;
    raster.cullMode = VK_CULL_MODE_NONE;
    raster.frontFace = VK_FRONT_FACE_CLOCKWISE;
    raster.lineWidth = 1.0f;
    VkPipelineMultisampleStateCreateInfo multisample{
        VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
    multisample.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;
    VkPipelineColorBlendAttachmentState color{};
    color.colorWriteMask = VK_COLOR_COMPONENT_R_BIT | VK_COLOR_COMPONENT_G_BIT
        | VK_COLOR_COMPONENT_B_BIT | VK_COLOR_COMPONENT_A_BIT;
    VkPipelineColorBlendStateCreateInfo blend{
        VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
    blend.attachmentCount = 1;
    blend.pAttachments = &color;
    VkGraphicsPipelineCreateInfo pipeline{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
    pipeline.stageCount = uint32_t(stages.size());
    pipeline.pStages = stages.data();
    pipeline.pVertexInputState = &vertexInput;
    pipeline.pInputAssemblyState = &assembly;
    pipeline.pViewportState = &viewportState;
    pipeline.pRasterizationState = &raster;
    pipeline.pMultisampleState = &multisample;
    pipeline.pColorBlendState = &blend;
    pipeline.layout = fdmPipelineLayout_;
    pipeline.renderPass = pass;
    VkPipeline result = VK_NULL_HANDLE;
    requireVk(vkCreateGraphicsPipelines(device_, VK_NULL_HANDLE, 1, &pipeline, nullptr,
        &result), "fdm.create_pipeline");
    return result;
}

void createFdmResources(std::string const& vertexPath, std::string const& fragmentPath) {
    VkPhysicalDeviceProperties2 properties{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2};
    properties.pNext = &fdmProperties_;
    vkGetPhysicalDeviceProperties2(physical_, &properties);
    if (fdmProperties_.maxFragmentDensityTexelSize.width == 0
            || fdmProperties_.maxFragmentDensityTexelSize.height == 0) {
        throw std::runtime_error("FDM_TEXEL_EXTENT_INVALID");
    }
    VkFormatProperties densityFormat{};
    vkGetPhysicalDeviceFormatProperties(physical_, VK_FORMAT_R8G8_UNORM, &densityFormat);
    if ((densityFormat.optimalTilingFeatures
            & VK_FORMAT_FEATURE_FRAGMENT_DENSITY_MAP_BIT_EXT) == 0) {
        throw std::runtime_error("FDM_R8G8_FORMAT_UNSUPPORTED");
    }
    VkImageFormatProperties subsampledProperties{};
    VkResult subsampledSupport = vkGetPhysicalDeviceImageFormatProperties(physical_,
        VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_TYPE_2D, VK_IMAGE_TILING_OPTIMAL,
        VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT,
        VK_IMAGE_CREATE_SUBSAMPLED_BIT_EXT, &subsampledProperties);
    if (subsampledSupport != VK_SUCCESS) {
        throw std::runtime_error("FDM_SUBSAMPLED_RGBA8_UNSUPPORTED:vk="
            + std::to_string(subsampledSupport));
    }
    fdmDensityExtent_.width = (rasterWidth_
        + fdmProperties_.maxFragmentDensityTexelSize.width - 1u)
        / fdmProperties_.maxFragmentDensityTexelSize.width;
    fdmDensityExtent_.height = (rasterHeight_
        + fdmProperties_.maxFragmentDensityTexelSize.height - 1u)
        / fdmProperties_.maxFragmentDensityTexelSize.height;
    createFdmImage(fdmSourceColor_, VK_FORMAT_R8G8B8A8_UNORM,
        {rasterWidth_, rasterHeight_, 1},
        VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
        0, VK_IMAGE_ASPECT_COLOR_BIT, fdmSourceAllocationBytes_);
    createFdmImage(fdmSubsampledColor_, VK_FORMAT_R8G8B8A8_UNORM,
        {rasterWidth_, rasterHeight_, 1},
        VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT,
        VK_IMAGE_CREATE_SUBSAMPLED_BIT_EXT, VK_IMAGE_ASPECT_COLOR_BIT,
        fdmSubsampledAllocationBytes_);
    createFdmImage(fdmResolvedColor_, VK_FORMAT_R8G8B8A8_UNORM,
        {rasterWidth_, rasterHeight_, 1},
        VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
        0, VK_IMAGE_ASPECT_COLOR_BIT, fdmResolvedAllocationBytes_);
    createFdmImage(fdmDensityMap_, VK_FORMAT_R8G8_UNORM,
        {fdmDensityExtent_.width, fdmDensityExtent_.height, 1},
        VK_IMAGE_USAGE_FRAGMENT_DENSITY_MAP_BIT_EXT | VK_IMAGE_USAGE_TRANSFER_DST_BIT,
        0, VK_IMAGE_ASPECT_COLOR_BIT, fdmDensityAllocationBytes_);
    initializeFdmDensityMap();

    fdmPass_[0] = createFdmColorPass(fdmSourceColor_.format, false, false);
    fdmPass_[1] = createFdmColorPass(fdmSubsampledColor_.format, true, true);
    fdmPass_[2] = createFdmColorPass(fdmResolvedColor_.format, false, false);
    std::array<VkImageView, 2> sourceViews{fdmSourceColor_.view, VK_NULL_HANDLE};
    std::array<VkImageView, 2> densityViews{
        fdmSubsampledColor_.view, fdmDensityMap_.view};
    std::array<VkImageView, 2> resolvedViews{fdmResolvedColor_.view, VK_NULL_HANDLE};
    std::array<std::array<VkImageView, 2>*, 3> views{&sourceViews, &densityViews,
        &resolvedViews};
    for (uint32_t i = 0; i < 3; ++i) {
        VkFramebufferCreateInfo framebuffer{VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO};
        framebuffer.renderPass = fdmPass_[i];
        framebuffer.attachmentCount = i == 1 ? 2u : 1u;
        framebuffer.pAttachments = views[i]->data();
        framebuffer.width = rasterWidth_;
        framebuffer.height = rasterHeight_;
        framebuffer.layers = 1;
        requireVk(vkCreateFramebuffer(device_, &framebuffer, nullptr, &fdmFramebuffer_[i]),
            "fdm.create_framebuffer");
    }

    VkSamplerCreateInfo sampler{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
    sampler.flags = VK_SAMPLER_CREATE_SUBSAMPLED_BIT_EXT;
    sampler.magFilter = VK_FILTER_LINEAR;
    sampler.minFilter = VK_FILTER_LINEAR;
    sampler.mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST;
    sampler.addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    sampler.addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    sampler.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    sampler.minLod = 0.0f;
    sampler.maxLod = 0.0f;
    requireVk(vkCreateSampler(device_, &sampler, nullptr, &fdmSampler_),
        "fdm.create_sampler");
    VkDescriptorSetLayoutBinding binding{};
    binding.binding = 0;
    binding.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
    binding.descriptorCount = 1;
    binding.stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
    VkDescriptorSetLayoutCreateInfo setLayout{
        VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    setLayout.bindingCount = 1;
    setLayout.pBindings = &binding;
    requireVk(vkCreateDescriptorSetLayout(device_, &setLayout, nullptr, &fdmSetLayout_),
        "fdm.create_set_layout");
    VkDescriptorPoolSize poolSize{VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1};
    VkDescriptorPoolCreateInfo pool{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    pool.maxSets = 1;
    pool.poolSizeCount = 1;
    pool.pPoolSizes = &poolSize;
    requireVk(vkCreateDescriptorPool(device_, &pool, nullptr, &fdmDescriptorPool_),
        "fdm.create_descriptor_pool");
    VkDescriptorSetAllocateInfo allocate{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    allocate.descriptorPool = fdmDescriptorPool_;
    allocate.descriptorSetCount = 1;
    allocate.pSetLayouts = &fdmSetLayout_;
    requireVk(vkAllocateDescriptorSets(device_, &allocate, &fdmDescriptorSet_),
        "fdm.allocate_descriptor_set");
    VkDescriptorImageInfo sampled{fdmSampler_, fdmSubsampledColor_.view,
        VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
    VkWriteDescriptorSet write{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};
    write.dstSet = fdmDescriptorSet_;
    write.dstBinding = 0;
    write.descriptorCount = 1;
    write.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
    write.pImageInfo = &sampled;
    vkUpdateDescriptorSets(device_, 1, &write, 0, nullptr);
    VkPushConstantRange push{};
    push.stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
    push.size = sizeof(float);
    VkPipelineLayoutCreateInfo pipelineLayout{
        VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    pipelineLayout.setLayoutCount = 1;
    pipelineLayout.pSetLayouts = &fdmSetLayout_;
    pipelineLayout.pushConstantRangeCount = 1;
    pipelineLayout.pPushConstantRanges = &push;
    requireVk(vkCreatePipelineLayout(device_, &pipelineLayout, nullptr,
        &fdmPipelineLayout_), "fdm.create_pipeline_layout");

    auto createShader = [&](std::string const& path) {
        std::vector<uint32_t> code = readSpirv(path);
        VkShaderModuleCreateInfo info{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        info.codeSize = code.size() * sizeof(uint32_t);
        info.pCode = code.data();
        VkShaderModule module = VK_NULL_HANDLE;
        requireVk(vkCreateShaderModule(device_, &info, nullptr, &module),
            "fdm.create_shader");
        return module;
    };
    VkShaderModule vertex = createShader(vertexPath);
    VkShaderModule shading = createShader(fragmentPath);
    VkShaderModule composite = createShader(fragmentPath + ".composite");
    fdmPipeline_[0] = createFdmPipeline(vertex, shading, fdmPass_[0]);
    fdmPipeline_[1] = createFdmPipeline(vertex, shading, fdmPass_[1]);
    fdmPipeline_[2] = createFdmPipeline(vertex, composite, fdmPass_[2]);
    vkDestroyShaderModule(device_, composite, nullptr);
    vkDestroyShaderModule(device_, shading, nullptr);
    vkDestroyShaderModule(device_, vertex, nullptr);

    fdmReadbackBytes_ = VkDeviceSize(rasterWidth_) * rasterHeight_ * 4u;
    VkBufferCreateInfo readback{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    readback.size = fdmReadbackBytes_;
    readback.usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT;
    readback.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
    requireVk(vkCreateBuffer(device_, &readback, nullptr, &fdmReadback_),
        "fdm.create_readback");
    VkMemoryRequirements readbackRequirements{};
    vkGetBufferMemoryRequirements(device_, fdmReadback_, &readbackRequirements);
    VkMemoryAllocateInfo readbackAllocation{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    readbackAllocation.allocationSize = readbackRequirements.size;
    readbackAllocation.memoryTypeIndex = findMemoryType(memoryProperties_,
        readbackRequirements.memoryTypeBits,
        VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    requireVk(vkAllocateMemory(device_, &readbackAllocation, nullptr,
        &fdmReadbackMemory_), "fdm.allocate_readback");
    requireVk(vkBindBufferMemory(device_, fdmReadback_, fdmReadbackMemory_, 0),
        "fdm.bind_readback");
}

FdmTiming executeFdm(bool candidate, float phase, std::vector<uint8_t>* output = nullptr) {
    requireVk(vkResetFences(device_, 1, &fence_), "fdm.reset_fence");
    requireVk(vkResetCommandBuffer(command_, 0), "fdm.reset_command");
    VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    requireVk(vkBeginCommandBuffer(command_, &begin), "fdm.begin");
    if (candidate) {
        // The density attachment has mandatory DONT_CARE store semantics. Refresh the
        // tiny constant map before each candidate pass, outside the timed interval.
        VkImageMemoryBarrier toClear{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        toClear.srcAccessMask = 0;
        toClear.dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        toClear.oldLayout = VK_IMAGE_LAYOUT_UNDEFINED;
        toClear.newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        toClear.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        toClear.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        toClear.image = fdmDensityMap_.image;
        toClear.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
        toClear.subresourceRange.levelCount = 1;
        toClear.subresourceRange.layerCount = 1;
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
            VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, nullptr, 0, nullptr, 1, &toClear);
        VkClearColorValue density{{0.5f, 0.5f, 0.0f, 0.0f}};
        vkCmdClearColorImage(command_, fdmDensityMap_.image,
            VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &density, 1, &toClear.subresourceRange);
        VkImageMemoryBarrier toDensity = toClear;
        toDensity.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        toDensity.dstAccessMask = VK_ACCESS_FRAGMENT_DENSITY_MAP_READ_BIT_EXT;
        toDensity.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        toDensity.newLayout = VK_IMAGE_LAYOUT_FRAGMENT_DENSITY_MAP_OPTIMAL_EXT;
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_TRANSFER_BIT,
            VK_PIPELINE_STAGE_FRAGMENT_DENSITY_PROCESS_BIT_EXT, 0,
            0, nullptr, 0, nullptr, 1, &toDensity);
    }
    vkCmdResetQueryPool(command_, queryPool_, 0, 3);
    vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, queryPool_, 0);
    VkClearValue clear{};
    clear.color = {{0.0f, 0.0f, 0.0f, 1.0f}};
    VkRenderPassBeginInfo shadingPass{VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO};
    shadingPass.renderPass = fdmPass_[candidate ? 1 : 0];
    shadingPass.framebuffer = fdmFramebuffer_[candidate ? 1 : 0];
    shadingPass.renderArea.extent = {rasterWidth_, rasterHeight_};
    shadingPass.clearValueCount = 1;
    shadingPass.pClearValues = &clear;
    vkCmdBeginRenderPass(command_, &shadingPass, VK_SUBPASS_CONTENTS_INLINE);
    vkCmdBindPipeline(command_, VK_PIPELINE_BIND_POINT_GRAPHICS,
        fdmPipeline_[candidate ? 1 : 0]);
    vkCmdPushConstants(command_, fdmPipelineLayout_, VK_SHADER_STAGE_FRAGMENT_BIT,
        0, sizeof(phase), &phase);
    vkCmdDraw(command_, 3, 1, 0, 0);
    vkCmdEndRenderPass(command_);
    vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, queryPool_, 1);
    VkImage outputImage = fdmSourceColor_.image;
    if (candidate) {
        VkImageMemoryBarrier sampled{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        sampled.srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
        sampled.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
        sampled.oldLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
        sampled.newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
        sampled.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        sampled.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        sampled.image = fdmSubsampledColor_.image;
        sampled.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
        sampled.subresourceRange.levelCount = 1;
        sampled.subresourceRange.layerCount = 1;
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
            VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, VK_DEPENDENCY_BY_REGION_BIT,
            0, nullptr, 0, nullptr, 1, &sampled);
        VkRenderPassBeginInfo compositePass{VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO};
        compositePass.renderPass = fdmPass_[2];
        compositePass.framebuffer = fdmFramebuffer_[2];
        compositePass.renderArea.extent = {rasterWidth_, rasterHeight_};
        compositePass.clearValueCount = 1;
        compositePass.pClearValues = &clear;
        vkCmdBeginRenderPass(command_, &compositePass, VK_SUBPASS_CONTENTS_INLINE);
        vkCmdBindPipeline(command_, VK_PIPELINE_BIND_POINT_GRAPHICS, fdmPipeline_[2]);
        vkCmdBindDescriptorSets(command_, VK_PIPELINE_BIND_POINT_GRAPHICS,
            fdmPipelineLayout_, 0, 1, &fdmDescriptorSet_, 0, nullptr);
        vkCmdDraw(command_, 3, 1, 0, 0);
        vkCmdEndRenderPass(command_);
        outputImage = fdmResolvedColor_.image;
    }
    vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, queryPool_, 2);
    if (output) {
        VkBufferImageCopy copy{};
        copy.imageSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
        copy.imageSubresource.layerCount = 1;
        copy.imageExtent = {rasterWidth_, rasterHeight_, 1};
        vkCmdCopyImageToBuffer(command_, outputImage, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
            fdmReadback_, 1, &copy);
        VkBufferMemoryBarrier host{VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER};
        host.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        host.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
        host.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        host.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        host.buffer = fdmReadback_;
        host.size = VK_WHOLE_SIZE;
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_TRANSFER_BIT,
            VK_PIPELINE_STAGE_HOST_BIT, 0, 0, nullptr, 1, &host, 0, nullptr);
    }
    requireVk(vkEndCommandBuffer(command_), "fdm.end");
    VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
    submit.commandBufferCount = 1;
    submit.pCommandBuffers = &command_;
    requireVk(vkQueueSubmit(queue_, 1, &submit, fence_), "fdm.submit");
    requireVk(vkWaitForFences(device_, 1, &fence_, VK_TRUE, UINT64_MAX), "fdm.wait");
    std::array<uint64_t, 3> timestamps{};
    requireVk(vkGetQueryPoolResults(device_, queryPool_, 0, 3, sizeof(timestamps),
        timestamps.data(), sizeof(uint64_t),
        VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT), "fdm.timestamps");
    auto elapsed = [&](uint32_t first, uint32_t second) {
        uint64_t ticks = timestamps[second] - timestamps[first];
        if (timestampValidBits_ < 64) {
            ticks &= (uint64_t(1) << timestampValidBits_) - 1u;
        }
        return double(ticks) * properties_.limits.timestampPeriod / 1.0e6;
    };
    if (output) {
        output->resize(size_t(fdmReadbackBytes_));
        void* mapped = nullptr;
        requireVk(vkMapMemory(device_, fdmReadbackMemory_, 0, fdmReadbackBytes_, 0,
            &mapped), "fdm.map_readback");
        std::memcpy(output->data(), mapped, output->size());
        vkUnmapMemory(device_, fdmReadbackMemory_);
    }
    FdmTiming result;
    result.shadingMs = elapsed(0, 1);
    result.totalMs = elapsed(0, 2);
    result.compositionMs = candidate ? elapsed(1, 2) : 0.0;
    return result;
}

FdmQuality compareFdmImages(std::vector<uint8_t> const& source,
        std::vector<uint8_t> const& candidate) {
    if (source.size() != candidate.size() || source.empty()) {
        throw std::runtime_error("FDM_QUALITY_IMAGE_SIZE_MISMATCH");
    }
    FdmQuality out;
    size_t pixels = source.size() / 4u;
    double meanA = 0.0, meanB = 0.0;
    std::vector<double> lumaA(pixels), lumaB(pixels);
    for (size_t pixel = 0; pixel < pixels; ++pixel) {
        size_t offset = pixel * 4u;
        bool changed = false;
        for (uint32_t channel = 0; channel < 3; ++channel) {
            double difference = std::abs(int(source[offset + channel])
                - int(candidate[offset + channel])) / 255.0;
            out.meanAbsoluteRgb += difference;
            out.maximumAbsoluteRgb = std::max(out.maximumAbsoluteRgb, difference);
            changed |= source[offset + channel] != candidate[offset + channel];
        }
        if (changed) ++out.changedPixels;
        if (source[offset + 3] != candidate[offset + 3]) ++out.alphaMismatchPixels;
        lumaA[pixel] = (0.2126 * source[offset] + 0.7152 * source[offset + 1]
            + 0.0722 * source[offset + 2]) / 255.0;
        lumaB[pixel] = (0.2126 * candidate[offset] + 0.7152 * candidate[offset + 1]
            + 0.0722 * candidate[offset + 2]) / 255.0;
        meanA += lumaA[pixel];
        meanB += lumaB[pixel];
    }
    out.meanAbsoluteRgb /= double(pixels * 3u);
    meanA /= double(pixels);
    meanB /= double(pixels);
    double varianceA = 0.0, varianceB = 0.0, covariance = 0.0;
    for (size_t pixel = 0; pixel < pixels; ++pixel) {
        double a = lumaA[pixel] - meanA;
        double b = lumaB[pixel] - meanB;
        varianceA += a * a;
        varianceB += b * b;
        covariance += a * b;
    }
    double denominator = std::max(1.0, double(pixels - 1u));
    varianceA /= denominator;
    varianceB /= denominator;
    covariance /= denominator;
    constexpr double c1 = 0.01 * 0.01;
    constexpr double c2 = 0.03 * 0.03;
    out.lumaSsim = ((2.0 * meanA * meanB + c1) * (2.0 * covariance + c2))
        / ((meanA * meanA + meanB * meanB + c1)
            * (varianceA + varianceB + c2));
    return out;
}

void saveFdmPpm(char const* name, std::vector<uint8_t> const& rgba) {
    char const* directory = std::getenv("SOLUM_FDM_CAPTURE_DIR");
    if (!directory || rgba.empty()) return;
    std::string path = std::string(directory) + "/" + name;
    std::ofstream output(path, std::ios::binary);
    if (!output) throw std::runtime_error("FDM_CAPTURE_OPEN_FAILED:" + path);
    output << "P6\n" << rasterWidth_ << ' ' << rasterHeight_ << "\n255\n";
    for (size_t offset = 0; offset < rgba.size(); offset += 4u) {
        output.write(reinterpret_cast<char const*>(rgba.data() + offset), 3);
    }
}

void runFragmentDensity() {
    for (uint32_t warmup = 0; warmup < 2; ++warmup) {
        if (warmup & 1u) {
            executeFdm(true, float(warmup) * 0.013f);
            executeFdm(false, float(warmup) * 0.013f);
        } else {
            executeFdm(false, float(warmup) * 0.013f);
            executeFdm(true, float(warmup) * 0.013f);
        }
    }
    std::vector<double> sourceA0, sourceA1, candidateTotal, candidateShading,
        composition, pairedSaving, pairedPercent;
    uint32_t candidateWins = 0;
    std::ostringstream raw;
    raw << std::fixed << std::setprecision(6) << '[';
    for (uint32_t round = 0; round < 12; ++round) {
        float phase = float(round) * 0.017f;
        FdmTiming a0 = executeFdm(false, phase);
        FdmTiming b = executeFdm(true, phase);
        FdmTiming a1 = executeFdm(false, phase);
        double sourceInterpolated = (a0.totalMs + a1.totalMs) * 0.5;
        double saving = sourceInterpolated - b.totalMs;
        sourceA0.push_back(a0.totalMs);
        sourceA1.push_back(a1.totalMs);
        candidateTotal.push_back(b.totalMs);
        candidateShading.push_back(b.shadingMs);
        composition.push_back(b.compositionMs);
        pairedSaving.push_back(saving);
        pairedPercent.push_back(100.0 * saving / sourceInterpolated);
        if (saving > 0.0) ++candidateWins;
        if (round) raw << ',';
        raw << '[' << a0.totalMs << ',' << b.totalMs << ',' << a1.totalMs << ']';
    }
    raw << ']';

    std::array<float, 3> qualityPhases{{0.0f, 0.071f, 0.143f}};
    std::array<FdmQuality, 3> quality{};
    std::array<char const*, 3> labels{{"STATIC", "MOTION_1", "MOTION_2"}};
    for (uint32_t i = 0; i < qualityPhases.size(); ++i) {
        std::vector<uint8_t> source, candidate;
        executeFdm(false, qualityPhases[i], &source);
        executeFdm(true, qualityPhases[i], &candidate);
        quality[i] = compareFdmImages(source, candidate);
        if (i == 0) {
            saveFdmPpm("FDM_SOURCE_STATIC.ppm", source);
            saveFdmPpm("FDM_CANDIDATE_STATIC.ppm", candidate);
        } else if (i == qualityPhases.size() - 1u) {
            saveFdmPpm("FDM_SOURCE_MOTION.ppm", source);
            saveFdmPpm("FDM_CANDIDATE_MOTION.ppm", candidate);
        }
    }
    std::vector<uint8_t> invocationSource, invocationCandidate;
    executeFdm(false, -1.0f, &invocationSource);
    executeFdm(true, -1.0f, &invocationCandidate);
    uint32_t sourceFragmentWidth = 0u, sourceFragmentHeight = 0u;
    uint32_t candidateFragmentWidth = 0u, candidateFragmentHeight = 0u;
    uint64_t candidateCoarsePixels = 0u;
    for (size_t offset = 0; offset + 3u < invocationSource.size(); offset += 4u) {
        sourceFragmentWidth = std::max(sourceFragmentWidth,
            uint32_t(invocationSource[offset]));
        sourceFragmentHeight = std::max(sourceFragmentHeight,
            uint32_t(invocationSource[offset + 1u]));
        candidateFragmentWidth = std::max(candidateFragmentWidth,
            uint32_t(invocationCandidate[offset]));
        candidateFragmentHeight = std::max(candidateFragmentHeight,
            uint32_t(invocationCandidate[offset + 1u]));
        if (invocationCandidate[offset] > invocationSource[offset]
                || invocationCandidate[offset + 1u] > invocationSource[offset + 1u]) {
            ++candidateCoarsePixels;
        }
    }
    bool physicalDensityActive = candidateCoarsePixels > 0u;
    double minimumSsim = 1.0;
    double maximumMae = 0.0;
    uint64_t alphaMismatches = 0;
    for (FdmQuality const& item : quality) {
        minimumSsim = std::min(minimumSsim, item.lumaSsim);
        maximumMae = std::max(maximumMae, item.meanAbsoluteRgb);
        alphaMismatches += item.alphaMismatchPixels;
    }
    bool qualityPass = minimumSsim >= 0.990 && maximumMae <= 0.020
        && alphaMismatches == 0;
    Distribution savingPercent = distribution(pairedPercent);
    bool valuePass = savingPercent.p50 >= 20.0 && candidateWins >= 10u;
    Distribution a0Distribution = distribution(sourceA0);
    Distribution a1Distribution = distribution(sourceA1);
    double sourceDriftPercent = 100.0 * (a1Distribution.p50 - a0Distribution.p50)
        / std::max(0.000001, a0Distribution.p50);
    std::ostringstream result;
    result << std::fixed << std::setprecision(6)
        << "{\"testId\":\"FRAGMENT_DENSITY_MAP_2X2_V1\",\"fullScene\":false,"
        << "\"physicalMechanism\":\"VK_EXT_fragment_density_map\","
        << "\"densityEncodedRG\":[0.5,0.5],\"logicalExtent\":{\"width\":"
        << rasterWidth_ << ",\"height\":" << rasterHeight_ << "},"
        << "\"densityMapExtent\":{\"width\":" << fdmDensityExtent_.width
        << ",\"height\":" << fdmDensityExtent_.height << "},"
        << "\"densityTexelExtent\":{\"width\":"
        << fdmProperties_.maxFragmentDensityTexelSize.width << ",\"height\":"
        << fdmProperties_.maxFragmentDensityTexelSize.height << "},"
        << "\"subsampledColorTarget\":true,\"mandatoryFullResolutionComposition\":true,"
        << "\"physicalDensityActive\":" << (physicalDensityActive ? "true" : "false") << ','
        << "\"sourceFragSizeEncoded\":[" << sourceFragmentWidth << ','
        << sourceFragmentHeight << "],\"candidateFragSizeEncoded\":["
        << candidateFragmentWidth << ',' << candidateFragmentHeight << "],"
        << "\"candidateCoarsePixels\":" << candidateCoarsePixels << ','
        << "\"readbackOutsideTiming\":true,\"warmupRounds\":2,\"brackets\":12,"
        << "\"sourceA0\":" << distributionJson(a0Distribution, "ms") << ','
        << "\"candidateTotal\":" << distributionJson(distribution(candidateTotal), "ms") << ','
        << "\"candidateShading\":" << distributionJson(distribution(candidateShading), "ms") << ','
        << "\"composition\":" << distributionJson(distribution(composition), "ms") << ','
        << "\"sourceA1\":" << distributionJson(a1Distribution, "ms") << ','
        << "\"sourceDriftPercent\":" << sourceDriftPercent << ','
        << "\"pairedSavingMs\":" << distributionJson(distribution(pairedSaving), "ms") << ','
        << "\"pairedSavingPercent\":" << distributionJson(savingPercent, "percent") << ','
        << "\"candidateWins\":" << candidateWins << ','
        << "\"memory\":{\"sourceAllocationBytes\":" << fdmSourceAllocationBytes_
        << ",\"subsampledAllocationBytes\":" << fdmSubsampledAllocationBytes_
        << ",\"resolvedAllocationBytes\":" << fdmResolvedAllocationBytes_
        << ",\"densityAllocationBytes\":" << fdmDensityAllocationBytes_
        << ",\"candidateAdditionalResidentBytes\":"
        << fdmSubsampledAllocationBytes_ + fdmResolvedAllocationBytes_
            + fdmDensityAllocationBytes_ << "},"
        << "\"qualityFrames\":[";
    for (uint32_t i = 0; i < quality.size(); ++i) {
        if (i) result << ',';
        result << "{\"fixture\":\"" << labels[i] << "\",\"phase\":"
            << qualityPhases[i] << ",\"lumaSsim\":" << quality[i].lumaSsim
            << ",\"meanAbsoluteRgb\":" << quality[i].meanAbsoluteRgb
            << ",\"maximumAbsoluteRgb\":" << quality[i].maximumAbsoluteRgb
            << ",\"changedPixels\":" << quality[i].changedPixels
            << ",\"alphaMismatchPixels\":" << quality[i].alphaMismatchPixels << '}';
    }
    result << "],\"quality\":\""
        << (qualityPass ? "B_PERCEPTUALLY_EQUIVALENT" : "C_NOTICEABLE_DEGRADATION")
        << "\",\"valueGate\":\"" << (valuePass ? "PASS" : "FAIL")
        << "\",\"verdict\":\""
        << (!physicalDensityActive ? "REJECTED_NO_PHYSICAL_DENSITY_REDUCTION"
            : (qualityPass && valuePass ? "PROVEN" : "REJECTED"))
        << "\",\"rawA0BA1\":" << raw.str() << '}';
    fdmProof_ = result.str();
}
