package com.solum.companion

import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.OpenableColumns
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import org.json.JSONObject
import java.util.UUID

class AgentHubActivity : Activity() {
    private val store by lazy { AgentHubStore(this) }
    private val jobs by lazy { AgentHubJobRegistry(this) }
    private val handler = Handler(Looper.getMainLooper())
    private lateinit var screen: FrameLayout
    private var currentTab = Tab.CHAT
    private val pendingAttachments = mutableListOf<AgentHubAttachment>()
    private var pendingAttachmentLabel: TextView? = null
    private val activePolls = mutableMapOf<String, Runnable>()

    private val folderRequest = 5101
    private val attachmentRequest = 5102
    private val termuxPermissionRequest = 5103
    private val prefsName = "solum_companion_output"
    private val treeKey = "saf_output_tree_uri"
    private val jobPrefs = "solum_agent_hub_jobs"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        title = "SOLUM Agent Hub"
        window.statusBarColor = BG
        window.navigationBarColor = BG
        setContentView(buildRoot())
        showTab(Tab.CHAT)
        requestTermuxPermissionIfNeeded()
        resumePendingJobs()
    }

    override fun onDestroy() {
        activePolls.values.forEach(handler::removeCallbacks)
        activePolls.clear()
        super.onDestroy()
    }

    private fun buildRoot(): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setBackgroundColor(BG)
        addView(LinearLayout(this@AgentHubActivity).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(18), dp(14), dp(18), dp(10))
            addView(label("SOLUM", 21f, true).apply { setTextColor(ACCENT) })
            addView(label("  Agent Hub", 18f, true))
        })
        screen = FrameLayout(this@AgentHubActivity)
        addView(screen, LinearLayout.LayoutParams(-1, 0, 1f))
        addView(LinearLayout(this@AgentHubActivity).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(8), dp(6), dp(8), dp(8))
            listOf(
                Triple(Tab.CHAT, "Чат", "●"), Triple(Tab.PROJECTS, "Проекты", "▦"),
                Triple(Tab.ACCOUNTS, "Аккаунты", "◉"), Triple(Tab.MORE, "Ещё", "⋯"),
            ).forEach { (tab, name, icon) ->
                addView(navButton("$icon\n$name") { showTab(tab) }, LinearLayout.LayoutParams(0, dp(58), 1f))
            }
        })
    }

    private fun showTab(tab: Tab) {
        currentTab = tab
        screen.removeAllViews()
        screen.addView(when (tab) {
            Tab.CHAT -> chatScreen()
            Tab.PROJECTS -> projectsScreen()
            Tab.ACCOUNTS -> accountsScreen()
            Tab.MORE -> moreScreen()
        })
    }

    private fun chatScreen(): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(14), dp(4), dp(14), dp(8))
        val account = store.activeAccount()
        val project = store.activeProject()
        addView(card().apply {
            orientation = LinearLayout.VERTICAL
            addView(label(project.name, 17f, true))
            addView(label("${account.displayName}  •  запрос: ${modelLabel(account)}", 13f).apply { setTextColor(MUTED) })
            addView(label(AgentHubControlTruth.modelActualLabel(account), 12f).apply { setTextColor(MUTED) })
            val projectJobs = jobs.all().filter { it.projectId == project.id }
            if (projectJobs.isNotEmpty()) {
                addView(label("Активно: ${projectJobs.size} • " + projectJobs.joinToString { if (it.mode == "READ_ONLY") "чтение" else "запись" }, 12f).apply {
                    setTextColor(WARN)
                })
            }
        })

        val messageColumn = LinearLayout(this@AgentHubActivity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, dp(8), 0, dp(8))
            val visible = store.projectMessages().takeLast(60)
            if (visible.isEmpty()) {
                addView(label("Локальная история проекта пуста. Напишите первую задачу.", 15f).apply {
                    setTextColor(MUTED); gravity = Gravity.CENTER; setPadding(dp(12), dp(42), dp(12), dp(20))
                })
            }
            visible.forEach { addView(messageBubble(it)) }
        }
        val scroll = ScrollView(this@AgentHubActivity).apply {
            isFillViewport = true
            addView(messageColumn)
        }
        addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        scroll.post { scroll.fullScroll(View.FOCUS_DOWN) }

        pendingAttachmentLabel = label("", 12f).apply { setTextColor(MUTED) }
        addView(pendingAttachmentLabel)
        refreshAttachmentLabel()

        val input = EditText(this@AgentHubActivity).apply {
            hint = "Задача для агента…"
            setHintTextColor(MUTED)
            setTextColor(TEXT)
            textSize = 16f
            minLines = 2
            maxLines = 6
            setPadding(dp(14), dp(10), dp(14), dp(10))
            background = rounded(PANEL, 14f, STROKE)
        }
        addView(input, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(5) })
        val readOnly = CheckBox(this@AgentHubActivity).apply {
            text = "Только чтение — можно параллельно с работающим агентом"
            setTextColor(TEXT)
            minHeight = dp(44)
        }
        addView(readOnly)
        addView(LinearLayout(this@AgentHubActivity).apply {
            orientation = LinearLayout.HORIZONTAL
            addView(actionButton("＋ Файл") { chooseAttachments() }, LinearLayout.LayoutParams(0, dp(50), 1f))
            addView(actionButton("Отправить  ➜", true) {
                val request = input.text.toString().trim()
                if (request.isBlank() && pendingAttachments.isEmpty()) toast("Введите задачу")
                else sendChat(request, readOnly.isChecked)
            }, LinearLayout.LayoutParams(0, dp(50), 1.35f).apply { marginStart = dp(8) })
        }.also { it.setPadding(0, dp(8), 0, 0) })
    }

    private fun projectsScreen(): View = scrollScreen {
        addView(sectionHeader("Проекты", "Раздельная память и рабочая папка"))
        store.projects.forEach { project ->
            addView(card().apply {
                orientation = LinearLayout.VERTICAL
                addView(label((if (project.id == store.activeProjectId) "●  " else "") + project.name, 17f, true))
                addView(label(project.runtimePath, 12f).apply { setTextColor(MUTED) })
                addView(label(if (project.allowCrossProjectRead) "Другие проекты: чтение только по запросу" else "Другие проекты: изолированы", 12f).apply { setTextColor(MUTED) })
                addView(rowButtons(
                    "Открыть" to { store.activeProjectId = project.id; store.save(); backupState(); showTab(Tab.CHAT) },
                    "Изменить" to { editProject(project) },
                    "Удалить" to { confirmDeleteProject(project) },
                ))
            })
        }
        addView(actionButton("＋ Новый проект", true) { addProject() })
    }

    private fun accountsScreen(): View = scrollScreen {
        addView(sectionHeader("Аккаунты", "Остаток лимитов, свежесть и фактически применённые настройки"))
        addView(actionButton("↻ Обновить лимиты", true) { refreshLimits() })
        store.accounts.forEach { account -> addView(accountCard(account)) }
        addView(actionButton("＋ Привязать plusN") { addAccount() })
    }

    private fun accountCard(account: AgentHubAccount): View = card().apply {
        orientation = LinearLayout.VERTICAL
        addView(label((if (account.id == store.activeAccountId) "●  " else "") + account.displayName, 17f, true))
        addView(label("Профиль: ${account.profileKey}  •  запрос: ${modelLabel(account)}", 12f).apply { setTextColor(MUTED) })
        addView(label(AgentHubControlTruth.modelActualLabel(account), 12f).apply { setTextColor(MUTED) })
        val limitsStatus = AgentHubControlTruth.effectiveLimitsStatus(account)
        addView(label("План: ${account.plan}  •  авторизация: ${account.status}  •  лимиты: $limitsStatus", 12f).apply {
            setTextColor(statusColor(limitsStatus))
        })
        AgentHubControlTruth.checkedAtLocal(account.limitsCheckedAt)?.let { checked ->
            addView(label("Проверено: $checked (местное время)", 12f).apply { setTextColor(MUTED) })
        }
        val limitsFresh = limitsStatus == "READY"
        addView(limitLine("5 часов", account.fiveHourRemaining, account.fiveHourReset, limitsFresh))
        addView(limitLine("Неделя", account.weeklyRemaining, account.weeklyReset, limitsFresh))
        account.additionalLimitWindows.forEach { window ->
            addView(limitLine(AgentHubControlTruth.windowLabel(window.durationMinutes), window.remaining, window.reset, limitsFresh))
        }
        account.limitsError?.takeIf { limitsStatus != "READY" }?.let { error ->
            addView(label("Причина: $error", 12f).apply { setTextColor(WARN) })
        }
        addView(rowButtons(
            "Выбрать" to { store.activeAccountId = account.id; store.save(); backupState(); showTab(Tab.ACCOUNTS) },
            "Настроить" to { editAccount(account) },
            "Удалить" to { confirmDeleteAccount(account) },
        ))
    }

    private fun limitLine(title: String, remaining: Double?, reset: String?, fresh: Boolean): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(0, dp(8), 0, 0)
        val resetText = reset?.let { " • сброс через $it" }.orEmpty()
        addView(label("$title: ${remaining?.let { "${formatPercent(it)} осталось" } ?: "нет данных"}$resetText", 12f))
        if (remaining != null) {
            addView(ProgressBar(this@AgentHubActivity, null, android.R.attr.progressBarStyleHorizontal).apply {
                max = 100
                progress = remaining.toInt().coerceIn(0, 100)
                progressTintList = android.content.res.ColorStateList.valueOf(
                    if (!fresh) MUTED else if (remaining < 20) WARN else ACCENT,
                )
            }, LinearLayout.LayoutParams(-1, dp(8)))
        }
    }

    private fun moreScreen(): View = scrollScreen {
        addView(sectionHeader("Локальные данные", "Чаты хранятся в приложении и резервируются в SOLUMCreative"))
        addView(card().apply {
            orientation = LinearLayout.VERTICAL
            addView(label(if (treeUri() == null) "Папка SOLUMCreative не выбрана" else "SOLUMCreative подключена", 16f, true))
            addView(label("Резервная копия содержит проекты, сообщения и настройки, но не пароли и не auth.json.", 13f).apply { setTextColor(MUTED) })
            addView(actionButton("Выбрать папку SOLUMCreative", true) { chooseOutputFolder() })
            addView(actionButton("Создать резервную копию") { backupState(true) })
            addView(actionButton("Восстановить latest backup") { restoreBackup() })
        })
        addView(sectionHeader("Системные инструменты", "Обычная работа не требует команд в Termux"))
        val preflight = AgentHubTermuxBridge.localPreflight(this@AgentHubActivity)
        val remotePreflight = getSharedPreferences(jobPrefs, MODE_PRIVATE)
            .getString(PREFLIGHT_RESULT_KEY, "Ещё не проверено") ?: "Ещё не проверено"
        addView(card().apply {
            orientation = LinearLayout.VERTICAL
            addView(label(
                if (preflight.ready) "Android ↔ Termux: локальное разрешение есть" else "Android ↔ Termux: не готово",
                15f, true,
            ).apply { setTextColor(if (preflight.ready) SUCCESS else WARN) })
            addView(label("Локально: ${preflight.reason}", 12f).apply { setTextColor(MUTED) })
            addView(label("Полная проверка: $remotePreflight", 12f).apply { setTextColor(MUTED) })
            addView(actionButton("Проверить связь с Termux", true) { runTermuxPreflight() })
        })
        addView(actionButton("Открыть диагностику SOLUM") {
            startActivity(Intent(this@AgentHubActivity, MainActivity::class.java))
        })
        addView(label("Первый запуск требует один раз разрешить Termux:RUN_COMMAND и включить allow-external-apps=true в Termux. Команды моста жёстко ограничены chat / limits / link-account.", 13f).apply {
            setTextColor(MUTED); setPadding(dp(4), dp(14), dp(4), dp(12))
        })
    }

    private fun sendChat(request: String, readOnly: Boolean) {
        val tree = requireTree() ?: return
        val account = store.activeAccount()
        val project = store.activeProject()
        val mode = if (readOnly) "READ_ONLY" else "WRITE"
        if (mode == "WRITE" && jobs.activeWriter(project.runtimePath) != null) {
            toast("В этом repo уже работает агент с записью. Откройте текущую работу или включите «Только чтение».")
            return
        }
        val attached = pendingAttachments.toList()
        val modeBoundary = if (readOnly) {
            "Режим этой сессии: READ_ONLY. Не изменяй файлы, не запускай build и не выполняй внешние записи."
        } else {
            "Режим этой сессии: WRITE. Соблюдай project rules; destructive actions и выход за repo запрещены."
        }
        val prompt = "$modeBoundary\n\n${store.buildAgentPrompt(request, attached)}"
        val job = newJob()
        val write = SolumDeviceAgentState.writeBytesViaSaf(
            this, tree, AgentHubTermuxBridge.requestPath(job), prompt.toByteArray(), "text/plain",
        )
        if (!write.success) { toast("Не удалось записать задачу: ${write.reason}"); return }
        val started = AgentHubTermuxBridge.start(this, "chat", listOf(
            job, account.profileKey, project.id, project.runtimePath, account.model, account.reasoning, mode,
        ))
        if (!started.started) { toast(bridgeFailureText(started.reason)); return }
        account.actualModel = null
        account.actualReasoning = null
        account.selectionStatus = "UNKNOWN"
        account.selectionError = "actual_selection_not_reported_by_background_exec"
        store.addMessage("user", request.ifBlank { "[Вложения]" }, account.id, attached)
        pendingAttachments.clear()
        val pending = AgentHubPendingJob(
            job, "chat", account.id, project.id, project.runtimePath, mode, System.currentTimeMillis(),
        )
        jobs.put(pending)
        toast("Агент запущен")
        showTab(Tab.CHAT)
        pollJob(pending)
    }

    private fun refreshLimits() {
        requireTree() ?: return
        val profileKeys = store.accounts.map { it.profileKey }.toSet()
        if (profileKeys.isEmpty()) { toast("Нет зарегистрированных профилей"); return }
        val job = newJob()
        AgentHubControlTruth.markLimitsPending(store.accounts, profileKeys)
        store.save()
        val result = AgentHubTermuxBridge.start(this, "limits", listOf(job, profileKeys.sorted().joinToString(",")))
        if (!result.started) {
            AgentHubControlTruth.markLimitsFailure(store.accounts, profileKeys, result.reason ?: "termux_start_failed")
            store.save(); toast(bridgeFailureText(result.reason)); showTab(Tab.ACCOUNTS); return
        }
        val pending = AgentHubPendingJob(job, "limits", "", "", "", "READ_ONLY", System.currentTimeMillis())
        jobs.put(pending)
        toast("Проверяю лимиты…")
        pollJob(pending)
    }

    private fun runTermuxPreflight() {
        requireTree() ?: return
        val local = AgentHubTermuxBridge.localPreflight(this)
        if (!local.ready) { toast(bridgeFailureText(local.reason)); showTab(Tab.MORE); return }
        val job = newJob()
        val result = AgentHubTermuxBridge.start(this, "preflight", listOf(job))
        if (!result.started) { toast(bridgeFailureText(result.reason)); return }
        val pending = AgentHubPendingJob(job, "preflight", "", "", "", "READ_ONLY", System.currentTimeMillis())
        jobs.put(pending)
        getSharedPreferences(jobPrefs, MODE_PRIVATE).edit().putString(PREFLIGHT_RESULT_KEY, "Проверяется…").apply()
        toast("Проверяю Termux…")
        pollJob(pending)
    }

    private fun pollJob(pending: AgentHubPendingJob) {
        if (activePolls.containsKey(pending.jobId)) return
        val poll = object : Runnable {
            override fun run() {
                val tree = treeUri() ?: return
                val status = SolumDeviceAgentState.readTextViaSaf(
                    this@AgentHubActivity, tree, AgentHubTermuxBridge.statusPath(pending.jobId), 4096,
                )?.trim()
                val elapsed = System.currentTimeMillis() - pending.startedAt
                if (status != null && !pending.statusSeen) jobs.markStatusSeen(pending.jobId)
                when {
                    status == "DONE" -> {
                        val result = SolumDeviceAgentState.readTextViaSaf(
                            this@AgentHubActivity, tree, AgentHubTermuxBridge.resultPath(pending.jobId), 8 * 1024 * 1024,
                        ).orEmpty()
                        finishJob(pending.jobId)
                        if (pending.kind == "chat") {
                            val oldProject = store.activeProjectId
                            store.activeProjectId = pending.projectId.takeIf { id -> store.projects.any { it.id == id } } ?: oldProject
                            store.addMessage("assistant", result.ifBlank { "[Пустой ответ агента]" }, pending.accountId)
                            store.activeProjectId = oldProject
                            store.save(); backupState()
                            toast("Ответ готов")
                            if (currentTab == Tab.CHAT) showTab(Tab.CHAT)
                        } else if (pending.kind == "limits") {
                            applyLimits(result)
                            if (currentTab == Tab.ACCOUNTS) showTab(Tab.ACCOUNTS)
                        } else if (pending.kind == "link") {
                            store.accounts.firstOrNull { it.id == pending.accountId }?.status = "READY"
                            store.save(); backupState(); toast("Аккаунт привязан"); showTab(Tab.ACCOUNTS)
                        } else if (pending.kind == "preflight") {
                            val ready = runCatching { JSONObject(result).optString("status") == "READY" }.getOrDefault(false)
                            val value = if (ready) "Готово: permission и allow-external-apps подтверждены запуском" else "Ошибка: неверный ответ preflight"
                            getSharedPreferences(jobPrefs, MODE_PRIVATE).edit().putString(PREFLIGHT_RESULT_KEY, value).apply()
                            toast(value)
                            if (currentTab == Tab.MORE) showTab(Tab.MORE)
                        }
                    }
                    status?.startsWith("FAILED") == true -> {
                        val result = SolumDeviceAgentState.readTextViaSaf(
                            this@AgentHubActivity, tree, AgentHubTermuxBridge.resultPath(pending.jobId), 256 * 1024,
                        ).orEmpty()
                        failPendingJob(pending, "$status ${result.take(180)}")
                    }
                    status == null && elapsed > AgentHubJobPolicy.START_STATUS_TIMEOUT_MS ->
                        failPendingJob(pending, "termux_no_status_check_allow_external_apps")
                    status == "RUNNING" && elapsed > AgentHubJobPolicy.runtimeTimeoutMs(pending.kind) ->
                        failPendingJob(pending, "${pending.kind}_runtime_timeout")
                    else -> {
                        if (pending.kind == "link") openDeviceAuthLinkOnce(pending.jobId, tree)
                        handler.postDelayed(this, 1500)
                    }
                }
            }
        }
        activePolls[pending.jobId] = poll
        handler.post(poll)
    }

    private fun applyLimits(text: String) {
        val requested = store.accounts.map { it.profileKey }.toSet()
        runCatching { AgentHubControlTruth.parseLimits(text) }
            .onSuccess { snapshot ->
                val applied = AgentHubControlTruth.applyLimits(store.accounts, requested, snapshot)
                store.save(); backupState()
                toast("Лимиты: готово ${applied.ready}, ошибок ${applied.errors + applied.missing}")
            }
            .onFailure { error ->
                AgentHubControlTruth.markLimitsFailure(store.accounts, requested, "limits_payload_invalid:${error.message}")
                store.save(); backupState(); toast("Лимиты не приняты: неверный формат")
            }
    }

    private fun addAccount() {
        val input = EditText(this).apply { hint = "plus10"; setSingleLine() }
        dialog("Новый Codex-профиль", input, "Привязать") {
            val key = input.text.toString().trim().lowercase()
            runCatching { store.addAccount(key, "CX ${key.replaceFirstChar { it.uppercase() }}") }
                .onSuccess { account ->
                    backupState()
                    requireTree() ?: return@onSuccess
                    val job = newJob()
                    val result = AgentHubTermuxBridge.start(this, "link-account", listOf(job, key))
                    if (!result.started) { account.status = "ERROR"; store.save(); toast(bridgeFailureText(result.reason)) }
                    else {
                        val pending = AgentHubPendingJob(job, "link", account.id, "", "", "READ_ONLY", System.currentTimeMillis())
                        jobs.put(pending); pollJob(pending); toast("Откройте ссылку device auth")
                    }
                }.onFailure { toast("Нужно уникальное имя plusN") }
        }
    }

    private fun editAccount(account: AgentHubAccount) {
        val name = EditText(this).apply { hint = "Название"; setText(account.displayName) }
        val model = EditText(this).apply { hint = "default / gpt-5.6-terra / gpt-5.6-sol"; setText(account.model) }
        val reasoning = EditText(this).apply { hint = "auto, low, medium, high, xhigh…"; setText(account.reasoning) }
        val body = dialogColumn(name, model, reasoning).apply {
            addView(label("Профиль ${account.profileKey} неизменяем: переименование не трогает авторизацию.", 12f).apply { setTextColor(MUTED) }, 0)
        }
        dialog("Аккаунт и модель", body, "Сохранить") {
            val m = model.text.toString().trim().ifBlank { "default" }
            val r = reasoning.text.toString().trim().lowercase()
            if (!Regex("[A-Za-z0-9._-]{2,96}|default").matches(m) || r !in REASONING) toast("Неверная модель или глубина")
            else {
                account.displayName = name.text.toString().trim().ifBlank { account.profileKey }
                account.model = m; account.reasoning = r
                account.actualModel = null; account.actualReasoning = null
                account.selectionStatus = "UNKNOWN"
                account.selectionError = "selection_changed_actual_readback_pending_next_transport"
                store.save(); backupState(); showTab(Tab.ACCOUNTS)
            }
        }
    }

    private fun confirmDeleteAccount(account: AgentHubAccount) {
        AlertDialog.Builder(this).setTitle("Удалить ${account.displayName}?")
            .setMessage("Удалится только регистрация и настройки в Agent Hub. Авторизация Termux и история проектов не удаляются.")
            .setNegativeButton("Отмена", null).setPositiveButton("Удалить") { _, _ ->
                if (!store.deleteAccount(account.id)) toast("Нельзя удалить последний аккаунт")
                else { backupState(); showTab(Tab.ACCOUNTS) }
            }.show()
    }

    private fun addProject() {
        val name = EditText(this).apply { hint = "Название проекта" }
        val path = EditText(this).apply { hint = "/mnt/termux-home/PROJECT" }
        dialog("Новый проект", dialogColumn(name, path), "Создать") {
            runCatching { store.addProject(name.text.toString(), path.text.toString()) }
                .onSuccess { backupState(); showTab(Tab.PROJECTS) }.onFailure { toast("Нужен абсолютный путь Ubuntu") }
        }
    }

    private fun editProject(project: AgentHubProject) {
        val name = EditText(this).apply { setText(project.name); hint = "Название" }
        val path = EditText(this).apply { setText(project.runtimePath); hint = "Путь" }
        val cross = CheckBox(this).apply { text = "Разрешить чтение других проектов по явному запросу"; isChecked = project.allowCrossProjectRead }
        dialog("Настройки проекта", dialogColumn(name, path, cross), "Сохранить") {
            if (!path.text.toString().trim().startsWith("/")) toast("Нужен абсолютный путь") else {
                project.name = name.text.toString().trim().ifBlank { project.name }
                project.runtimePath = path.text.toString().trim(); project.allowCrossProjectRead = cross.isChecked
                store.save(); backupState(); showTab(Tab.PROJECTS)
            }
        }
    }

    private fun confirmDeleteProject(project: AgentHubProject) {
        AlertDialog.Builder(this).setTitle("Удалить проект?")
            .setMessage("Локальная история «${project.name}» будет удалена из приложения. Сначала создайте backup, если она нужна.")
            .setNegativeButton("Отмена", null).setPositiveButton("Удалить") { _, _ ->
                if (!store.deleteProject(project.id)) toast("Нельзя удалить последний проект")
                else { backupState(); showTab(Tab.PROJECTS) }
            }.show()
    }

    private fun chooseAttachments() {
        try {
            startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                type = "*/*"; putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
                addCategory(Intent.CATEGORY_OPENABLE)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }, attachmentRequest)
        } catch (_: ActivityNotFoundException) { toast("Выбор файлов недоступен") }
    }

    private fun chooseOutputFolder() {
        startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).apply {
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION or Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION or Intent.FLAG_GRANT_PREFIX_URI_PERMISSION)
        }, folderRequest)
    }

    @Deprecated("No AndroidX ActivityResult dependency in this narrow companion module.")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode != RESULT_OK || data == null) return
        if (requestCode == folderRequest) {
            val uri = data.data ?: return
            runCatching {
                val flags = data.flags and (Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
                contentResolver.takePersistableUriPermission(uri, flags)
                getSharedPreferences(prefsName, MODE_PRIVATE).edit().putString(treeKey, uri.toString()).apply()
                backupState(true); showTab(Tab.MORE)
            }.onFailure { toast("Не удалось сохранить доступ к папке") }
        } else if (requestCode == attachmentRequest) {
            val uris = mutableListOf<Uri>()
            data.data?.let(uris::add)
            data.clipData?.let { clip -> for (i in 0 until clip.itemCount) uris += clip.getItemAt(i).uri }
            uris.distinct().take(8).forEach(::importAttachment)
            refreshAttachmentLabel()
        }
    }

    private fun importAttachment(uri: Uri) {
        val tree = requireTree() ?: return
        val meta = contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { c ->
            if (!c.moveToFirst()) null else Pair(c.getString(0) ?: "file", c.getLong(1))
        } ?: Pair("file", -1L)
        if (meta.second > MAX_ATTACHMENT) { toast("${meta.first}: больше 20 МБ"); return }
        val bytes = contentResolver.openInputStream(uri)?.use { input ->
            val out = java.io.ByteArrayOutputStream(); val buffer = ByteArray(16 * 1024); var total = 0
            while (true) { val n = input.read(buffer); if (n < 0) break; total += n; if (total > MAX_ATTACHMENT) return@use null; out.write(buffer, 0, n) }
            out.toByteArray()
        } ?: run { toast("Не удалось прочитать ${meta.first}"); return }
        val safeName = meta.first.replace(Regex("[^A-Za-zА-Яа-я0-9._-]"), "_").take(96)
        val path = "agent_hub/projects/${store.activeProjectId}/attachments/${System.currentTimeMillis()}_$safeName"
        val mime = contentResolver.getType(uri) ?: "application/octet-stream"
        val result = SolumDeviceAgentState.writeBytesViaSaf(this, tree, path, bytes, mime)
        if (result.success) pendingAttachments += AgentHubAttachment(meta.first, mime, path, bytes.size.toLong())
        else toast("Не удалось сохранить ${meta.first}: ${result.reason}")
    }

    private fun refreshAttachmentLabel() {
        pendingAttachmentLabel?.text = if (pendingAttachments.isEmpty()) "" else "Вложения: " + pendingAttachments.joinToString { it.name }
    }

    private fun backupState(showToast: Boolean = false) {
        val tree = treeUri() ?: run { if (showToast) toast("Сначала выберите SOLUMCreative") ; return }
        val result = SolumDeviceAgentState.writeBytesViaSaf(this, tree, BACKUP_PATH, store.exportJson().toByteArray(), "application/json")
        if (showToast) toast(if (result.success) "Резервная копия создана" else "Ошибка backup: ${result.reason}")
    }

    private fun restoreBackup() {
        val tree = requireTree() ?: return
        val text = SolumDeviceAgentState.readTextViaSaf(this, tree, BACKUP_PATH, 16 * 1024 * 1024)
        if (text == null) toast("Backup не найден") else AlertDialog.Builder(this).setTitle("Восстановить backup?")
            .setMessage("Текущее локальное состояние будет заменено проверенной копией.")
            .setNegativeButton("Отмена", null).setPositiveButton("Восстановить") { _, _ ->
                if (store.restoreJson(text)) { toast("Восстановлено"); showTab(Tab.CHAT) } else toast("Backup повреждён или несовместим")
            }.show()
    }

    private fun openDeviceAuthLinkOnce(job: String, tree: Uri) {
        val prefs = getSharedPreferences(jobPrefs, MODE_PRIVATE)
        if (prefs.getBoolean("opened_$job", false)) return
        val log = SolumDeviceAgentState.readTextViaSaf(this, tree, AgentHubTermuxBridge.logPath(job), 256 * 1024) ?: return
        val url = Regex("https://[^\\s]+", RegexOption.IGNORE_CASE).find(log)?.value?.trimEnd('.', ',', ')') ?: return
        val authText = log.takeLast(1400).replace(Regex("(?i)bearer\\s+[A-Za-z0-9._-]+"), "[secret hidden]")
        prefs.edit().putBoolean("opened_$job", true).apply()
        AlertDialog.Builder(this).setTitle("Привязка Codex")
            .setMessage("Код из официального device-auth процесса:\n\n$authText")
            .setNegativeButton("Позже", null)
            .setPositiveButton("Открыть браузер") { _, _ ->
                runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) }
                    .onFailure { toast("Браузер не открылся") }
            }.show()
    }

    private fun requestTermuxPermissionIfNeeded() {
        if (android.os.Build.VERSION.SDK_INT >= 23 &&
            checkSelfPermission(TERMUX_PERMISSION) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(TERMUX_PERMISSION), termuxPermissionRequest)
        }
    }

    private fun finishJob(jobId: String) {
        activePolls.remove(jobId)?.let(handler::removeCallbacks)
        jobs.remove(jobId)
    }

    private fun failPendingJob(pending: AgentHubPendingJob, reason: String) {
        finishJob(pending.jobId)
        when (pending.kind) {
            "limits" -> AgentHubControlTruth.markLimitsFailure(
                store.accounts, store.accounts.map { it.profileKey }.toSet(), reason,
            )
            "link" -> store.accounts.firstOrNull { it.id == pending.accountId }?.status = "ERROR"
            "chat" -> {
                val oldProject = store.activeProjectId
                store.activeProjectId = pending.projectId.takeIf { id -> store.projects.any { it.id == id } } ?: oldProject
                store.addMessage("assistant", "[Задача остановлена: $reason]", pending.accountId)
                store.activeProjectId = oldProject
            }
            "preflight" -> getSharedPreferences(jobPrefs, MODE_PRIVATE).edit()
                .putString(PREFLIGHT_RESULT_KEY, "Ошибка: $reason").apply()
        }
        store.save(); backupState()
        toast("Ошибка: $reason")
        if (currentTab == Tab.CHAT || currentTab == Tab.ACCOUNTS || currentTab == Tab.MORE) showTab(currentTab)
    }

    private fun resumePendingJobs() {
        jobs.all().forEach(::pollJob)
    }

    private fun bridgeFailureText(reason: String?): String = when (reason) {
        "termux_not_installed" -> "Termux не установлен"
        "termux_run_command_permission_required" -> "Разрешите SOLUM Companion запускать команды Termux"
        "termux_no_status_check_allow_external_apps" -> "Termux не принял команду. Включите allow-external-apps=true и выполните termux-reload-settings"
        else -> "Termux: ${reason ?: "неизвестная ошибка"}"
    }
    private fun treeUri(): Uri? = getSharedPreferences(prefsName, MODE_PRIVATE).getString(treeKey, null)?.let(Uri::parse)
    private fun requireTree(): Uri? = treeUri() ?: run { toast("Сначала выберите папку SOLUMCreative во вкладке «Ещё»"); showTab(Tab.MORE); null }
    private fun newJob() = "job-${UUID.randomUUID()}"
    private fun modelLabel(account: AgentHubAccount) = "${account.model} / ${account.reasoning}"
    private fun formatPercent(value: Double): String =
        if (kotlin.math.abs(value - value.toInt()) < 0.05) "${value.toInt()}%" else "%.1f%%".format(value)

    private fun statusColor(status: String): Int = when (status) {
        "READY" -> SUCCESS
        "LOADING", "STALE" -> WARN
        else -> ERROR
    }

    private fun messageBubble(message: AgentHubMessage): View = TextView(this).apply {
        text = buildString {
            append(if (message.role == "assistant") "AGENT\n" else "ВЫ\n")
            append(message.text)
            if (message.attachments.isNotEmpty()) append("\n📎 ${message.attachments.joinToString { it.name }}")
        }
        textSize = 15f; setTextColor(TEXT); setPadding(dp(14), dp(10), dp(14), dp(10))
        background = rounded(if (message.role == "assistant") PANEL else USER_PANEL, 14f, null)
        layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(7); if (message.role != "assistant") marginStart = dp(34) else marginEnd = dp(24) }
    }

    private fun sectionHeader(title: String, subtitle: String): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(3), dp(10), dp(3), dp(10))
        addView(label(title, 22f, true)); addView(label(subtitle, 13f).apply { setTextColor(MUTED) })
    }
    private fun scrollScreen(content: LinearLayout.() -> Unit): View = ScrollView(this).apply {
        isFillViewport = true
        addView(LinearLayout(this@AgentHubActivity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(2), dp(14), dp(28))
            content()
        }, ViewGroup.LayoutParams(-1, -2))
    }
    private fun card(): LinearLayout = LinearLayout(this).apply {
        setPadding(dp(14), dp(13), dp(14), dp(13)); background = rounded(PANEL, 15f, STROKE)
        layoutParams = LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(10) }
    }
    private fun rowButtons(vararg actions: Pair<String, () -> Unit>): View = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL; setPadding(0, dp(8), 0, 0)
        actions.forEachIndexed { i, pair -> addView(actionButton(pair.first, i == 0, pair.second), LinearLayout.LayoutParams(0, dp(46), 1f).apply { if (i > 0) marginStart = dp(5) }) }
    }
    private fun actionButton(textValue: String, primary: Boolean = false, action: () -> Unit): Button = Button(this).apply {
        text = textValue; textSize = 13f; isAllCaps = false; setTextColor(TEXT); minHeight = dp(46)
        background = rounded(if (primary) ACCENT_DARK else PANEL_2, 12f, if (primary) ACCENT else STROKE)
        setOnClickListener { action() }
    }
    private fun navButton(value: String, action: () -> Unit): Button = actionButton(value, false, action).apply { textSize = 12f }
    private fun label(value: String, size: Float, bold: Boolean = false): TextView = TextView(this).apply {
        text = value; textSize = size; setTextColor(TEXT); if (bold) typeface = Typeface.DEFAULT_BOLD
    }
    private fun dialogColumn(vararg views: View): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(4), dp(20), 0)
        views.forEach { addView(it, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) }) }
    }
    private fun dialog(titleValue: String, body: View, positive: String, action: () -> Unit) {
        AlertDialog.Builder(this).setTitle(titleValue).setView(body).setNegativeButton("Отмена", null).setPositiveButton(positive) { _, _ -> action() }.show()
    }
    private fun rounded(color: Int, radius: Float, stroke: Int?): GradientDrawable = GradientDrawable().apply {
        setColor(color); cornerRadius = dp(radius.toInt()).toFloat(); if (stroke != null) setStroke(dp(1), stroke)
    }
    private fun toast(value: String) = Toast.makeText(this, value, Toast.LENGTH_LONG).show()
    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    private enum class Tab { CHAT, PROJECTS, ACCOUNTS, MORE }

    companion object {
        private const val BG = 0xFF0B1016.toInt()
        private const val PANEL = 0xFF121B24.toInt()
        private const val PANEL_2 = 0xFF192632.toInt()
        private const val USER_PANEL = 0xFF12304A.toInt()
        private const val ACCENT = 0xFF47B6FF.toInt()
        private const val ACCENT_DARK = 0xFF075C91.toInt()
        private const val TEXT = 0xFFF3F7FA.toInt()
        private const val MUTED = 0xFF94A7B5.toInt()
        private const val STROKE = 0xFF263A49.toInt()
        private const val WARN = 0xFFFF8A65.toInt()
        private const val SUCCESS = 0xFF43A047.toInt()
        private const val ERROR = 0xFFE53935.toInt()
        private const val MAX_ATTACHMENT = 20 * 1024 * 1024L
        private const val BACKUP_PATH = "agent_hub/backups/latest/state_v1.json"
        private const val TERMUX_PERMISSION = AgentHubTermuxBridge.TERMUX_PERMISSION
        private const val PREFLIGHT_RESULT_KEY = "preflight_result"
        private val REASONING = setOf("auto", "low", "medium", "high", "xhigh", "max", "ultra")
    }
}
