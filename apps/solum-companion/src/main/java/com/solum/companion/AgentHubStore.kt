package com.solum.companion

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.util.UUID

data class AgentHubAccount(
    val id: String,
    val profileKey: String,
    var displayName: String,
    var model: String = "gpt-5.6-sol",
    var reasoning: String = "xhigh",
    var status: String = "READY",
    var actualModel: String? = null,
    var actualReasoning: String? = null,
    var selectionStatus: String = "UNKNOWN",
    var selectionError: String? = "actual_selection_not_reported_by_background_exec",
    var fiveHourRemaining: Double? = null,
    var weeklyRemaining: Double? = null,
    var fiveHourReset: String? = null,
    var weeklyReset: String? = null,
    var limitsCheckedAt: String? = null,
    var limitsStatus: String = "STALE",
    var limitsError: String? = "not_checked",
    var additionalLimitWindows: List<AgentHubLimitWindow> = emptyList(),
    var plan: String = "-",
    var availableModels: Map<String, List<String>> = emptyMap(),
    var capabilitiesCheckedAt: String? = null,
    var capabilitiesStatus: String = "UNKNOWN",
    var capabilitiesError: String? = "not_checked",
    var sessionHealth: String = "UNKNOWN",
)

data class AgentHubLimitWindow(
    val durationMinutes: Int,
    val remaining: Double,
    val reset: String? = null,
)

data class AgentHubProject(
    val id: String,
    var name: String,
    var runtimePath: String,
    var allowCrossProjectRead: Boolean = true,
)

data class AgentHubAttachment(
    val name: String,
    val mimeType: String,
    val relativePath: String,
    val sizeBytes: Long,
)

data class AgentHubMessage(
    val id: String,
    val projectId: String,
    val role: String,
    val text: String,
    val createdAt: Long,
    val accountId: String?,
    val attachments: List<AgentHubAttachment> = emptyList(),
)

class AgentHubStore(private val context: Context) {
    val accounts = mutableListOf<AgentHubAccount>()
    val projects = mutableListOf<AgentHubProject>()
    val messages = mutableListOf<AgentHubMessage>()
    var activeAccountId: String = "account-plus5"
    var activeProjectId: String = "project-p63"
    val hadLocalState: Boolean

    private val root = File(context.filesDir, "agent_hub")
    private val stateFile = File(root, "state_v1.json")

    init {
        hadLocalState = stateFile.isFile && stateFile.length() > 0L
        if (!loadLocal()) seedDefaults()
        if (ensureProductionAccounts()) save()
    }

    fun productionAccounts(): List<AgentHubAccount> = PRODUCTION_PLUS_KEYS.mapNotNull { key ->
        accounts.firstOrNull { it.profileKey == key }
    }

    fun archivedAccounts(): List<AgentHubAccount> = accounts.filter { it.profileKey !in PRODUCTION_PLUS_KEYS }

    fun selectProductionAccount(id: String): Boolean {
        val account = productionAccounts().firstOrNull { it.id == id } ?: return false
        activeAccountId = account.id
        save()
        return true
    }

    fun activeAccount(): AgentHubAccount =
        accounts.firstOrNull { it.id == activeAccountId }
            ?: accounts.first().also { activeAccountId = it.id }

    fun activeProject(): AgentHubProject =
        projects.firstOrNull { it.id == activeProjectId }
            ?: projects.first().also { activeProjectId = it.id }

    fun projectMessages(): List<AgentHubMessage> =
        messages.filter { it.projectId == activeProjectId }.sortedBy { it.createdAt }

    fun addAccount(profileKey: String, displayName: String = profileKey): AgentHubAccount {
        require(isValidProfileKey(profileKey)) { "invalid_profile_key" }
        require(accounts.none { it.profileKey == profileKey }) { "profile_already_registered" }
        return AgentHubAccount(
            id = "account-${UUID.randomUUID()}",
            profileKey = profileKey,
            displayName = displayName.trim().ifBlank { profileKey },
            status = "LINKING",
        ).also { accounts += it; activeAccountId = it.id; save() }
    }

    fun deleteAccount(id: String): Boolean {
        if (accounts.size <= 1) return false
        val removed = accounts.removeAll { it.id == id }
        if (removed && activeAccountId == id) activeAccountId = accounts.first().id
        if (removed) save()
        return removed
    }

