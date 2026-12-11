package com.solum.companion

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.util.UUID

data class AgentHubLiveResumeState(
    var projectId: String,
    var projectName: String,
    var goal: String = "Продолжать текущую работу Solum без потери контекста.",
    var currentTask: String = "Ожидает следующего действия",
    var currentAccount: String = "plus5",
    var currentPhase: String = "READY",
    var currentHypothesis: String = "Сначала проверить существующую truth и прошлые решения.",
    var lastGoodCheckpoint: String = "Локальное состояние сохранено",
    var filesChanged: List<String> = emptyList(),
    var dirtyState: String = "UNKNOWN",
    var lastTestResult: String = "Нет нового результата",
    var currentBlocker: String = "",
    var nextExactAction: String = "Выбрать задачу в чате",
    var lastConfirmedState: String = "READY",
    var lastRunningOperation: String = "",
    var nextRecoveryAction: String = "Проверить Git/workspace truth",
    var updatedAt: Long = System.currentTimeMillis(),
)

data class AgentHubConversationV3(
    val id: String,
    val projectId: String,
    var title: String,
    val createdAt: Long,
    var updatedAt: Long,
)

data class AgentHubDecisionMemory(
    val id: String,
    val projectId: String,
    val category: String,
    val title: String,
    val idea: String,
    val result: String,
    val reason: String,
    val reopenWhen: String,
    val semanticScope: String,
    val implementedScope: String,
    val measuredScope: String,
    val deviceProvenScope: String,
    val createdAt: Long,
)

data class AgentHubStructuredEvent(
    val id: String,
    val projectId: String?,
    val category: String,
    val title: String,
    val detail: String,
    val status: String,
    val createdAt: Long,
)

class AgentHubWorkspaceState(context: Context) {
    val conversations = mutableListOf<AgentHubConversationV3>()
    val decisions = mutableListOf<AgentHubDecisionMemory>()
    val events = mutableListOf<AgentHubStructuredEvent>()
    val resumeByProject = linkedMapOf<String, AgentHubLiveResumeState>()

    var activeConversationId: String = ""
    var developerMode: Boolean = false
    var limitApproachingUsedPercent: Int = 80
    var prepareSwapUsedPercent: Int = 90
    var stayOnCurrentAccountUntil: Long = 0L

    private val root = File(context.filesDir, "agent_hub")
    private val stateFile = File(root, "workspace_v3.json")

    init { load() }

    fun ensureProject(project: AgentHubProject): AgentHubLiveResumeState {
        val resume = resumeByProject.getOrPut(project.id) {
            AgentHubLiveResumeState(project.id, project.name)
        }
        resume.projectName = project.name
        if (conversations.none { it.projectId == project.id }) {
            val now = System.currentTimeMillis()
            conversations += AgentHubConversationV3("chat-" + UUID.randomUUID(), project.id, "Рабочий чат", 0L, now)
        }
        if (conversations.none { it.id == activeConversationId && it.projectId == project.id }) {
            activeConversationId = conversations.filter { it.projectId == project.id }.maxByOrNull { it.updatedAt }!!.id
        }
        return resume
    }

    fun activeConversation(project: AgentHubProject): AgentHubConversationV3 {
        ensureProject(project)
        return conversations.first { it.id == activeConversationId && it.projectId == project.id }
    }

    fun startNewChat(project: AgentHubProject): AgentHubConversationV3 {
        val now = System.currentTimeMillis()
        val conversation = AgentHubConversationV3("chat-" + UUID.randomUUID(), project.id, "Новый чат", now, now)
        conversations += conversation
        activeConversationId = conversation.id
        updateResume(project) {
            currentPhase = "READY"
            lastConfirmedState = "NEW_CHAT_READY"
            nextExactAction = "Продолжить текущую задачу в чистом диалоге"
        }
        record(project.id, "WORK", "Создан новый чат", "Проект, знания и progress сохранены.", "OK")
        return conversation
    }

    fun updateResume(project: AgentHubProject, block: AgentHubLiveResumeState.() -> Unit) {
        val state = ensureProject(project)
        state.block()
        state.projectName = project.name
        state.updatedAt = System.currentTimeMillis()
        save()
    }

    fun markTaskStarted(project: AgentHubProject, account: AgentHubAccount, task: String, operation: String) {
        updateResume(project) {
            currentTask = task.take(1200).ifBlank { "Обработка вложений" }
            currentAccount = account.profileKey
            currentPhase = "RUNNING"
            lastRunningOperation = operation
            lastConfirmedState = "TASK_ACCEPTED"
            nextRecoveryAction = "Проверить фактическое состояние операции " + operation
            nextExactAction = "Дождаться атомарного результата текущей операции"
            currentBlocker = ""
        }
        record(project.id, "WORK", "Работа начата", operation, "RUNNING")
    }

