#pragma once
// Cold compiler building block shared by CLI and JNI,never a renderer/VM.
#include "SolumVfxStageSource.h"
#include <shaderc/shaderc.h>
#include <memory>
namespace solum::vfx {
struct StageShaderCompilation {
    StageSource::Result source;
    std::array<std::vector<uint8_t>,2> binaries;
    static StageShaderCompilation compile(std::string const& raw) {
        StageShaderCompilation result;result.source=StageSource::lower(raw);
        using Compiler=std::unique_ptr<shaderc_compiler,decltype(&shaderc_compiler_release)>;
        using Options=std::unique_ptr<shaderc_compile_options,decltype(&shaderc_compile_options_release)>;
        Compiler compiler(shaderc_compiler_initialize(),shaderc_compiler_release);
        Options options(shaderc_compile_options_initialize(),shaderc_compile_options_release);
        if(!compiler||!options)throw std::runtime_error("STAGE_NATIVE_SHADER_COMPILER_UNAVAILABLE");
        shaderc_compile_options_set_source_language(options.get(),shaderc_source_language_glsl);
        shaderc_compile_options_set_target_env(options.get(),shaderc_target_env_vulkan,shaderc_env_version_vulkan_1_0);
        shaderc_compile_options_set_target_spirv(options.get(),shaderc_spirv_version_1_0);
        shaderc_compile_options_set_optimization_level(options.get(),shaderc_optimization_level_performance);
        for(size_t group=0;group<2;++group) {
            auto const& shader=result.source.stages[group].shader;
            auto binary=shaderc_compile_into_spv(compiler.get(),shader.data(),shader.size(),shaderc_compute_shader,
                group==0?"INITIALIZE.comp":"UPDATE.comp","main",options.get());
            std::unique_ptr<shaderc_compilation_result,decltype(&shaderc_result_release)> owned(binary,shaderc_result_release);
            if(!binary||shaderc_result_get_compilation_status(binary)!=shaderc_compilation_status_success)
                throw std::runtime_error("STAGE_NATIVE_SHADER_COMPILE_REJECTED");
            size_t length=shaderc_result_get_length(binary);
            if(length<20||length>256*1024||length%4)throw std::runtime_error("STAGE_NATIVE_SHADER_BYTE_BUDGET");
            auto bytes=reinterpret_cast<uint8_t const*>(shaderc_result_get_bytes(binary));
            result.binaries[group].assign(bytes,bytes+length);
        }
        return result;
    }
};
} // namespace solum::vfx