    fun addProject(name: String, runtimePath: String): AgentHubProject {
        val cleanName = name.trim().ifBlank { "Новый проект" }
        val cleanPath = runtimePath.trim()
        require(cleanPath.startsWith("/")) { "project_path_must_be_absolute" }
        return AgentHubProject(
            id = "project-${UUID.randomUUID()}",
            name = cleanName,
            runtimePath = cleanPath,
        ).also { projects += it; activeProjectId = it.id; save() }
    }

    fun deleteProject(id: String): Boolean {
        if (projects.size <= 1) return false
        val removed = projects.removeAll { it.id == id }
        if (removed) {
            messages.removeAll { it.projectId == id }
            if (activeProjectId == id) activeProjectId = projects.first().id
            save()
        }
        return removed
    }

    fun deleteProjectMessages(projectId: String): Int {
        val before = messages.size
        messages.removeAll { it.projectId == projectId }
        val removed = before - messages.size
        if (removed > 0) save()
        return removed
    }

    fun addMessage(
        role: String,
        text: String,
        accountId: String? = activeAccountId,
        attachments: List<AgentHubAttachment> = emptyList(),
    ): AgentHubMessage {
        return AgentHubMessage(
            id = "message-${UUID.randomUUID()}",
            projectId = activeProjectId,
            role = role,
            text = text,
            createdAt = System.currentTimeMillis(),
            accountId = accountId,
            attachments = attachments,
        ).also { messages += it; save() }
    }

    fun buildAgentPrompt(newRequest: String, attachments: List<AgentHubAttachment>): String {
        val project = activeProject()
        val recent = projectMessages().takeLast(30)
        val otherProjects = if (project.allowCrossProjectRead) {
            projects.filter { it.id != project.id }.joinToString("\n") {
                "- ${it.name}: ${it.runtimePath} (read only unless the user explicitly asks to edit it)"
            }
        } else "- disabled"
        val history = recent.joinToString("\n") { message ->
            val who = if (message.role == "assistant") "AGENT" else "USER"
            "$who: ${message.text.take(4000)}"
        }
        val files = attachments.joinToString("\n") {
            "- /mnt/shared/SOLUMCreative/${it.relativePath} (${it.mimeType}, ${it.sizeBytes} bytes)"
        }.ifBlank { "- none" }
        return """
            SOLUM Agent Hub local project context.
            Active project: ${project.name}
            Working directory: ${project.runtimePath}
            Other registered projects available only on explicit request:
            $otherProjects

            Full local archive backup (read only unless the user explicitly requests otherwise):
            /mnt/shared/SOLUMCreative/agent_hub/backups/latest/state_v1.json

            Recent visible conversation (local archive remains authoritative):
            $history

            Files attached to this message:
            $files

            Current user request:
            $newRequest
        """.trimIndent()
    }

    @Synchronized
    fun save() {
        root.mkdirs()
        val temp = File(root, "state_v1.json.tmp")
        val backup = File(root, "state_v1.json.bak")
        temp.writeText(toJson().toString(2), Charsets.UTF_8)
        check(temp.length() > 0L) { "agent_hub_state_empty" }
        // Keep the previous valid state until the replacement is complete. A killed process must
        // never turn a rename/display-name edit into lost chat history.
        if (stateFile.isFile) {
            Files.copy(stateFile.toPath(), backup.toPath(), StandardCopyOption.REPLACE_EXISTING)
        }
        runCatching {
            Files.move(
                temp.toPath(), stateFile.toPath(),
                StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING,
            )
        }.recoverCatching {
            Files.move(temp.toPath(), stateFile.toPath(), StandardCopyOption.REPLACE_EXISTING)
        }.getOrElse { throw IllegalStateException("agent_hub_state_commit_failed", it) }
    }

    fun exportJson(): String = toJson().toString(2)

    fun restoreJson(value: String): Boolean {
        return runCatching {
            val parsed = JSONObject(value)
            require(parsed.optString("schema") == SCHEMA)
            require(parsed.optInt("schemaVersion") == 1)
            loadJson(parsed)
            save()
        }.isSuccess
    }

    private fun loadLocal(): Boolean = runCatching {
        if (!stateFile.isFile || stateFile.length() <= 0L) return false
        loadJson(JSONObject(stateFile.readText(Charsets.UTF_8)))
        accounts.isNotEmpty() && projects.isNotEmpty()
    }.getOrDefault(false)

