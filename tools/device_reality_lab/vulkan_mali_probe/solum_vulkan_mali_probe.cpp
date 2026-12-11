#include <jni.h>
#include <vulkan/vulkan.h>

#include <algorithm>
#include <cstdint>
#include <iomanip>
#include <sstream>
#include <string>
#include <vector>

namespace {

std::string escapeJson(char const* value) {
    std::ostringstream out;
    for (unsigned char c : std::string(value ? value : "")) {
        switch (c) {
            case '\"': out << "\\\""; break;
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

char const* deviceTypeName(VkPhysicalDeviceType type) {
    switch (type) {
        case VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU: return "INTEGRATED_GPU";
        case VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU: return "DISCRETE_GPU";
        case VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU: return "VIRTUAL_GPU";
        case VK_PHYSICAL_DEVICE_TYPE_CPU: return "CPU";
        default: return "OTHER";
    }
}

char const* counterUnitName(VkPerformanceCounterUnitKHR unit) {
    switch (unit) {
        case VK_PERFORMANCE_COUNTER_UNIT_GENERIC_KHR: return "GENERIC";
        case VK_PERFORMANCE_COUNTER_UNIT_PERCENTAGE_KHR: return "PERCENTAGE";
        case VK_PERFORMANCE_COUNTER_UNIT_NANOSECONDS_KHR: return "NANOSECONDS";
        case VK_PERFORMANCE_COUNTER_UNIT_BYTES_KHR: return "BYTES";
        case VK_PERFORMANCE_COUNTER_UNIT_BYTES_PER_SECOND_KHR: return "BYTES_PER_SECOND";
        case VK_PERFORMANCE_COUNTER_UNIT_KELVIN_KHR: return "KELVIN";
        case VK_PERFORMANCE_COUNTER_UNIT_WATTS_KHR: return "WATTS";
        case VK_PERFORMANCE_COUNTER_UNIT_VOLTS_KHR: return "VOLTS";
        case VK_PERFORMANCE_COUNTER_UNIT_AMPS_KHR: return "AMPS";
        case VK_PERFORMANCE_COUNTER_UNIT_HERTZ_KHR: return "HERTZ";
        case VK_PERFORMANCE_COUNTER_UNIT_CYCLES_KHR: return "CYCLES";
        default: return "UNKNOWN";
    }
}

char const* counterScopeName(VkPerformanceCounterScopeKHR scope) {
    switch (scope) {
        case VK_PERFORMANCE_COUNTER_SCOPE_COMMAND_BUFFER_KHR: return "COMMAND_BUFFER";
        case VK_PERFORMANCE_COUNTER_SCOPE_RENDER_PASS_KHR: return "RENDER_PASS";
        case VK_PERFORMANCE_COUNTER_SCOPE_COMMAND_KHR: return "COMMAND";
        default: return "UNKNOWN";
    }
}

bool hasExtension(std::vector<VkExtensionProperties> const& extensions, char const* name) {
    return std::any_of(extensions.begin(), extensions.end(), [name](auto const& value) {
        return std::string(value.extensionName) == name;
    });
}

std::string query() {
    VkApplicationInfo application{
        VK_STRUCTURE_TYPE_APPLICATION_INFO, nullptr, "SOLUM Mali Probe", 1,
        "SOLUM", 1, VK_API_VERSION_1_1
    };
    VkInstanceCreateInfo createInfo{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    createInfo.pApplicationInfo = &application;
    VkInstance instance = VK_NULL_HANDLE;
    VkResult result = vkCreateInstance(&createInfo, nullptr, &instance);
    if (result != VK_SUCCESS) {
        return "{\"schema\":\"solum.vulkan_mali_probe/v1\",\"status\":\"CREATE_INSTANCE_FAILED\",\"vkResult\":"
            + std::to_string(result) + "}";
    }

    uint32_t deviceCount = 0;
    result = vkEnumeratePhysicalDevices(instance, &deviceCount, nullptr);
    std::vector<VkPhysicalDevice> devices(deviceCount);
    if (result == VK_SUCCESS && deviceCount > 0) {
        result = vkEnumeratePhysicalDevices(instance, &deviceCount, devices.data());
    }
    if (result != VK_SUCCESS || devices.empty()) {
        vkDestroyInstance(instance, nullptr);
        return "{\"schema\":\"solum.vulkan_mali_probe/v1\",\"status\":\"NO_DEVICE\",\"vkResult\":"
            + std::to_string(result) + "}";
    }

    VkPhysicalDevice physical = devices.front();
    VkPhysicalDeviceProperties properties{};
    for (VkPhysicalDevice candidate : devices) {
        VkPhysicalDeviceProperties candidateProperties{};
        vkGetPhysicalDeviceProperties(candidate, &candidateProperties);
        if (candidateProperties.deviceType != VK_PHYSICAL_DEVICE_TYPE_CPU) {
            physical = candidate;
            properties = candidateProperties;
            break;
        }
    }
    if (properties.apiVersion == 0) {
        vkGetPhysicalDeviceProperties(physical, &properties);
    }

    uint32_t extensionCount = 0;
    vkEnumerateDeviceExtensionProperties(physical, nullptr, &extensionCount, nullptr);
    std::vector<VkExtensionProperties> extensions(extensionCount);
    if (extensionCount) {
        vkEnumerateDeviceExtensionProperties(physical, nullptr, &extensionCount, extensions.data());
    }
    std::sort(extensions.begin(), extensions.end(), [](auto const& a, auto const& b) {
        return std::string(a.extensionName) < std::string(b.extensionName);
    });

    bool const hasFloat16Int8 = hasExtension(extensions,
            VK_KHR_SHADER_FLOAT16_INT8_EXTENSION_NAME);
    bool const hasFragmentDensityMap = hasExtension(extensions,
            VK_EXT_FRAGMENT_DENSITY_MAP_EXTENSION_NAME);
    bool const hasFragmentDensityMap2 = hasExtension(extensions,
            VK_EXT_FRAGMENT_DENSITY_MAP_2_EXTENSION_NAME);

    VkPhysicalDeviceFeatures2 features2{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
    VkPhysicalDeviceShaderFloat16Int8Features float16Int8{
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES};
    VkPhysicalDeviceFragmentDensityMapFeaturesEXT fragmentDensityFeatures{
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FRAGMENT_DENSITY_MAP_FEATURES_EXT};
    VkPhysicalDeviceFragmentDensityMap2FeaturesEXT fragmentDensity2Features{
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FRAGMENT_DENSITY_MAP_2_FEATURES_EXT};
    features2.pNext = &float16Int8;
    if (hasFragmentDensityMap) {
        float16Int8.pNext = &fragmentDensityFeatures;
        if (hasFragmentDensityMap2) {
            fragmentDensityFeatures.pNext = &fragmentDensity2Features;
        }
    }
    vkGetPhysicalDeviceFeatures2(physical, &features2);

    VkPhysicalDeviceProperties2 properties2{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2};
    VkPhysicalDeviceFragmentDensityMapPropertiesEXT fragmentDensityProperties{
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FRAGMENT_DENSITY_MAP_PROPERTIES_EXT};
    VkPhysicalDeviceFragmentDensityMap2PropertiesEXT fragmentDensity2Properties{
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FRAGMENT_DENSITY_MAP_2_PROPERTIES_EXT};
    if (hasFragmentDensityMap) {
        properties2.pNext = &fragmentDensityProperties;
        if (hasFragmentDensityMap2) {
            fragmentDensityProperties.pNext = &fragmentDensity2Properties;
        }
    }
    vkGetPhysicalDeviceProperties2(physical, &properties2);

    VkFormatProperties densityMapFormatProperties{};
    vkGetPhysicalDeviceFormatProperties(physical, VK_FORMAT_R8G8_UNORM,
            &densityMapFormatProperties);
    bool const densityMapFormatSupported =
            (densityMapFormatProperties.optimalTilingFeatures &
                    VK_FORMAT_FEATURE_FRAGMENT_DENSITY_MAP_BIT_EXT) != 0 ||
            (densityMapFormatProperties.linearTilingFeatures &
                    VK_FORMAT_FEATURE_FRAGMENT_DENSITY_MAP_BIT_EXT) != 0;

    VkPhysicalDeviceMemoryProperties memory{};
    vkGetPhysicalDeviceMemoryProperties(physical, &memory);
    bool lazyMemory = false;
    for (uint32_t i = 0; i < memory.memoryTypeCount; ++i) {
        lazyMemory |= (memory.memoryTypes[i].propertyFlags &
                VK_MEMORY_PROPERTY_LAZILY_ALLOCATED_BIT) != 0;
    }

    uint32_t queueCount = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &queueCount, nullptr);
    std::vector<VkQueueFamilyProperties> queues(queueCount);
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &queueCount, queues.data());

    std::ostringstream out;
    out << "{\n  \"schema\": \"solum.vulkan_mali_probe/v1\",\n"
        << "  \"status\": \"PASS\",\n"
        << "  \"deviceName\": \"" << escapeJson(properties.deviceName) << "\",\n"
        << "  \"deviceType\": \"" << deviceTypeName(properties.deviceType) << "\",\n"
        << "  \"vendorId\": " << properties.vendorID << ",\n"
        << "  \"deviceId\": " << properties.deviceID << ",\n"
        << "  \"apiVersion\": \"" << VK_VERSION_MAJOR(properties.apiVersion) << "."
        << VK_VERSION_MINOR(properties.apiVersion) << "."
        << VK_VERSION_PATCH(properties.apiVersion) << "\",\n"
        << "  \"limits\": {\"maxColorAttachments\": "
        << properties.limits.maxColorAttachments
        << ", \"maxFragmentInputComponents\": "
        << properties.limits.maxFragmentInputComponents << "},\n"
        << "  \"lazyMemoryType\": " << (lazyMemory ? "true" : "false") << ",\n"
        << "  \"capabilities\": {\n"
        << "    \"shaderFloat16Extension\": " << (hasFloat16Int8 ? "true" : "false") << ",\n"
        << "    \"shaderFloat16Feature\": " << (float16Int8.shaderFloat16 ? "true" : "false") << ",\n"
        << "    \"shaderInt8Feature\": " << (float16Int8.shaderInt8 ? "true" : "false") << ",\n"
        << "    \"fragmentDensityMapExtension\": " << (hasFragmentDensityMap ? "true" : "false") << ",\n"
        << "    \"fragmentDensityMapFeature\": " << (fragmentDensityFeatures.fragmentDensityMap ? "true" : "false") << ",\n"
        << "    \"fragmentDensityMapDynamic\": " << (fragmentDensityFeatures.fragmentDensityMapDynamic ? "true" : "false") << ",\n"
        << "    \"fragmentDensityMapNonSubsampledImages\": "
        << (fragmentDensityFeatures.fragmentDensityMapNonSubsampledImages ? "true" : "false") << ",\n"
        << "    \"fragmentDensityMap2Extension\": " << (hasFragmentDensityMap2 ? "true" : "false") << ",\n"
        << "    \"fragmentDensityMapDeferred\": " << (fragmentDensity2Features.fragmentDensityMapDeferred ? "true" : "false") << ",\n"
        << "    \"densityMapR8G8UnormFormatSupported\": " << (densityMapFormatSupported ? "true" : "false") << ",\n"
        << "    \"minFragmentDensityTexelSize\": {\"width\": "
        << fragmentDensityProperties.minFragmentDensityTexelSize.width
        << ", \"height\": " << fragmentDensityProperties.minFragmentDensityTexelSize.height << "},\n"
        << "    \"maxFragmentDensityTexelSize\": {\"width\": "
        << fragmentDensityProperties.maxFragmentDensityTexelSize.width
        << ", \"height\": " << fragmentDensityProperties.maxFragmentDensityTexelSize.height << "},\n"
        << "    \"fragmentDensityInvocations\": "
        << (fragmentDensityProperties.fragmentDensityInvocations ? "true" : "false") << ",\n"
        << "    \"subsampledLoads\": " << (fragmentDensity2Properties.subsampledLoads ? "true" : "false") << ",\n"
        << "    \"subsampledCoarseReconstructionEarlyAccess\": "
        << (fragmentDensity2Properties.subsampledCoarseReconstructionEarlyAccess ? "true" : "false") << ",\n"
        << "    \"maxSubsampledArrayLayers\": "
        << fragmentDensity2Properties.maxSubsampledArrayLayers << ",\n"
        << "    \"maxDescriptorSetSubsampledSamplers\": "
        << fragmentDensity2Properties.maxDescriptorSetSubsampledSamplers << "\n"
        << "  },\n"
        << "  \"relevantExtensions\": {\n";

    char const* relevant[] = {
        VK_KHR_PERFORMANCE_QUERY_EXTENSION_NAME,
        "VK_EXT_subpass_merge_feedback",
        "VK_KHR_dynamic_rendering_local_read",
        "VK_EXT_shader_tile_image",
        "VK_ARM_rasterization_order_attachment_access",
        "VK_EXT_rasterization_order_attachment_access",
        "VK_EXT_multisampled_render_to_single_sampled",
        "VK_KHR_fragment_shading_rate",
        VK_EXT_FRAGMENT_DENSITY_MAP_EXTENSION_NAME,
        VK_EXT_FRAGMENT_DENSITY_MAP_2_EXTENSION_NAME,
        VK_KHR_SHADER_FLOAT16_INT8_EXTENSION_NAME
    };
    for (size_t i = 0; i < std::size(relevant); ++i) {
        out << "    \"" << relevant[i] << "\": "
            << (hasExtension(extensions, relevant[i]) ? "true" : "false")
            << (i + 1 == std::size(relevant) ? "\n" : ",\n");
    }
    out << "  },\n  \"queueFamilies\": [";
    for (uint32_t i = 0; i < queueCount; ++i) {
        if (i) out << ',';
        out << "{\"index\":" << i << ",\"flags\":" << queues[i].queueFlags
            << ",\"count\":" << queues[i].queueCount << '}';
    }
    out << "],\n  \"performanceCounters\": [";

    auto enumerateCounters = reinterpret_cast<
        PFN_vkEnumeratePhysicalDeviceQueueFamilyPerformanceQueryCountersKHR>(
            vkGetInstanceProcAddr(instance,
                "vkEnumeratePhysicalDeviceQueueFamilyPerformanceQueryCountersKHR"));
    bool firstCounter = true;
    if (hasExtension(extensions, VK_KHR_PERFORMANCE_QUERY_EXTENSION_NAME) && enumerateCounters) {
        for (uint32_t family = 0; family < queueCount; ++family) {
            if ((queues[family].queueFlags & VK_QUEUE_GRAPHICS_BIT) == 0) continue;
            uint32_t count = 0;
            if (enumerateCounters(physical, family, &count, nullptr, nullptr) != VK_SUCCESS || !count) {
                continue;
            }
            std::vector<VkPerformanceCounterKHR> counters(count);
            std::vector<VkPerformanceCounterDescriptionKHR> descriptions(count);
            for (auto& counter : counters) counter.sType = VK_STRUCTURE_TYPE_PERFORMANCE_COUNTER_KHR;
            for (auto& description : descriptions) {
                description.sType = VK_STRUCTURE_TYPE_PERFORMANCE_COUNTER_DESCRIPTION_KHR;
            }
            if (enumerateCounters(physical, family, &count, counters.data(),
                    descriptions.data()) != VK_SUCCESS) continue;
            for (uint32_t i = 0; i < count; ++i) {
                if (!firstCounter) out << ',';
                firstCounter = false;
                out << "{\"queueFamily\":" << family
                    << ",\"name\":\"" << escapeJson(descriptions[i].name)
                    << "\",\"category\":\"" << escapeJson(descriptions[i].category)
                    << "\",\"description\":\"" << escapeJson(descriptions[i].description)
                    << "\",\"unit\":\"" << counterUnitName(counters[i].unit)
                    << "\",\"scope\":\"" << counterScopeName(counters[i].scope) << "\"}";
            }
        }
    }
    out << "],\n  \"allExtensions\": [";
    for (size_t i = 0; i < extensions.size(); ++i) {
        if (i) out << ',';
        out << '\"' << escapeJson(extensions[i].extensionName) << '\"';
    }
    out << "]\n}\n";
    vkDestroyInstance(instance, nullptr);
    return out.str();
}

} // namespace

extern "C" JNIEXPORT jstring JNICALL
Java_com_solum_probe_SolumVulkanMaliProbe_queryVulkanJson(JNIEnv* env, jclass) {
    std::string value = query();
    return env->NewStringUTF(value.c_str());
}
