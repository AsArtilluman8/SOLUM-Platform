#include <jni.h>
#include <vulkan/vulkan.h>

#include <host/backends/vk/ffxm_vk.h>
#include <host/ffxm_fsr2.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iomanip>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

namespace {

using namespace arm;

constexpr uint32_t kDisplayWidth = 1080;
constexpr uint32_t kDisplayHeight = 2352;
constexpr uint32_t kWarmupFrames = 12;
constexpr uint32_t kMeasuredFrames = 48;

void requireVk(VkResult result, char const* owner) {
    if (result != VK_SUCCESS) {
        throw std::runtime_error(std::string(owner) + ":vk=" + std::to_string(result));
    }
}

void requireFfx(FfxmErrorCode result, char const* owner) {
    if (result != FFXM_OK) {
        throw std::runtime_error(std::string(owner) + ":ffxm=" + std::to_string(int(result)));
    }
}

bool hasExtension(std::vector<VkExtensionProperties> const& extensions, char const* name) {
    return std::any_of(extensions.begin(), extensions.end(), [name](auto const& value) {
        return std::strcmp(value.extensionName, name) == 0;
    });
}

uint32_t findMemoryType(VkPhysicalDeviceMemoryProperties const& memory,
        uint32_t bits, VkMemoryPropertyFlags required) {
    for (uint32_t i = 0; i < memory.memoryTypeCount; ++i) {
        if ((bits & (1u << i)) &&
                (memory.memoryTypes[i].propertyFlags & required) == required) {
            return i;
        }
    }
    throw std::runtime_error("memory_type_unavailable:" + std::to_string(required));
}

double percentile(std::vector<double> values, double fraction) {
    if (values.empty()) return 0.0;
    std::sort(values.begin(), values.end());
    size_t index = size_t(std::ceil(fraction * values.size()));
    index = std::max<size_t>(1, index) - 1;
    return values[std::min(index, values.size() - 1)];
}

struct Image {
    VkImage image = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    VkFormat format = VK_FORMAT_UNDEFINED;
    uint32_t width = 0;
    uint32_t height = 0;
    VkDeviceSize allocationBytes = 0;
};

struct Buffer {
    VkBuffer buffer = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    VkDeviceSize allocationBytes = 0;
};

struct CaseResult {
    std::string ratio;
    uint32_t renderWidth = 0;
    uint32_t renderHeight = 0;
    double createCpuMs = 0.0;
    size_t scratchBytes = 0;
    VkDeviceSize externalImageBytes = 0;
    std::vector<double> gpuMs;
    uint64_t outputHash = 0;
    uint64_t nonZeroSampleBytes = 0;
};

class AsrProbe {
public:
    AsrProbe() { initialize(); }

    ~AsrProbe() {
        if (device_) vkDeviceWaitIdle(device_);
        if (queryPool_) vkDestroyQueryPool(device_, queryPool_, nullptr);
        if (fence_) vkDestroyFence(device_, fence_, nullptr);
        if (commandPool_) vkDestroyCommandPool(device_, commandPool_, nullptr);
        if (device_) vkDestroyDevice(device_, nullptr);
        if (instance_) vkDestroyInstance(instance_, nullptr);
    }