    private fun seedDefaults() {
        accounts.clear()
        PRODUCTION_PLUS_KEYS.forEach { key ->
            accounts += AgentHubAccount("account-$key", key, "cx $key")
        }
        projects.clear()
        projects += AgentHubProject(
            "project-p63",
            "SOLUM P63",
            "/mnt/termux-home/SOLUM-P63-INTENSITY-TEST",
            true,
        )
        messages.clear()
        activeAccountId = "account-plus5"
        activeProjectId = "project-p63"
        save()
    }

    private fun ensureProductionAccounts(): Boolean {
        var changed = false
        PRODUCTION_PLUS_KEYS.forEach { key ->
            val existing = accounts.firstOrNull { it.profileKey == key }
            if (existing == null) {
                accounts += AgentHubAccount("account-$key", key, "cx $key")
                changed = true
            } else if (existing.displayName != "cx $key") {
                existing.displayName = "cx $key"
                changed = true
            }
            if (existing != null && existing.model == "default") {
                existing.model = "gpt-5.6-sol"
                if (existing.reasoning == "medium") existing.reasoning = "xhigh"
                changed = true
            }
        }
        if (accounts.none { it.id == activeAccountId && it.profileKey in PRODUCTION_PLUS_KEYS }) {
            activeAccountId = accounts.first { it.profileKey == "plus5" }.id
            changed = true
        }
        return changed
    }

    private fun toJson(): JSONObject = JSONObject().apply {
        put("schema", SCHEMA)
        put("schemaVersion", 1)
        put("activeAccountId", activeAccountId)
        put("activeProjectId", activeProjectId)
        put("accounts", JSONArray().apply {
            accounts.forEach { account -> put(JSONObject().apply {
                put("id", account.id)
                put("profileKey", account.profileKey)
                put("displayName", account.displayName)
                put("model", account.model)
                put("reasoning", account.reasoning)
                put("status", account.status)
                put("actualModel", account.actualModel ?: JSONObject.NULL)
                put("actualReasoning", account.actualReasoning ?: JSONObject.NULL)
                put("selectionStatus", account.selectionStatus)
                put("selectionError", account.selectionError ?: JSONObject.NULL)
                put("fiveHourRemaining", account.fiveHourRemaining ?: JSONObject.NULL)
                put("weeklyRemaining", account.weeklyRemaining ?: JSONObject.NULL)
                put("fiveHourReset", account.fiveHourReset ?: JSONObject.NULL)
                put("weeklyReset", account.weeklyReset ?: JSONObject.NULL)
                put("limitsCheckedAt", account.limitsCheckedAt ?: JSONObject.NULL)
                put("limitsStatus", account.limitsStatus)
                put("limitsError", account.limitsError ?: JSONObject.NULL)
                put("additionalLimitWindows", JSONArray().apply {
                    account.additionalLimitWindows.forEach { window -> put(JSONObject().apply {
                        put("durationMinutes", window.durationMinutes)
                        put("remaining", window.remaining)
                        put("reset", window.reset ?: JSONObject.NULL)
                    }) }
                })
                put("plan", account.plan)
                put("availableModels", JSONObject().apply {
                    account.availableModels.forEach { (model, levels) -> put(model, JSONArray(levels)) }
                })
                put("capabilitiesCheckedAt", account.capabilitiesCheckedAt ?: JSONObject.NULL)
                put("capabilitiesStatus", account.capabilitiesStatus)
                put("capabilitiesError", account.capabilitiesError ?: JSONObject.NULL)
                put("sessionHealth", account.sessionHealth)
            }) }
        })
        put("projects", JSONArray().apply {
            projects.forEach { project -> put(JSONObject().apply {
                put("id", project.id)
                put("name", project.name)
                put("runtimePath", project.runtimePath)
                put("allowCrossProjectRead", project.allowCrossProjectRead)
            }) }
        })
        put("messages", JSONArray().apply {
            messages.forEach { message -> put(JSONObject().apply {
                put("id", message.id)
                put("projectId", message.projectId)
                put("role", message.role)
                put("text", message.text)
                put("createdAt", message.createdAt)
                put("accountId", message.accountId ?: JSONObject.NULL)
                put("attachments", JSONArray().apply {
                    message.attachments.forEach { attachment -> put(JSONObject().apply {
                        put("name", attachment.name)
                        put("mimeType", attachment.mimeType)
                        put("relativePath", attachment.relativePath)
                        put("sizeBytes", attachment.sizeBytes)
                    }) }
                })
            }) }
        })
    }

