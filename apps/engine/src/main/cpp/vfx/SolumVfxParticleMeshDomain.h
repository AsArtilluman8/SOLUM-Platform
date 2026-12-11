#pragma once
#include <cstdint>
#include <stdexcept>

namespace solum::vfx {
// Cold topology admission plus completed-population draw domain, no clock/particle VM.
// Each particle owns one contiguous vertex block and one contiguous triangle block.
struct ParticleMeshDomain {
    uint32_t particleCapacity,verticesPerParticle,indicesPerParticle;
    ParticleMeshDomain(uint32_t particles,uint32_t vertices,uint32_t indices,uint32_t totalVertices,
            uint32_t totalIndices,uint16_t const* elements)
            :particleCapacity(particles),verticesPerParticle(vertices),indicesPerParticle(indices) {
        if(!particles||particles>4096||vertices<3||indices<3||indices%3||!elements
                ||uint64_t(particles)*vertices!=totalVertices||totalVertices>4096
                ||uint64_t(particles)*indices!=totalIndices||totalIndices>49152)
            throw std::invalid_argument("STAGE_LINKED_MESH_DOMAIN_LAYOUT");
        for(uint32_t i=0;i<totalIndices;++i) {
            uint32_t particle=i/indices;
            if(elements[i]<particle*vertices||elements[i]>=(particle+1)*vertices)
                throw std::invalid_argument("STAGE_LINKED_MESH_CROSS_PARTICLE_INDEX");
        }
    }
    uint32_t vertexCount(uint32_t alive) const {
        if(alive>particleCapacity)throw std::invalid_argument("STAGE_LINKED_POPULATION_RANGE");
        return alive*verticesPerParticle;
    }
    uint32_t indexCount(uint32_t alive) const {vertexCount(alive);return alive*indicesPerParticle;}
};
}
