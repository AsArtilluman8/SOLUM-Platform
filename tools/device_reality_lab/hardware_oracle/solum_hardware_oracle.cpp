#include <jni.h>
#include <vulkan/vulkan.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <iterator>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

using Clock = std::chrono::steady_clock;

bool volumeSlicesOnly() {
    char const* value = std::getenv("SOLUM_ORACLE_SUITE");
    return value && std::string(value) == "VOLUME_SLICES";
}

bool surfaceCacheOnly() {
    char const* value = std::getenv("SOLUM_ORACLE_SUITE");
    return value && std::string(value) == "SURFACE_CACHE";
}

bool lateLightingOnly() {
    char const* value = std::getenv("SOLUM_ORACLE_SUITE");
    return value && std::string(value) == "LATE_LIGHTING";
}

bool fragmentDensityOnly() {
    char const* value = std::getenv("SOLUM_ORACLE_SUITE");
    return value && std::string(value) == "FRAGMENT_DENSITY";
}

bool motionAwareTesseraOnly() {
    char const* value = std::getenv("SOLUM_ORACLE_SUITE");
    return value && std::string(value) == "MOTION_AWARE_TESSERA";
}

bool capabilitiesOnly() {
    char const* value = std::getenv("SOLUM_ORACLE_SUITE");
    return value && std::string(value) == "CAPABILITIES";
}

void requireVk(VkResult result, char const* owner) {
    if (result != VK_SUCCESS) {
        throw std::runtime_error(std::string(owner) + ":vk=" + std::to_string(result));
    }
}

std::string escapeJson(std::string const& value) {
    std::ostringstream out;
    for (unsigned char c : value) {
        switch (c) {
            case '"': out << "\\\""; break;
            case '\\': out << "\\\\"; break;
            case '\n': out << "\\n"; break;
            case '\r': out << "\\r"; break;
            case '\t': out << "\\t"; break;
            default:
                if (c < 0x20) {
                    out << "\\u" << std::hex << std::setw(4) << std::setfill('0')
                        << unsigned(c) << std::dec;
                } else {
                    out << c;
                }
        }
    }
    return out.str();
}

uint32_t mixBits(uint32_t value) {
    value ^= value >> 16;
    value *= 0x7feb352du;
    value ^= value >> 15;
    value *= 0x846ca68bu;
    return value ^ (value >> 16);
}

struct Distribution {
    double minimum = 0.0;
    double p50 = 0.0;
    double p95 = 0.0;
    double p99 = 0.0;
    double maximum = 0.0;
    size_t count = 0;
};

Distribution distribution(std::vector<double> values) {
    Distribution out;
    if (values.empty()) return out;
    std::sort(values.begin(), values.end());
    auto percentile = [&](double fraction) {
        double position = fraction * double(values.size() - 1);
        size_t lower = size_t(std::floor(position));
        size_t upper = std::min(values.size() - 1, lower + 1);
        double alpha = position - double(lower);
        return values[lower] * (1.0 - alpha) + values[upper] * alpha;
    };
    out.minimum = values.front();
    out.p50 = percentile(0.50);
    out.p95 = percentile(0.95);
    out.p99 = percentile(0.99);
    out.maximum = values.back();
    out.count = values.size();
    return out;
}

std::string distributionJson(Distribution const& value, char const* unit) {
    std::ostringstream out;
    out << std::fixed << std::setprecision(6)
        << "{\"unit\":\"" << unit << "\",\"n\":" << value.count
        << ",\"min\":" << value.minimum
        << ",\"p50\":" << value.p50
        << ",\"p95\":" << value.p95
        << ",\"p99\":" << value.p99
        << ",\"max\":" << value.maximum << '}';
    return out.str();
}

template<typename Function>
Distribution measureCpu(size_t warmup, size_t repeats, double operations, Function&& function) {
    volatile uint64_t sink = 0;
    for (size_t i = 0; i < warmup; ++i) sink ^= function();
    std::vector<double> samples;
    samples.reserve(repeats);
    for (size_t i = 0; i < repeats; ++i) {
        auto start = Clock::now();
        sink ^= function();
        auto end = Clock::now();
        double nanos = std::chrono::duration<double, std::nano>(end - start).count();
        samples.push_back(nanos / operations);
    }
    if (sink == 0x4f5241434c45ull) throw std::runtime_error("cpu_sink_collision");
    return distribution(std::move(samples));
}

struct CpuTest {
    std::string id;
    uint64_t operations;
    Distribution nanosPerOperation;
};

std::vector<CpuTest> runCpuTests() {
    constexpr size_t count = 1u << 20;
    std::vector<uint32_t> source(count);
    std::vector<uint32_t> output(count);
    for (size_t i = 0; i < count; ++i) source[i] = mixBits(uint32_t(i));

    std::vector<CpuTest> tests;
    tests.push_back({"CPU_BRANCH_CLASSIFY", count,
        measureCpu(2, 11, double(count), [&]() {
            uint64_t sum = 0;
            for (uint32_t value : source) {
                sum += (value & 3u) == 0u ? value : (value ^ 0x9e3779b9u);
            }
            return sum;
        })});
    tests.push_back({"CPU_HASH_REVISION", count,
        measureCpu(2, 11, double(count), [&]() {
            uint64_t sum = 0;
            for (uint32_t value : source) sum += mixBits(value + uint32_t(sum));
            return sum;
        })});
    tests.push_back({"CPU_COMPACTION_25_PERCENT", count,
        measureCpu(2, 11, double(count), [&]() {
            size_t write = 0;
            for (uint32_t value : source) {
                if ((value & 3u) == 0u) output[write++] = value;
            }
            return uint64_t(write) ^ output[write ? write - 1 : 0];
        })});
    tests.push_back({"CPU_SEQUENTIAL_RECORD_READ_64B", count / 16,
        measureCpu(2, 11, double(count / 16), [&]() {
            uint64_t sum = 0;
            for (size_t i = 0; i < count; i += 16) sum += source[i];
            return sum;
        })});
    tests.push_back({"CPU_RANDOM_RECORD_READ_64B", count / 16,
        measureCpu(2, 11, double(count / 16), [&]() {
            uint64_t sum = 0;
            uint32_t cursor = 0x12345678u;
            for (size_t i = 0; i < count / 16; ++i) {
                cursor = mixBits(cursor + uint32_t(i));
                sum += source[(cursor & uint32_t(count - 1)) & ~15u];
            }
            return sum;
        })});

    constexpr size_t sortCount = 1u << 17;
    tests.push_back({"CPU_SORT_U32", sortCount,
        measureCpu(1, 7, double(sortCount), [&]() {
            std::copy_n(source.begin(), sortCount, output.begin());
            std::sort(output.begin(), output.begin() + sortCount);
            return uint64_t(output[0]) ^ output[sortCount - 1];
        })});
    return tests;
}

std::vector<uint32_t> readSpirv(std::string const& path) {
    std::ifstream stream(path, std::ios::binary | std::ios::ate);
    if (!stream) throw std::runtime_error("shader_open_failed:" + path);
    std::streamsize bytes = stream.tellg();
    if (bytes <= 0 || (bytes % 4) != 0) throw std::runtime_error("shader_size_invalid");
    stream.seekg(0);
    std::vector<uint32_t> words(size_t(bytes) / sizeof(uint32_t));
    if (!stream.read(reinterpret_cast<char*>(words.data()), bytes)) {
        throw std::runtime_error("shader_read_failed");
    }
    return words;
}

uint32_t findMemoryType(VkPhysicalDeviceMemoryProperties const& memory,
        uint32_t bits, VkMemoryPropertyFlags required) {
    for (uint32_t i = 0; i < memory.memoryTypeCount; ++i) {
        if ((bits & (1u << i)) != 0u
                && (memory.memoryTypes[i].propertyFlags & required) == required) {
            return i;
        }
    }
    throw std::runtime_error("memory_type_not_found");
}

struct GpuTest {
    std::string id;
    uint64_t operations;
    uint32_t groups;
    uint32_t inner;
    uint32_t dispatches;
    uint32_t barriers;
    Distribution milliseconds;
};

struct ImageResource {
    VkImage image = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    VkImageView view = VK_NULL_HANDLE;
    VkFormat format = VK_FORMAT_UNDEFINED;
    VkExtent3D extent{};
    uint32_t mipLevels = 1;
    uint32_t arrayLayers = 1;
};

struct RasterTest {
    std::string id;
    uint32_t draws;
    uint64_t nominalFragments;
    float alphaCutoff;
    bool earlyDepthReject;
    Distribution milliseconds;
};

