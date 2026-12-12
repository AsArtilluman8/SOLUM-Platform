#pragma once
// Cold Creator document validation shared by project/gameplay authoring. No world or file owner.
#include <rapidjson/document.h>
#include <rapidjson/stringbuffer.h>
#include <rapidjson/writer.h>
#include <cstddef>
#include <initializer_list>
#include <set>
#include <stdexcept>
#include <string>

namespace solum::creator {
class ContractError final : public std::runtime_error {
public:
    const std::string code;
    explicit ContractError(std::string reason)
        : std::runtime_error("OWNER=CreatorContract REASON_CODE=" + reason
            + " INPUT_STATE=AUTHORING_DOCUMENT EXPECTED=BOUNDED_TYPED_DOCUMENT"
              " ACTUAL=REJECTED ACTION_TAKEN=KEEP_CURRENT_STATE"), code(std::move(reason)) {}
};
inline void require(bool condition, const char* reason) {
    if (!condition) throw ContractError(reason);
}
using Json = rapidjson::Value;
using JsonWriter = rapidjson::Writer<rapidjson::StringBuffer, rapidjson::UTF8<>,
    rapidjson::UTF8<>, rapidjson::CrtAllocator, rapidjson::kWriteValidateEncodingFlag>;

inline void text(const std::string& value, std::size_t minimum, std::size_t maximum) {
    require(value.size() >= minimum && value.size() <= maximum
        && value.find('\0') == std::string::npos, "TEXT_BUDGET_OR_NUL");
    rapidjson::StringBuffer buffer;
    JsonWriter writer(buffer);
    require(writer.String(value.data(), static_cast<rapidjson::SizeType>(value.size())),
        "TEXT_UTF8_INVALID");
    std::size_t characters = 0;
    for (unsigned char ch : value) if ((ch & 0xc0u) != 0x80u) ++characters;
    require(characters >= minimum, "TEXT_BUDGET_OR_NUL");
}
inline std::string string(const Json& value, std::size_t minimum = 1,
                          std::size_t maximum = 512) {
    require(value.IsString(), "STRING_TYPE_REQUIRED");
    std::string result(value.GetString(), value.GetStringLength());
    text(result, minimum, maximum);
    return result;
}
inline void fields(const Json& object, std::initializer_list<const char*> names) {
    require(object.IsObject(), "OBJECT_REQUIRED");
    std::set<std::string> allowed(names.begin(), names.end()), found;
    for (auto member = object.MemberBegin(); member != object.MemberEnd(); ++member) {
        auto name = string(member->name, 1, 128);
        require(allowed.count(name) != 0, "FIELD_UNKNOWN");
        require(found.insert(name).second, "FIELD_DUPLICATE");
    }
    require(found.size() == allowed.size(), "FIELD_MISSING");
}
inline rapidjson::Document parse(const std::string& raw, std::size_t budget = 65536, unsigned maxDepth = 16) {
    require(!raw.empty() && raw.size() <= budget, "DOCUMENT_BYTE_BUDGET");
    require(raw.find('\0') == std::string::npos, "JSON_SYNTAX_OR_ENCODING");
    // Bound depth before DOM allocation/destruction, including malformed nested input.
    unsigned depth = 0;
    bool quoted = false, escaped = false;
    for (unsigned char ch : raw) {
        if (quoted) {
            if (escaped) escaped = false;
            else if (ch == '\\') escaped = true;
            else if (ch == '"') quoted = false;
        } else if (ch == '"') quoted = true;
        else if (ch == '{' || ch == '[') require(++depth <= maxDepth, "DOCUMENT_DEPTH_BUDGET");
        else if (ch == '}' || ch == ']') {
            require(depth != 0, "JSON_SYNTAX");
            --depth;
        }
    }
    rapidjson::Document document;
    document.Parse<rapidjson::kParseValidateEncodingFlag | rapidjson::kParseIterativeFlag | rapidjson::kParseFullPrecisionFlag>(
        raw.data(), raw.size());
    require(!document.HasParseError(), "JSON_SYNTAX_OR_ENCODING");
    require(document.IsObject(), "OBJECT_REQUIRED");
    return document;
}
inline void writeString(JsonWriter& writer, const std::string& value) {
    require(writer.String(value.data(), static_cast<rapidjson::SizeType>(value.size())),
        "TEXT_UTF8_INVALID");
}
} // namespace solum::creator
