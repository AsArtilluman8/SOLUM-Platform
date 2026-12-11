package com.solum.companion

import org.json.JSONObject
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

data class AgentHubProfileLimits(
    val profileKey: String,
    val plan: String,
    val status: String,
    val error: String?,
    val fiveHourRemaining: Double?,
    val weeklyRemaining: Double?,
    val fiveHourReset: String?,
    val weeklyReset: String?,
    val additionalWindows: List<AgentHubLimitWindow>,
)

data class AgentHubLimitsSnapshot(
    val checkedAt: String,
    val profiles: Map<String, AgentHubProfileLimits>,
)

data class AgentHubLimitsApplyResult(
    val ready: Int,
    val errors: Int,
    val missing: Int,
)

enum class AgentHubLimitState {
    NORMAL,
    LIMIT_APPROACHING,
    PREPARE_SWAP,
    UNKNOWN,
}

data class AgentHubLimitTruth(
    val usedPercent: Double?,
    val remainingPercent: Double?,
    val state: AgentHubLimitState,
    val reason: String,
)

data class AgentHubProfileCapabilities(
    val profileKey: String,
    val status: String,
    val models: Map<String, List<String>>,
    val error: String?,
)

data class AgentHubCapabilitiesSnapshot(
    val checkedAt: String,
    val profiles: Map<String, AgentHubProfileCapabilities>,
)

data class AgentHubSessionTruth(
    val account: String,
    val requestedModel: String,
    val actualModel: String?,
    val requestedReasoning: String,
    val actualReasoning: String?,
    val health: String,
    val reasonCode: String?,
    val timestamp: String,
)

object AgentHubControlTruth {
    private val extraWindowPattern = Regex("^(\\d+)m=([0-9]+(?:\\.[0-9]+)?)%$")
    private val localTime = DateTimeFormatter.ofPattern("dd.MM.yyyy HH:mm")
    private const val STALE_AFTER_MS = 15 * 60_000L

    fun parseLimits(text: String): AgentHubLimitsSnapshot {
        val root = JSONObject(text)
        require(root.optString("schema") == "solum.agent_hub.limits") { "limits_schema_invalid" }
        require(root.optInt("schemaVersion") == 1) { "limits_schema_version_unsupported" }
        val checkedAt = root.optString("checkedAt").trim()
        require(checkedAt.isNotEmpty()) { "limits_checked_at_missing" }
        OffsetDateTime.parse(checkedAt)
        val values = linkedMapOf<String, AgentHubProfileLimits>()
        val profiles = root.getJSONArray("profiles")
        for (index in 0 until profiles.length()) {
            val item = profiles.getJSONObject(index)
            val profile = item.optString("profile").trim()
            require(AgentHubStore.isValidProfileKey(profile)) { "limits_profile_invalid" }
            require(profile !in values) { "limits_profile_duplicate" }
            val rawStatus = item.optString("status", "ERROR").trim().uppercase()
            val error = item.optNullableText("error")
            val extras = mutableListOf<AgentHubLimitWindow>()
            item.optJSONArray("extras")?.let { array ->
                for (itemIndex in 0 until array.length()) {
                    val match = extraWindowPattern.matchEntire(array.optString(itemIndex).trim())
                        ?: continue
                    val duration = match.groupValues[1].toIntOrNull() ?: continue
                    val remaining = match.groupValues[2].toDoubleOrNull() ?: continue
                    if (duration > 0 && remaining.isFinite()) {
                        extras += AgentHubLimitWindow(duration, remaining.coerceIn(0.0, 100.0))
                    }
                }
            }
            val five = item.optRemaining("five")
            val weekly = item.optRemaining("weekly")
            val normalizedStatus = when {
                rawStatus == "OK" && (five != null || weekly != null || extras.isNotEmpty()) -> "READY"
                rawStatus == "OK" -> "ERROR"
                rawStatus.startsWith("LIMIT:") -> "READY"
                rawStatus == "NO AUTH" -> "ERROR"
                rawStatus == "TIMEOUT" -> "ERROR"
                else -> "ERROR"
            }
            val normalizedError = when {
                normalizedStatus == "READY" -> null
                !error.isNullOrBlank() -> error
                rawStatus == "OK" -> "backend_returned_no_rate_limit_windows"
                else -> rawStatus.lowercase().replace(' ', '_')
            }
            values[profile] = AgentHubProfileLimits(
                profileKey = profile,
                plan = item.optString("plan", "-").ifBlank { "-" },
                status = normalizedStatus,
                error = normalizedError,
                fiveHourRemaining = five,
                weeklyRemaining = weekly,
                fiveHourReset = item.optReset("five_reset"),
                weeklyReset = item.optReset("weekly_reset"),
                additionalWindows = extras,
            )
        }
        return AgentHubLimitsSnapshot(checkedAt, values)
    }

