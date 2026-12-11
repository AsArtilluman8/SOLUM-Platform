#pragma once
// Storage owned by a component and leased by its existing GpuProgrammes. No
// resource manager, new clock, particle evaluator, or backend fork.
#include "SolumVfxResourceData.h"
#include "SolumVfxSourceGpuResources.h"
#include "details/Engine.h"
#include <backend/platforms/VulkanPlatform.h>

namespace solum::vfx {
class GpuResourceArena final {
public:
    GpuResourceArena(filament::Engine& engine,std::vector<std::vector<ResourceDeclaration>> const& programmes,
            std::vector<uint32_t> const& owners)
            :mEngine(engine),mThread(std::this_thread::get_id()),mData(ResourceData::merge(programmes,owners)) {
        using namespace filament::backend;
        FILAMENT_CHECK_PRECONDITION(engine.getBackend()==Backend::VULKAN)<<"RESOURCE_ARENA_VULKAN_REQUIRED";
        // A declaration may describe an unsupported source mode, but it must
        // not be executed as a silently equivalent GPU-only view.
        for(auto const& d:mData.declarations) {
            ResourceDeclaration::need(d.semantics!=ResourceDeclaration::Semantics::UE51_CPU,"RESOURCE_CPU_EXECUTION_NOT_BOUND");
            ResourceDeclaration::need(d.sync==ResourceDeclaration::Sync::NONE,"RESOURCE_CPU_GPU_SYNC_NOT_BOUND");
        }
        auto* platform=static_cast<VulkanPlatform*>(filament::downcast(engine).getPlatform());
        FILAMENT_CHECK_PRECONDITION(platform&&platform->getPhysicalDevice()!=VK_NULL_HANDLE
                &&bluevk::vkGetPhysicalDeviceProperties)<<"RESOURCE_ARENA_DEVICE_LIMITS_UNAVAILABLE";
        VkPhysicalDeviceProperties properties{};
        bluevk::vkGetPhysicalDeviceProperties(platform->getPhysicalDevice(),&properties);
        auto const& limits=properties.limits;
        FILAMENT_CHECK_PRECONDITION(limits.maxPerStageDescriptorStorageBuffers>=5
                &&limits.maxDescriptorSetStorageBuffers>=5&&limits.maxStorageBufferRange>=bytes())
                <<"RESOURCE_ARENA_DEVICE_STORAGE_LIMIT";
        auto& d=driver();
        mBuffer=d.createBufferObject(bytes(),BufferObjectBinding::SHADER_STORAGE,BufferUsage::DYNAMIC);
        d.updateBufferObject(mBuffer,BufferDescriptor(mData.words.data(),bytes()),0);
        // mData retains this upload until the owner and all stage leases close.
        // No per-tick CPU mirror upload, particle copy or additional JNI work.
    }
    ~GpuResourceArena() {
        requireThread();
        if(mBuffer) {driver().finish();mEngine.flushAndWait();mEngine.pumpMessageQueues();driver().destroyBufferObject(mBuffer);}
    }
    GpuResourceArena(GpuResourceArena const&)=delete;
    GpuResourceArena& operator=(GpuResourceArena const&)=delete;
    SourceGpuBodyResources::Buffer buffer(filament::Engine& engine) const {
        requireThread();ResourceDeclaration::need(&engine==&mEngine,"RESOURCE_ARENA_FOREIGN_ENGINE");return mBuffer;
    }
    uint32_t bytes() const {return uint32_t(mData.words.size()*4);}
    std::array<uint32_t,32> mapping(std::vector<ResourceDeclaration> local,uint32_t emitterOwner) const {
        requireThread();ResourceDeclaration::need(emitterOwner>0&&emitterOwner<=24,"RESOURCE_COMPONENT_EMITTER_OWNER");
        for(auto& d:local) {
            ResourceDeclaration::need(d.owner==0,"RESOURCE_CACHE_RUNTIME_OWNER_FORBIDDEN");
            if(d.scope==ResourceDeclaration::Scope::EMITTER)d.owner=emitterOwner;
        }
        return mData.mapping(local);
    }
private:
    SourceGpuBodyResources::Driver& driver(){return filament::downcast(mEngine).getDriverApi();}
    void requireThread() const {
        FILAMENT_CHECK_PRECONDITION(mThread==std::this_thread::get_id())<<"RESOURCE_ARENA_OWNER_THREAD";
    }
    filament::Engine& mEngine;
    std::thread::id const mThread;
    ResourceData mData;
    SourceGpuBodyResources::Buffer mBuffer{};
};
} // namespace solum::vfx