    private fun loadJson(root: JSONObject) {
        require(root.optString("schema") == SCHEMA)
        require(root.optInt("schemaVersion") == 1)
        accounts.clear()
        root.getJSONArray("accounts").forEachObject { value ->
            val additionalWindows = mutableListOf<AgentHubLimitWindow>()
            value.optJSONArray("additionalLimitWindows")?.forEachObject { item ->
                val remaining = item.optNullableDouble("remaining")
                if (item.optInt("durationMinutes", 0) > 0 && remaining != null) {
                    additionalWindows += AgentHubLimitWindow(
                        item.getInt("durationMinutes"), remaining.coerceIn(0.0, 100.0),
                        item.optNullableString("reset"),
                    )
                }
            }
            accounts += AgentHubAccount(
                value.getString("id"), value.getString("profileKey"),
                value.getString("displayName"), value.optString("model", "gpt-5.6-sol"),
                value.optString("reasoning", "xhigh"), value.optString("status", "READY"),
                value.optNullableString("actualModel"),
                value.optNullableString("actualReasoning"),
                value.optString("selectionStatus", "UNKNOWN"),
                value.optNullableString("selectionError")
                    ?: "actual_selection_not_reported_by_background_exec",
                value.optNullableDouble("fiveHourRemaining"),
                value.optNullableDouble("weeklyRemaining"),
                value.optNullableString("fiveHourReset"),
                value.optNullableString("weeklyReset"),
                value.optNullableString("limitsCheckedAt"),
                value.optString("limitsStatus", "STALE"),
                value.optNullableString("limitsError") ?: "not_checked",
                additionalWindows,
                value.optString("plan", "-"),
                buildMap {
                    value.optJSONObject("availableModels")?.let { models ->
                        models.keys().forEach { model ->
                            val levels = models.optJSONArray(model)
                            put(model, buildList {
                                if (levels != null) for (i in 0 until levels.length()) add(levels.optString(i))
                            })
                        }
                    }
                },
                value.optNullableString("capabilitiesCheckedAt"),
                value.optString("capabilitiesStatus", "UNKNOWN"),
                value.optNullableString("capabilitiesError") ?: "not_checked",
                value.optString("sessionHealth", "UNKNOWN"),
            )
        }
        projects.clear()
        root.getJSONArray("projects").forEachObject { value ->
            projects += AgentHubProject(
                value.getString("id"), value.getString("name"), value.getString("runtimePath"),
                value.optBoolean("allowCrossProjectRead", true),
            )
        }
        messages.clear()
        root.optJSONArray("messages")?.forEachObject { value ->
            val attachments = mutableListOf<AgentHubAttachment>()
            value.optJSONArray("attachments")?.forEachObject { item ->
                attachments += AgentHubAttachment(
                    item.getString("name"), item.optString("mimeType", "application/octet-stream"),
                    item.getString("relativePath"), item.optLong("sizeBytes", 0L),
                )
            }
            messages += AgentHubMessage(
                value.getString("id"), value.getString("projectId"), value.getString("role"),
                value.getString("text"), value.getLong("createdAt"),
                if (value.isNull("accountId")) null else value.optString("accountId"), attachments,
            )
        }
        require(accounts.isNotEmpty() && projects.isNotEmpty())
        activeAccountId = root.optString("activeAccountId", accounts.first().id)
        activeProjectId = root.optString("activeProjectId", projects.first().id)
        if (accounts.none { it.id == activeAccountId }) activeAccountId = accounts.first().id
        if (projects.none { it.id == activeProjectId }) activeProjectId = projects.first().id
    }

    companion object {
        const val SCHEMA = "solum.agent_hub.state"
        val PRODUCTION_PLUS_KEYS = listOf("plus5", "plus10", "plus11", "plus12", "plus13")
        fun isValidProfileKey(value: String): Boolean =
            value == "old" || value == "plus" || Regex("plus[1-9][0-9]*").matches(value)
    }
}

private inline fun JSONArray.forEachObject(block: (JSONObject) -> Unit) {
    for (index in 0 until length()) block(getJSONObject(index))
}

private fun JSONObject.optNullableDouble(key: String): Double? =
    if (!has(key) || isNull(key)) null else optDouble(key).takeIf { it.isFinite() }

private fun JSONObject.optNullableString(key: String): String? =
    if (!has(key) || isNull(key)) null else optString(key).trim().takeIf { it.isNotEmpty() }
