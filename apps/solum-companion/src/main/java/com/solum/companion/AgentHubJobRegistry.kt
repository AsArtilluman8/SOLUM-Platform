package com.solum.companion

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

data class AgentHubPendingJob(
    val jobId: String,
    val kind: String,
    val accountId: String,
    val projectId: String,
    val projectPath: String,
    val mode: String,
    val startedAt: Long,
    val statusSeen: Boolean = false,
    val conversationId: String = "",
)

class AgentHubJobRegistry(context: Context) {
    private val preferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    @Synchronized
    fun all(): List<AgentHubPendingJob> = runCatching {
        val array = JSONArray(preferences.getString(KEY, "[]"))
        buildList {
            for (index in 0 until array.length()) {
                val item = array.getJSONObject(index)
                val jobId = item.optString("jobId")
                if (!Regex("[A-Za-z0-9_-]{8,96}").matches(jobId)) continue
                add(AgentHubPendingJob(
                    jobId = jobId,
                    kind = item.optString("kind", "chat"),
                    accountId = item.optString("accountId"),
                    projectId = item.optString("projectId"),
                    projectPath = item.optString("projectPath"),
                    mode = item.optString("mode", "WRITE"),
                    startedAt = item.optLong("startedAt", System.currentTimeMillis()),
                    statusSeen = item.optBoolean("statusSeen", false),
                    conversationId = item.optString("conversationId"),
                ))
            }
        }
    }.getOrDefault(emptyList())

    @Synchronized
    fun put(job: AgentHubPendingJob) {
        val jobs = all().filterNot { it.jobId == job.jobId } + job
        write(jobs)
    }

    @Synchronized
    fun markStatusSeen(jobId: String) {
        write(all().map { if (it.jobId == jobId) it.copy(statusSeen = true) else it })
    }

    @Synchronized
    fun remove(jobId: String) {
        write(all().filterNot { it.jobId == jobId })
    }

    fun activeWriter(projectPath: String): AgentHubPendingJob? =
        all().firstOrNull { it.kind == "chat" && it.mode == "WRITE" && it.projectPath == projectPath }

    private fun write(jobs: List<AgentHubPendingJob>) {
        val array = JSONArray()
        jobs.forEach { job -> array.put(JSONObject().apply {
            put("jobId", job.jobId)
            put("kind", job.kind)
            put("accountId", job.accountId)
            put("projectId", job.projectId)
            put("projectPath", job.projectPath)
            put("mode", job.mode)
            put("startedAt", job.startedAt)
            put("statusSeen", job.statusSeen)
            put("conversationId", job.conversationId)
        }) }
        check(preferences.edit().putString(KEY, array.toString()).commit()) {
            "agent_hub_job_registry_commit_failed"
        }
    }

    companion object {
        private const val PREFS = "solum_agent_hub_jobs_v2"
        private const val KEY = "jobs"
    }
}

object AgentHubJobPolicy {
    const val START_STATUS_TIMEOUT_MS = 25_000L

    fun runtimeTimeoutMs(kind: String): Long = when (kind) {
        "preflight" -> 45_000L
        "limits" -> 120_000L
        "capabilities" -> 120_000L
        "tools" -> 120_000L
        "workspace" -> 120_000L
        "link" -> 20 * 60_000L
        "chat" -> 4 * 60 * 60_000L
        else -> 120_000L
    }
}
