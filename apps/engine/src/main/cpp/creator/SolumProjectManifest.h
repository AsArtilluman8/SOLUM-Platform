#pragma once
#include "SolumCreatorContract.h"
#include <vector>
#include <cstdint>

namespace solum::creator {
// Owns only project metadata semantics. Scene contents and AssetIDs keep their existing owners.
// assetRoots are opaque manifest locators, NEVER filenames to open without a host capability.
struct ProjectManifest final {
    struct Resource final {
        std::string id, role, name, sha256;
        std::uint64_t bytes = 0;
    };
    unsigned schemaVersion = 1;
    std::string projectId, displayName, createdAt, createdBy;
    std::vector<std::string> assetRoots;
    std::string validationState = "pending";
    // v2 points only at immutable content-addressed blobs. These are not AssetIDs
    // or filenames supplied by a client. The trusted host owns path resolution.
    std::string commitId;
    std::uint64_t revision = 0;
    std::vector<Resource> resources;
    // Optional v2 extension: scene resource ID, never a global demo or path.
    // Legacy single-scene projects retain their wire form until their next save.
    std::string mainMap;
    std::string mainMapId() const {
        if (!mainMap.empty()) return mainMap;
        for (const auto& resource : resources) if (resource.role == "scene") return resource.id;
        return {};
    }

    static bool digest(const std::string& value) {
        return value.size() == 64 && value.find_first_not_of("0123456789abcdef") == std::string::npos;
    }