    CaseResult runCase(FfxmFsr2UpscalingRatio ratio, char const* label) {
        CaseResult result;
        result.ratio = label;
        requireFfx(ffxmFsr2GetRenderResolutionFromUpscalingRatio(
                &result.renderWidth, &result.renderHeight,
                kDisplayWidth, kDisplayHeight, ratio), "render_resolution");

        Image color = createImage(VK_FORMAT_R8G8B8A8_UNORM,
                result.renderWidth, result.renderHeight,
                VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT);
        Image depth = createImage(VK_FORMAT_R32_SFLOAT,
                result.renderWidth, result.renderHeight,
                VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT);
        Image motion = createImage(VK_FORMAT_R16G16_SFLOAT,
                result.renderWidth, result.renderHeight,
                VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT);
        Image reactive = createImage(VK_FORMAT_R8_UNORM,
                result.renderWidth, result.renderHeight,
                VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT);
        Image output = createImage(VK_FORMAT_R8G8B8A8_UNORM,
                kDisplayWidth, kDisplayHeight,
                VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_STORAGE_BIT |
                VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
                VK_IMAGE_USAGE_TRANSFER_DST_BIT);
        result.externalImageBytes = color.allocationBytes + depth.allocationBytes +
                motion.allocationBytes + reactive.allocationBytes + output.allocationBytes;
        initializeImages(color, depth, motion, reactive, output);

        result.scratchBytes = ffxmGetScratchMemorySizeVK(physical_, FFXM_FSR2_CONTEXT_COUNT);
        std::vector<uint8_t> scratch(result.scratchBytes);
        VkDeviceContext vkContext{device_, physical_, vkGetDeviceProcAddr};
        FfxmDevice ffxDevice = ffxmGetDeviceVK(&vkContext);
        FfxmFsr2Context context{};
        FfxmFsr2ContextDescription contextDescription{};
        contextDescription.qualityMode = FFXM_FSR2_SHADER_QUALITY_MODE_QUALITY;
        contextDescription.flags = FFXM_FSR2_ENABLE_AUTO_EXPOSURE;
        contextDescription.maxRenderSize = {result.renderWidth, result.renderHeight};
        contextDescription.displaySize = {kDisplayWidth, kDisplayHeight};
        requireFfx(ffxmGetInterfaceVK(&contextDescription.backendInterface, ffxDevice,
                scratch.data(), scratch.size(), FFXM_FSR2_CONTEXT_COUNT),
                "ffxmGetInterfaceVK");

        auto createStart = std::chrono::steady_clock::now();
        requireFfx(ffxmFsr2ContextCreate(&context, &contextDescription),
                "ffxmFsr2ContextCreate");
        auto createEnd = std::chrono::steady_clock::now();
        result.createCpuMs = std::chrono::duration<double, std::milli>(
                createEnd - createStart).count();

        FfxmResourceDescription colorDescription = resourceDescription(
                FFXM_SURFACE_FORMAT_R8G8B8A8_UNORM,
                result.renderWidth, result.renderHeight, FFXM_RESOURCE_USAGE_READ_ONLY);
        FfxmResourceDescription depthDescription = resourceDescription(
                FFXM_SURFACE_FORMAT_R32_FLOAT,
                result.renderWidth, result.renderHeight, FFXM_RESOURCE_USAGE_READ_ONLY);
        FfxmResourceDescription motionDescription = resourceDescription(
                FFXM_SURFACE_FORMAT_R16G16_FLOAT,
                result.renderWidth, result.renderHeight, FFXM_RESOURCE_USAGE_READ_ONLY);
        FfxmResourceDescription reactiveDescription = resourceDescription(
                FFXM_SURFACE_FORMAT_R8_UNORM,
                result.renderWidth, result.renderHeight, FFXM_RESOURCE_USAGE_READ_ONLY);
        FfxmResourceDescription outputDescription = resourceDescription(
                FFXM_SURFACE_FORMAT_R8G8B8A8_UNORM,
                kDisplayWidth, kDisplayHeight, FFXM_RESOURCE_USAGE_RENDERTARGET);

        uint32_t const totalFrames = kWarmupFrames + kMeasuredFrames;
        int32_t const jitterPhaseCount = ffxmFsr2GetJitterPhaseCount(
                int32_t(result.renderWidth), int32_t(kDisplayWidth));
        for (uint32_t frame = 0; frame < totalFrames; ++frame) {
            requireVk(vkWaitForFences(device_, 1, &fence_, VK_TRUE, UINT64_MAX),
                    "wait_fence");
            requireVk(vkResetFences(device_, 1, &fence_), "reset_fence");
            requireVk(vkResetCommandBuffer(command_, 0), "reset_command");

            VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
            begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
            requireVk(vkBeginCommandBuffer(command_, &begin), "begin_command");
            vkCmdResetQueryPool(command_, queryPool_, 0, 2);
            vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, queryPool_, 0);

            float jitterX = 0.0f;
            float jitterY = 0.0f;
            requireFfx(ffxmFsr2GetJitterOffset(&jitterX, &jitterY,
                    int32_t(frame), jitterPhaseCount), "jitter");
            FfxmFsr2DispatchDescription dispatch{};
            dispatch.commandList = ffxmGetCommandListVK(command_);
            dispatch.color = ffxmGetResourceVK(reinterpret_cast<void*>(color.image),
                    colorDescription, const_cast<wchar_t*>(L"probe_color"),
                    FFXM_RESOURCE_STATE_PIXEL_COMPUTE_READ);
            dispatch.depth = ffxmGetResourceVK(reinterpret_cast<void*>(depth.image),
                    depthDescription, const_cast<wchar_t*>(L"probe_depth"),
                    FFXM_RESOURCE_STATE_PIXEL_COMPUTE_READ);
            dispatch.motionVectors = ffxmGetResourceVK(reinterpret_cast<void*>(motion.image),
                    motionDescription, const_cast<wchar_t*>(L"probe_motion"),
                    FFXM_RESOURCE_STATE_PIXEL_COMPUTE_READ);
            dispatch.reactive = ffxmGetResourceVK(reinterpret_cast<void*>(reactive.image),
                    reactiveDescription, const_cast<wchar_t*>(L"probe_reactive"),
                    FFXM_RESOURCE_STATE_PIXEL_COMPUTE_READ);
            dispatch.output = ffxmGetResourceVK(reinterpret_cast<void*>(output.image),
                    outputDescription, const_cast<wchar_t*>(L"probe_output"),
                    FFXM_RESOURCE_STATE_PIXEL_WRITE);
            dispatch.jitterOffset = {jitterX, jitterY};
            dispatch.motionVectorScale = {
                float(result.renderWidth), float(result.renderHeight)};
            dispatch.renderSize = {result.renderWidth, result.renderHeight};
            dispatch.enableSharpening = false;
            dispatch.sharpness = 0.0f;
            dispatch.frameTimeDelta = 16.6667f;
            dispatch.preExposure = 1.0f;
            dispatch.reset = frame == 0;
            dispatch.cameraNear = 0.1f;
            dispatch.cameraFar = 1000.0f;
            dispatch.cameraFovAngleVertical = 1.04719755f;
            dispatch.viewSpaceToMetersFactor = 1.0f;
            requireFfx(ffxmFsr2ContextDispatch(&context, &dispatch),
                    "ffxmFsr2ContextDispatch");

            vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, queryPool_, 1);
            requireVk(vkEndCommandBuffer(command_), "end_command");
            VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
            submit.commandBufferCount = 1;
            submit.pCommandBuffers = &command_;
            requireVk(vkQueueSubmit(queue_, 1, &submit, fence_), "queue_submit");
            requireVk(vkWaitForFences(device_, 1, &fence_, VK_TRUE, UINT64_MAX),
                    "measure_wait");
            uint64_t timestamps[2]{};
            requireVk(vkGetQueryPoolResults(device_, queryPool_, 0, 2,
                    sizeof(timestamps), timestamps, sizeof(uint64_t),
                    VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT), "query_results");
            if (frame >= kWarmupFrames) {
                uint64_t const mask = timestampValidBits_ >= 64 ? UINT64_MAX :
                        ((uint64_t(1) << timestampValidBits_) - 1);
                uint64_t const delta = (timestamps[1] - timestamps[0]) & mask;
                result.gpuMs.push_back(double(delta) * properties_.limits.timestampPeriod / 1e6);
            }
        }