    fun markTaskFinished(project: AgentHubProject, result: String) {
        updateResume(project) {
            currentPhase = "READY"
            lastConfirmedState = "TASK_FINISHED"
            lastRunningOperation = ""
            lastTestResult = result.take(1200)
            nextRecoveryAction = "Проверить Git/workspace truth и продолжить"
            nextExactAction = extractNextAction(result) ?: "Проверить результат и выбрать следующий шаг"
        }
        record(project.id, "WORK", "Работа завершена", result.take(1200), "OK")
    }

    fun markTaskFailed(project: AgentHubProject, owner: String, reason: String) {
        updateResume(project) {
            currentPhase = "BLOCKED"
            currentBlocker = "OWNER=" + owner + " REASON_CODE=" + reason
            lastConfirmedState = "TASK_FAILED"
            lastRunningOperation = ""
            nextRecoveryAction = "Проверить first causal failure и фактический workspace state"
            nextExactAction = nextRecoveryAction
        }
        record(project.id, "ERROR", "Операция остановлена", "owner=" + owner + " reason=" + reason, "ERROR")
    }

    fun markAccountChanged(project: AgentHubProject, account: AgentHubAccount) {
        updateResume(project) {
            currentAccount = account.profileKey
            currentPhase = "READY"
            lastConfirmedState = "ACCOUNT_SWITCHED"
            nextRecoveryAction = "Проверить Git/workspace truth, затем выполнить NEXT_EXACT_ACTION"
        }
        record(project.id, "WORK", "Аккаунт переключён", "Активен " + account.displayName + "; progress сохранён.", "OK")
    }

    fun setPrepareSwap(project: AgentHubProject, account: AgentHubAccount, running: Boolean) {
        updateResume(project) {
            currentAccount = account.profileKey
            currentPhase = if (running) "FINISH_ATOMIC_OPERATION" else "READY_TO_CONTINUE_ON_ANOTHER_ACCOUNT"
            lastConfirmedState = if (running) "LIMIT_PREPARE_SWAP_RUNNING" else "READY_TO_CONTINUE_ON_ANOTHER_ACCOUNT"
            nextRecoveryAction = if (running) {
                "Дождаться текущей атомарной операции и проверить её фактический результат"
            } else {
                "Переключить Plus account, проверить Git/workspace truth и продолжить NEXT_EXACT_ACTION"
            }
        }
    }

    fun applyWorkspaceSnapshot(project: AgentHubProject, text: String): Boolean = runCatching {
        val value = JSONObject(text)
        require(value.optString("schema") == "solum.agent_hub.workspace_snapshot")
        updateResume(project) {
            dirtyState = value.optString("dirtyState", "UNKNOWN")
            filesChanged = value.optJSONArray("filesChanged").toStrings().take(60)
            lastGoodCheckpoint = value.optString("checkpoint", lastGoodCheckpoint)
            lastConfirmedState = value.optString("lastConfirmedState", lastConfirmedState)
            lastRunningOperation = value.optString("lastRunningOperation", lastRunningOperation)
            nextRecoveryAction = value.optString("nextRecoveryAction", nextRecoveryAction)
            value.optString("lastTestResult").takeIf { it.isNotBlank() }?.let { lastTestResult = it.take(1200) }
            value.optString("blocker").takeIf { it.isNotBlank() }?.let { currentBlocker = it.take(1200) }
            value.optString("nextExactAction").takeIf { it.isNotBlank() }?.let { nextExactAction = it.take(1200) }
        }
        true
    }.getOrDefault(false)

    fun record(projectId: String?, category: String, title: String, detail: String, status: String) {
        events += AgentHubStructuredEvent(
            "event-" + UUID.randomUUID(), projectId, category, title, detail.take(2000), status, System.currentTimeMillis(),
        )
        while (events.size > MAX_EVENTS) events.removeAt(0)
        save()
    }

    fun addDecision(project: AgentHubProject, category: String, title: String, idea: String, result: String, reason: String, reopenWhen: String) {
        decisions += AgentHubDecisionMemory(
            "decision-" + UUID.randomUUID(), project.id, category, title, idea, result, reason, reopenWhen,
            "", "", "", "", System.currentTimeMillis(),
        )
        while (decisions.size > MAX_DECISIONS) decisions.removeAt(0)
        record(project.id, "RESEARCH", "Решение сохранено", title + ": " + result, "OK")
    }

    fun projectDecisions(projectId: String): List<AgentHubDecisionMemory> =
        decisions.filter { it.projectId == projectId }.sortedByDescending { it.createdAt }