    fun parseCapabilities(text: String): AgentHubCapabilitiesSnapshot {
        val root = JSONObject(text)
        require(root.optString("schema") == "solum.agent_hub.capabilities") { "capabilities_schema_invalid" }
        require(root.optInt("schemaVersion") == 1) { "capabilities_version_unsupported" }
        val checkedAt = root.optString("checkedAt").trim()
        require(checkedAt.isNotEmpty()) { "capabilities_checked_at_missing" }
        OffsetDateTime.parse(checkedAt)
        val profiles = linkedMapOf<String, AgentHubProfileCapabilities>()
        val array = root.getJSONArray("profiles")
        for (index in 0 until array.length()) {
            val item = array.getJSONObject(index)
            val profile = item.optString("profile").trim()
            require(profile in AgentHubStore.PRODUCTION_PLUS_KEYS) { "capabilities_profile_invalid" }
            val models = linkedMapOf<String, List<String>>()
            item.optJSONObject("models")?.let { values ->
                values.keys().forEach { model ->
                    val levels = values.optJSONArray(model)
                    if (Regex("[A-Za-z0-9._-]{2,96}").matches(model) && levels != null) {
                        models[model] = buildList {
                            for (levelIndex in 0 until levels.length()) {
                                val level = levels.optString(levelIndex)
                                if (level in REASONING_LEVELS) add(level)
                            }
                        }.distinct()
                    }
                }
            }
            val status = if (item.optString("status") == "READY" && models.isNotEmpty()) "READY" else "ERROR"
            profiles[profile] = AgentHubProfileCapabilities(
                profile, status, models,
                item.optNullableText("error") ?: if (status == "READY") null else "models_unavailable",
            )
        }
        return AgentHubCapabilitiesSnapshot(checkedAt, profiles)
    }

    fun applyCapabilities(accounts: List<AgentHubAccount>, snapshot: AgentHubCapabilitiesSnapshot) {
        accounts.filter { it.profileKey in AgentHubStore.PRODUCTION_PLUS_KEYS }.forEach { account ->
            val value = snapshot.profiles[account.profileKey]
            account.capabilitiesCheckedAt = snapshot.checkedAt
            if (value == null) {
                account.availableModels = emptyMap()
                account.capabilitiesStatus = "ERROR"
                account.capabilitiesError = "profile_missing_from_capabilities"
            } else {
                account.availableModels = value.models
                account.capabilitiesStatus = value.status
                account.capabilitiesError = value.error
            }
        }
    }

    fun parseSessionTruth(text: String): AgentHubSessionTruth {
        val root = JSONObject(text)
        require(root.optString("schema") == "solum.agent_hub.session_truth") { "session_truth_schema_invalid" }
        require(root.optInt("schemaVersion") == 1) { "session_truth_version_unsupported" }
        return AgentHubSessionTruth(
            root.getString("account"), root.getString("requestedModel"), root.optNullableText("actualModel"),
            root.getString("requestedReasoning"), root.optNullableText("actualReasoning"),
            root.optString("health", "ERROR"), root.optNullableText("reasonCode"), root.optString("timestamp"),
        )
    }

    fun applySessionTruth(account: AgentHubAccount, truth: AgentHubSessionTruth): Boolean {
        account.actualModel = truth.actualModel
        account.actualReasoning = truth.actualReasoning
        account.sessionHealth = truth.health
        val exact = truth.health == "OK" && truth.requestedModel == truth.actualModel &&
            truth.requestedReasoning == truth.actualReasoning
        account.selectionStatus = if (exact) "APPLIED" else "ERROR"
        account.selectionError = if (exact) null else truth.reasonCode ?: "requested_actual_mismatch"
        return exact
    }

    fun applyLimits(
        accounts: List<AgentHubAccount>,
        requestedProfileKeys: Set<String>,
        snapshot: AgentHubLimitsSnapshot,
    ): AgentHubLimitsApplyResult {
        var ready = 0
        var errors = 0
        var missing = 0
        accounts.filter { it.profileKey in requestedProfileKeys }.forEach { account ->
            val value = snapshot.profiles[account.profileKey]
            if (value == null) {
                account.limitsStatus = "ERROR"
                account.limitsError = "profile_missing_from_limits_response"
                account.limitsCheckedAt = snapshot.checkedAt
                missing += 1
            } else {
                account.plan = value.plan
                account.fiveHourRemaining = value.fiveHourRemaining
                account.weeklyRemaining = value.weeklyRemaining
                account.fiveHourReset = value.fiveHourReset
                account.weeklyReset = value.weeklyReset
                account.additionalLimitWindows = value.additionalWindows
                account.limitsCheckedAt = snapshot.checkedAt
                account.limitsStatus = value.status
                account.limitsError = value.error
                if (value.status == "READY") ready += 1 else errors += 1
            }
        }
        return AgentHubLimitsApplyResult(ready, errors, missing)
    }