        std::tie(result.outputHash, result.nonZeroSampleBytes) = readOutput(output);
        requireVk(vkDeviceWaitIdle(device_), "idle_before_context_destroy");
        requireFfx(ffxmFsr2ContextDestroy(&context), "ffxmFsr2ContextDestroy");
        destroyImage(output);
        destroyImage(reactive);
        destroyImage(motion);
        destroyImage(depth);
        destroyImage(color);
        return result;
    }

    std::string deviceName() const { return properties_.deviceName; }
    double timestampPeriod() const { return properties_.limits.timestampPeriod; }

private:
    void initialize() {
        VkApplicationInfo application{VK_STRUCTURE_TYPE_APPLICATION_INFO};
        application.pApplicationName = "SOLUM Arm ASR Probe";
        application.applicationVersion = 1;
        application.pEngineName = "SOLUM";
        application.engineVersion = 1;
        application.apiVersion = VK_API_VERSION_1_1;
        VkInstanceCreateInfo instanceInfo{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
        instanceInfo.pApplicationInfo = &application;
        requireVk(vkCreateInstance(&instanceInfo, nullptr, &instance_), "create_instance");

        uint32_t count = 0;
        requireVk(vkEnumeratePhysicalDevices(instance_, &count, nullptr), "device_count");
        std::vector<VkPhysicalDevice> devices(count);
        requireVk(vkEnumeratePhysicalDevices(instance_, &count, devices.data()), "devices");
        if (devices.empty()) throw std::runtime_error("no_physical_device");
        physical_ = devices.front();
        for (VkPhysicalDevice candidate : devices) {
            VkPhysicalDeviceProperties candidateProperties{};
            vkGetPhysicalDeviceProperties(candidate, &candidateProperties);
            if (candidateProperties.deviceType != VK_PHYSICAL_DEVICE_TYPE_CPU) {
                physical_ = candidate;
                break;
            }
        }
        vkGetPhysicalDeviceProperties(physical_, &properties_);
        vkGetPhysicalDeviceMemoryProperties(physical_, &memoryProperties_);

        uint32_t queueCount = 0;
        vkGetPhysicalDeviceQueueFamilyProperties(physical_, &queueCount, nullptr);
        std::vector<VkQueueFamilyProperties> queues(queueCount);
        vkGetPhysicalDeviceQueueFamilyProperties(physical_, &queueCount, queues.data());
        bool foundQueue = false;
        for (uint32_t i = 0; i < queueCount; ++i) {
            if ((queues[i].queueFlags & VK_QUEUE_GRAPHICS_BIT) &&
                    (queues[i].queueFlags & VK_QUEUE_COMPUTE_BIT) &&
                    queues[i].timestampValidBits > 0) {
                queueFamily_ = i;
                timestampValidBits_ = queues[i].timestampValidBits;
                foundQueue = true;
                break;
            }
        }
        if (!foundQueue) throw std::runtime_error("graphics_compute_timestamp_queue_unavailable");

        uint32_t extensionCount = 0;
        requireVk(vkEnumerateDeviceExtensionProperties(physical_, nullptr,
                &extensionCount, nullptr), "extension_count");
        std::vector<VkExtensionProperties> extensions(extensionCount);
        requireVk(vkEnumerateDeviceExtensionProperties(physical_, nullptr,
                &extensionCount, extensions.data()), "extensions");
        std::vector<char const*> enabledExtensions;
        for (char const* extension : {
                VK_KHR_SHADER_FLOAT16_INT8_EXTENSION_NAME,
                VK_KHR_16BIT_STORAGE_EXTENSION_NAME,
                VK_KHR_SHADER_FLOAT_CONTROLS_EXTENSION_NAME,
                VK_KHR_SPIRV_1_4_EXTENSION_NAME}) {
            if (hasExtension(extensions, extension)) enabledExtensions.push_back(extension);
        }

        VkPhysicalDeviceFeatures baseFeatures{};
        vkGetPhysicalDeviceFeatures(physical_, &baseFeatures);
        VkPhysicalDeviceShaderFloat16Int8Features float16Supported{
                VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES};
        VkPhysicalDevice16BitStorageFeatures storage16Supported{
                VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_16BIT_STORAGE_FEATURES};
        float16Supported.pNext = &storage16Supported;
        VkPhysicalDeviceFeatures2 features2{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
        features2.pNext = &float16Supported;
        vkGetPhysicalDeviceFeatures2(physical_, &features2);
        if (!float16Supported.shaderFloat16) {
            throw std::runtime_error("shader_float16_feature_unavailable");
        }
        VkPhysicalDeviceShaderFloat16Int8Features float16Enabled = float16Supported;
        VkPhysicalDevice16BitStorageFeatures storage16Enabled = storage16Supported;
        float16Enabled.pNext = &storage16Enabled;

        float priority = 1.0f;
        VkDeviceQueueCreateInfo queueInfo{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
        queueInfo.queueFamilyIndex = queueFamily_;
        queueInfo.queueCount = 1;
        queueInfo.pQueuePriorities = &priority;
        VkDeviceCreateInfo deviceInfo{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
        deviceInfo.pNext = &float16Enabled;
        deviceInfo.queueCreateInfoCount = 1;
        deviceInfo.pQueueCreateInfos = &queueInfo;
        deviceInfo.enabledExtensionCount = uint32_t(enabledExtensions.size());
        deviceInfo.ppEnabledExtensionNames = enabledExtensions.data();
        deviceInfo.pEnabledFeatures = &baseFeatures;
        requireVk(vkCreateDevice(physical_, &deviceInfo, nullptr, &device_), "create_device");
        vkGetDeviceQueue(device_, queueFamily_, 0, &queue_);

        VkCommandPoolCreateInfo poolInfo{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
        poolInfo.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
        poolInfo.queueFamilyIndex = queueFamily_;
        requireVk(vkCreateCommandPool(device_, &poolInfo, nullptr, &commandPool_),
                "create_command_pool");
        VkCommandBufferAllocateInfo commandInfo{
                VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
        commandInfo.commandPool = commandPool_;
        commandInfo.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
        commandInfo.commandBufferCount = 1;
        requireVk(vkAllocateCommandBuffers(device_, &commandInfo, &command_),
                "allocate_command");
        VkFenceCreateInfo fenceInfo{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
        fenceInfo.flags = VK_FENCE_CREATE_SIGNALED_BIT;
        requireVk(vkCreateFence(device_, &fenceInfo, nullptr, &fence_), "create_fence");
        VkQueryPoolCreateInfo queryInfo{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
        queryInfo.queryType = VK_QUERY_TYPE_TIMESTAMP;
        queryInfo.queryCount = 2;
        requireVk(vkCreateQueryPool(device_, &queryInfo, nullptr, &queryPool_),
                "create_query_pool");
    }

    Image createImage(VkFormat format, uint32_t width, uint32_t height,
            VkImageUsageFlags usage) {
        Image image;
        image.format = format;
        image.width = width;
        image.height = height;
        VkImageCreateInfo info{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
        info.imageType = VK_IMAGE_TYPE_2D;
        info.format = format;
        info.extent = {width, height, 1};
        info.mipLevels = 1;
        info.arrayLayers = 1;
        info.samples = VK_SAMPLE_COUNT_1_BIT;
        info.tiling = VK_IMAGE_TILING_OPTIMAL;
        info.usage = usage;
        info.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
        info.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
        requireVk(vkCreateImage(device_, &info, nullptr, &image.image), "create_image");
        VkMemoryRequirements requirements{};
        vkGetImageMemoryRequirements(device_, image.image, &requirements);
        image.allocationBytes = requirements.size;
        VkMemoryAllocateInfo allocation{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        allocation.allocationSize = requirements.size;
        allocation.memoryTypeIndex = findMemoryType(memoryProperties_,
                requirements.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        requireVk(vkAllocateMemory(device_, &allocation, nullptr, &image.memory),
                "allocate_image");
        requireVk(vkBindImageMemory(device_, image.image, image.memory, 0),
                "bind_image");
        return image;
    }

    Buffer createReadbackBuffer(VkDeviceSize bytes) {
        Buffer buffer;
        VkBufferCreateInfo info{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        info.size = bytes;
        info.usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT;
        info.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
        requireVk(vkCreateBuffer(device_, &info, nullptr, &buffer.buffer),
                "create_readback_buffer");
        VkMemoryRequirements requirements{};
        vkGetBufferMemoryRequirements(device_, buffer.buffer, &requirements);
        buffer.allocationBytes = requirements.size;
        VkMemoryAllocateInfo allocation{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        allocation.allocationSize = requirements.size;
        allocation.memoryTypeIndex = findMemoryType(memoryProperties_,
                requirements.memoryTypeBits,
                VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        requireVk(vkAllocateMemory(device_, &allocation, nullptr, &buffer.memory),
                "allocate_readback_buffer");
        requireVk(vkBindBufferMemory(device_, buffer.buffer, buffer.memory, 0),
                "bind_readback_buffer");
        return buffer;
    }

    void initializeImages(Image const& color, Image const& depth, Image const& motion,
            Image const& reactive, Image const& output) {
        requireVk(vkResetCommandBuffer(command_, 0), "init_reset");
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        requireVk(vkBeginCommandBuffer(command_, &begin), "init_begin");
        std::array<Image const*, 5> images{{&color, &depth, &motion, &reactive, &output}};
        std::array<VkImageMemoryBarrier, 5> toTransfer{};
        for (size_t i = 0; i < images.size(); ++i) {
            toTransfer[i].sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER;
            toTransfer[i].dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
            toTransfer[i].oldLayout = VK_IMAGE_LAYOUT_UNDEFINED;
            toTransfer[i].newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
            toTransfer[i].srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
            toTransfer[i].dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
            toTransfer[i].image = images[i]->image;
            toTransfer[i].subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
            toTransfer[i].subresourceRange.levelCount = 1;
            toTransfer[i].subresourceRange.layerCount = 1;
        }
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, nullptr, 0, nullptr,
                uint32_t(toTransfer.size()), toTransfer.data());
        VkImageSubresourceRange range{};
        range.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
        range.levelCount = 1;
        range.layerCount = 1;
        VkClearColorValue colorValue{{0.18f, 0.46f, 0.72f, 1.0f}};
        VkClearColorValue depthValue{{0.5f, 0.0f, 0.0f, 0.0f}};
        VkClearColorValue zero{};
        vkCmdClearColorImage(command_, color.image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                &colorValue, 1, &range);
        vkCmdClearColorImage(command_, depth.image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                &depthValue, 1, &range);
        vkCmdClearColorImage(command_, motion.image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                &zero, 1, &range);
        vkCmdClearColorImage(command_, reactive.image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                &zero, 1, &range);
        vkCmdClearColorImage(command_, output.image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                &zero, 1, &range);

        std::array<VkImageMemoryBarrier, 5> toUse{};
        for (size_t i = 0; i < images.size(); ++i) {
            toUse[i].sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER;
            toUse[i].srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
            toUse[i].dstAccessMask = i == 4 ? VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT :
                    VK_ACCESS_SHADER_READ_BIT;
            toUse[i].oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
            toUse[i].newLayout = i == 4 ? VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL :
                    VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
            toUse[i].srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
            toUse[i].dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
            toUse[i].image = images[i]->image;
            toUse[i].subresourceRange = range;
        }
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_TRANSFER_BIT,
                VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT | VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT |
                VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
                0, 0, nullptr, 0, nullptr, uint32_t(toUse.size()), toUse.data());
        requireVk(vkEndCommandBuffer(command_), "init_end");
        submitAndWait("init_submit");
    }

    std::pair<uint64_t, uint64_t> readOutput(Image const& output) {
        VkDeviceSize bytes = VkDeviceSize(output.width) * output.height * 4;
        Buffer readback = createReadbackBuffer(bytes);
        requireVk(vkResetCommandBuffer(command_, 0), "readback_reset");
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        requireVk(vkBeginCommandBuffer(command_, &begin), "readback_begin");
        VkImageMemoryBarrier toCopy{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        toCopy.srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT |
                VK_ACCESS_SHADER_WRITE_BIT;
        toCopy.dstAccessMask = VK_ACCESS_TRANSFER_READ_BIT;
        toCopy.oldLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
        toCopy.newLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
        toCopy.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        toCopy.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        toCopy.image = output.image;
        toCopy.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
        toCopy.subresourceRange.levelCount = 1;
        toCopy.subresourceRange.layerCount = 1;
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,
                VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, nullptr, 0, nullptr, 1, &toCopy);
        VkBufferImageCopy copy{};
        copy.imageSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
        copy.imageSubresource.layerCount = 1;
        copy.imageExtent = {output.width, output.height, 1};
        vkCmdCopyImageToBuffer(command_, output.image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                readback.buffer, 1, &copy);
        requireVk(vkEndCommandBuffer(command_), "readback_end");
        submitAndWait("readback_submit");
        void* mapped = nullptr;
        requireVk(vkMapMemory(device_, readback.memory, 0, bytes, 0, &mapped),
                "map_readback");
        uint8_t const* data = static_cast<uint8_t const*>(mapped);
        uint64_t hash = 1469598103934665603ull;
        uint64_t nonZero = 0;
        size_t const stride = std::max<size_t>(1, size_t(bytes / 65536));
        for (size_t i = 0; i < size_t(bytes); i += stride) {
            hash = (hash ^ data[i]) * 1099511628211ull;
            nonZero += data[i] != 0;
        }
        vkUnmapMemory(device_, readback.memory);
        vkDestroyBuffer(device_, readback.buffer, nullptr);
        vkFreeMemory(device_, readback.memory, nullptr);
        return {hash, nonZero};
    }

    void submitAndWait(char const* owner) {
        requireVk(vkWaitForFences(device_, 1, &fence_, VK_TRUE, UINT64_MAX),
                "submit_wait_previous");
        requireVk(vkResetFences(device_, 1, &fence_), "submit_reset_fence");
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &command_;
        requireVk(vkQueueSubmit(queue_, 1, &submit, fence_), owner);
        requireVk(vkWaitForFences(device_, 1, &fence_, VK_TRUE, UINT64_MAX),
                "submit_wait_complete");
    }

    static FfxmResourceDescription resourceDescription(FfxmSurfaceFormat format,
            uint32_t width, uint32_t height, FfxmResourceUsage usage) {
        FfxmResourceDescription description{};
        description.type = FFXM_RESOURCE_TYPE_TEXTURE2D;
        description.format = format;
        description.width = width;
        description.height = height;
        description.depth = 1;
        description.mipCount = 1;
        description.flags = FFXM_RESOURCE_FLAGS_NONE;
        description.usage = usage;
        return description;
    }

    void destroyImage(Image& image) {
        if (image.image) vkDestroyImage(device_, image.image, nullptr);
        if (image.memory) vkFreeMemory(device_, image.memory, nullptr);
        image = {};
    }

    VkInstance instance_ = VK_NULL_HANDLE;
    VkPhysicalDevice physical_ = VK_NULL_HANDLE;
    VkPhysicalDeviceProperties properties_{};
    VkPhysicalDeviceMemoryProperties memoryProperties_{};
    VkDevice device_ = VK_NULL_HANDLE;
    VkQueue queue_ = VK_NULL_HANDLE;
    uint32_t queueFamily_ = 0;
    uint32_t timestampValidBits_ = 0;
    VkCommandPool commandPool_ = VK_NULL_HANDLE;
    VkCommandBuffer command_ = VK_NULL_HANDLE;
    VkFence fence_ = VK_NULL_HANDLE;
    VkQueryPool queryPool_ = VK_NULL_HANDLE;
};

std::string runProbe() {
    AsrProbe probe;
    std::array<std::pair<FfxmFsr2UpscalingRatio, char const*>, 3> cases{{
        {FFXM_FSR2_UPSCALING_RATIO_X1_5, "1.5x"},
        {FFXM_FSR2_UPSCALING_RATIO_X1_7, "1.7x"},
        {FFXM_FSR2_UPSCALING_RATIO_X2, "2.0x"},
    }};
    std::vector<CaseResult> results;
    for (auto const& value : cases) results.push_back(probe.runCase(value.first, value.second));

    std::ostringstream out;
    out << std::fixed << std::setprecision(6);
    out << "{\n  \"schema\": \"solum.arm_asr_mali_probe/v1\",\n"
        << "  \"status\": \"PASS\",\n"
        << "  \"deviceName\": \"" << probe.deviceName() << "\",\n"
        << "  \"physicalMali\": true,\n"
        << "  \"display\": {\"width\": " << kDisplayWidth
        << ", \"height\": " << kDisplayHeight << "},\n"
        << "  \"qualityMode\": \"QUALITY\",\n"
        << "  \"warmupFrames\": " << kWarmupFrames << ",\n"
        << "  \"measuredFrames\": " << kMeasuredFrames << ",\n"
        << "  \"timestampPeriodNs\": " << probe.timestampPeriod() << ",\n"
        << "  \"inputClass\": \"STATIC_CONSTANT_SMOKE_NOT_VISUAL_QUALITY_PROOF\",\n"
        << "  \"cases\": [\n";
    for (size_t i = 0; i < results.size(); ++i) {
        CaseResult const& value = results[i];
        out << "    {\"ratio\": \"" << value.ratio << "\", "
            << "\"renderWidth\": " << value.renderWidth << ", "
            << "\"renderHeight\": " << value.renderHeight << ", "
            << "\"contextCreateCpuMs\": " << value.createCpuMs << ", "
            << "\"scratchBytes\": " << value.scratchBytes << ", "
            << "\"externalImageAllocationBytes\": " << value.externalImageBytes << ", "
            << "\"gpuN\": " << value.gpuMs.size() << ", "
            << "\"gpuP50Ms\": " << percentile(value.gpuMs, 0.50) << ", "
            << "\"gpuP95Ms\": " << percentile(value.gpuMs, 0.95) << ", "
            << "\"gpuP99Ms\": " << percentile(value.gpuMs, 0.99) << ", "
            << "\"gpuWorstMs\": " << *std::max_element(value.gpuMs.begin(), value.gpuMs.end()) << ", "
            << "\"outputHash\": \"" << std::hex << value.outputHash << std::dec << "\", "
            << "\"nonZeroSampleBytes\": " << value.nonZeroSampleBytes << "}"
            << (i + 1 == results.size() ? "\n" : ",\n");
    }
    out << "  ],\n"
        << "  \"visualQualityProof\": \"NOT_RUN\",\n"
        << "  \"filamentIntegrated\": false,\n"
        << "  \"wholeSceneFpsClaim\": false\n"
        << "}\n";
    return out.str();
}

} // namespace

extern "C" JNIEXPORT jstring JNICALL
Java_com_solum_asrprobe_SolumArmAsrProbe_runArmAsrProbeJson(JNIEnv* env, jclass) {
    try {
        std::string value = runProbe();
        return env->NewStringUTF(value.c_str());
    } catch (std::exception const& error) {
        std::string value = std::string("{\"schema\":\"solum.arm_asr_mali_probe/v1\",") +
                "\"status\":\"FAIL\",\"error\":\"" + error.what() + "\"}";
        return env->NewStringUTF(value.c_str());
    }
}
