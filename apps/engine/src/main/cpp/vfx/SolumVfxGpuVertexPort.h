#pragma once
// Native adapter to Filament's EXISTING vertex pipeline. Does not simulate,
// own a clock,upload/read back particles,or replace material/render policy.
#include "SolumVfxGpuProgramme.h"
#include "SolumVfxVertexProjectionShader.h"
#include <filament/VertexBuffer.h>
#include "details/VertexBuffer.h"
#include <vector>

namespace solum::vfx {
class GpuVertexPositionPort final {
public:
    struct AttributeBinding {
        filament::VertexAttribute semantic;
        uint32_t field;
        uint8_t width;
    };
    // The admitted typed layout must identify one FLOAT3 position field.
    // Wide state uses a pure compact GPU gather,never truncation/default-zero.
    // Close port/renderables BEFORE programme/Engine. Engine thread only.
    GpuVertexPositionPort(GpuProgramme& programme,uint32_t fields,uint32_t positionField)
            :GpuVertexPositionPort(programme,fields,
                std::vector<AttributeBinding>{{filament::VertexAttribute::POSITION,positionField,3}}){}
    // Shared typed attribute view. All fields retain their16-byte lanes;no
    // inferred colors/UVs or reinterpretation of integer/bool storage. Factory
    // must validate float kinds and required material attributes before here.
    GpuVertexPositionPort(GpuProgramme& programme,uint32_t fields,
            std::vector<AttributeBinding> const& attributes)
            :mProgramme(programme),mEngine(programme.engine()) {
        FILAMENT_CHECK_PRECONDITION(programme.hasVertexOutput()&&programme.healthy()
                &&fields>0&&fields<=256&&!attributes.empty()&&attributes.size()<=13
                &&programme.bytes()==programme.capacity()*fields*16)
                <<"AUTHORED_VERTEX_POSITION_PORT_LAYOUT_OR_PROFILE";
        mProjected=fields>15;
        uint64_t mask=0;bool position=false;uint32_t slot=0;
        mProjectionSpec[0]={programme.capacity(),fields,uint32_t(attributes.size()),0};
        auto builder=filament::VertexBuffer::Builder().vertexCount(programme.capacity()).bufferCount(1).enableBufferObjects(true);
        for(auto const& attribute:attributes) {
            uint32_t const semantic=uint32_t(attribute.semantic);
            FILAMENT_CHECK_PRECONDITION(semantic<64&&attribute.field<fields
                    &&attribute.width>0&&attribute.width<=4&&!(mask&(uint64_t(1)<<semantic)))
                    <<"AUTHORED_VERTEX_ATTRIBUTE_LAYOUT_INVALID";
            mask|=uint64_t(1)<<semantic;
            if(attribute.semantic==filament::VertexAttribute::POSITION) {
                FILAMENT_CHECK_PRECONDITION(attribute.width==3)<<"AUTHORED_VERTEX_POSITION_FLOAT3_REQUIRED";
                position=true;
            }
            using Type=filament::VertexBuffer::AttributeType;
            Type const types[]={Type::FLOAT,Type::FLOAT2,Type::FLOAT3,Type::FLOAT4};
            auto stride=mProjected?uint32_t(attributes.size()):fields;
            builder.attribute(attribute.semantic,0,types[attribute.width-1],
                    (mProjected?slot:attribute.field)*16,uint8_t(stride*16));
            mProjectionSpec[1+slot]={attribute.field,0,0,0};++slot;
        }
        FILAMENT_CHECK_PRECONDITION(position)<<"AUTHORED_VERTEX_POSITION_BINDING_REQUIRED";
        mVertices=builder.build(mEngine);
        try {if(mProjected)createProjection();bindCurrent();}
        catch (...) {mEngine.destroy(mVertices);mVertices=nullptr;releaseProjection();throw;}
    }
    ~GpuVertexPositionPort(){mProgramme.engine();mEngine.destroy(mVertices);mVertices=nullptr;releaseProjection();}
    GpuVertexPositionPort(GpuVertexPositionPort const&)=delete;
    GpuVertexPositionPort& operator=(GpuVertexPositionPort const&)=delete;
    // Rebind after each accepted state swap and before render. Backpressure
    // keeps the prior current allocation;faulted output cannot acquire a port.
    void bindCurrent() {
        mProgramme.engine();auto current=mProgramme.currentBuffer();
        if(mProjected) {
            // The source state may exceed Filament's uint8 vertex stride.
            // Gather only admitted float ports in one bounded GPU dispatch.
            // Cache two immutable descriptor sets for the existing ping-pong
            // allocations;never rewrite a descriptor still used by the GPU.
            auto sequence=mProgramme.lastAcceptedSequence();
            if(!mProjectionReady||current!=mProjectionSource||sequence!=mBoundSequence) {
                auto& d=filament::downcast(mEngine).getDriverApi();
                uint32_t index=0;
                while(index<2&&mProjectionSets[index]&&mProjectionInputs[index]!=current)++index;
                FILAMENT_CHECK_PRECONDITION(index<2)<<"AUTHORED_VERTEX_PROJECTION_SOURCE_IDENTITY";
                if(!mProjectionSets[index]) {
                    auto set=d.createDescriptorSet(mProjectionLayout);mProjectionSets[index]=set;mProjectionInputs[index]=current;
                    d.updateDescriptorSetBuffer(set,0,current,0,mProgramme.bytes());
                    d.updateDescriptorSetBuffer(set,1,mProjectionOutput,0,mProjectionBytes);
                    d.updateDescriptorSetBuffer(set,2,mProjectionUniform,0,sizeof(mProjectionSpec));
                }
                d.bindDescriptorSet(mProjectionSets[index],0,filament::backend::DescriptorSetOffsetArray{});
                d.dispatchCompute(mProjectionProgram,filament::math::uint3{(mProgramme.capacity()+63)/64,1,1});
                mProjectionSource=current;mProjectionReady=true;
            }
            current=mProjectionOutput;
        }
        if(current!=mBoundBuffer) {
            filament::downcast(mEngine).getDriverApi().setVertexBufferObject(
                filament::downcast(mVertices)->getHwHandle(),0,current);
            mBoundBuffer=current;
        }
        mBoundSequence=mProgramme.lastAcceptedSequence();
    }
    bool usesProjection()const noexcept{return mProjected;}
    filament::VertexBuffer* vertices() {
        mProgramme.engine();
        FILAMENT_CHECK_PRECONDITION(mProgramme.healthy()
                &&mBoundSequence==mProgramme.lastAcceptedSequence())
                <<"AUTHORED_VERTEX_PORT_STALE_OR_FAULTED";
        return mVertices;
    }
private:
    void createProjection() {
        using namespace filament::backend;
        auto& d=filament::downcast(mEngine).getDriverApi();
        DescriptorSetLayout layout;
        layout.descriptors=utils::FixedCapacityVector<DescriptorSetLayoutDescriptor>::with_capacity(3);
        for(uint8_t i=0;i<3;++i)layout.descriptors.push_back({
            .type=i==2?DescriptorType::UNIFORM_BUFFER:DescriptorType::SHADER_STORAGE_BUFFER,
            .stageFlags=ShaderStageFlags::COMPUTE,.binding=i,.flags=DescriptorFlags::NONE,.count=1});
        mProjectionLayout=d.createDescriptorSetLayout(std::move(layout));
        mProjectionBytes=mProgramme.capacity()*mProjectionSpec[0][2]*16;
        mProjectionOutput=d.createBufferObject(mProjectionBytes,BufferObjectBinding::SHADER_STORAGE_VERTEX,BufferUsage::DYNAMIC);
        mProjectionUniform=d.createBufferObject(sizeof(mProjectionSpec),BufferObjectBinding::UNIFORM,BufferUsage::STATIC);
        // Immutable cold metadata remains alive until releaseProjection drains
        // pending DriverApi work. No per-frame uniforms,particle CPU copies,
        // allocations,shader compilation or additional simulation owner.
        d.updateBufferObject(mProjectionUniform,BufferDescriptor(mProjectionSpec.data(),sizeof(mProjectionSpec)),0);
        Program program;program.shaderLanguage(ShaderLanguage::SPIRV).shader(ShaderStage::COMPUTE,
                VERTEX_PROJECTION_SPIRV,sizeof(VERTEX_PROJECTION_SPIRV));
        mProjectionProgram=d.createProgram(std::move(program));
    }
    void releaseProjection() {
        if(!mProjected||!mProjectionLayout)return;
        // Cold destruction only:metadata upload storage and compute outputs
        // must outlive pending commands. The steady-state path never drains.
        mProgramme.drain();
        auto& d=filament::downcast(mEngine).getDriverApi();
        for(auto set:mProjectionSets)if(set)d.destroyDescriptorSet(set);
        if(mProjectionProgram)d.destroyProgram(mProjectionProgram);
        if(mProjectionOutput)d.destroyBufferObject(mProjectionOutput);
        if(mProjectionUniform)d.destroyBufferObject(mProjectionUniform);
        d.destroyDescriptorSetLayout(mProjectionLayout);mProjectionLayout={};
    }
    GpuProgramme& mProgramme;
    filament::Engine& mEngine;
    filament::VertexBuffer* mVertices=nullptr;
    SourceGpuBodyResources::Buffer mBoundBuffer;
    uint64_t mBoundSequence=0;
    bool mProjected=false,mProjectionReady=false;
    uint32_t mProjectionBytes=0;
    alignas(16) std::array<std::array<uint32_t,4>,14> mProjectionSpec{};
    filament::backend::DescriptorSetLayoutHandle mProjectionLayout;
    filament::backend::ProgramHandle mProjectionProgram;
    filament::backend::DescriptorSetHandle mProjectionSets[2]{};
    SourceGpuBodyResources::Buffer mProjectionOutput,mProjectionUniform,mProjectionSource,mProjectionInputs[2];
};
} // namespace solum::vfx