    void validate() const {
        require(schemaVersion == 1 || schemaVersion == 2, "PROJECT_VERSION_UNSUPPORTED");
        text(projectId, 8, 128); text(displayName, 1, 256);
        text(createdAt, 10, 128); text(createdBy, 1, 256);
        require(assetRoots.size() <= 64, "PROJECT_ROOT_COUNT_BUDGET");
        for (const auto& root : assetRoots) text(root, 1, 512);
        require(validationState == "valid" || validationState == "invalid"
            || validationState == "pending" || validationState == "incompatible",
            "PROJECT_VALIDATION_STATE");
        if (schemaVersion == 1) {
            require(commitId.empty() && revision == 0 && resources.empty() && mainMap.empty(), "PROJECT_V1_CHECKPOINT_UNSUPPORTED");
            return;
        }
        text(commitId, 8, 128);
        require(revision > 0 && revision <= 9007199254740991ULL, "PROJECT_REVISION_RANGE");
        require(!resources.empty() && resources.size() <= 128, "PROJECT_RESOURCE_COUNT_BUDGET");
        std::set<std::string> ids, names;
        std::size_t scenes = 0;
        std::uint64_t total = 0;
        for (const auto& resource : resources) {
            text(resource.id, 1, 128); text(resource.name, 1, 256);
            require(ids.insert(resource.id).second, "PROJECT_RESOURCE_ID_DUPLICATE");
            require(resource.name.find('\\')==std::string::npos,"PROJECT_RESOURCE_NAME_INVALID");
            if(resource.role=="scene")require(resource.name.find('/')==std::string::npos,"PROJECT_RESOURCE_NAME_INVALID");
            std::size_t offset=0;
            do {
                const auto end=resource.name.find('/',offset);
                const auto part=resource.name.substr(offset,end==std::string::npos?end:end-offset);
                require(!part.empty()&&part!="."&&part!="..","PROJECT_RESOURCE_NAME_INVALID");
                if(end==std::string::npos)break;
                offset=end+1;
            }while(offset<=resource.name.size());
            for (unsigned char c : resource.name) require(c >= 32 && c != 127, "PROJECT_RESOURCE_NAME_INVALID");
            require(resource.role == "scene" || resource.role == "blueprint.authoring"
                || resource.role == "blueprint.layout", "PROJECT_RESOURCE_ROLE_UNSUPPORTED");
            require(names.insert(resource.role + ":" + resource.name).second, "PROJECT_RESOURCE_NAME_DUPLICATE");
            scenes += resource.role == "scene";
            require(digest(resource.sha256), "PROJECT_RESOURCE_DIGEST_INVALID");
            const std::uint64_t budget = resource.role == "scene" ? 1048576 : 131072;
            require(resource.bytes > 0 && resource.bytes <= budget, "PROJECT_RESOURCE_BYTE_BUDGET");
            total += resource.bytes;
        }
        require(scenes == 1, "PROJECT_SCENE_COUNT");
        if (!mainMap.empty()) {
            bool matched = false;
            for (const auto& resource : resources) if (resource.role == "scene" && resource.id == mainMap) matched = true;
            require(matched, "PROJECT_MAIN_MAP_NOT_SCENE");
        }
        require(total <= 8 * 1048576, "PROJECT_TOTAL_BYTE_BUDGET");
        for (const auto& resource : resources) if (resource.role == "blueprint.layout")
            require(names.count("blueprint.authoring:" + resource.name) != 0, "PROJECT_LAYOUT_SOURCE_MISSING");
    }
    static ProjectManifest decode(const std::string& raw) {
        auto document = parse(raw);
        require(document.HasMember("schemaVersion"), "FIELD_MISSING");
        require(document["schemaVersion"].IsUint() && (document["schemaVersion"].GetUint() == 1
            || document["schemaVersion"].GetUint() == 2), "PROJECT_VERSION_UNSUPPORTED");
        const unsigned version = document["schemaVersion"].GetUint();
        if (version == 1) fields(document, {"schema", "schemaVersion", "projectId", "displayName",
                          "createdAt", "createdBy", "assetRoots", "validationState"});
        else if (document.HasMember("mainMap")) fields(document, {"schema", "schemaVersion", "projectId", "displayName",
                          "createdAt", "createdBy", "assetRoots", "validationState", "checkpoint", "mainMap"});
        else fields(document, {"schema", "schemaVersion", "projectId", "displayName",
                          "createdAt", "createdBy", "assetRoots", "validationState", "checkpoint"});
        require(string(document["schema"]) == "solum.project", "PROJECT_SCHEMA");
        ProjectManifest result;
        result.schemaVersion = version;
        result.projectId = string(document["projectId"], 8, 128);
        result.displayName = string(document["displayName"], 1, 256);
        result.createdAt = string(document["createdAt"], 10, 128);
        result.createdBy = string(document["createdBy"], 1, 256);
        result.validationState = string(document["validationState"]);
        if (version == 2 && document.HasMember("mainMap")) result.mainMap = string(document["mainMap"], 1, 128);
        const auto& roots = document["assetRoots"];
        require(roots.IsArray() && roots.Size() <= 64, "PROJECT_ROOT_COUNT_BUDGET");
        for (const auto& root : roots.GetArray()) result.assetRoots.push_back(string(root));
        if (version == 2) {
            const auto& checkpoint = document["checkpoint"];
            fields(checkpoint, {"commitId", "revision", "resources"});
            result.commitId = string(checkpoint["commitId"], 8, 128);
            require(checkpoint["revision"].IsUint64(), "PROJECT_REVISION_RANGE");
            result.revision = checkpoint["revision"].GetUint64();
            const auto& resources = checkpoint["resources"];
            require(resources.IsArray() && resources.Size() <= 128, "PROJECT_RESOURCE_COUNT_BUDGET");
            for (const auto& resource : resources.GetArray()) {
                fields(resource, {"id", "role", "name", "sha256", "bytes"});
                require(resource["bytes"].IsUint64(), "PROJECT_RESOURCE_BYTE_BUDGET");
                result.resources.push_back({string(resource["id"], 1, 128), string(resource["role"]),
                    string(resource["name"], 1, 256), string(resource["sha256"]), resource["bytes"].GetUint64()});
            }
        }
        result.validate();
        return result;
    }
    std::string encode() const {
        validate();
        rapidjson::StringBuffer buffer;
        JsonWriter writer(buffer);
        writer.StartObject();
        writer.Key("schema"); writer.String("solum.project");
        writer.Key("schemaVersion"); writer.Uint(schemaVersion);
        writer.Key("projectId"); writeString(writer, projectId);
        writer.Key("displayName"); writeString(writer, displayName);
        writer.Key("createdAt"); writeString(writer, createdAt);
        writer.Key("createdBy"); writeString(writer, createdBy);
        writer.Key("assetRoots"); writer.StartArray();
        for (const auto& root : assetRoots) writeString(writer, root);
        writer.EndArray();
        writer.Key("validationState"); writeString(writer, validationState);
        if (schemaVersion == 2) {
            if (!mainMap.empty()) { writer.Key("mainMap"); writeString(writer, mainMap); }
            writer.Key("checkpoint"); writer.StartObject();
            writer.Key("commitId"); writeString(writer, commitId);
            writer.Key("revision"); writer.Uint64(revision);
            writer.Key("resources"); writer.StartArray();
            for (const auto& resource : resources) {
                writer.StartObject();
                writer.Key("id"); writeString(writer, resource.id);
                writer.Key("role"); writeString(writer, resource.role);
                writer.Key("name"); writeString(writer, resource.name);
                writer.Key("sha256"); writeString(writer, resource.sha256);
                writer.Key("bytes"); writer.Uint64(resource.bytes);
                writer.EndObject();
            }
            writer.EndArray(); writer.EndObject();
        }
        writer.EndObject();
        return {buffer.GetString(), buffer.GetSize()};
    }
};
} // namespace solum::creator