    fun compactResumePrompt(project: AgentHubProject): String {
        val state = ensureProject(project)
        val memory = projectDecisions(project.id).take(12).joinToString("\n") {
            "- " + it.title + ": " + it.result + "; причина: " + it.reason + "; открыть снова: " + it.reopenWhen
        }.ifBlank { "- нет сохранённых решений" }
        return listOf(
            "SOLUM Agent Hub LIVE RESUME STATE (automatic, not a manual handoff)",
            "PROJECT=" + state.projectName,
            "GOAL=" + state.goal,
            "CURRENT_TASK=" + state.currentTask,
            "CURRENT_ACCOUNT=" + state.currentAccount,
            "CURRENT_PHASE=" + state.currentPhase,
            "CURRENT_HYPOTHESIS=" + state.currentHypothesis,
            "LAST_GOOD_CHECKPOINT=" + state.lastGoodCheckpoint,
            "FILES_CHANGED=" + state.filesChanged.joinToString(", ").ifBlank { "UNKNOWN" },
            "DIRTY_STATE=" + state.dirtyState,
            "LAST_TEST_RESULT=" + state.lastTestResult,
            "CURRENT_BLOCKER=" + state.currentBlocker.ifBlank { "NONE" },
            "NEXT_EXACT_ACTION=" + state.nextExactAction,
            "LAST_CONFIRMED_STATE=" + state.lastConfirmedState,
            "LAST_RUNNING_OPERATION=" + state.lastRunningOperation.ifBlank { "NONE" },
            "NEXT_RECOVERY_ACTION=" + state.nextRecoveryAction,
            "",
            "COMPACT DECISION MEMORY",
            memory,
            "",
            "Startup: read small Solum law + this state, verify branch/HEAD/dirty/checkpoint, then continue.",
            "Do not read the full project or manual HANDOFF.md unless exact evidence requires it.",
        ).joinToString("\n")
    }

