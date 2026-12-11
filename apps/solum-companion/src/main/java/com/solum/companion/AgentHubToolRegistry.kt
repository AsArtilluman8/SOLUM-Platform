package com.solum.companion

import org.json.JSONArray
import org.json.JSONObject

data class AgentHubToolDefinition(
    val id: String,
    val title: String,
    val description: String,
    val entrypoint: String,
    val argumentsSchema: String,
    val resultSchema: String,
    val safetyLevel: String,
    val timeoutSeconds: Int,
    val iconKey: String,
    val confirmationRequired: Boolean,
)

data class AgentHubToolRegistrySnapshot(
    val checkedAt: String,
    val tools: List<AgentHubToolDefinition>,
    val errors: List<String>,
)

object AgentHubToolRegistry {
    private val idPattern = Regex("[a-z][a-z0-9-]{2,47}")
    private val iconKeys = setOf("search", "diagnostics", "cleanup", "test", "research", "build", "git", "tool")
    private val safetyLevels = setOf("READ_ONLY", "WRITE_SCOPED", "DESTRUCTIVE_CONFIRM")

    fun parse(text: String): AgentHubToolRegistrySnapshot {
        val root = JSONObject(text)
        require(root.optString("schema") == "solum.agent_hub.tool_registry") { "tool_registry_schema_invalid" }
        require(root.optInt("schemaVersion") == 1) { "tool_registry_version_unsupported" }
        val tools = mutableListOf<AgentHubToolDefinition>()
        val errors = mutableListOf<String>()
        val seen = mutableSetOf<String>()
        val array = root.optJSONArray("tools") ?: JSONArray()
        for (index in 0 until array.length()) {
            val item = array.optJSONObject(index) ?: continue
            runCatching {
                val id = item.optString("id").trim()
                require(idPattern.matches(id)) { "invalid_id" }
                require(seen.add(id)) { "duplicate_id" }
                val title = item.optString("title").trim()
                val description = item.optString("description").trim()
                val entrypoint = item.optString("entrypoint").trim()
                val safety = item.optString("safetyLevel").trim().uppercase()
                val icon = item.optString("iconKey", "tool").trim()
                require(title.isNotBlank() && title.length <= 80) { "invalid_title" }
                require(description.isNotBlank() && description.length <= 400) { "invalid_description" }
                require(entrypoint.startsWith("tools/agent_hub_tools/") && !entrypoint.contains("..")) { "entrypoint_not_trusted" }
                require(safety in safetyLevels) { "invalid_safety_level" }
                require(icon in iconKeys) { "invalid_icon_key" }
                val timeout = item.optInt("timeoutSeconds", 120).coerceIn(5, 3600)
                val confirmation = item.optBoolean("confirmationRequired", safety != "READ_ONLY")
                tools += AgentHubToolDefinition(
                    id, title, description, entrypoint,
                    item.optJSONObject("argumentsSchema")?.toString() ?: "{}",
                    item.optJSONObject("resultSchema")?.toString() ?: "{}",
                    safety, timeout, icon, confirmation,
                )
            }.onFailure { error ->
                errors += "entry_" + index + ":" + (error.message ?: "invalid")
            }
        }
        return AgentHubToolRegistrySnapshot(root.optString("checkedAt"), tools, errors)
    }
}