class VulkanOracle {
public:
    VulkanOracle(std::string const& shaderPath, std::string const& rasterVertexPath,
            std::string const& rasterFragmentPath) {
        VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
        app.pApplicationName = "SOLUM Hardware Oracle";
        app.applicationVersion = 1;
        app.pEngineName = "SOLUM";
        app.engineVersion = 1;
        app.apiVersion = VK_API_VERSION_1_1;
        VkInstanceCreateInfo instanceInfo{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
        instanceInfo.pApplicationInfo = &app;
        requireVk(vkCreateInstance(&instanceInfo, nullptr, &instance_), "vkCreateInstance");

        uint32_t physicalCount = 0;
        requireVk(vkEnumeratePhysicalDevices(instance_, &physicalCount, nullptr),
            "vkEnumeratePhysicalDevices.count");
        if (physicalCount == 0) throw std::runtime_error("no_physical_device");
        std::vector<VkPhysicalDevice> physicals(physicalCount);
        requireVk(vkEnumeratePhysicalDevices(instance_, &physicalCount, physicals.data()),
            "vkEnumeratePhysicalDevices.values");
        physical_ = physicals.front();
        for (VkPhysicalDevice candidate : physicals) {
            VkPhysicalDeviceProperties candidateProperties{};
            vkGetPhysicalDeviceProperties(candidate, &candidateProperties);
            if (candidateProperties.deviceType != VK_PHYSICAL_DEVICE_TYPE_CPU) {
                physical_ = candidate;
                break;
            }
        }
        vkGetPhysicalDeviceProperties(physical_, &properties_);
        vkGetPhysicalDeviceMemoryProperties(physical_, &memoryProperties_);

        uint32_t familyCount = 0;
        vkGetPhysicalDeviceQueueFamilyProperties(physical_, &familyCount, nullptr);
        std::vector<VkQueueFamilyProperties> families(familyCount);
        vkGetPhysicalDeviceQueueFamilyProperties(physical_, &familyCount, families.data());
        bool found = false;
        for (uint32_t i = 0; i < familyCount; ++i) {
            if ((families[i].queueFlags & VK_QUEUE_COMPUTE_BIT) != 0u
                    && families[i].timestampValidBits > 0u) {
                queueFamily_ = i;
                timestampValidBits_ = families[i].timestampValidBits;
                found = true;
                if ((families[i].queueFlags & VK_QUEUE_GRAPHICS_BIT) != 0u) break;
            }
        }
        if (!found) throw std::runtime_error("compute_timestamp_queue_not_found");

        float priority = 1.0f;
        VkDeviceQueueCreateInfo queueInfo{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
        queueInfo.queueFamilyIndex = queueFamily_;
        queueInfo.queueCount = 1;
        queueInfo.pQueuePriorities = &priority;
        VkDeviceCreateInfo deviceInfo{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
        deviceInfo.queueCreateInfoCount = 1;
        deviceInfo.pQueueCreateInfos = &queueInfo;
        char const* fdmExtension = VK_EXT_FRAGMENT_DENSITY_MAP_EXTENSION_NAME;
        VkPhysicalDeviceFragmentDensityMapFeaturesEXT enabledFdm{
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FRAGMENT_DENSITY_MAP_FEATURES_EXT};
        if (fragmentDensityOnly()) {
            uint32_t extensionCount = 0;
            requireVk(vkEnumerateDeviceExtensionProperties(physical_, nullptr,
                &extensionCount, nullptr), "fdm.extensions.count");
            std::vector<VkExtensionProperties> extensions(extensionCount);
            requireVk(vkEnumerateDeviceExtensionProperties(physical_, nullptr,
                &extensionCount, extensions.data()), "fdm.extensions.values");
            bool available = std::any_of(extensions.begin(), extensions.end(),
                [&](VkExtensionProperties const& extension) {
                    return std::strcmp(extension.extensionName, fdmExtension) == 0;
                });
            if (!available) throw std::runtime_error("FDM_EXTENSION_UNAVAILABLE");
            VkPhysicalDeviceFeatures2 features{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
            features.pNext = &enabledFdm;
            vkGetPhysicalDeviceFeatures2(physical_, &features);
            if (!enabledFdm.fragmentDensityMap) {
                throw std::runtime_error("FDM_FEATURE_UNAVAILABLE");
            }
            enabledFdm.fragmentDensityMap = VK_TRUE;
            enabledFdm.fragmentDensityMapDynamic = VK_TRUE;
            enabledFdm.fragmentDensityMapNonSubsampledImages = VK_FALSE;
            deviceInfo.pNext = &enabledFdm;
            deviceInfo.enabledExtensionCount = 1;
            deviceInfo.ppEnabledExtensionNames = &fdmExtension;
        }
        requireVk(vkCreateDevice(physical_, &deviceInfo, nullptr, &device_), "vkCreateDevice");
        vkGetDeviceQueue(device_, queueFamily_, 0, &queue_);

        VkCommandPoolCreateInfo poolInfo{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
        poolInfo.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
        poolInfo.queueFamilyIndex = queueFamily_;
        requireVk(vkCreateCommandPool(device_, &poolInfo, nullptr, &commandPool_),
            "vkCreateCommandPool");
        VkCommandBufferAllocateInfo commandInfo{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
        commandInfo.commandPool = commandPool_;
        commandInfo.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
        commandInfo.commandBufferCount = 1;
        requireVk(vkAllocateCommandBuffers(device_, &commandInfo, &command_),
            "vkAllocateCommandBuffers");

        if (capabilitiesOnly()) {
            // Query the Android-loader physical device; never substitute host Mesa vulkaninfo.
        } else if (lateLightingOnly()) {
            createLateResources(rasterVertexPath, rasterFragmentPath);
        } else if (fragmentDensityOnly()) {
            createFdmResources(rasterVertexPath, rasterFragmentPath);
        } else {
        createBuffer();
        createTextureResources();
        createDescriptors();
        createPipelines(readSpirv(shaderPath));
        if (!surfaceCacheOnly() && !motionAwareTesseraOnly()) {
            createRasterResources(readSpirv(rasterVertexPath), readSpirv(rasterFragmentPath));
        }
        }

        VkQueryPoolCreateInfo queryInfo{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
        queryInfo.queryType = VK_QUERY_TYPE_TIMESTAMP;
        queryInfo.queryCount = (fragmentDensityOnly() || motionAwareTesseraOnly()) ? 3u : 2u;
        requireVk(vkCreateQueryPool(device_, &queryInfo, nullptr, &queryPool_),
            "vkCreateQueryPool");
        VkFenceCreateInfo fenceInfo{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
        requireVk(vkCreateFence(device_, &fenceInfo, nullptr, &fence_), "vkCreateFence");
    }

    ~VulkanOracle() {
        if (device_ != VK_NULL_HANDLE) vkDeviceWaitIdle(device_);
        destroyFdmResources();
        destroyLateResources();
        if (fence_) vkDestroyFence(device_, fence_, nullptr);
        if (queryPool_) vkDestroyQueryPool(device_, queryPool_, nullptr);
        if (rasterFramebuffer_) vkDestroyFramebuffer(device_, rasterFramebuffer_, nullptr);
        for (VkPipeline pipeline : rasterPipelines_) {
            if (pipeline) vkDestroyPipeline(device_, pipeline, nullptr);
        }
        if (rasterPipelineLayout_) {
            vkDestroyPipelineLayout(device_, rasterPipelineLayout_, nullptr);
        }
        if (rasterRenderPass_) vkDestroyRenderPass(device_, rasterRenderPass_, nullptr);
        destroyAttachment(rasterDepth_);
        destroyAttachment(rasterColor_);
        for (VkPipeline pipeline : pipelines_) {
            if (pipeline) vkDestroyPipeline(device_, pipeline, nullptr);
        }
        if (pipelineLayout_) vkDestroyPipelineLayout(device_, pipelineLayout_, nullptr);
        if (descriptorPool_) vkDestroyDescriptorPool(device_, descriptorPool_, nullptr);
        if (descriptorLayout_) vkDestroyDescriptorSetLayout(device_, descriptorLayout_, nullptr);
        for (VkSampler sampler : samplers_) {
            if (sampler) vkDestroySampler(device_, sampler, nullptr);
        }
        for (ImageResource const& image : images_) {
            if (image.view) vkDestroyImageView(device_, image.view, nullptr);
            if (image.image) vkDestroyImage(device_, image.image, nullptr);
            if (image.memory) vkFreeMemory(device_, image.memory, nullptr);
        }
        if (surfaceBufferView_) vkDestroyBufferView(device_, surfaceBufferView_, nullptr);
        if (buffer_) vkDestroyBuffer(device_, buffer_, nullptr);
        if (bufferMemory_) vkFreeMemory(device_, bufferMemory_, nullptr);
        if (commandPool_) vkDestroyCommandPool(device_, commandPool_, nullptr);
        if (device_) vkDestroyDevice(device_, nullptr);
        if (instance_) vkDestroyInstance(instance_, nullptr);
    }

    std::vector<GpuTest> run() {
        if (capabilitiesOnly()) return {};
        if (lateLightingOnly()) { runLateLighting(); return {}; }
        if (fragmentDensityOnly()) { runFragmentDensity(); return {}; }
        if (motionAwareTesseraOnly()) { runMotionAwareTessera(); return {}; }
        if (surfaceCacheOnly()) return runSurfaceCache();
        if (volumeSlicesOnly()) return runVolumeSlices();
        std::vector<GpuTest> tests;
        tests.push_back(runTest("GPU_FMA_DEPENDENT", 0, 4096, 64, 1, false,
            uint64_t(4096) * 64u * 64u));
        tests.push_back(runTest("GPU_SSBO_SEQUENTIAL", 1, 4096, 16, 1, false,
            uint64_t(4096) * 64u * 16u));
        tests.push_back(runTest("GPU_SSBO_RANDOM", 2, 4096, 16, 1, false,
            uint64_t(4096) * 64u * 16u));
        tests.push_back(runTest("GPU_BRANCH_DIVERGENT", 3, 4096, 64, 1, false,
            uint64_t(4096) * 64u * 64u));
        for (uint32_t dispatches : {1u, 10u, 100u, 1000u}) {
            tests.push_back(runTest("GPU_DISPATCH_BATCH_" + std::to_string(dispatches),
                4, 1, 1, dispatches, false, uint64_t(dispatches) * 64u));
        }
        tests.push_back(runTest("GPU_DISPATCH_100_WITH_BARRIERS", 4, 1, 1, 100, true,
            uint64_t(100) * 64u));
        std::vector<GpuTest> textureTests = runInterleavedTextureTests();
        tests.insert(tests.end(), std::make_move_iterator(textureTests.begin()),
            std::make_move_iterator(textureTests.end()));
        return tests;
    }

    std::vector<RasterTest> runRaster();

    std::string deviceName() const { return properties_.deviceName; }
    double timestampPeriod() const { return properties_.limits.timestampPeriod; }
    uint32_t timestampValidBits() const { return timestampValidBits_; }
    uint32_t queueFamily() const { return queueFamily_; }
    uint64_t bufferBytes() const { return bufferBytes_; }
    uint32_t rasterWidth() const { return rasterWidth_; }
    uint32_t rasterHeight() const { return rasterHeight_; }
    std::string volumeProofJson() const { return volumeProof_; }
    std::string surfaceProofJson() const { return surfaceProof_; }
    std::string lateProofJson() const { return lateProof_; }
    std::string fdmProofJson() const { return fdmProof_; }
    std::string tesseraProofJson() const { return tesseraProof_; }
    std::string capabilitiesJson() const {
        VkPhysicalDeviceFeatures f{};
        vkGetPhysicalDeviceFeatures(physical_, &f);
        uint32_t count=0;
        requireVk(vkEnumerateDeviceExtensionProperties(physical_,nullptr,&count,nullptr),"caps.extensions.count");
        std::vector<VkExtensionProperties> extensions(count);
        requireVk(vkEnumerateDeviceExtensionProperties(physical_,nullptr,&count,extensions.data()),"caps.extensions");
        auto has=[&](char const* name) {
            return std::any_of(extensions.begin(),extensions.end(),[&](auto const& e) {
                return std::strcmp(e.extensionName,name)==0;
            });
        };
        std::ostringstream out;
        out << std::boolalpha << "{\"pipelineStatisticsQuery\":" << bool(f.pipelineStatisticsQuery)
            << ",\"fragmentStoresAndAtomics\":" << bool(f.fragmentStoresAndAtomics)
            << ",\"performanceQueryExtension\":" << has("VK_KHR_performance_query")
            << ",\"shaderClockExtension\":" << has("VK_KHR_shader_clock")
            << ",\"armShaderCorePropertiesExtension\":" << has("VK_ARM_shader_core_properties")
            << ",\"armShaderCoreBuiltinsExtension\":" << has("VK_ARM_shader_core_builtins")
            << ",\"maxColorAttachments\":" << properties_.limits.maxColorAttachments
            << ",\"maxFragmentInputAttachments\":" << properties_.limits.maxPerStageDescriptorInputAttachments
            << ",\"deviceLocalTimestampOnlyIsNotLightingCost\":true}";
        return out.str();
    }

private:
#include "oracle_late_lighting.inc"
#include "oracle_fdm.inc"
#include "oracle_tessera.inc"
    struct Push {
        uint32_t innerIterations;
        uint32_t wordMask;
        uint32_t stride;
        uint32_t seed;
    };

    void createBuffer() {
        bufferBytes_ = VkDeviceSize((surfaceCacheOnly() || motionAwareTesseraOnly())
            ? 1u << 23 : 1u << 22)
            * sizeof(uint32_t); // Surface suite: cache + two disjoint output buffers, 32 MiB.
        VkBufferCreateInfo info{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        info.size = bufferBytes_;
        info.usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT
            | (surfaceCacheOnly() ? VK_BUFFER_USAGE_UNIFORM_TEXEL_BUFFER_BIT : 0);
        info.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
        requireVk(vkCreateBuffer(device_, &info, nullptr, &buffer_), "vkCreateBuffer");
        VkMemoryRequirements requirements{};
        vkGetBufferMemoryRequirements(device_, buffer_, &requirements);
        uint32_t memoryType = findMemoryType(memoryProperties_, requirements.memoryTypeBits,
            VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        VkMemoryAllocateInfo allocation{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        allocation.allocationSize = requirements.size;
        allocation.memoryTypeIndex = memoryType;
        requireVk(vkAllocateMemory(device_, &allocation, nullptr, &bufferMemory_),
            "vkAllocateMemory.buffer");
        requireVk(vkBindBufferMemory(device_, buffer_, bufferMemory_, 0), "vkBindBufferMemory");
        if (surfaceCacheOnly()) {
            constexpr uint32_t texels = 262144u * 3u;
            VkFormatProperties format{};
            vkGetPhysicalDeviceFormatProperties(physical_, VK_FORMAT_R32G32B32A32_UINT, &format);
            if (!(format.bufferFeatures & VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT)
                    || properties_.limits.maxTexelBufferElements < texels) {
                throw std::runtime_error("surface_texel_buffer_capability_unavailable");
            }
            VkBufferViewCreateInfo view{VK_STRUCTURE_TYPE_BUFFER_VIEW_CREATE_INFO};
            view.buffer = buffer_; view.format = VK_FORMAT_R32G32B32A32_UINT;
            view.range = VkDeviceSize(texels)*16u;
            requireVk(vkCreateBufferView(device_, &view, nullptr, &surfaceBufferView_),
                "surface.createTexelBufferView");
        }
        void* mapped = nullptr;
        requireVk(vkMapMemory(device_, bufferMemory_, 0, bufferBytes_, 0, &mapped), "vkMapMemory");
        uint32_t* words = static_cast<uint32_t*>(mapped);
        for (uint32_t i = 0; i < (1u << 22); ++i) words[i] = mixBits(i);
        vkUnmapMemory(device_, bufferMemory_);
    }

    static uint32_t bytesPerTexel(VkFormat format) {
        switch (format) {
            case VK_FORMAT_R8_UNORM: return 1;
            case VK_FORMAT_R16_SFLOAT: return 2;
            case VK_FORMAT_R16G16_SFLOAT: return 4;
            default: throw std::runtime_error("unsupported_oracle_texture_format");
        }
    }

    void uploadImage(ImageResource const& resource) {
        uint32_t bytesPerPixel = bytesPerTexel(resource.format);
        VkDeviceSize totalBytes = 0;
        std::vector<VkBufferImageCopy> copies;
        for (uint32_t mip = 0; mip < resource.mipLevels; ++mip) {
            VkExtent3D extent{
                std::max(1u, resource.extent.width >> mip),
                std::max(1u, resource.extent.height >> mip),
                std::max(1u, resource.extent.depth >> mip)};
            VkBufferImageCopy copy{};
            copy.bufferOffset = totalBytes;
            copy.imageSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
            copy.imageSubresource.mipLevel = mip;
            copy.imageSubresource.layerCount = resource.arrayLayers;
            copy.imageExtent = extent;
            copies.push_back(copy);
            totalBytes += VkDeviceSize(extent.width) * extent.height * extent.depth
                * resource.arrayLayers * bytesPerPixel;
        }

        VkBuffer staging = VK_NULL_HANDLE;
        VkDeviceMemory stagingMemory = VK_NULL_HANDLE;
        VkBufferCreateInfo bufferInfo{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        bufferInfo.size = totalBytes;
        bufferInfo.usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT;
        bufferInfo.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
        requireVk(vkCreateBuffer(device_, &bufferInfo, nullptr, &staging),
            "vkCreateBuffer.texture_staging");
        VkMemoryRequirements requirements{};
        vkGetBufferMemoryRequirements(device_, staging, &requirements);
        VkMemoryAllocateInfo allocation{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        allocation.allocationSize = requirements.size;
        allocation.memoryTypeIndex = findMemoryType(memoryProperties_, requirements.memoryTypeBits,
            VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        requireVk(vkAllocateMemory(device_, &allocation, nullptr, &stagingMemory),
            "vkAllocateMemory.texture_staging");
        requireVk(vkBindBufferMemory(device_, staging, stagingMemory, 0),
            "vkBindBufferMemory.texture_staging");
        void* mapped = nullptr;
        requireVk(vkMapMemory(device_, stagingMemory, 0, totalBytes, 0, &mapped),
            "vkMapMemory.texture_staging");
        uint8_t* bytes = static_cast<uint8_t*>(mapped);
        uint64_t texelCount = uint64_t(totalBytes) / bytesPerPixel;
        for (uint64_t i = 0; i < texelCount; ++i) {
            uint32_t pattern = mixBits(uint32_t(i));
            if (resource.format == VK_FORMAT_R8_UNORM) {
                bytes[i] = uint8_t(pattern);
            } else if (resource.format == VK_FORMAT_R16_SFLOAT) {
                uint16_t value = uint16_t(0x3000u | (pattern & 0x07ffu));
                std::memcpy(bytes + i * 2u, &value, sizeof(value));
            } else {
                uint16_t values[2]{
                    uint16_t(0x3000u | (pattern & 0x07ffu)),
                    uint16_t(0x3400u | ((pattern >> 11u) & 0x03ffu))};
                std::memcpy(bytes + i * 4u, values, sizeof(values));
            }
        }
        vkUnmapMemory(device_, stagingMemory);

        requireVk(vkResetCommandBuffer(command_, 0), "vkResetCommandBuffer.texture_upload");
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        requireVk(vkBeginCommandBuffer(command_, &begin), "vkBeginCommandBuffer.texture_upload");
        VkImageMemoryBarrier toTransfer{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        toTransfer.srcAccessMask = 0;
        toTransfer.dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        toTransfer.oldLayout = VK_IMAGE_LAYOUT_UNDEFINED;
        toTransfer.newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        toTransfer.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        toTransfer.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        toTransfer.image = resource.image;
        toTransfer.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
        toTransfer.subresourceRange.levelCount = resource.mipLevels;
        toTransfer.subresourceRange.layerCount = resource.arrayLayers;
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
            VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, nullptr, 0, nullptr, 1, &toTransfer);
        vkCmdCopyBufferToImage(command_, staging, resource.image,
            VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, uint32_t(copies.size()), copies.data());
        VkImageMemoryBarrier toShader{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        toShader.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        toShader.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
        toShader.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        toShader.newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
        toShader.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        toShader.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        toShader.image = resource.image;
        toShader.subresourceRange = toTransfer.subresourceRange;
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_TRANSFER_BIT,
            VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 0, nullptr, 0, nullptr, 1, &toShader);
        requireVk(vkEndCommandBuffer(command_), "vkEndCommandBuffer.texture_upload");
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &command_;
        requireVk(vkQueueSubmit(queue_, 1, &submit, VK_NULL_HANDLE),
            "vkQueueSubmit.texture_upload");
        requireVk(vkQueueWaitIdle(queue_), "vkQueueWaitIdle.texture_upload");
        vkDestroyBuffer(device_, staging, nullptr);
        vkFreeMemory(device_, stagingMemory, nullptr);
    }

    void createImageResource(ImageResource& resource, VkFormat format, VkImageType imageType,
            VkImageViewType viewType, VkExtent3D extent, uint32_t mipLevels,
            uint32_t arrayLayers = 1) {
        VkFormatProperties formatProperties{};
        vkGetPhysicalDeviceFormatProperties(physical_, format, &formatProperties);
        VkFormatFeatureFlags required = VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT
            | VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT;
        if ((formatProperties.optimalTilingFeatures & required) != required) {
            throw std::runtime_error("texture_format_missing_sampled_linear_support:"
                + std::to_string(uint32_t(format)));
        }
        resource.format = format;
        resource.extent = extent;
        resource.mipLevels = mipLevels;
        resource.arrayLayers = arrayLayers;
        VkImageCreateInfo info{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
        info.imageType = imageType;
        info.format = format;
        info.extent = extent;
        info.mipLevels = mipLevels;
        info.arrayLayers = arrayLayers;
        info.samples = VK_SAMPLE_COUNT_1_BIT;
        info.tiling = VK_IMAGE_TILING_OPTIMAL;
        info.usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
        info.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
        info.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
        requireVk(vkCreateImage(device_, &info, nullptr, &resource.image),
            "vkCreateImage.oracle_texture");
        VkMemoryRequirements requirements{};
        vkGetImageMemoryRequirements(device_, resource.image, &requirements);
        VkMemoryAllocateInfo allocation{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        allocation.allocationSize = requirements.size;
        allocation.memoryTypeIndex = findMemoryType(memoryProperties_, requirements.memoryTypeBits,
            VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        requireVk(vkAllocateMemory(device_, &allocation, nullptr, &resource.memory),
            "vkAllocateMemory.oracle_texture");
        requireVk(vkBindImageMemory(device_, resource.image, resource.memory, 0),
            "vkBindImageMemory.oracle_texture");
        VkImageViewCreateInfo viewInfo{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
        viewInfo.image = resource.image;
        viewInfo.viewType = viewType;
        viewInfo.format = format;
        viewInfo.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
        viewInfo.subresourceRange.levelCount = mipLevels;
        viewInfo.subresourceRange.layerCount = arrayLayers;
        requireVk(vkCreateImageView(device_, &viewInfo, nullptr, &resource.view),
            "vkCreateImageView.oracle_texture");
        uploadImage(resource);
    }

    void createTextureResources() {
        createImageResource(images_[0], VK_FORMAT_R8_UNORM, VK_IMAGE_TYPE_2D,
            VK_IMAGE_VIEW_TYPE_2D, {1024, 1024, 1}, 1);
        createImageResource(images_[1], VK_FORMAT_R16_SFLOAT, VK_IMAGE_TYPE_2D,
            VK_IMAGE_VIEW_TYPE_2D, {1024, 1024, 1}, 1);
        createImageResource(images_[2], VK_FORMAT_R16G16_SFLOAT, VK_IMAGE_TYPE_2D,
            VK_IMAGE_VIEW_TYPE_2D, {1024, 1024, 1}, 1);
        createImageResource(images_[3], VK_FORMAT_R8_UNORM, VK_IMAGE_TYPE_3D,
            VK_IMAGE_VIEW_TYPE_3D, {128, 128, 128}, 2);
        createImageResource(images_[4], VK_FORMAT_R8_UNORM, VK_IMAGE_TYPE_2D,
            VK_IMAGE_VIEW_TYPE_2D_ARRAY, {128, 128, 1}, 1, 128);

        for (uint32_t i = 0; i < samplers_.size(); ++i) {
            VkSamplerCreateInfo info{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
            bool nearest = i == 0;
            info.magFilter = nearest ? VK_FILTER_NEAREST : VK_FILTER_LINEAR;
            info.minFilter = nearest ? VK_FILTER_NEAREST : VK_FILTER_LINEAR;
            info.mipmapMode = i == 2 ? VK_SAMPLER_MIPMAP_MODE_LINEAR
                                     : VK_SAMPLER_MIPMAP_MODE_NEAREST;
            info.addressModeU = VK_SAMPLER_ADDRESS_MODE_REPEAT;
            info.addressModeV = VK_SAMPLER_ADDRESS_MODE_REPEAT;
            info.addressModeW = VK_SAMPLER_ADDRESS_MODE_REPEAT;
            info.maxLod = i == 2 ? 1.0f : 0.0f;
            requireVk(vkCreateSampler(device_, &info, nullptr, &samplers_[i]),
                "vkCreateSampler.oracle_texture");
        }
    }

    void createDescriptors() {
        std::array<VkDescriptorSetLayoutBinding, 12> bindings{};
        bindings[0].binding = 0;
        bindings[0].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        bindings[0].descriptorCount = 1;
        bindings[0].stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
        for (uint32_t i = 1; i < 10; ++i) {
            bindings[i].binding = i;
            bindings[i].descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
            bindings[i].descriptorCount = 1;
            bindings[i].stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
        }
        bindings[10] = bindings[0];
        bindings[10].binding = 10;
        bindings[11] = bindings[0];
        bindings[11].binding = 11;
        bindings[11].descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_TEXEL_BUFFER;
        VkDescriptorSetLayoutCreateInfo layoutInfo{
            VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
        layoutInfo.bindingCount = uint32_t(bindings.size());
        layoutInfo.pBindings = bindings.data();
        requireVk(vkCreateDescriptorSetLayout(device_, &layoutInfo, nullptr, &descriptorLayout_),
            "vkCreateDescriptorSetLayout");
        std::array<VkDescriptorPoolSize, 3> poolSizes{{
            {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 2},
            {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 9},
            {VK_DESCRIPTOR_TYPE_UNIFORM_TEXEL_BUFFER, 1}}};
        VkDescriptorPoolCreateInfo poolInfo{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
        poolInfo.maxSets = 1;
        poolInfo.poolSizeCount = uint32_t(poolSizes.size());
        poolInfo.pPoolSizes = poolSizes.data();
        requireVk(vkCreateDescriptorPool(device_, &poolInfo, nullptr, &descriptorPool_),
            "vkCreateDescriptorPool");
        VkDescriptorSetAllocateInfo setInfo{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
        setInfo.descriptorPool = descriptorPool_;
        setInfo.descriptorSetCount = 1;
        setInfo.pSetLayouts = &descriptorLayout_;
        requireVk(vkAllocateDescriptorSets(device_, &setInfo, &descriptorSet_),
            "vkAllocateDescriptorSets");
        VkDescriptorBufferInfo bufferInfo{buffer_, 0, bufferBytes_};
        std::array<VkDescriptorImageInfo, 9> imageInfos{{
            {samplers_[0], images_[0].view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL},
            {samplers_[1], images_[0].view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL},
            {samplers_[0], images_[1].view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL},
            {samplers_[1], images_[1].view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL},
            {samplers_[0], images_[2].view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL},
            {samplers_[1], images_[2].view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL},
            {samplers_[0], images_[3].view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL},
            {samplers_[2], images_[3].view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL},
            {samplers_[1], images_[4].view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL}}};
        std::array<VkWriteDescriptorSet, 12> writes{};
        writes[0].sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        writes[0].dstSet = descriptorSet_;
        writes[0].dstBinding = 0;
        writes[0].descriptorCount = 1;
        writes[0].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        writes[0].pBufferInfo = &bufferInfo;
        for (uint32_t i = 1; i < 10; ++i) {
            writes[i].sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
            writes[i].dstSet = descriptorSet_;
            writes[i].dstBinding = i;
            writes[i].descriptorCount = 1;
            writes[i].descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
            writes[i].pImageInfo = &imageInfos[i - 1];
        }
        writes[10] = writes[0];
        writes[10].dstBinding = 10;
        writes[11] = writes[0];
        writes[11].dstBinding = 11;
        writes[11].descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_TEXEL_BUFFER;
        writes[11].pBufferInfo = nullptr;
        writes[11].pTexelBufferView = &surfaceBufferView_;
        vkUpdateDescriptorSets(device_, surfaceCacheOnly() ? 12u : 11u, writes.data(), 0, nullptr);

        VkPushConstantRange push{};
        push.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
        push.offset = 0;
        push.size = sizeof(Push);
        VkPipelineLayoutCreateInfo pipelineLayoutInfo{
            VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
        pipelineLayoutInfo.setLayoutCount = 1;
        pipelineLayoutInfo.pSetLayouts = &descriptorLayout_;
        pipelineLayoutInfo.pushConstantRangeCount = 1;
        pipelineLayoutInfo.pPushConstantRanges = &push;
        requireVk(vkCreatePipelineLayout(device_, &pipelineLayoutInfo, nullptr, &pipelineLayout_),
            "vkCreatePipelineLayout");
    }

    void createPipelines(std::vector<uint32_t> const& spirv) {
        VkShaderModuleCreateInfo shaderInfo{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        shaderInfo.codeSize = spirv.size() * sizeof(uint32_t);
        shaderInfo.pCode = spirv.data();
        VkShaderModule shader = VK_NULL_HANDLE;
        requireVk(vkCreateShaderModule(device_, &shaderInfo, nullptr, &shader),
            "vkCreateShaderModule");
        for (uint32_t mode = 0; mode < pipelines_.size(); ++mode) {
            if (surfaceCacheOnly()) {
                if (mode < 16u || mode > 21u) continue;
            } else if (motionAwareTesseraOnly()) {
                if (mode < 22u || mode > 25u) continue;
            } else if (mode >= 16u) {
                continue;
            }
            VkSpecializationMapEntry entry{0, 0, sizeof(uint32_t)};
            VkSpecializationInfo specialization{};
            specialization.mapEntryCount = 1;
            specialization.pMapEntries = &entry;
            specialization.dataSize = sizeof(mode);
            specialization.pData = &mode;
            VkPipelineShaderStageCreateInfo stage{
                VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO};
            stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
            stage.module = shader;
            stage.pName = "main";
            stage.pSpecializationInfo = &specialization;
            VkComputePipelineCreateInfo pipelineInfo{
                VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
            pipelineInfo.stage = stage;
            pipelineInfo.layout = pipelineLayout_;
            requireVk(vkCreateComputePipelines(device_, VK_NULL_HANDLE, 1, &pipelineInfo,
                nullptr, &pipelines_[mode]), "vkCreateComputePipelines");
        }
        vkDestroyShaderModule(device_, shader, nullptr);
    }

    void destroyAttachment(ImageResource& resource) {
        if (resource.view) vkDestroyImageView(device_, resource.view, nullptr);
        if (resource.image) vkDestroyImage(device_, resource.image, nullptr);
        if (resource.memory) vkFreeMemory(device_, resource.memory, nullptr);
        resource = {};
    }

    void createAttachment(ImageResource& resource, VkFormat format,
            VkImageUsageFlags usage, VkImageAspectFlags aspect) {
        resource.format = format;
        resource.extent = {rasterWidth_, rasterHeight_, 1};
        VkImageCreateInfo imageInfo{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
        imageInfo.imageType = VK_IMAGE_TYPE_2D;
        imageInfo.format = format;
        imageInfo.extent = resource.extent;
        imageInfo.mipLevels = 1;
        imageInfo.arrayLayers = 1;
        imageInfo.samples = VK_SAMPLE_COUNT_1_BIT;
        imageInfo.tiling = VK_IMAGE_TILING_OPTIMAL;
        imageInfo.usage = usage;
        imageInfo.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
        imageInfo.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
        requireVk(vkCreateImage(device_, &imageInfo, nullptr, &resource.image),
            "vkCreateImage.raster_attachment");
        VkMemoryRequirements requirements{};
        vkGetImageMemoryRequirements(device_, resource.image, &requirements);
        VkMemoryAllocateInfo allocation{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        allocation.allocationSize = requirements.size;
        allocation.memoryTypeIndex = findMemoryType(memoryProperties_, requirements.memoryTypeBits,
            VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        requireVk(vkAllocateMemory(device_, &allocation, nullptr, &resource.memory),
            "vkAllocateMemory.raster_attachment");
        requireVk(vkBindImageMemory(device_, resource.image, resource.memory, 0),
            "vkBindImageMemory.raster_attachment");
        VkImageViewCreateInfo viewInfo{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
        viewInfo.image = resource.image;
        viewInfo.viewType = VK_IMAGE_VIEW_TYPE_2D;
        viewInfo.format = format;
        viewInfo.subresourceRange.aspectMask = aspect;
        viewInfo.subresourceRange.levelCount = 1;
        viewInfo.subresourceRange.layerCount = 1;
        requireVk(vkCreateImageView(device_, &viewInfo, nullptr, &resource.view),
            "vkCreateImageView.raster_attachment");
    }

    void createRasterResources(std::vector<uint32_t> const& vertexSpirv,
            std::vector<uint32_t> const& fragmentSpirv) {
        createAttachment(rasterColor_, VK_FORMAT_R8G8B8A8_UNORM,
            VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
            VK_IMAGE_ASPECT_COLOR_BIT);
        createAttachment(rasterDepth_, VK_FORMAT_D32_SFLOAT,
            VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT, VK_IMAGE_ASPECT_DEPTH_BIT);

        std::array<VkAttachmentDescription, 2> attachments{};
        attachments[0].format = rasterColor_.format;
        attachments[0].samples = VK_SAMPLE_COUNT_1_BIT;
        attachments[0].loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
        attachments[0].storeOp = VK_ATTACHMENT_STORE_OP_STORE;
        attachments[0].stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
        attachments[0].stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
        attachments[0].initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
        attachments[0].finalLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
        attachments[1].format = rasterDepth_.format;
        attachments[1].samples = VK_SAMPLE_COUNT_1_BIT;
        attachments[1].loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
        attachments[1].storeOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
        attachments[1].stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
        attachments[1].stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
        attachments[1].initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
        attachments[1].finalLayout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
        VkAttachmentReference colorReference{0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
        VkAttachmentReference depthReference{1,
            VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL};
        VkSubpassDescription subpass{};
        subpass.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS;
        subpass.colorAttachmentCount = 1;
        subpass.pColorAttachments = &colorReference;
        subpass.pDepthStencilAttachment = &depthReference;
        VkSubpassDependency dependency{};
        dependency.srcSubpass = VK_SUBPASS_EXTERNAL;
        dependency.dstSubpass = 0;
        dependency.srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT
            | VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT;
        dependency.dstStageMask = dependency.srcStageMask;
        dependency.dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT
            | VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
        VkRenderPassCreateInfo renderPassInfo{VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO};
        renderPassInfo.attachmentCount = uint32_t(attachments.size());
        renderPassInfo.pAttachments = attachments.data();
        renderPassInfo.subpassCount = 1;
        renderPassInfo.pSubpasses = &subpass;
        renderPassInfo.dependencyCount = 1;
        renderPassInfo.pDependencies = &dependency;
        requireVk(vkCreateRenderPass(device_, &renderPassInfo, nullptr, &rasterRenderPass_),
            "vkCreateRenderPass.oracle_raster");

        std::array<VkImageView, 2> views{{rasterColor_.view, rasterDepth_.view}};
        VkFramebufferCreateInfo framebufferInfo{VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO};
        framebufferInfo.renderPass = rasterRenderPass_;
        framebufferInfo.attachmentCount = uint32_t(views.size());
        framebufferInfo.pAttachments = views.data();
        framebufferInfo.width = rasterWidth_;
        framebufferInfo.height = rasterHeight_;
        framebufferInfo.layers = 1;
        requireVk(vkCreateFramebuffer(device_, &framebufferInfo, nullptr, &rasterFramebuffer_),
            "vkCreateFramebuffer.oracle_raster");

        VkPushConstantRange push{};
        push.stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
        push.size = sizeof(float);
        VkPipelineLayoutCreateInfo layoutInfo{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
        layoutInfo.pushConstantRangeCount = 1;
        layoutInfo.pPushConstantRanges = &push;
        requireVk(vkCreatePipelineLayout(device_, &layoutInfo, nullptr, &rasterPipelineLayout_),
            "vkCreatePipelineLayout.oracle_raster");

        auto createShader = [&](std::vector<uint32_t> const& spirv) {
            VkShaderModuleCreateInfo info{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
            info.codeSize = spirv.size() * sizeof(uint32_t);
            info.pCode = spirv.data();
            VkShaderModule shader = VK_NULL_HANDLE;
            requireVk(vkCreateShaderModule(device_, &info, nullptr, &shader),
                "vkCreateShaderModule.oracle_raster");
            return shader;
        };
        VkShaderModule vertex = createShader(vertexSpirv);
        VkShaderModule fragment = createShader(fragmentSpirv);
        auto createPipeline = [&](uint32_t index, uint32_t fragmentMode,
                bool earlyReject, bool twoSided) {
            VkSpecializationMapEntry mapEntry{0, 0, sizeof(uint32_t)};
            VkSpecializationInfo specialization{};
            specialization.mapEntryCount = 1;
            specialization.pMapEntries = &mapEntry;
            specialization.dataSize = sizeof(fragmentMode);
            specialization.pData = &fragmentMode;
            std::array<VkPipelineShaderStageCreateInfo, 2> stages{};
            stages[0].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
            stages[0].stage = VK_SHADER_STAGE_VERTEX_BIT;
            stages[0].module = vertex;
            stages[0].pName = "main";
            stages[1].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
            stages[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT;
            stages[1].module = fragment;
            stages[1].pName = "main";
            stages[1].pSpecializationInfo = &specialization;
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
            VkPipelineRasterizationStateCreateInfo rasterization{
                VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
            rasterization.polygonMode = VK_POLYGON_MODE_FILL;
            rasterization.cullMode = twoSided ? VK_CULL_MODE_NONE : VK_CULL_MODE_BACK_BIT;
            // A positive-height Vulkan viewport maps NDC Y into framebuffer-down Y and flips
            // the fullscreen triangle's apparent winding. CLOCKWISE keeps the intended face.
            rasterization.frontFace = VK_FRONT_FACE_CLOCKWISE;
            rasterization.lineWidth = 1.0f;
            VkPipelineMultisampleStateCreateInfo multisample{
                VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
            multisample.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;
            VkPipelineDepthStencilStateCreateInfo depth{
                VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO};
            depth.depthTestEnable = earlyReject ? VK_TRUE : VK_FALSE;
            depth.depthWriteEnable = VK_FALSE;
            depth.depthCompareOp = VK_COMPARE_OP_LESS;
            VkPipelineColorBlendAttachmentState blendAttachment{};
            blendAttachment.colorWriteMask = VK_COLOR_COMPONENT_R_BIT | VK_COLOR_COMPONENT_G_BIT
                | VK_COLOR_COMPONENT_B_BIT | VK_COLOR_COMPONENT_A_BIT;
            VkPipelineColorBlendStateCreateInfo blend{
                VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
            blend.attachmentCount = 1;
            blend.pAttachments = &blendAttachment;
            VkGraphicsPipelineCreateInfo pipelineInfo{
                VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
            pipelineInfo.stageCount = uint32_t(stages.size());
            pipelineInfo.pStages = stages.data();
            pipelineInfo.pVertexInputState = &vertexInput;
            pipelineInfo.pInputAssemblyState = &assembly;
            pipelineInfo.pViewportState = &viewportState;
            pipelineInfo.pRasterizationState = &rasterization;
            pipelineInfo.pMultisampleState = &multisample;
            pipelineInfo.pDepthStencilState = &depth;
            pipelineInfo.pColorBlendState = &blend;
            pipelineInfo.layout = rasterPipelineLayout_;
            pipelineInfo.renderPass = rasterRenderPass_;
            requireVk(vkCreateGraphicsPipelines(device_, VK_NULL_HANDLE, 1, &pipelineInfo,
                nullptr, &rasterPipelines_[index]), "vkCreateGraphicsPipelines.oracle_raster");
        };
        createPipeline(0, 0, false, false); // opaque, back-face culling.
        createPipeline(1, 1, false, false); // alpha-tested.
        createPipeline(2, 2, false, false); // PBR-like arithmetic.
        createPipeline(3, 0, true, false);  // fixed-function early depth reject.
        createPipeline(4, 0, false, true);  // opaque, two-sided.
        vkDestroyShaderModule(device_, fragment, nullptr);
        vkDestroyShaderModule(device_, vertex, nullptr);
    }

    double executeRaster(uint32_t pipelineIndex, uint32_t draws, float alphaCutoff,
            uint32_t seed) {
        (void) seed;
        requireVk(vkResetFences(device_, 1, &fence_), "vkResetFences.raster");
        requireVk(vkResetCommandBuffer(command_, 0), "vkResetCommandBuffer.raster");
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        requireVk(vkBeginCommandBuffer(command_, &begin), "vkBeginCommandBuffer.raster");
        vkCmdResetQueryPool(command_, queryPool_, 0, 2);
        vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, queryPool_, 0);
        std::array<VkClearValue, 2> clears{};
        clears[0].color = {{0.0f, 0.0f, 0.0f, 0.0f}};
        clears[1].depthStencil = {0.0f, 0};
        VkRenderPassBeginInfo renderBegin{VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO};
        renderBegin.renderPass = rasterRenderPass_;
        renderBegin.framebuffer = rasterFramebuffer_;
        renderBegin.renderArea.extent = {rasterWidth_, rasterHeight_};
        renderBegin.clearValueCount = uint32_t(clears.size());
        renderBegin.pClearValues = clears.data();
        vkCmdBeginRenderPass(command_, &renderBegin, VK_SUBPASS_CONTENTS_INLINE);
        if (draws > 0) {
            vkCmdBindPipeline(command_, VK_PIPELINE_BIND_POINT_GRAPHICS,
                rasterPipelines_[pipelineIndex]);
            vkCmdPushConstants(command_, rasterPipelineLayout_, VK_SHADER_STAGE_FRAGMENT_BIT,
                0, sizeof(alphaCutoff), &alphaCutoff);
            for (uint32_t i = 0; i < draws; ++i) vkCmdDraw(command_, 3, 1, 0, 0);
        }
        vkCmdEndRenderPass(command_);
        vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, queryPool_, 1);
        requireVk(vkEndCommandBuffer(command_), "vkEndCommandBuffer.raster");
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &command_;
        requireVk(vkQueueSubmit(queue_, 1, &submit, fence_), "vkQueueSubmit.raster");
        requireVk(vkWaitForFences(device_, 1, &fence_, VK_TRUE, UINT64_MAX),
            "vkWaitForFences.raster");
        uint64_t timestamps[2]{};
        requireVk(vkGetQueryPoolResults(device_, queryPool_, 0, 2, sizeof(timestamps), timestamps,
            sizeof(uint64_t), VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT),
            "vkGetQueryPoolResults.raster");
        uint64_t delta = timestamps[1] - timestamps[0];
        if (timestampValidBits_ < 64) {
            uint64_t mask = (uint64_t(1) << timestampValidBits_) - 1u;
            delta &= mask;
        }
        return double(delta) * double(properties_.limits.timestampPeriod) / 1.0e6;
    }

    // A single timed batch: optional dirty preparation, one storage barrier, CURRENT resolve.
    // No GPU-idle gap between preparation and resolve. Initial population is separately measured.
    double executeSurface(uint32_t surfaceCount, uint32_t dirtyCount, bool scattered,
            uint32_t seed, uint32_t mode, bool initialize = false, bool skipUpdate = false) {
        requireVk(vkResetFences(device_, 1, &fence_), "surface.resetFence");
        requireVk(vkResetCommandBuffer(command_, 0), "surface.resetCommand");
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        requireVk(vkBeginCommandBuffer(command_, &begin), "surface.begin");
        vkCmdResetQueryPool(command_, queryPool_, 0, 2);
        vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, queryPool_, 0);
        VkMemoryBarrier memory{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        memory.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
        memory.dstAccessMask = VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT;
        auto barrier = [&]() {
            vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 1, &memory, 0, nullptr, 0, nullptr);
        };
        barrier(); // carry the persistent cache across submissions, not across a screen history.
        vkCmdBindDescriptorSets(command_, VK_PIPELINE_BIND_POINT_COMPUTE, pipelineLayout_,
            0, 1, &descriptorSet_, 0, nullptr);
        char const* layout = std::getenv("SOLUM_SURFACE_LAYOUT");
        bool tile = layout && std::string(layout) == "TILE_LOCAL";
        Push push{surfaceCount, dirtyCount, (scattered ? 1u : 0u) | (tile ? 2u : 0u)
            | (initialize ? 256u : 0u), seed};
        vkCmdPushConstants(command_, pipelineLayout_, VK_SHADER_STAGE_COMPUTE_BIT,
            0, sizeof(push), &push);
        if (initialize || ((mode == 18u || mode == 19u || mode == 21u) && dirtyCount && !skipUpdate)) {
            vkCmdBindPipeline(command_, VK_PIPELINE_BIND_POINT_COMPUTE, pipelines_[17]);
            vkCmdDispatch(command_, ((initialize ? surfaceCount : dirtyCount) + 63u) / 64u, 1, 1);
            barrier();
        }
        if (!initialize) {
            vkCmdBindPipeline(command_, VK_PIPELINE_BIND_POINT_COMPUTE, pipelines_[mode]);
            vkCmdDispatch(command_, 4096, 1, 1); // 262,144 CURRENT visible sample requests.
        }
        vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, queryPool_, 1);
        VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        host.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
        host.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
            VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &host, 0, nullptr, 0, nullptr);
        requireVk(vkEndCommandBuffer(command_), "surface.end");
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &command_;
        requireVk(vkQueueSubmit(queue_, 1, &submit, fence_), "surface.submit");
        requireVk(vkWaitForFences(device_, 1, &fence_, VK_TRUE, UINT64_MAX), "surface.wait");
        uint64_t times[2]{};
        requireVk(vkGetQueryPoolResults(device_, queryPool_, 0, 2, sizeof(times), times,
            sizeof(uint64_t), VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT), "surface.timestamps");
        uint64_t ticks = times[1] - times[0];
        if (timestampValidBits_ < 64) ticks &= (uint64_t(1) << timestampValidBits_) - 1;
        return double(ticks) * properties_.limits.timestampPeriod / 1e6;
    }

    struct SurfaceQuality {
        uint32_t bitMismatches = 0;
        uint32_t nonfinite = 0;
        uint32_t fallbackSamples = 0;
        double maximumError = 0;
    };

    SurfaceQuality checkSurface() {
        SurfaceQuality result;
        void* mapped = nullptr;
        requireVk(vkMapMemory(device_, bufferMemory_, 0, bufferBytes_, 0, &mapped), "surface.map");
        auto const* words = static_cast<uint32_t const*>(mapped);
        for (uint32_t i = 0; i < 262144; ++i) {
            result.fallbackSamples += words[4194304 + i*4 + 3] != 0;
            for (uint32_t c = 0; c < 3; ++c) {
                uint32_t a = words[3145728 + i*4 + c], b = words[4194304 + i*4 + c];
                if (a != b) ++result.bitMismatches;
                float af, bf;
                std::memcpy(&af, &a, sizeof(af)); std::memcpy(&bf, &b, sizeof(bf));
                if (!std::isfinite(af) || !std::isfinite(bf)) ++result.nonfinite;
                else result.maximumError = std::max(result.maximumError, double(std::abs(af-bf)));
            }
        }
        vkUnmapMemory(device_, bufferMemory_);
        return result;
    }

    std::vector<GpuTest> runSurfaceCache() {
        char const* layout = std::getenv("SOLUM_SURFACE_LAYOUT");
        bool tile = layout && std::string(layout) == "TILE_LOCAL";
        uint32_t candidateMode = tile ? 20u : (layout && std::string(layout) == "TEXEL" ? 21u
            : (layout && std::string(layout) == "VEC4" ? 19u : 18u));
        std::ostringstream rows;
        rows << std::setprecision(10) << '[';
        bool comma = false;
        uint32_t failedQualityCases = 0;
        for (uint32_t reuse : {1u, 4u, 16u}) {
            uint32_t surfaces = 262144u / reuse;
            for (uint32_t dirtySixteenths : {0u, 1u, 4u, 16u}) {
                uint32_t dirty = surfaces * dirtySixteenths / 16u;
                for (bool scattered : {false, true}) {
                    std::vector<double> source, candidate, deltas, initial;
                    std::ostringstream pairs;
                    pairs << std::setprecision(10) << '[';
                    for (uint32_t round = 0; round < 14; ++round) {
                        double bake = tile ? 0.0 : executeSurface(surfaces, dirty, scattered, round, 17, true);
                        double pair[2]{};
                        // Reverse order every round; identical current view and world revisions.
                        for (uint32_t order = 0; order < 2; ++order) {
                            uint32_t choice = (round + order) & 1u;
                            pair[choice] = executeSurface(surfaces, dirty, scattered, round,
                                choice == 0 ? 16u : candidateMode);
                        }
                        if (round < 2) continue;
                        source.push_back(pair[0]); candidate.push_back(pair[1]);
                        deltas.push_back(pair[0] - pair[1]); initial.push_back(bake);
                        if (round > 2) pairs << ',';
                        pairs << '[' << pair[0] << ',' << pair[1] << ']';
                    }
                    pairs << ']';
                    SurfaceQuality q = checkSurface();
                    if (q.nonfinite || q.maximumError > 1e-6 || q.fallbackSamples) ++failedQualityCases;
                    // Force stale entries ONLY in the correctness test: must recompute CURRENT.
                    if (!tile) executeSurface(surfaces, dirty, scattered, 31, 17, true);
                    executeSurface(surfaces, dirty, scattered, 31, 16);
                    executeSurface(surfaces, dirty, scattered, 31, candidateMode, false, true);
                    SurfaceQuality missing = checkSurface();
                    uint32_t expectedFallback = tile ? 0u : dirty * reuse;
                    if (missing.nonfinite || missing.maximumError > 1e-6
                            || missing.fallbackSamples != expectedFallback) ++failedQualityCases;
                    if (comma) rows << ',';
                    comma = true;
                    rows << "{\"surfaceCount\":" << surfaces << ",\"visibleRequests\":262144"
                        << ",\"candidateMode\":" << candidateMode
                        << ",\"requestsPerSurface\":" << reuse << ",\"dirtySurfaceCount\":" << dirty
                        << ",\"cameraAddressing\":\"" << (scattered ? "SCATTERED" : "COHERENT") << "\""
                        << ",\"residentCacheBytes\":" << (tile ? 0 : uint64_t(surfaces)*48)
                        << ",\"dirtyWrittenBytes\":" << (tile ? 0 : uint64_t(dirty)*48)
                        << ",\"resolveReadBytesLogical\":" << (tile ? 0 : uint64_t(262144)*48)
                        << ",\"tileLocalSharing\":" << (tile ? "true" : "false")
                        << ",\"sourceLocalReplicaAddressing\":" << (tile ? "true" : "false")
                        << ",\"workgroupSharedAllocationBytes\":" << (tile ? 64*48 : 0)
                        << ",\"sourceMs\":" << distributionJson(distribution(source), "ms")
                        << ",\"candidateTotalMs\":" << distributionJson(distribution(candidate), "ms")
                        << ",\"pairedSavingMs\":" << distributionJson(distribution(deltas), "ms")
                        << ",\"initialBakeMs\":" << distributionJson(distribution(initial), "ms")
                        << ",\"rawPairs\":" << pairs.str()
                        << ",\"bitMismatchedRgbComponents\":" << q.bitMismatches
                        << ",\"maxRgbError\":" << q.maximumError
                        << ",\"nonfinite\":" << q.nonfinite
                        << ",\"ordinaryFallbackSamples\":" << q.fallbackSamples
                        << ",\"forcedStaleFallbackSamples\":" << missing.fallbackSamples
                        << ",\"forcedStaleExpected\":" << expectedFallback
                        << ",\"forcedStaleMaxRgbError\":" << missing.maximumError << '}';
                }
            }
        }
        rows << ']';
        surfaceProof_ = "{\"schema\":\"solum.surface_cache_cost/v1\","
            "\"fullScene\":false,\"productionMaterial\":false,\"screenHistory\":false,"
            "\"sourceUvReconstructionProven\":false,\"eligibleSceneMs\":null,"
            "\"candidateIncludesDirtyUpdateBarrierAndCurrentResolve\":true,"
            "\"initialPopulationCostAmortizedNotIncludedInSteadyPair\":true,"
            "\"fixtureCurrentShadowAndSpecular\":true,"
            "\"gpuReadbackTestedSamplesPerCase\":262144,\"failedQualityCases\":"
            + std::to_string(failedQualityCases) + ",\"cases\":" + rows.str() + '}';
        return {};
    }

    double execute(uint32_t mode, uint32_t groups, uint32_t inner,
            uint32_t dispatches, bool barriers, uint32_t seed) {
        requireVk(vkResetFences(device_, 1, &fence_), "vkResetFences");
        requireVk(vkResetCommandBuffer(command_, 0), "vkResetCommandBuffer");
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        requireVk(vkBeginCommandBuffer(command_, &begin), "vkBeginCommandBuffer");
        vkCmdResetQueryPool(command_, queryPool_, 0, 2);
        vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, queryPool_, 0);
        vkCmdBindPipeline(command_, VK_PIPELINE_BIND_POINT_COMPUTE, pipelines_[mode]);
        vkCmdBindDescriptorSets(command_, VK_PIPELINE_BIND_POINT_COMPUTE, pipelineLayout_, 0,
            1, &descriptorSet_, 0, nullptr);
        Push push{inner, (1u << 22) - 1u, 17u, seed};
        vkCmdPushConstants(command_, pipelineLayout_, VK_SHADER_STAGE_COMPUTE_BIT,
            0, sizeof(push), &push);
        for (uint32_t i = 0; i < dispatches; ++i) {
            vkCmdDispatch(command_, groups, 1, 1);
            if (barriers && i + 1 < dispatches) {
                VkMemoryBarrier barrier{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
                barrier.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
                barrier.dstAccessMask = VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT;
                vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                    VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 1, &barrier,
                    0, nullptr, 0, nullptr);
            }
        }
        vkCmdWriteTimestamp(command_, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, queryPool_, 1);
        requireVk(vkEndCommandBuffer(command_), "vkEndCommandBuffer");
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &command_;
        requireVk(vkQueueSubmit(queue_, 1, &submit, fence_), "vkQueueSubmit");
        requireVk(vkWaitForFences(device_, 1, &fence_, VK_TRUE, UINT64_MAX), "vkWaitForFences");
        uint64_t timestamps[2]{};
        requireVk(vkGetQueryPoolResults(device_, queryPool_, 0, 2, sizeof(timestamps), timestamps,
            sizeof(uint64_t), VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT),
            "vkGetQueryPoolResults");
        uint64_t delta = timestamps[1] - timestamps[0];
        if (timestampValidBits_ < 64) {
            uint64_t mask = (uint64_t(1) << timestampValidBits_) - 1u;
            delta = (timestamps[1] - timestamps[0]) & mask;
        }
        return double(delta) * double(properties_.limits.timestampPeriod) / 1.0e6;
    }

    GpuTest runTest(std::string id, uint32_t mode, uint32_t groups, uint32_t inner,
            uint32_t dispatches, bool barriers, uint64_t operations) {
        for (uint32_t i = 0; i < 3; ++i) execute(mode, groups, inner, dispatches,
            barriers, 0x12340000u + i);
        std::vector<double> samples;
        for (uint32_t i = 0; i < 13; ++i) {
            samples.push_back(execute(mode, groups, inner, dispatches,
                barriers, 0x45670000u + i));
        }
        return {std::move(id), operations, groups, inner, dispatches,
            barriers ? dispatches - 1u : 0u, distribution(std::move(samples))};
    }

    std::vector<GpuTest> runInterleavedTextureTests() {
        struct Spec { char const* id; uint32_t mode; };
        constexpr std::array<Spec, 8> specs{{
            {"GPU_TEX2D_R8_NEAREST_INTERLEAVED", 5},
            {"GPU_TEX2D_R8_LINEAR_INTERLEAVED", 6},
            {"GPU_TEX2D_R16F_NEAREST_INTERLEAVED", 7},
            {"GPU_TEX2D_R16F_LINEAR_INTERLEAVED", 8},
            {"GPU_TEX2D_RG16F_NEAREST_INTERLEAVED", 9},
            {"GPU_TEX2D_RG16F_LINEAR_INTERLEAVED", 10},
            {"GPU_TEX3D_R8_NEAREST_INTERLEAVED", 11},
            {"GPU_TEX3D_R8_TRILINEAR_INTERLEAVED", 12}}};
        constexpr uint32_t groups = 4096;
        constexpr uint32_t inner = 16;
        constexpr uint64_t operations = uint64_t(groups) * 64u * inner;
        for (uint32_t warmup = 0; warmup < 2; ++warmup) {
            for (uint32_t i = 0; i < specs.size(); ++i) {
                execute(specs[i].mode, groups, inner, 1, false,
                    0x789a0000u + warmup * uint32_t(specs.size()) + i);
            }
        }
        std::array<std::vector<double>, 8> samples;
        // Two complete cyclic Latin schedules: every variant occupies every temporal slot twice.
        for (uint32_t round = 0; round < 16; ++round) {
            for (uint32_t slot = 0; slot < specs.size(); ++slot) {
                uint32_t candidate = (round + slot) % uint32_t(specs.size());
                samples[candidate].push_back(execute(specs[candidate].mode,
                    groups, inner, 1, false, 0x9abc0000u + round * 8u + slot));
            }
        }
        std::vector<GpuTest> tests;
        for (uint32_t i = 0; i < specs.size(); ++i) {
            tests.push_back({specs[i].id, operations, groups, inner, 1, 0,
                distribution(std::move(samples[i]))});
        }
        return tests;
    }

    std::vector<GpuTest> runVolumeSlices() {
        constexpr uint32_t groups = 4096, inner = 16;
        // No unrelated CPU/raster/texture catalog. Adjacent alternating AB/BA pairs.
        for (uint32_t i = 0; i < 8; ++i) execute(13 + (i & 1), groups, inner, 1, false, 1);
        std::array<std::vector<double>, 2> samples;
        std::ostringstream pairs;
        pairs << std::setprecision(9) << '[';
        for (uint32_t round = 0; round < 24; ++round) {
            double pair[2]{};
            for (uint32_t slot = 0; slot < 2; ++slot) {
                uint32_t variant = (round + slot) & 1;
                pair[variant] = execute(13 + variant, groups, inner, 1, false, 1);
                samples[variant].push_back(pair[variant]);
            }
            if (round) pairs << ',';
            pairs << '[' << pair[0] << ',' << pair[1] << ']';
        }
        pairs << ']';
        execute(15, groups, inner, 1, false, 1);
        // Queue fence completed. Make compute writes available to host before coherent readback.
        requireVk(vkResetCommandBuffer(command_, 0), "volume_validation.reset");
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        requireVk(vkBeginCommandBuffer(command_, &begin), "volume_validation.begin");
        VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        host.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
        host.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(command_, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
            VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &host, 0, nullptr, 0, nullptr);
        requireVk(vkEndCommandBuffer(command_), "volume_validation.end");
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1; submit.pCommandBuffers = &command_;
        requireVk(vkQueueSubmit(queue_, 1, &submit, VK_NULL_HANDLE), "volume_validation.submit");
        requireVk(vkQueueWaitIdle(queue_), "volume_validation.wait");
        void* mapped = nullptr;
        requireVk(vkMapMemory(device_, bufferMemory_, 0, bufferBytes_, 0, &mapped),
            "volume_validation.map");
        float const* errors = static_cast<float const*>(mapped);
        double maximum = 0, mean = 0;
        uint32_t nonfinite = 0;
        for (uint32_t i = 0; i < groups * 64u; ++i) {
            if (!std::isfinite(errors[i])) { ++nonfinite; continue; }
            maximum = std::max(maximum, double(errors[i])); mean += errors[i];
        }
        vkUnmapMemory(device_, bufferMemory_);
        std::ostringstream quality;
        quality << std::setprecision(10)
            << "{\"sameLod\":0,\"sameUploadedBaseBytes\":true,\"nonfinite\":" << nonfinite
            << ",\"maxSampleError\":" << maximum
            << ",\"meanPerInvocationMaxError\":" << mean / (groups * 64u)
            << ",\"sampleObservations\":" << uint64_t(groups) * 64u * inner
            << ",\"rawSourceCandidateMs\":" << pairs.str() << '}';
        volumeProof_ = quality.str();
        return {{"VOLUME_NATIVE_3D_LINEAR_LOD0", uint64_t(groups)*64u*inner,
                    groups, inner, 1, 0, distribution(samples[0])},
                {"VOLUME_TWO_2D_SLICES_LINEAR_LOD0", uint64_t(groups)*64u*inner,
                    groups, inner, 1, 0, distribution(samples[1])}};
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
    VkBuffer buffer_ = VK_NULL_HANDLE;
    VkBufferView surfaceBufferView_ = VK_NULL_HANDLE;
    VkDeviceMemory bufferMemory_ = VK_NULL_HANDLE;
    VkDeviceSize bufferBytes_ = 0;
    std::array<ImageResource, 5> images_{};
    std::array<VkSampler, 3> samplers_{};
    VkDescriptorSetLayout descriptorLayout_ = VK_NULL_HANDLE;
    VkDescriptorPool descriptorPool_ = VK_NULL_HANDLE;
    VkDescriptorSet descriptorSet_ = VK_NULL_HANDLE;
    VkPipelineLayout pipelineLayout_ = VK_NULL_HANDLE;
    std::array<VkPipeline, 26> pipelines_{};
    std::string volumeProof_ = "null";
    std::string surfaceProof_ = "null";
    static constexpr uint32_t rasterWidth_ = 540;
    static constexpr uint32_t rasterHeight_ = 1176;
    ImageResource rasterColor_{};
    ImageResource rasterDepth_{};
    VkRenderPass rasterRenderPass_ = VK_NULL_HANDLE;
    VkFramebuffer rasterFramebuffer_ = VK_NULL_HANDLE;
    VkPipelineLayout rasterPipelineLayout_ = VK_NULL_HANDLE;
    std::array<VkPipeline, 5> rasterPipelines_{};
    VkQueryPool queryPool_ = VK_NULL_HANDLE;
    VkFence fence_ = VK_NULL_HANDLE;
};

std::vector<RasterTest> VulkanOracle::runRaster() {
    struct Spec {
        char const* id;
        uint32_t pipeline;
        uint32_t draws;
        float alphaCutoff;
        bool earlyReject;
    };
    constexpr std::array<Spec, 12> specs{{
        {"GPU_RASTER_RENDERPASS_CLEAR_STORE", 0, 0, 0.0f, false},
        {"GPU_RASTER_OPAQUE_X1", 0, 1, 0.0f, false},
        {"GPU_RASTER_MASK_ACCEPT_X1", 1, 1, 0.0f, false},
        {"GPU_RASTER_MASK_50_PERCENT_X1", 1, 1, 0.5f, false},
        {"GPU_RASTER_MASK_DISCARD_X1", 1, 1, 1.0f, false},
        {"GPU_RASTER_OPAQUE_OVERDRAW_X2", 0, 2, 0.0f, false},
        {"GPU_RASTER_OPAQUE_OVERDRAW_X4", 0, 4, 0.0f, false},
        {"GPU_RASTER_OPAQUE_OVERDRAW_X8", 0, 8, 0.0f, false},
        {"GPU_RASTER_EARLY_DEPTH_REJECT_X1", 3, 1, 0.0f, true},
        {"GPU_RASTER_EARLY_DEPTH_REJECT_X4", 3, 4, 0.0f, true},
        {"GPU_RASTER_TWO_SIDED_X1", 4, 1, 0.0f, false},
        {"GPU_RASTER_PBR_LIKE_X1", 2, 1, 0.0f, false}}};
    for (uint32_t warmup = 0; warmup < 2; ++warmup) {
        for (uint32_t i = 0; i < specs.size(); ++i) {
            executeRaster(specs[i].pipeline, specs[i].draws, specs[i].alphaCutoff,
                0xabcd0000u + warmup * uint32_t(specs.size()) + i);
        }
    }
    std::array<std::vector<double>, 12> samples;
    // One complete cyclic schedule: every variant occupies every temporal slot once.
    for (uint32_t round = 0; round < specs.size(); ++round) {
        for (uint32_t slot = 0; slot < specs.size(); ++slot) {
            uint32_t candidate = (round + slot) % uint32_t(specs.size());
            samples[candidate].push_back(executeRaster(specs[candidate].pipeline,
                specs[candidate].draws, specs[candidate].alphaCutoff,
                0xcdef0000u + round * uint32_t(specs.size()) + slot));
        }
    }
    std::vector<RasterTest> tests;
    uint64_t pixels = uint64_t(rasterWidth_) * rasterHeight_;
    for (uint32_t i = 0; i < specs.size(); ++i) {
        tests.push_back({specs[i].id, specs[i].draws, pixels * specs[i].draws,
            specs[i].alphaCutoff, specs[i].earlyReject,
            distribution(std::move(samples[i]))});
    }
    return tests;
}

std::string runOracle(std::string const& shaderPath, std::string const& rasterVertexPath,
        std::string const& rasterFragmentPath) {
    std::vector<CpuTest> cpu = (volumeSlicesOnly() || surfaceCacheOnly() || lateLightingOnly()
        || fragmentDensityOnly() || motionAwareTesseraOnly() || capabilitiesOnly())
        ? std::vector<CpuTest>{} : runCpuTests();
    VulkanOracle gpu(shaderPath, rasterVertexPath, rasterFragmentPath);
    std::vector<GpuTest> gpuTests = gpu.run();
    std::vector<RasterTest> rasterTests = (volumeSlicesOnly() || surfaceCacheOnly()
        || lateLightingOnly() || fragmentDensityOnly() || motionAwareTesseraOnly()
        || capabilitiesOnly())
        ? std::vector<RasterTest>{} : gpu.runRaster();

    std::ostringstream out;
    out << std::fixed << std::setprecision(6)
        << "{\n  \"schema\": \"solum.termux_hardware_oracle/v1\",\n"
        << "  \"status\": \"PASS\",\n"
        << "  \"device\": {\"name\":\"" << escapeJson(gpu.deviceName())
        << "\",\"physicalMali\":"
        << (gpu.deviceName().find("Mali") != std::string::npos ? "true" : "false") << "},\n"
        << "  \"timestamp\": {\"periodNs\":" << gpu.timestampPeriod()
        << ",\"validBits\":" << gpu.timestampValidBits()
        << ",\"queueFamily\":" << gpu.queueFamily() << "},\n"
        << "  \"storageBufferBytes\":" << gpu.bufferBytes() << ",\n"
        << "  \"volumeSliceProof\":" << gpu.volumeProofJson() << ",\n"
        << "  \"surfaceCacheProof\":" << gpu.surfaceProofJson() << ",\n"
        << "  \"lateLightingProof\":" << gpu.lateProofJson() << ",\n"
        << "  \"fragmentDensityProof\":" << gpu.fdmProofJson() << ",\n"
        << "  \"motionAwareTesseraProof\":" << gpu.tesseraProofJson() << ",\n"
        << "  \"capabilities\":" << gpu.capabilitiesJson() << ",\n"
        << "  \"cpuTests\": [\n";
    for (size_t i = 0; i < cpu.size(); ++i) {
        if (i) out << ",\n";
        out << "    {\"testId\":\"" << cpu[i].id << "\",\"operations\":"
            << cpu[i].operations << ",\"timing\":"
            << distributionJson(cpu[i].nanosPerOperation, "ns_per_operation") << '}';
    }
    out << "\n  ],\n  \"gpuTests\": [\n";
    for (size_t i = 0; i < gpuTests.size(); ++i) {
        if (i) out << ",\n";
        GpuTest const& test = gpuTests[i];
        out << "    {\"testId\":\"" << test.id << "\",\"operations\":"
            << test.operations << ",\"groups\":" << test.groups
            << ",\"inner\":" << test.inner
            << ",\"dispatches\":" << test.dispatches
            << ",\"barriers\":" << test.barriers
            << ",\"timing\":" << distributionJson(test.milliseconds, "ms") << '}';
    }
    out << "\n  ],\n  \"rasterExtent\": {\"width\":" << gpu.rasterWidth()
        << ",\"height\":" << gpu.rasterHeight() << "},\n"
        << "  \"rasterTests\": [\n";
    for (size_t i = 0; i < rasterTests.size(); ++i) {
        if (i) out << ",\n";
        RasterTest const& test = rasterTests[i];
        out << "    {\"testId\":\"" << test.id << "\",\"draws\":" << test.draws
            << ",\"nominalFragments\":" << test.nominalFragments
            << ",\"alphaCutoff\":" << test.alphaCutoff
            << ",\"earlyDepthReject\":" << (test.earlyDepthReject ? "true" : "false")
            << ",\"timing\":" << distributionJson(test.milliseconds, "ms") << '}';
    }
    out << "\n  ]\n}\n";
    return out.str();
}

} // namespace

extern "C" JNIEXPORT jstring JNICALL
Java_com_solum_oracle_SolumHardwareOracle_runOracleJson(
        JNIEnv* env, jclass, jstring shaderPath, jstring rasterVertexPath,
        jstring rasterFragmentPath) {
    try {
        auto readString = [&](jstring value) {
            char const* chars = env->GetStringUTFChars(value, nullptr);
            std::string result(chars ? chars : "");
            if (chars) env->ReleaseStringUTFChars(value, chars);
            return result;
        };
        std::string result = runOracle(readString(shaderPath), readString(rasterVertexPath),
            readString(rasterFragmentPath));
        return env->NewStringUTF(result.c_str());
    } catch (std::exception const& error) {
        std::string failed = std::string("{\"schema\":\"solum.termux_hardware_oracle/v1\","
            "\"status\":\"FAIL\",\"error\":\"") + escapeJson(error.what()) + "\"}";
        return env->NewStringUTF(failed.c_str());
    }
}