    @Synchronized
    fun save() {
        root.mkdirs()
        val temporary = File(root, "workspace_v3.json.tmp")
        val backup = File(root, "workspace_v3.json.bak")
        temporary.writeText(toJson().toString(2), Charsets.UTF_8)
        check(temporary.length() > 0L) { "workspace_state_empty" }
        if (stateFile.isFile) Files.copy(stateFile.toPath(), backup.toPath(), StandardCopyOption.REPLACE_EXISTING)
        runCatching {
            Files.move(temporary.toPath(), stateFile.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
        }.recoverCatching {
            Files.move(temporary.toPath(), stateFile.toPath(), StandardCopyOption.REPLACE_EXISTING)
        }.getOrElse { throw IllegalStateException("workspace_state_commit_failed", it) }
    }

    fun exportJson(): String = toJson().toString(2)

    fun restoreJson(text: String): Boolean = runCatching {
        val value = JSONObject(text)
        require(value.optString("schema") == SCHEMA)
        val temporary = File(root, "workspace_v3.restore.json")
        temporary.writeText(value.toString(2), Charsets.UTF_8)
        Files.move(temporary.toPath(), stateFile.toPath(), StandardCopyOption.REPLACE_EXISTING)
    }.isSuccess

    private fun load() {
        if (!stateFile.isFile || stateFile.length() == 0L) return
        runCatching {
            val value = JSONObject(stateFile.readText(Charsets.UTF_8))
            require(value.optString("schema") == SCHEMA)
            activeConversationId = value.optString("activeConversationId")
            developerMode = value.optBoolean("developerMode", false)
            limitApproachingUsedPercent = value.optInt("limitApproachingUsedPercent", 80).coerceIn(50, 98)
            prepareSwapUsedPercent = value.optInt("prepareSwapUsedPercent", 90).coerceIn(limitApproachingUsedPercent + 1, 99)
            stayOnCurrentAccountUntil = value.optLong("stayOnCurrentAccountUntil", 0L)
            value.optJSONArray("conversations")?.eachObject { item ->
                conversations += AgentHubConversationV3(item.getString("id"), item.getString("projectId"), item.optString("title", "Чат"), item.optLong("createdAt"), item.optLong("updatedAt"))
            }
            value.optJSONArray("resume")?.eachObject { item ->
                val state = AgentHubLiveResumeState(
                    item.getString("projectId"), item.optString("projectName", "SOLUM"), item.optString("goal"),
                    item.optString("currentTask"), item.optString("currentAccount", "plus5"),
                    item.optString("currentPhase", "READY"), item.optString("currentHypothesis"),
                    item.optString("lastGoodCheckpoint"), item.optJSONArray("filesChanged").toStrings().take(60),
                    item.optString("dirtyState", "UNKNOWN"), item.optString("lastTestResult"),
                    item.optString("currentBlocker"), item.optString("nextExactAction"),
                    item.optString("lastConfirmedState", "READY"), item.optString("lastRunningOperation"),
                    item.optString("nextRecoveryAction"), item.optLong("updatedAt"),
                )
                resumeByProject[state.projectId] = state
            }
            value.optJSONArray("decisions")?.eachObject { item ->
                decisions += AgentHubDecisionMemory(
                    item.getString("id"), item.getString("projectId"), item.optString("category", "Решение"),
                    item.getString("title"), item.optString("idea"), item.optString("result"), item.optString("reason"),
                    item.optString("reopenWhen"), item.optString("semanticScope"), item.optString("implementedScope"),
                    item.optString("measuredScope"), item.optString("deviceProvenScope"), item.optLong("createdAt"),
                )
            }
            value.optJSONArray("events")?.eachObject { item ->
                events += AgentHubStructuredEvent(
                    item.getString("id"), item.optNullable("projectId"), item.optString("category", "WORK"),
                    item.getString("title"), item.optString("detail"), item.optString("status", "INFO"), item.optLong("createdAt"),
                )
            }
        }.onFailure {
            conversations.clear(); decisions.clear(); events.clear(); resumeByProject.clear()
        }
    }

    private fun toJson() = JSONObject().apply {
        put("schema", SCHEMA); put("schemaVersion", 1)
        put("activeConversationId", activeConversationId); put("developerMode", developerMode)
        put("limitApproachingUsedPercent", limitApproachingUsedPercent)
        put("prepareSwapUsedPercent", prepareSwapUsedPercent)
        put("stayOnCurrentAccountUntil", stayOnCurrentAccountUntil)
        put("conversations", JSONArray().apply { conversations.forEach { item -> put(JSONObject().apply {
            put("id", item.id); put("projectId", item.projectId); put("title", item.title)
            put("createdAt", item.createdAt); put("updatedAt", item.updatedAt)
        }) } })
        put("resume", JSONArray().apply { resumeByProject.values.forEach { item -> put(item.toJson()) } })
        put("decisions", JSONArray().apply { decisions.forEach { item -> put(item.toJson()) } })
        put("events", JSONArray().apply { events.forEach { item -> put(item.toJson()) } })
    }

    private fun extractNextAction(result: String): String? {
        val line = result.lineSequence().firstOrNull {
            val upper = it.trim().uppercase()
            upper.startsWith("NEXT_ACTION:") || upper.startsWith("NEXT_EXACT_ACTION:")
        } ?: return null
        return line.substringAfter(':').trim().take(1000)
    }

    companion object {
        const val SCHEMA = "solum.agent_hub.workspace"
        const val MAX_EVENTS = 400
        const val MAX_DECISIONS = 200
    }
}

private fun AgentHubLiveResumeState.toJson() = JSONObject().apply {
    put("projectId", projectId); put("projectName", projectName); put("goal", goal); put("currentTask", currentTask)
    put("currentAccount", currentAccount); put("currentPhase", currentPhase); put("currentHypothesis", currentHypothesis)
    put("lastGoodCheckpoint", lastGoodCheckpoint); put("filesChanged", JSONArray(filesChanged)); put("dirtyState", dirtyState)
    put("lastTestResult", lastTestResult); put("currentBlocker", currentBlocker); put("nextExactAction", nextExactAction)
    put("lastConfirmedState", lastConfirmedState); put("lastRunningOperation", lastRunningOperation)
    put("nextRecoveryAction", nextRecoveryAction); put("updatedAt", updatedAt)
}

private fun AgentHubDecisionMemory.toJson() = JSONObject().apply {
    put("id", id); put("projectId", projectId); put("category", category); put("title", title); put("idea", idea)
    put("result", result); put("reason", reason); put("reopenWhen", reopenWhen); put("semanticScope", semanticScope)
    put("implementedScope", implementedScope); put("measuredScope", measuredScope)
    put("deviceProvenScope", deviceProvenScope); put("createdAt", createdAt)
}

private fun AgentHubStructuredEvent.toJson() = JSONObject().apply {
    put("id", id); put("projectId", projectId ?: JSONObject.NULL); put("category", category)
    put("title", title); put("detail", detail); put("status", status); put("createdAt", createdAt)
}

private inline fun JSONArray.eachObject(block: (JSONObject) -> Unit) {
    for (index in 0 until length()) block(getJSONObject(index))
}

private fun JSONArray?.toStrings(): List<String> {
    if (this == null) return emptyList()
    return buildList { for (index in 0 until length()) add(optString(index)) }
}

private fun JSONObject.optNullable(key: String): String? =
    if (!has(key) || isNull(key)) null else optString(key).trim().takeIf { it.isNotEmpty() }