    fun markLimitsPending(accounts: List<AgentHubAccount>, profileKeys: Set<String>) {
        accounts.filter { it.profileKey in profileKeys }.forEach {
            it.limitsStatus = "LOADING"
            it.limitsError = null
        }
    }

    fun markLimitsFailure(accounts: List<AgentHubAccount>, profileKeys: Set<String>, reason: String) {
        accounts.filter { it.profileKey in profileKeys }.forEach {
            it.limitsStatus = "ERROR"
            it.limitsError = reason.take(240)
        }
    }

    fun checkedAtLocal(value: String?): String? = runCatching {
        value?.let { OffsetDateTime.parse(it).atZoneSameInstant(ZoneId.systemDefault()).format(localTime) }
    }.getOrNull()

    fun effectiveLimitsStatus(account: AgentHubAccount, nowMillis: Long = System.currentTimeMillis()): String {
        if (account.limitsStatus != "READY") return account.limitsStatus
        val checked = runCatching { account.limitsCheckedAt?.let { OffsetDateTime.parse(it).toInstant().toEpochMilli() } }.getOrNull()
            ?: return "STALE"
        return if (nowMillis - checked > STALE_AFTER_MS) "STALE" else "READY"
    }

    fun windowLabel(durationMinutes: Int): String = when (durationMinutes) {
        300 -> "5 часов"
        10080 -> "Неделя"
        43200 -> "30 дней"
        else -> if (durationMinutes % 1440 == 0) {
            "${durationMinutes / 1440} дн."
        } else {
            "$durationMinutes мин."
        }
    }

    fun modelActualLabel(account: AgentHubAccount): String = when (account.selectionStatus) {
        "APPLIED" -> "Фактически: ${account.actualModel ?: "?"} / ${account.actualReasoning ?: "?"}"
        "ERROR" -> "Фактически: ошибка — ${account.selectionError ?: "unknown"}"
        else -> "Фактически: неизвестно — ${account.selectionError ?: "нет readback"}"
    }

    fun limitTruth(
        account: AgentHubAccount,
        approachingUsedPercent: Int = 80,
        prepareSwapUsedPercent: Int = 90,
        nowMillis: Long = System.currentTimeMillis(),
    ): AgentHubLimitTruth {
        if (effectiveLimitsStatus(account, nowMillis) != "READY") {
            return AgentHubLimitTruth(null, null, AgentHubLimitState.UNKNOWN, "limits_not_fresh")
        }
        val remaining = buildList {
            account.fiveHourRemaining?.let(::add)
            account.weeklyRemaining?.let(::add)
            account.additionalLimitWindows.forEach { add(it.remaining) }
        }.minOrNull()?.coerceIn(0.0, 100.0)
            ?: return AgentHubLimitTruth(null, null, AgentHubLimitState.UNKNOWN, "no_limit_windows")
        val used = 100.0 - remaining
        val state = when {
            used >= prepareSwapUsedPercent -> AgentHubLimitState.PREPARE_SWAP
            used >= approachingUsedPercent -> AgentHubLimitState.LIMIT_APPROACHING
            else -> AgentHubLimitState.NORMAL
        }
        return AgentHubLimitTruth(used, remaining, state, "minimum_remaining_across_reported_windows")
    }

    fun recommendAccount(
        accounts: List<AgentHubAccount>,
        currentAccountId: String,
        approachingUsedPercent: Int = 80,
        prepareSwapUsedPercent: Int = 90,
    ): AgentHubAccount? = accounts.asSequence()
        .filter { it.id != currentAccountId && it.profileKey in AgentHubStore.PRODUCTION_PLUS_KEYS }
        .map { it to limitTruth(it, approachingUsedPercent, prepareSwapUsedPercent) }
        .filter { (account, truth) ->
            truth.remainingPercent != null && truth.state != AgentHubLimitState.PREPARE_SWAP &&
                account.status == "READY" && account.capabilitiesStatus == "READY" &&
                account.availableModels["gpt-5.6-sol"]?.contains("xhigh") == true
        }
        .maxByOrNull { (_, truth) -> truth.remainingPercent ?: -1.0 }
        ?.first

    private fun JSONObject.optRemaining(key: String): Double? =
        if (!has(key) || isNull(key)) null else optDouble(key).takeIf { it.isFinite() }?.coerceIn(0.0, 100.0)

    private fun JSONObject.optReset(key: String): String? =
        if (!has(key) || isNull(key)) null else optString(key).trim().takeIf { it.isNotEmpty() && it != "-" }

    private fun JSONObject.optNullableText(key: String): String? =
        if (!has(key) || isNull(key)) null else optString(key).trim().takeIf { it.isNotEmpty() }

    val REASONING_LEVELS = setOf("auto", "low", "medium", "high", "xhigh", "max", "ultra")
}
