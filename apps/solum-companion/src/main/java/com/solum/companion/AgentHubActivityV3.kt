package com.solum.companion

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.app.Dialog
import android.content.ActivityNotFoundException
import android.content.ContentUris
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.util.Size
import android.text.Spannable
import android.text.SpannableString
import android.text.TextUtils
import android.text.TextPaint
import android.text.method.LinkMovementMethod
import android.text.style.ClickableSpan
import android.text.util.Linkify
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.GridLayout
import android.widget.HorizontalScrollView
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import org.json.JSONObject
import java.time.ZoneId
import java.time.Instant
import java.time.format.DateTimeFormatter
import java.util.UUID

class AgentHubActivity : Activity() {
    private val store by lazy { AgentHubStore(this) }
    private val workspace by lazy { AgentHubWorkspaceState(this) }
    private val jobs by lazy { AgentHubJobRegistry(this) }
    private val handler = Handler(Looper.getMainLooper())
    private val activePolls = mutableMapOf<String, Runnable>()
    private val pendingAttachments = mutableListOf<AgentHubAttachment>()
    private val pendingPreviewUris = mutableMapOf<String, Uri>()
    private val observedJobStatus = mutableMapOf<String, String>()

    private lateinit var screen: FrameLayout
    private lateinit var accountChip: TextView
    private var attachmentRow: LinearLayout? = null
    private var agentStatusView: TextView? = null
    private var currentTab = Tab.CHAT
    private var attachmentTab = AttachmentTab.PHOTOS
    private var liveStateExpanded = false
    private var toolRegistry: AgentHubToolRegistrySnapshot? = null
    private var developerFilter = "ALL"
    private var lastInfrastructureRefresh = 0L
    private var activeBottomSheet: Dialog? = null
    private var bottomSheetHeightFraction = 0.58f
    private val limitTicker = object : Runnable {
        override fun run() {
            if (treeUri() != null) refreshLimits(true)
            handler.postDelayed(this, INFRA_REFRESH_MS)
        }
    }

    private val folderRequest = 5101
    private val documentRequest = 5102
    private val photoRequest = 5104
    private val imagePermissionRequest = 5105
    private val termuxPermissionRequest = 5103
    private val prefsName = "solum_companion_output"
    private val treeKey = "saf_output_tree_uri"
    private val jobPrefs = "solum_agent_hub_jobs"
    private val backupPath = "agent_hub/backups/latest/state_v3.json"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        title = "SOLUM Agent Hub"
        window.statusBarColor = BG
        window.navigationBarColor = BG
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        workspace.ensureProject(store.activeProject())
        setContentView(buildRoot())
        showTab(Tab.CHAT)
        requestTermuxPermissionIfNeeded()
        resumePendingJobs()
    }

    override fun onResume() {
        super.onResume()
        handler.removeCallbacks(limitTicker)
        handler.postDelayed(limitTicker, INFRA_REFRESH_MS)
        if (treeUri() != null && System.currentTimeMillis() - lastInfrastructureRefresh > INFRA_REFRESH_MS) {
            handler.postDelayed({ refreshInfrastructure(true) }, 600)
        }
    }

    override fun onPause() {
        handler.removeCallbacks(limitTicker)
        super.onPause()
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
            setPadding(dp(12), dp(7), dp(8), dp(6))
            addView(ImageView(this@AgentHubActivity).apply {
                setImageResource(R.drawable.agent_hub_logo_generated)
                scaleType = ImageView.ScaleType.CENTER_INSIDE
                contentDescription = "SOLUM"
            }, LinearLayout.LayoutParams(dp(42), dp(42)))
            addView(LinearLayout(this@AgentHubActivity).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(7), 0, dp(6), 0)
                addView(label("SOLUM", 16f, true).apply { setTextColor(TEXT) })
                addView(label("AGENT HUB", 9.5f, true).apply { setTextColor(ACCENT) })
            })
            accountChip = TextView(this@AgentHubActivity).apply {
                textSize = 10.5f
                gravity = Gravity.CENTER
                setTextColor(TEXT)
                maxLines = 2
                setPadding(dp(7), dp(3), dp(7), dp(3))
                background = rounded(PANEL_2, 11f, STROKE)
                setOnClickListener { showAccountManager() }
            }
            addView(accountChip, LinearLayout.LayoutParams(0, dp(42), 1f))
            addView(iconButton(R.drawable.ic_hub_settings, false, "Настройки") { showSettings() },
                LinearLayout.LayoutParams(dp(42), dp(42)).apply { marginStart = dp(5) })
        })
        screen = FrameLayout(this@AgentHubActivity)
        addView(screen, LinearLayout.LayoutParams(-1, 0, 1f))
        addView(LinearLayout(this@AgentHubActivity).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(7), dp(4), dp(7), dp(7))
            background = rounded(PANEL, 18f, STROKE)
            addView(navButton(R.drawable.ic_hub_chat, "Чат", Tab.CHAT) { showTab(Tab.CHAT) }, LinearLayout.LayoutParams(0, dp(58), 1f))
            addView(navButton(R.drawable.ic_hub_work, "Работа", Tab.WORK) { showTab(Tab.WORK) }, LinearLayout.LayoutParams(0, dp(58), 1f))
            addView(navButton(R.drawable.ic_hub_knowledge, "Знания", Tab.KNOWLEDGE) { showTab(Tab.KNOWLEDGE) }, LinearLayout.LayoutParams(0, dp(58), 1f))
        })
    }

    private fun showTab(tab: Tab) {
        currentTab = tab
        refreshHeader()
        screen.removeAllViews()
        screen.addView(when (tab) {
            Tab.CHAT -> chatScreen()
            Tab.WORK -> workScreen()
            Tab.KNOWLEDGE -> knowledgeScreen()
        })
    }

    private fun refreshHeader() {
        val account = store.activeAccount()
        val truth = AgentHubControlTruth.limitTruth(account, workspace.limitApproachingUsedPercent, workspace.prepareSwapUsedPercent)
        val remaining = truth.remainingPercent?.let { formatPercent(it) } ?: "нет данных"
        accountChip.text = "● " + account.displayName + "  •  " + remaining + "\n" +
            modelShort(account.model) + " / " + account.reasoning.uppercase()
        accountChip.setTextColor(if (truth.state == AgentHubLimitState.PREPARE_SWAP) WARN else TEXT)
    }

    private fun chatScreen(): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(11), dp(1), dp(11), dp(7))
        val project = store.activeProject()
        val resume = workspace.ensureProject(project)
        val conversation = workspace.activeConversation(project)
        addView(LinearLayout(this@AgentHubActivity).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(LinearLayout(this@AgentHubActivity).apply {
                orientation = LinearLayout.VERTICAL
                addView(label(project.name, 16f, true))
                addView(label(resume.currentPhase.humanPhase(), 11f).apply { setTextColor(statusColorForPhase(resume.currentPhase)) })
            }, LinearLayout.LayoutParams(0, -2, 1f))
            addView(compactButton("Новый чат") { confirmNewChat() })
        })
        addView(liveStateCard(resume))
        addView(agentPresenceCard(resume))

        val column = LinearLayout(this@AgentHubActivity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, dp(4), 0, dp(8))
            val visible = store.projectMessages().filter { it.createdAt >= conversation.createdAt }.takeLast(80)
            if (visible.isEmpty()) {
                addView(label("Чистый диалог. Проект, решения и прогресс сохранены.", 14f).apply {
                    setTextColor(MUTED)
                    gravity = Gravity.CENTER
                    setPadding(dp(16), dp(36), dp(16), dp(24))
                })
            } else visible.forEach { addView(messageBubble(it)) }
        }
        val scroll = ScrollView(this@AgentHubActivity).apply {
            isFillViewport = true
            addView(column)
        }
        addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        scroll.post { scroll.fullScroll(View.FOCUS_DOWN) }

        attachmentRow = LinearLayout(this@AgentHubActivity).apply { orientation = LinearLayout.HORIZONTAL }
        addView(HorizontalScrollView(this@AgentHubActivity).apply { addView(attachmentRow) })
        refreshAttachmentChips()

        val input = EditText(this@AgentHubActivity).apply {
            hint = "Задача для агента…"
            setHintTextColor(MUTED)
            setTextColor(TEXT)
            textSize = 16f
            minLines = 1
            maxLines = 7
            setPadding(dp(14), dp(9), dp(14), dp(9))
            background = rounded(PANEL, 14f, STROKE)
        }
        addView(input, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(4) })
        addView(LinearLayout(this@AgentHubActivity).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            addView(iconButton(R.drawable.ic_hub_attach, false, "Прикрепить файлы") { showAttachmentSheet() }, LinearLayout.LayoutParams(dp(50), dp(50)))
            val running = jobs.activeWriter(project.runtimePath)
            if (running != null) {
                addView(iconButton(R.drawable.ic_hub_stop, false, "Остановить") { confirmStop(running) }, LinearLayout.LayoutParams(dp(50), dp(50)).apply { marginStart = dp(6) })
            }
            addView(actionButton("Отправить", true) {
                val request = input.text.toString().trim()
                if (request.isBlank() && pendingAttachments.isEmpty()) toast("Введите задачу") else sendChat(request, false)
            }, LinearLayout.LayoutParams(0, dp(50), 1f).apply { marginStart = dp(6) })
        }.also { it.setPadding(0, dp(7), 0, 0) })
    }

    private fun liveStateCard(state: AgentHubLiveResumeState): View = card().apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(12), dp(9), dp(10), dp(9))
        addView(LinearLayout(this@AgentHubActivity).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(iconView(R.drawable.ic_hub_work, ACCENT), LinearLayout.LayoutParams(dp(24), dp(24)))
            addView(LinearLayout(this@AgentHubActivity).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(9), 0, dp(7), 0)
                addView(label("Текущая задача", 11f, true).apply { setTextColor(MUTED) })
                addView(label(state.currentTask.ifBlank { "Ожидает задачу" }, 13.5f, true).apply {
                    maxLines = if (liveStateExpanded) 4 else 1
                    ellipsize = TextUtils.TruncateAt.END
                })
            }, LinearLayout.LayoutParams(0, -2, 1f))
            addView(iconView(if (liveStateExpanded) R.drawable.ic_hub_expand_less else R.drawable.ic_hub_expand_more, MUTED), LinearLayout.LayoutParams(dp(24), dp(24)))
        })
        if (liveStateExpanded) {
            addView(stateLine("Цель", state.goal))
            addView(stateLine("Почему", state.currentHypothesis))
            addView(stateLine("Последний результат", state.lastTestResult))
            if (state.currentBlocker.isNotBlank()) addView(stateLine("Что мешает", state.currentBlocker, WARN))
            addView(stateLine("Дальше", state.nextExactAction, ACCENT))
        }
        setOnClickListener {
            liveStateExpanded = !liveStateExpanded
            showTab(Tab.CHAT)
        }
    }

    private fun agentPresenceCard(state: AgentHubLiveResumeState): View = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL
        setPadding(dp(12), dp(8), dp(10), dp(8))
        background = rounded(PANEL_2, 13f, null)
        val status = agentPresence(state)
        addView(TextView(this@AgentHubActivity).apply {
            text = "●"
            textSize = 14f
            setTextColor(status.color)
            gravity = Gravity.CENTER
        }, LinearLayout.LayoutParams(dp(24), dp(28)))
        agentStatusView = label(status.title + "\n" + status.detail, 12f).apply {
            setTextColor(TEXT)
            maxLines = 2
            ellipsize = TextUtils.TruncateAt.END
        }
        addView(agentStatusView, LinearLayout.LayoutParams(0, -2, 1f))
        addView(iconView(R.drawable.ic_hub_more, MUTED), LinearLayout.LayoutParams(dp(26), dp(26)))
        setOnClickListener { showWorkTimeline() }
        layoutParams = LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(3) }
    }

    private fun agentPresence(state: AgentHubLiveResumeState): AgentPresence {
        val pending = jobs.activeWriter(store.activeProject().runtimePath)
        return when {
            pending != null -> AgentPresence("Операция отслеживается", pending.jobId, ACCENT)
            state.currentPhase == "BLOCKED" -> AgentPresence("Работа заблокирована", state.currentBlocker.ifBlank { "Откройте журнал" }, WARN)
            state.currentPhase == "RUNNING" -> AgentPresence("Нужна проверка операции", state.lastRunningOperation.ifBlank { "Нет активного job receipt" }, WARN)
            else -> AgentPresence("Агент не запущен", state.currentPhase.humanPhase(), MUTED)
        }
    }

    private fun showWorkTimeline() {
        val projectId = store.activeProjectId
        val recent = workspace.events.filter { it.projectId == null || it.projectId == projectId }.takeLast(40).asReversed()
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(4), dp(14), dp(14))
            addView(sectionHeader("Ход работы", "Фактические события Agent Hub"))
            if (recent.isEmpty()) addView(emptyHint("Событий пока нет."))
            recent.forEach { event ->
                addView(card().apply {
                    orientation = LinearLayout.VERTICAL
                    addView(label(event.title, 13f, true))
                    addView(label(timeFormat.format(Instant.ofEpochMilli(event.createdAt)) + " • " + event.status, 11f).apply {
                        setTextColor(if (event.status == "ERROR" || event.status == "BLOCKED") WARN else MUTED)
                    })
                    if (event.detail.isNotBlank()) addView(label(event.detail.take(400), 11.5f).apply { setTextColor(MUTED) })
                })
            }
        }
        showBottomSheet(content, 0.82f)
    }

    private fun workScreen(): View = scrollScreen {
        val project = store.activeProject()
        val state = workspace.ensureProject(project)
        addView(sectionHeader("Активная работа", "Автоматический live resume state"))
        addView(card().apply {
            orientation = LinearLayout.VERTICAL
            addView(label(project.name, 19f, true))
            addView(stateLine("Цель", state.goal))
            addView(stateLine("Статус", state.currentPhase.humanPhase()))
            addView(stateLine("Аккаунт", "cx " + state.currentAccount))
            addView(stateLine("Текущая теория", state.currentHypothesis))
            addView(stateLine("Checkpoint", state.lastGoodCheckpoint))
            addView(stateLine("Git", state.dirtyState))
            addView(stateLine("Следующее действие", state.nextExactAction, ACCENT))
            if (state.currentBlocker.isNotBlank()) addView(stateLine("Блокер", state.currentBlocker, WARN))
            addView(rowButtons("Обновить truth" to { requestWorkspaceSnapshot() }, "Изменить" to { editLiveState() }))
        })
        addLimitHandoffCard(this, project)
        addView(sectionHeader("Последние результаты", "Только решения, которые важно помнить"))
        val values = workspace.projectDecisions(project.id).take(8)
        if (values.isEmpty()) addView(emptyHint("Сохранённых milestone-решений пока нет."))
        values.forEach { decision ->
            addView(card().apply {
                orientation = LinearLayout.VERTICAL
                addView(label(decision.title, 16f, true))
                addView(label(decision.result, 13f).apply { setTextColor(if (decision.result.contains("REJECT", true)) WARN else SUCCESS) })
                addView(label(decision.reason, 12f).apply { setTextColor(MUTED) })
                addView(label("Открыть снова: " + decision.reopenWhen, 12f).apply { setTextColor(MUTED) })
            })
        }
        addView(rowButtons("Проекты" to { showProjectManager() }, "Режим разработчика" to { showDeveloperMode() }))
    }

    private fun knowledgeScreen(): View = scrollScreen {
        val project = store.activeProject()
        addView(sectionHeader("Знания", "Короткая truth вместо истории каждой команды"))
        listOf(
            "Концепция Solum" to "Законы и владельцы архитектуры.",
            "Решения" to "Принятые и отклонённые идеи с причиной.",
            "Исследования" to "Полезные источники и предупреждения.",
            "Что уже пробовали" to "Условия, при которых идею можно открыть снова.",
            "Текущие технологии" to "Реализовано, измерено и доказано на устройстве — отдельно.",
        ).forEach { item ->
            addView(card().apply {
                orientation = LinearLayout.VERTICAL
                addView(label(item.first, 16f, true))
                addView(label(item.second, 13f).apply { setTextColor(MUTED) })
            })
        }
        addView(sectionHeader("Технологии", "Смысл и доказательства не смешиваются"))
        listOf("Sensus", "Tessera", "Field").forEach { name ->
            val match = workspace.projectDecisions(project.id).firstOrNull { it.title.contains(name, true) }
            addView(card().apply {
                orientation = LinearLayout.VERTICAL
                addView(label(name, 17f, true))
                addView(stateLine("Идея", match?.idea ?: "Семантика хранится в project knowledge."))
                addView(stateLine("Сейчас реализовано", match?.implementedScope?.ifBlank { "Не зафиксировано" } ?: "Не зафиксировано"))
                addView(stateLine("Доказано на устройстве", match?.deviceProvenScope?.ifBlank { "Не зафиксировано" } ?: "Не зафиксировано"))
                addView(stateLine("Что ещё не проверено", match?.reopenWhen ?: "Открывать только по текущей mission."))
            })
        }
        addView(rowButtons("Проверить похожую идею" to { askDuplicateIdea() }, "Обновить инструменты" to { refreshToolRegistry(false) }))
    }

    private fun addLimitHandoffCard(target: LinearLayout, project: AgentHubProject) {
        val account = store.activeAccount()
        val truth = AgentHubControlTruth.limitTruth(account, workspace.limitApproachingUsedPercent, workspace.prepareSwapUsedPercent)
        if (truth.state == AgentHubLimitState.NORMAL || truth.state == AgentHubLimitState.UNKNOWN) return
        val running = jobs.activeWriter(project.runtimePath) != null
        if (truth.state == AgentHubLimitState.PREPARE_SWAP) workspace.setPrepareSwap(project, account, running)
        target.addView(card().apply {
            orientation = LinearLayout.VERTICAL
            addView(label(if (truth.state == AgentHubLimitState.PREPARE_SWAP) "Лимит почти исчерпан" else "Лимит подходит к концу", 16f, true).apply { setTextColor(WARN) })
            addView(label(if (running) "Текущая операция не прерывается. После атомарной точки state будет готов к переносу." else "✓ задача  ✓ код  ✓ результаты  ✓ следующий шаг", 13f))
            val recommended = AgentHubControlTruth.recommendAccount(store.productionAccounts(), account.id, workspace.limitApproachingUsedPercent, workspace.prepareSwapUsedPercent)
            if (recommended != null) {
                val remaining = AgentHubControlTruth.limitTruth(recommended).remainingPercent
                addView(label("Рекомендуется: " + recommended.displayName + " — осталось " + formatPercent(remaining ?: 0.0), 13f).apply { setTextColor(ACCENT) })
                addView(rowButtons(
                    "Продолжить" to { switchAccount(recommended) },
                    "Выбрать другой" to { showAccountManager() },
                    "Остаться" to {
                        workspace.stayOnCurrentAccountUntil = System.currentTimeMillis() + 60 * 60_000L
                        workspace.save()
                        toast("Остаёмся на текущем аккаунте на один час")
                    },
                ))
            } else addView(actionButton("Выбрать аккаунт") { showAccountManager() })
        })
    }

    private fun stateLine(name: String, value: String, color: Int = TEXT): View = TextView(this).apply {
        text = name + ":\n" + value.ifBlank { "—" }
        textSize = 12.5f
        setTextColor(color)
        setPadding(0, dp(5), 0, 0)
        setTextIsSelectable(true)
    }

    private fun messageBubble(message: AgentHubMessage): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(13), dp(9), dp(13), dp(10))
        background = rounded(if (message.role == "assistant") PANEL else USER_PANEL, 15f, STROKE)
        layoutParams = LinearLayout.LayoutParams(-1, -2).apply {
            topMargin = dp(7)
            if (message.role == "assistant") marginEnd = dp(18) else marginStart = dp(30)
        }
        addView(LinearLayout(this@AgentHubActivity).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(label(if (message.role == "assistant") "АГЕНТ" else "ВЫ", 11f, true).apply { setTextColor(MUTED) }, LinearLayout.LayoutParams(0, -2, 1f))
            if (message.role == "assistant") addView(compactButton("Копировать") { copyText(message.text, "Ответ скопирован") })
        })
        renderMessageParts(message.text).forEach { addView(it) }
        if (message.attachments.isNotEmpty()) {
            addView(label("📎 " + message.attachments.joinToString { it.name }, 12f).apply {
                setTextColor(ACCENT)
                setTextIsSelectable(true)
            })
        }
    }

    private fun renderMessageParts(text: String): List<View> {
        val fence = String(charArrayOf(96.toChar(), 96.toChar(), 96.toChar()))
        return text.split(fence).mapIndexedNotNull { index, part ->
            if (part.isEmpty()) null else if (index % 2 == 1) codeBlock(part) else selectableRichText(part)
        }
    }

    private fun selectableRichText(value: String): View = TextView(this).apply {
        textSize = 15f
        setTextColor(TEXT)
        setPadding(0, dp(5), 0, dp(2))
        setTextIsSelectable(true)
        setText(linkified(value), TextView.BufferType.SPANNABLE)
        movementMethod = LinkMovementMethod.getInstance()
        setOnLongClickListener { showTextActions(value); true }
    }

    private fun codeBlock(value: String): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(10), dp(7), dp(10), dp(8))
        background = rounded(CODE_BG, 10f, STROKE)
        addView(LinearLayout(this@AgentHubActivity).apply {
            addView(label("КОД / ТЕКСТ", 10f, true).apply { setTextColor(MUTED) }, LinearLayout.LayoutParams(0, -2, 1f))
            addView(compactButton("Копировать") { copyText(value.trim(), "Блок скопирован") })
        })
        addView(TextView(this@AgentHubActivity).apply {
            text = value.trim()
            textSize = 13f
            typeface = Typeface.MONOSPACE
            setTextColor(TEXT)
            setTextIsSelectable(true)
            setHorizontallyScrolling(false)
        })
    }

    private fun linkified(value: String): SpannableString {
        val span = SpannableString(value)
        Linkify.addLinks(span, Linkify.WEB_URLS)
        LOCAL_PATH.findAll(value).forEach { match ->
            span.setSpan(object : ClickableSpan() {
                override fun onClick(widget: View) { showPathActions(match.value) }
                override fun updateDrawState(ds: TextPaint) { ds.color = ACCENT; ds.isUnderlineText = true }
            }, match.range.first, match.range.last + 1, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        return span
    }

    private fun showTextActions(value: String) {
        val url = WEB_URL.find(value)?.value
        val path = LOCAL_PATH.find(value)?.value
        val actions = mutableListOf<Pair<String, () -> Unit>>()
        actions += "Копировать текст" to { copyText(value, "Текст скопирован") }
        actions += "Поделиться" to { shareText(value) }
        if (url != null) {
            actions += "Открыть ссылку" to { openUrl(url) }
            actions += "Копировать ссылку" to { copyText(url, "Ссылка скопирована") }
        }
        if (path != null) actions += "Действия с файлом" to { showPathActions(path) }
        showActionList("Действия", actions)
    }

    private fun showPathActions(path: String) {
        showActionList("Файл или путь", listOf(
            "Открыть файл" to { openLocalPath(path) },
            "Показать расположение" to { openDocumentsAtDownloads() },
            "Скопировать путь" to { copyText(path, "Путь скопирован") },
            "Поделиться путём" to { shareText(path) },
        ))
    }

    private fun copyText(value: String, toastText: String) {
        val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        clipboard.setPrimaryClip(ClipData.newPlainText("SOLUM", value))
        toast(toastText)
    }

    private fun shareText(value: String) {
        runCatching {
            startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply {
                type = "text/plain"; putExtra(Intent.EXTRA_TEXT, value)
            }, "Поделиться"))
        }.onFailure { toast("Не удалось открыть меню отправки") }
    }

    private fun openUrl(url: String) {
        runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) }.onFailure { toast("Не удалось открыть ссылку") }
    }

    private fun openLocalPath(path: String) {
        runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("file://" + path))) }.onFailure {
            toast("Прямой доступ недоступен. Открываю системный выбор файлов.")
            openDocumentsAtDownloads()
        }
    }

    private fun openDocumentsAtDownloads() {
        runCatching {
            startActivity(Intent(Intent.ACTION_OPEN_DOCUMENT).apply { type = "*/*"; addCategory(Intent.CATEGORY_OPENABLE) })
        }.onFailure { toast("Системный проводник недоступен") }
    }

    private fun showActionList(title: String, actions: List<Pair<String, () -> Unit>>) {
        AlertDialog.Builder(this).setTitle(title)
            .setItems(actions.map { it.first }.toTypedArray()) { _, which -> actions[which].second() }
            .setNegativeButton("Отмена", null).show()
    }

    private fun showAccountManager() {
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), 0, dp(14), dp(20))
            addView(sectionHeader("Аккаунт", "Модель, режим и остаток лимита"))
            addView(LinearLayout(this@AgentHubActivity).apply {
                gravity = Gravity.CENTER_VERTICAL
                addView(label("Рабочий профиль: Sol / XHIGH", 12f).apply { setTextColor(MUTED) }, LinearLayout.LayoutParams(0, -2, 1f))
                addView(iconButton(R.drawable.ic_hub_refresh, false, "Обновить") { refreshInfrastructure(false) }, LinearLayout.LayoutParams(dp(42), dp(42)))
            })
            store.productionAccounts().forEach { account -> addView(accountCard(account)) }
            addView(label("cx old и legacy-профили исключены из автоматической работы.", 12f).apply {
                setTextColor(MUTED); setPadding(dp(4), dp(8), dp(4), dp(12))
            })
        }
        showBottomSheet(content, 0.82f)
    }

    private fun accountCard(account: AgentHubAccount): View = card().apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        setPadding(dp(11), dp(9), dp(8), dp(9))
        val active = account.id == store.activeAccountId
        val truth = AgentHubControlTruth.limitTruth(account, workspace.limitApproachingUsedPercent, workspace.prepareSwapUsedPercent)
        val solReady = account.availableModels["gpt-5.6-sol"]?.contains("xhigh") == true
        addView(iconView(R.drawable.ic_hub_account, if (active) ACCENT else MUTED), LinearLayout.LayoutParams(dp(32), dp(32)))
        addView(LinearLayout(this@AgentHubActivity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(9), 0, dp(6), 0)
            addView(label(account.displayName + if (active) "  • активен" else "", 15f, true).apply {
                setTextColor(if (active) ACCENT else TEXT)
            })
            addView(label(
                (truth.remainingPercent?.let { "Осталось " + formatPercent(it) } ?: "Лимит не проверен") +
                    "  •  Sol " + if (solReady) "✓  XHIGH ✓" else "нет truth",
                11.5f,
            ).apply { setTextColor(if (truth.state == AgentHubLimitState.PREPARE_SWAP) WARN else MUTED) })
        }, LinearLayout.LayoutParams(0, -2, 1f))
        addView(compactButton(if (active) "Профиль" else "Выбрать") {
            if (active) showModelReasoningSelector(account) else switchAccount(account)
        })
        addView(iconButton(R.drawable.ic_hub_more, false, "Подробности") { showAccountDetails(account) },
            LinearLayout.LayoutParams(dp(40), dp(40)).apply { marginStart = dp(4) })
    }

    private fun switchAccount(account: AgentHubAccount) {
        val current = store.activeAccount()
        val model = current.model
        val reasoning = current.reasoning
        val supported = account.availableModels[model]?.contains(reasoning) == true
        if (account.capabilitiesStatus != "READY") {
            toast("Не удалось получить состояние аккаунта. Обновите данные.")
            refreshInfrastructure(false)
            return
        }
        if (!supported) {
            AlertDialog.Builder(this).setTitle("Рабочий профиль недоступен")
                .setMessage("На " + account.displayName + " недоступен " + modelShort(model) + " / " + reasoning.uppercase() + ".")
                .setNegativeButton("Отмена", null)
                .setNeutralButton("Выбрать другой") { _, _ -> showAccountManager() }
                .setPositiveButton("Выбрать модель") { _, _ -> showModelReasoningSelector(account) }.show()
            return
        }
        account.model = model
        account.reasoning = reasoning
        account.actualModel = null
        account.actualReasoning = null
        account.selectionStatus = "UNKNOWN"
        account.selectionError = "new_session_readback_pending"
        store.selectProductionAccount(account.id)
        workspace.markAccountChanged(store.activeProject(), account)
        backupState()
        toast("Активен " + account.displayName + ". Проект и следующий шаг сохранены.")
        refreshHeader()
        showTab(currentTab)
    }

    private fun showModelReasoningSelector(account: AgentHubAccount) {
        val models = account.availableModels.keys.sorted().ifEmpty { listOf(account.model) }
        val modelSpinner = Spinner(this).apply {
            adapter = ArrayAdapter(this@AgentHubActivity, android.R.layout.simple_spinner_dropdown_item, models)
            setSelection(models.indexOf(account.model).coerceAtLeast(0))
        }
        val levels = account.availableModels[account.model].orEmpty().ifEmpty { listOf(account.reasoning) }.toMutableList()
        val reasoningSpinner = Spinner(this).apply {
            adapter = ArrayAdapter(this@AgentHubActivity, android.R.layout.simple_spinner_dropdown_item, levels)
            setSelection(levels.indexOf(account.reasoning).coerceAtLeast(0))
        }
        modelSpinner.onItemSelectedListener = SimpleItemSelectedListener { position ->
            val next = account.availableModels[models[position]].orEmpty()
            levels.clear(); levels.addAll(next.ifEmpty { listOf(account.reasoning) })
            (reasoningSpinner.adapter as ArrayAdapter<*>).notifyDataSetChanged()
            reasoningSpinner.setSelection(levels.indexOf("xhigh").coerceAtLeast(0))
        }
        val body = dialogColumn(
            label("Модель", 12f).apply { setTextColor(MUTED) }, modelSpinner,
            label("Рассуждение", 12f).apply { setTextColor(MUTED) }, reasoningSpinner,
            label("Для серьёзной разработки рекомендуется Sol + XHIGH.", 12f).apply { setTextColor(ACCENT) },
        )
        dialog("Рабочий профиль", body, "Применить") {
            account.model = models[modelSpinner.selectedItemPosition]
            account.reasoning = levels[reasoningSpinner.selectedItemPosition]
            account.actualModel = null; account.actualReasoning = null
            account.selectionStatus = "UNKNOWN"; account.selectionError = "selection_changed_actual_readback_pending"
            store.save()
            if (account.model != "gpt-5.6-sol" || account.reasoning != "xhigh") toast("Для этой задачи рекомендуется Sol + XHIGH.")
            refreshHeader()
        }
    }
    private fun sendChat(request: String, readOnly: Boolean) {
        val tree = requireTree() ?: return
        val account = store.activeAccount()
        val project = store.activeProject()
        val conversation = workspace.activeConversation(project)
        val mode = if (readOnly) "READ_ONLY" else "WRITE"
        if (mode == "WRITE" && jobs.activeWriter(project.runtimePath) != null) {
            toast("В этом проекте уже идёт операция записи.")
            return
        }
        val limit = AgentHubControlTruth.limitTruth(account, workspace.limitApproachingUsedPercent, workspace.prepareSwapUsedPercent)
        if (limit.state == AgentHubLimitState.PREPARE_SWAP && System.currentTimeMillis() > workspace.stayOnCurrentAccountUntil) {
            workspace.setPrepareSwap(project, account, false)
            showAccountManager()
            toast("Перед новой большой операцией выберите аккаунт с доступным лимитом.")
            return
        }
        if (account.capabilitiesStatus != "READY") {
            refreshInfrastructure(false)
            toast("Сначала подтверждаю доступные модели аккаунта.")
            return
        }
        if (account.availableModels[account.model]?.contains(account.reasoning) != true) {
            showModelReasoningSelector(account)
            toast("Выбранный model/reasoning недоступен на этом аккаунте.")
            return
        }

        val attached = pendingAttachments.toList()
        val prompt = buildV3Prompt(request, attached, conversation)
        val job = newJob()
        val write = SolumDeviceAgentState.writeBytesViaSaf(
            this, tree, AgentHubTermuxBridge.requestPath(job), prompt.toByteArray(), "text/plain",
        )
        if (!write.success) {
            toast("Не удалось записать задачу: " + write.reason)
            return
        }
        val started = AgentHubTermuxBridge.start(this, "chat", listOf(
            job, account.profileKey, project.id, project.runtimePath, account.model, account.reasoning, mode, conversation.id,
        ))
        if (!started.started) {
            toast(bridgeFailureText(started.reason))
            return
        }
        account.actualModel = null
        account.actualReasoning = null
        account.selectionStatus = "UNKNOWN"
        account.selectionError = "session_readback_pending"
        account.sessionHealth = "STARTING"
        store.addMessage("user", request.ifBlank { "[Вложения]" }, account.id, attached)
        pendingAttachments.clear()
        workspace.markTaskStarted(project, account, request, "chat:" + job)
        val pending = AgentHubPendingJob(
            job, "chat", account.id, project.id, project.runtimePath, mode,
            System.currentTimeMillis(), false, conversation.id,
        )
        jobs.put(pending)
        toast("Агент запущен: " + account.displayName + " • " + modelShort(account.model) + " • " + account.reasoning.uppercase())
        showTab(Tab.CHAT)
        pollJob(pending)
    }

    private fun buildV3Prompt(request: String, attachments: List<AgentHubAttachment>, conversation: AgentHubConversationV3): String {
        val project = store.activeProject()
        val history = store.projectMessages().filter { it.createdAt >= conversation.createdAt }.takeLast(24).joinToString("\n") {
            (if (it.role == "assistant") "AGENT: " else "USER: ") + it.text.take(4000)
        }.ifBlank { "- Новый пустой диалог" }
        val files = attachments.joinToString("\n") {
            "- /mnt/shared/SOLUMCreative/" + it.relativePath + " (" + it.mimeType + ", " + it.sizeBytes + " bytes)"
        }.ifBlank { "- none" }
        return listOf(
            "Режим сессии: WRITE / full Termux YOLO execution.",
            "Технически доступные safe рабочие действия выполняй самостоятельно: shell, files, Download, network research, Git, Gradle, tests, Device Twin, diagnostics и создание tools.",
            "CAUTION действия требуют bounded evidence и authority mission. DANGEROUS/destructive/credentials/history rewrite требуют явного подтверждения пользователя.",
            "Соблюдай AGENTS.md, project scope, файловую дисциплину и не раскрывай secrets.",
            "",
            workspace.compactResumePrompt(project),
            "",
            "CURRENT CHAT ONLY",
            history,
            "",
            "ATTACHMENTS",
            files,
            "",
            "CURRENT USER REQUEST",
            request,
        ).joinToString("\n")
    }

    private fun pollJob(pending: AgentHubPendingJob) {
        if (activePolls.containsKey(pending.jobId)) return
        val poll = object : Runnable {
            override fun run() {
                val tree = treeUri() ?: return
                val status = SolumDeviceAgentState.readTextViaSaf(this@AgentHubActivity, tree, AgentHubTermuxBridge.statusPath(pending.jobId), 4096)?.trim()
                val elapsed = System.currentTimeMillis() - pending.startedAt
                if (status != null && !pending.statusSeen) jobs.markStatusSeen(pending.jobId)
                when {
                    status == "DONE" -> {
                        val result = SolumDeviceAgentState.readTextViaSaf(
                            this@AgentHubActivity, tree, AgentHubTermuxBridge.resultPath(pending.jobId), 8 * 1024 * 1024,
                        ).orEmpty()
                        finishJob(pending.jobId)
                        handleJobDone(pending, result, tree)
                    }
                    status?.startsWith("FAILED") == true -> {
                        val result = SolumDeviceAgentState.readTextViaSaf(
                            this@AgentHubActivity, tree, AgentHubTermuxBridge.resultPath(pending.jobId), 256 * 1024,
                        ).orEmpty()
                        failPendingJob(pending, status.substringAfter("FAILED:") + " " + result.take(240))
                    }
                    status == null && elapsed > AgentHubJobPolicy.START_STATUS_TIMEOUT_MS ->
                        failPendingJob(pending, "termux_no_status_check_allow_external_apps")
                    status == "RUNNING" && elapsed > AgentHubJobPolicy.runtimeTimeoutMs(pending.kind) ->
                        failPendingJob(pending, pending.kind + "_runtime_timeout")
                    else -> handler.postDelayed(this, 1500)
                }
            }
        }
        activePolls[pending.jobId] = poll
        handler.post(poll)
    }

    private fun handleJobDone(pending: AgentHubPendingJob, result: String, tree: Uri) {
        when (pending.kind) {
            "chat" -> handleChatDone(pending, result, tree)
            "limits" -> applyLimits(result)
            "capabilities" -> applyCapabilities(result)
            "tools" -> applyToolRegistry(result)
            "workspace" -> applyWorkspaceResult(pending.projectId, result)
            "environment" -> {
                workspace.record(store.activeProjectId, "DIAGNOSTICS", "Возможности окружения обновлены", result.take(1600), "OK")
                toast("Возможности Termux проверены")
            }
            "tool" -> {
                workspace.record(store.activeProjectId, "TEST", "Инструмент завершён", result.take(1600), "OK")
                store.addMessage("assistant", humanToolResult(result), store.activeAccountId)
                showTab(Tab.CHAT)
            }
            "cancel" -> {
                workspace.markTaskFailed(store.activeProject(), "AgentHub", "USER_CANCELLED")
                toast("Остановка запрошена")
                showTab(Tab.WORK)
            }
            "preflight" -> {
                getSharedPreferences(jobPrefs, MODE_PRIVATE).edit().putString("preflight_result", "Готово").apply()
                toast("Связь с Termux работает")
            }
            "link" -> {
                store.accounts.firstOrNull { it.id == pending.accountId }?.status = "READY"
                store.save()
                toast("Аккаунт привязан")
            }
        }
    }

    private fun handleChatDone(pending: AgentHubPendingJob, result: String, tree: Uri) {
        val account = store.accounts.firstOrNull { it.id == pending.accountId } ?: store.activeAccount()
        val project = store.projects.firstOrNull { it.id == pending.projectId } ?: store.activeProject()
        val truthText = SolumDeviceAgentState.readTextViaSaf(this, tree, AgentHubTermuxBridge.sessionTruthPath(pending.jobId), 64 * 1024)
        val exact = runCatching {
            val truth = AgentHubControlTruth.parseSessionTruth(truthText ?: error("session_truth_missing"))
            AgentHubControlTruth.applySessionTruth(account, truth)
        }.getOrElse {
            account.selectionStatus = "ERROR"
            account.selectionError = "session_truth_missing_or_invalid"
            account.sessionHealth = "ERROR"
            false
        }
        store.save()
        SolumDeviceAgentState.readTextViaSaf(this, tree, AgentHubTermuxBridge.workspaceSnapshotPath(project.id), 512 * 1024)
            ?.let { workspace.applyWorkspaceSnapshot(project, it) }

        val oldProject = store.activeProjectId
        store.activeProjectId = project.id
        if (exact) {
            store.addMessage("assistant", result.ifBlank { "[Пустой ответ агента]" }, account.id)
            workspace.markTaskFinished(project, result)
            if (AgentHubControlTruth.limitTruth(
                    account, workspace.limitApproachingUsedPercent, workspace.prepareSwapUsedPercent,
                ).state == AgentHubLimitState.PREPARE_SWAP
            ) workspace.setPrepareSwap(project, account, false)
            toast("Ответ готов")
        } else {
            val actual = (account.actualModel ?: "UNKNOWN") + " / " + (account.actualReasoning ?: "UNKNOWN")
            val warning = "Сессия остановлена: requested " + account.model + " / " + account.reasoning +
                ", actual " + actual + ". Причина: " + (account.selectionError ?: "UNKNOWN")
            store.addMessage("assistant", warning, account.id)
            workspace.markTaskFailed(project, "CX_SESSION", account.selectionError ?: "REQUESTED_ACTUAL_MISMATCH")
            showSessionMismatch(account, result)
        }
        store.activeProjectId = oldProject
        store.save()
        backupState()
        refreshHeader()
        if (currentTab == Tab.CHAT) showTab(Tab.CHAT)
    }

    private fun showSessionMismatch(account: AgentHubAccount, result: String) {
        AlertDialog.Builder(this)
            .setTitle("Рабочий профиль не совпал")
            .setMessage("Запрошено: " + account.model + " / " + account.reasoning.uppercase() +
                "\nФактически: " + (account.actualModel ?: "неизвестно") + " / " + (account.actualReasoning ?: "неизвестно"))
            .setNegativeButton("Выбрать другой аккаунт") { _, _ -> showAccountManager() }
            .setNeutralButton("Исправить") { _, _ -> showModelReasoningSelector(account) }
            .setPositiveButton("Принять этот ответ") { _, _ ->
                store.addMessage("assistant", result.ifBlank { "[Пустой ответ агента]" }, account.id)
                workspace.markTaskFinished(store.activeProject(), result)
                backupState()
                showTab(Tab.CHAT)
            }.show()
    }

    private fun refreshInfrastructure(silent: Boolean) {
        if (requireTree(silent) == null) return
        lastInfrastructureRefresh = System.currentTimeMillis()
        refreshLimits(silent)
        refreshCapabilities(silent)
        requestEnvironmentCapabilities(silent)
        refreshToolRegistry(true)
    }

    private fun refreshLimits(silent: Boolean) {
        val profiles = store.productionAccounts().map { it.profileKey }.toSet()
        if (profiles.isEmpty() || jobs.all().any { it.kind == "limits" }) return
        val job = newJob()
        AgentHubControlTruth.markLimitsPending(store.productionAccounts(), profiles)
        store.save()
        val result = AgentHubTermuxBridge.start(this, "limits", listOf(job, profiles.sorted().joinToString(",")))
        if (!result.started) {
            AgentHubControlTruth.markLimitsFailure(store.productionAccounts(), profiles, result.reason ?: "termux_start_failed")
            store.save()
            if (!silent) toast(bridgeFailureText(result.reason))
            return
        }
        val pending = AgentHubPendingJob(job, "limits", "", store.activeProjectId, "", "READ_ONLY", System.currentTimeMillis())
        jobs.put(pending)
        if (!silent) toast("Проверяю остаток лимитов…")
        pollJob(pending)
    }

    private fun refreshCapabilities(silent: Boolean) {
        if (jobs.all().any { it.kind == "capabilities" }) return
        val profiles = store.productionAccounts().map { it.profileKey }
        val job = newJob()
        val result = AgentHubTermuxBridge.start(this, "capabilities", listOf(job, profiles.joinToString(",")))
        if (!result.started) {
            store.productionAccounts().forEach {
                it.capabilitiesStatus = "ERROR"
                it.capabilitiesError = result.reason ?: "cxi_read_failed"
            }
            store.save()
            if (!silent) toast("Не удалось получить модели аккаунтов")
            return
        }
        val pending = AgentHubPendingJob(job, "capabilities", "", store.activeProjectId, "", "READ_ONLY", System.currentTimeMillis())
        jobs.put(pending)
        pollJob(pending)
    }

    private fun applyLimits(text: String) {
        val requested = store.productionAccounts().map { it.profileKey }.toSet()
        runCatching { AgentHubControlTruth.parseLimits(text) }.onSuccess { snapshot ->
            val applied = AgentHubControlTruth.applyLimits(store.productionAccounts(), requested, snapshot)
            store.save()
            val account = store.activeAccount()
            val truth = AgentHubControlTruth.limitTruth(account, workspace.limitApproachingUsedPercent, workspace.prepareSwapUsedPercent)
            if (truth.state == AgentHubLimitState.LIMIT_APPROACHING) toast("Лимит аккаунта подходит к концу.")
            if (truth.state == AgentHubLimitState.PREPARE_SWAP) workspace.setPrepareSwap(store.activeProject(), account, jobs.activeWriter(store.activeProject().runtimePath) != null)
            workspace.record(store.activeProjectId, "ACCOUNT", "Лимиты обновлены", "ready=" + applied.ready + " errors=" + (applied.errors + applied.missing), "OK")
            refreshHeader()
            if (currentTab == Tab.WORK) showTab(Tab.WORK)
        }.onFailure {
            AgentHubControlTruth.markLimitsFailure(store.productionAccounts(), requested, "cxi_read_failed")
            store.save()
            workspace.record(store.activeProjectId, "ERROR", "Не удалось получить лимиты", it.message ?: "invalid payload", "ERROR")
        }
    }

    private fun applyCapabilities(text: String) {
        runCatching { AgentHubControlTruth.parseCapabilities(text) }.onSuccess {
            AgentHubControlTruth.applyCapabilities(store.productionAccounts(), it)
            store.save()
            workspace.record(store.activeProjectId, "ACCOUNT", "Модели аккаунтов обновлены", "Sol/XHIGH capability truth refreshed", "OK")
            refreshHeader()
        }.onFailure {
            store.productionAccounts().forEach { account ->
                account.capabilitiesStatus = "ERROR"
                account.capabilitiesError = "cxi_read_failed"
            }
            store.save()
            workspace.record(store.activeProjectId, "ERROR", "Ошибка cx/cxi", it.message ?: "capabilities payload", "ERROR")
        }
    }

    private fun requestWorkspaceSnapshot() {
        val tree = requireTree() ?: return
        val project = store.activeProject()
        val job = newJob()
        val result = AgentHubTermuxBridge.start(this, "workspace-snapshot", listOf(job, project.id, project.runtimePath))
        if (!result.started) { toast(bridgeFailureText(result.reason)); return }
        val pending = AgentHubPendingJob(job, "workspace", "", project.id, project.runtimePath, "READ_ONLY", System.currentTimeMillis())
        jobs.put(pending)
        pollJob(pending)
        toast("Проверяю Git/workspace truth…")
    }

    private fun applyWorkspaceResult(projectId: String, result: String) {
        val project = store.projects.firstOrNull { it.id == projectId } ?: return
        if (workspace.applyWorkspaceSnapshot(project, result)) {
            toast("Рабочее состояние обновлено")
            if (currentTab == Tab.WORK) showTab(Tab.WORK)
        } else toast("Не удалось принять workspace snapshot")
    }

    private fun requestEnvironmentCapabilities(silent: Boolean) {
        if (jobs.all().any { it.kind == "environment" }) return
        val job = newJob()
        val result = AgentHubTermuxBridge.start(this, "environment-capabilities", listOf(job))
        if (!result.started) { if (!silent) toast(bridgeFailureText(result.reason)); return }
        val pending = AgentHubPendingJob(job, "environment", "", store.activeProjectId, "", "READ_ONLY", System.currentTimeMillis())
        jobs.put(pending)
        pollJob(pending)
    }

    private fun refreshToolRegistry(silent: Boolean) {
        if (jobs.all().any { it.kind == "tools" }) return
        if (requireTree(true) == null) return
        val job = newJob()
        val result = AgentHubTermuxBridge.start(this, "list-tools", listOf(job))
        if (!result.started) { if (!silent) toast(bridgeFailureText(result.reason)); return }
        val pending = AgentHubPendingJob(job, "tools", "", store.activeProjectId, "", "READ_ONLY", System.currentTimeMillis())
        jobs.put(pending)
        pollJob(pending)
    }

    private fun applyToolRegistry(result: String) {
        runCatching { AgentHubToolRegistry.parse(result) }.onSuccess {
            toolRegistry = it
            workspace.record(store.activeProjectId, "TOOLS", "Реестр инструментов обновлён", "tools=" + it.tools.size + " errors=" + it.errors.size, if (it.errors.isEmpty()) "OK" else "WARN")
            toast("Инструменты обновлены: " + it.tools.size)
        }.onFailure {
            workspace.record(store.activeProjectId, "ERROR", "Неверный tool registry", it.message ?: "invalid", "ERROR")
            toast("Реестр инструментов отклонён безопасно")
        }
    }

    private fun showAttachmentSheet() {
        val page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(13), 0, dp(13), dp(8))
            addView(label("Прикрепить", 20f, true))
            addView(label("Можно выбрать сразу нескольо файлов любых форматов.", 11.5f).apply { setTextColor(MUTED) })
            val content = FrameLayout(this@AgentHubActivity)
            addView(content, LinearLayout.LayoutParams(-1, 0, 1f).apply { topMargin = dp(8) })
            addView(LinearLayout(this@AgentHubActivity).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER
                background = rounded(PANEL, 15f, STROKE)
                setPadding(dp(3), dp(3), dp(3), dp(3))
                addView(attachmentTabButton(R.drawable.ic_hub_photo, "Фото", AttachmentTab.PHOTOS, content), LinearLayout.LayoutParams(0, dp(56), 1f))
                addView(attachmentTabButton(R.drawable.ic_hub_refresh, "Недавние", AttachmentTab.RECENT, content), LinearLayout.LayoutParams(0, dp(56), 1f))
                addView(attachmentTabButton(R.drawable.ic_hub_folder, "Файлы", AttachmentTab.FILES, content), LinearLayout.LayoutParams(0, dp(56), 1f))
            }, LinearLayout.LayoutParams(-1, dp(62)).apply { topMargin = dp(7) })
            renderAttachmentTab(content)
        }
        showBottomSheet(page, 0.84f, false)
    }

    private fun attachmentTabButton(icon: Int, title: String, tab: AttachmentTab, content: FrameLayout): View =
        LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            background = rounded(if (attachmentTab == tab) ACCENT_DARK else Color.TRANSPARENT, 12f, null)
            addView(iconView(icon, if (attachmentTab == tab) ACCENT else MUTED), LinearLayout.LayoutParams(dp(23), dp(23)))
            addView(label(title, 10.5f, attachmentTab == tab).apply {
                setTextColor(if (attachmentTab == tab) TEXT else MUTED)
                gravity = Gravity.CENTER
            })
            setOnClickListener {
                attachmentTab = tab
                val parent = parent as? LinearLayout
                parent?.let { row ->
                    for (index in 0 until row.childCount) {
                        val child = row.getChildAt(index) as? LinearLayout ?: continue
                        child.background = rounded(if (index == tab.ordinal) ACCENT_DARK else Color.TRANSPARENT, 12f, null)
                    }
                }
                renderAttachmentTab(content)
            }
        }

    private fun renderAttachmentTab(content: FrameLayout) {
        content.removeAllViews()
        when (attachmentTab) {
            AttachmentTab.PHOTOS -> renderPhotoPicker(content)
            AttachmentTab.RECENT -> renderRecentAttachments(content)
            AttachmentTab.FILES -> renderFilePicker(content)
        }
    }

    private fun renderPhotoPicker(content: FrameLayout) {
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(LinearLayout(this@AgentHubActivity).apply {
                gravity = Gravity.CENTER_VERTICAL
                addView(label("Недавние фото и скриншоты", 15f, true), LinearLayout.LayoutParams(0, -2, 1f))
                addView(compactButton("Все фото") { choosePhotos() })
            })
            if (!hasImageLibraryPermission()) {
                addView(card().apply {
                    orientation = LinearLayout.VERTICAL
                    addView(label("Показать фото сразу здесь", 14f, true))
                    addView(label("Разрешите доступ к изображениям. Без этого системный Photo Picker всё равно доступен.", 11.5f).apply { setTextColor(MUTED) })
                    addView(actionButton("Разрешить превью", true) { requestImageLibraryPermission() })
                })
            } else {
                val progress = ProgressBar(this@AgentHubActivity)
                addView(progress, LinearLayout.LayoutParams(-1, dp(42)))
                val grid = GridLayout(this@AgentHubActivity).apply {
                    columnCount = 3
                    alignmentMode = GridLayout.ALIGN_BOUNDS
                    useDefaultMargins = false
                }
                addView(grid)
                loadRecentPhotoGrid(grid, progress)
            }
        }
        content.addView(ScrollView(this).apply { addView(body) }, FrameLayout.LayoutParams(-1, -1))
    }

    private fun renderRecentAttachments(content: FrameLayout) {
        val recent = (pendingAttachments + store.projectMessages().flatMap { it.attachments })
            .distinctBy { it.relativePath }.takeLast(40).asReversed()
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(label("Недавние файлы этого проекта", 15f, true))
            if (recent.isEmpty()) addView(emptyHint("Здесь появятся файлы из предыдущих сообщений."))
            recent.forEach { attachment ->
                addView(fileRow(attachment.name, formatFileMeta(attachment.mimeType, attachment.sizeBytes), attachment.mimeType.startsWith("image/")) {
                    if (pendingAttachments.none { it.relativePath == attachment.relativePath }) pendingAttachments += attachment
                    refreshAttachmentChips()
                    toast("Файл добавлен")
                })
            }
        }
        content.addView(ScrollView(this).apply { addView(body) }, FrameLayout.LayoutParams(-1, -1))
    }

    private fun renderFilePicker(content: FrameLayout) {
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(label("Системный проводник", 15f, true))
            addView(label("Открывайте папки как в обычном файловом менеджере. Android сохраняет кнопку «Назад» и не отдаёт Hub лишний доступ.", 11.5f).apply { setTextColor(MUTED) })
            addView(fileActionRow(R.drawable.ic_hub_folder, "Все файлы", "txt, zip, json, apk, код, логи и любые другие") { chooseDocuments(false) })
            addView(fileActionRow(R.drawable.ic_hub_file, "Загрузки", "Сразу открыть Download") { chooseDocuments(true) })
            addView(fileActionRow(R.drawable.ic_hub_photo, "Изображения", "Фото, скриншоты и Google Photos") { choosePhotos() })
            addView(label("Количество вложений не ограничено. Защитный лимит одного файла — 20 МБ.", 11f).apply {
                setTextColor(MUTED); setPadding(dp(4), dp(12), dp(4), 0)
            })
        }
        content.addView(ScrollView(this).apply { addView(body) }, FrameLayout.LayoutParams(-1, -1))
    }

    private fun choosePhotos() {
        try {
            val intent = if (Build.VERSION.SDK_INT >= 33) {
                Intent(MediaStore.ACTION_PICK_IMAGES).apply {
                    type = "image/*"
                    putExtra(MediaStore.EXTRA_PICK_IMAGES_MAX, MediaStore.getPickImagesMaxLimit())
                }
            } else {
                Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                    type = "image/*"
                    putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
                    addCategory(Intent.CATEGORY_OPENABLE)
                }
            }
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            startActivityForResult(intent, photoRequest)
        } catch (_: Exception) {
            chooseDocuments(false, "image/*")
        }
    }

    private fun chooseDocuments(downloads: Boolean, mime: String = "*/*") {
        try {
            startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                type = mime
                putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
                addCategory(Intent.CATEGORY_OPENABLE)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                if (downloads && Build.VERSION.SDK_INT >= 26) {
                    putExtra("android.provider.extra.INITIAL_URI", Uri.parse("content://com.android.providers.downloads.documents/root/downloads"))
                }
            }, documentRequest)
        } catch (_: ActivityNotFoundException) {
            toast("Системный выбор файлов недоступен")
        }
    }

    @Deprecated("Narrow module uses platform Activity result APIs.")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode != RESULT_OK || data == null) return
        if (requestCode == folderRequest) {
            val uri = data.data ?: return
            runCatching {
                val flags = data.flags and (Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
                contentResolver.takePersistableUriPermission(uri, flags)
                getSharedPreferences(prefsName, MODE_PRIVATE).edit().putString(treeKey, uri.toString()).apply()
                backupState()
                refreshInfrastructure(false)
            }.onFailure { toast("Не удалось сохранить доступ к SOLUMCreative") }
            return
        }
        if (requestCode == documentRequest || requestCode == photoRequest) {
            val uris = mutableListOf<Uri>()
            data.data?.let(uris::add)
            data.clipData?.let { clip -> for (index in 0 until clip.itemCount) uris += clip.getItemAt(index).uri }
            uris.distinct().forEach(::importAttachment)
            refreshAttachmentChips()
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == imagePermissionRequest) {
            activeBottomSheet?.dismiss()
            if (grantResults.any { it == PackageManager.PERMISSION_GRANTED }) {
                attachmentTab = AttachmentTab.PHOTOS
                showAttachmentSheet()
            } else {
                toast("Превью недавних фото недоступно. Можно использовать Photo Picker.")
            }
        }
    }

    private fun importAttachment(uri: Uri) {
        val tree = requireTree() ?: return
        val metadata = contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { cursor ->
            if (!cursor.moveToFirst()) null else Pair(cursor.getString(0) ?: "file", cursor.getLong(1))
        } ?: Pair("file", -1L)
        if (metadata.second > MAX_ATTACHMENT) {
            toast(metadata.first + ": больше 20 МБ")
            return
        }
        val bytes = contentResolver.openInputStream(uri)?.use { input ->
            val output = java.io.ByteArrayOutputStream()
            val buffer = ByteArray(16 * 1024)
            var total = 0
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                total += count
                if (total > MAX_ATTACHMENT) return@use null
                output.write(buffer, 0, count)
            }
            output.toByteArray()
        } ?: run {
            toast("Не удалось прочитать " + metadata.first)
            return
        }
        val safeName = metadata.first.replace(Regex("[^A-Za-zА-Яа-я0-9._-]"), "_").take(96)
        val path = "agent_hub/projects/" + store.activeProjectId + "/attachments/" + System.currentTimeMillis() + "_" + safeName
        val mime = contentResolver.getType(uri) ?: "application/octet-stream"
        val result = SolumDeviceAgentState.writeBytesViaSaf(this, tree, path, bytes, mime)
        if (result.success) {
            pendingAttachments += AgentHubAttachment(metadata.first, mime, path, bytes.size.toLong())
            pendingPreviewUris[path] = uri
        }
        else toast("Не удалось сохранить " + metadata.first + ": " + result.reason)
    }

    private fun refreshAttachmentChips() {
        val row = attachmentRow ?: return
        row.removeAllViews()
        pendingAttachments.forEachIndexed { index, attachment ->
            val preview = if (attachment.mimeType.startsWith("image/")) imageAttachmentChip(attachment, index) else fileAttachmentChip(attachment, index)
            row.addView(preview, LinearLayout.LayoutParams(-2, dp(58)).apply {
                marginEnd = dp(6)
                topMargin = dp(4)
                bottomMargin = dp(4)
            })
        }
    }

    private fun hasImageLibraryPermission(): Boolean = when {
        Build.VERSION.SDK_INT >= 34 ->
            checkSelfPermission(Manifest.permission.READ_MEDIA_IMAGES) == PackageManager.PERMISSION_GRANTED ||
                checkSelfPermission(Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED) == PackageManager.PERMISSION_GRANTED
        Build.VERSION.SDK_INT >= 33 -> checkSelfPermission(Manifest.permission.READ_MEDIA_IMAGES) == PackageManager.PERMISSION_GRANTED
        else -> checkSelfPermission(Manifest.permission.READ_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED
    }

    private fun requestImageLibraryPermission() {
        val permissions = when {
            Build.VERSION.SDK_INT >= 34 -> arrayOf(Manifest.permission.READ_MEDIA_IMAGES, Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED)
            Build.VERSION.SDK_INT >= 33 -> arrayOf(Manifest.permission.READ_MEDIA_IMAGES)
            else -> arrayOf(Manifest.permission.READ_EXTERNAL_STORAGE)
        }
        requestPermissions(permissions, imagePermissionRequest)
    }

    private fun loadRecentPhotoGrid(grid: GridLayout, progress: ProgressBar) {
        Thread {
            val previews = mutableListOf<Pair<Uri, Bitmap?>>()
            runCatching {
                val column = MediaStore.Images.Media._ID
                contentResolver.query(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
                    arrayOf(column), null, null, MediaStore.Images.Media.DATE_ADDED + " DESC")?.use { cursor ->
                    val idColumn = cursor.getColumnIndexOrThrow(column)
                    while (previews.size < 15 && cursor.moveToNext()) {
                        val uri = ContentUris.withAppendedId(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, cursor.getLong(idColumn))
                        val bitmap = runCatching { contentResolver.loadThumbnail(uri, Size(160, 160), null) }.getOrNull()
                        previews += uri to bitmap
                    }
                }
            }
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                progress.visibility = View.GONE
                if (previews.isEmpty()) grid.addView(emptyHint("Недавние фото недоступны. Нажмите «Все фото»."))
                val width = (resources.displayMetrics.widthPixels - dp(64)) / 3
                previews.forEach { (uri, bitmap) ->
                    grid.addView(ImageView(this).apply {
                        scaleType = ImageView.ScaleType.CENTER_CROP
                        background = rounded(PANEL_2, 9f, STROKE)
                        if (bitmap != null) setImageBitmap(bitmap) else setImageResource(R.drawable.ic_hub_photo)
                        contentDescription = "Прикрепить фото"
                        setOnClickListener { importAttachment(uri); refreshAttachmentChips() }
                    }, GridLayout.LayoutParams().apply {
                        this.width = width
                        height = width
                        setMargins(dp(3), dp(3), dp(3), dp(3))
                    })
                }
            }
        }.start()
    }

    private fun formatFileMeta(mime: String, size: Long): String {
        val humanSize = when {
            size < 0 -> "размер неизвестен"
            size < 1024 -> "$size Б"
            size < 1024 * 1024 -> String.format("%.1f КБ", size / 1024.0)
            else -> String.format("%.1f МБ", size / (1024.0 * 1024.0))
        }
        return "$mime • $humanSize"
    }

    private fun fileRow(name: String, detail: String, image: Boolean, action: () -> Unit): View =
        fileActionRow(if (image) R.drawable.ic_hub_photo else R.drawable.ic_hub_file, name, detail, action)

    private fun fileActionRow(icon: Int, name: String, detail: String, action: () -> Unit): View =
        LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(12), dp(10), dp(12), dp(10))
            background = rounded(PANEL_2, 11f, STROKE)
            addView(iconView(icon, ACCENT), LinearLayout.LayoutParams(dp(30), dp(30)))
            addView(LinearLayout(this@AgentHubActivity).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(9), 0, 0, 0)
                addView(label(name, 13f, true).apply { maxLines = 1; ellipsize = TextUtils.TruncateAt.END })
                addView(label(detail, 11f).apply { setTextColor(MUTED); maxLines = 2 })
            }, LinearLayout.LayoutParams(0, -2, 1f))
            setOnClickListener { action() }
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(7) }
        }

    private fun imageAttachmentChip(attachment: AgentHubAttachment, index: Int): View = attachmentChip(attachment, index, true)
    private fun fileAttachmentChip(attachment: AgentHubAttachment, index: Int): View = attachmentChip(attachment, index, false)

    private fun attachmentChip(attachment: AgentHubAttachment, index: Int, image: Boolean): View =
        LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(8), dp(5), dp(5), dp(5))
            background = rounded(PANEL_2, 10f, STROKE)
            addView(iconView(if (image) R.drawable.ic_hub_photo else R.drawable.ic_hub_file, ACCENT),
                LinearLayout.LayoutParams(dp(22), dp(22)))
            addView(label(attachment.name, 11f).apply {
                maxLines = 1
                maxWidth = dp(140)
                ellipsize = TextUtils.TruncateAt.END
                setPadding(dp(6), 0, dp(5), 0)
            })
            addView(iconButton(R.drawable.ic_hub_close, false, "Убрать вложение") {
                if (index in pendingAttachments.indices) {
                    val removed = pendingAttachments.removeAt(index)
                    pendingPreviewUris.remove(removed.relativePath)
                    refreshAttachmentChips()
                }
            }, LinearLayout.LayoutParams(dp(30), dp(30)))
        }

    private fun confirmNewChat() {
        AlertDialog.Builder(this)
            .setTitle("Новый чат в этом проекте")
            .setMessage("Будет создан чистый диалог. Работа проекта, знания Solum, решения и сохранённый прогресс останутся.")
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Создать чат") { _, _ ->
                workspace.startNewChat(store.activeProject())
                pendingAttachments.clear()
                showTab(Tab.CHAT)
            }.show()
    }

    private fun confirmStop(running: AgentHubPendingJob) {
        AlertDialog.Builder(this)
            .setTitle("Остановить текущую работу?")
            .setMessage("Hub сохранит последний подтверждённый state. Следующий агент сначала проверит фактическое состояние операции.")
            .setNegativeButton("Продолжить работу", null)
            .setPositiveButton("Остановить") { _, _ ->
                val job = newJob()
                val started = AgentHubTermuxBridge.start(this, "cancel-job", listOf(job, running.jobId))
                if (!started.started) {
                    toast(bridgeFailureText(started.reason))
                } else {
                    val pending = AgentHubPendingJob(job, "cancel", "", store.activeProjectId, "", "READ_ONLY", System.currentTimeMillis())
                    jobs.put(pending)
                    pollJob(pending)
                }
            }.show()
    }

    private fun showDeveloperMode() {
        workspace.developerMode = true
        workspace.save()
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(sectionHeader("Режим разработчика", "Действия и truth без скрытых рассуждений модели"))
            addView(developerSessionHeader())
            addView(rowButtons(
                "Все" to { developerFilter = "ALL"; showDeveloperMode() },
                "Код" to { developerFilter = "CODE"; showDeveloperMode() },
                "Тесты" to { developerFilter = "TEST"; showDeveloperMode() },
                "Ошибки" to { developerFilter = "ERROR"; showDeveloperMode() },
            ))
            val visible = workspace.events.asReversed().filter {
                developerFilter == "ALL" || it.category == developerFilter
            }.take(80)
            if (visible.isEmpty()) addView(emptyHint("Структурированных событий пока нет."))
            visible.forEach { event ->
                addView(card().apply {
                    orientation = LinearLayout.VERTICAL
                    addView(label(event.title, 14f, true))
                    addView(label(event.category + " • " + event.status + " • " + timeFormat.format(java.time.Instant.ofEpochMilli(event.createdAt)), 11f).apply { setTextColor(MUTED) })
                    addView(selectableRichText(event.detail))
                })
            }
            addView(sectionHeader("Горячие инструменты", "Обновляются из trusted registry без APK build"))
            val tools = toolRegistry?.tools.orEmpty()
            if (tools.isEmpty()) addView(actionButton("Загрузить реестр", true) { refreshToolRegistry(false) })
            tools.forEach { tool ->
                addView(card().apply {
                    orientation = LinearLayout.VERTICAL
                    addView(label(tool.title, 15f, true))
                    addView(label(tool.description, 12f).apply { setTextColor(MUTED) })
                    addView(label(tool.safetyLevel + " • timeout " + tool.timeoutSeconds + " с", 11f).apply { setTextColor(MUTED) })
                    addView(actionButton("Запустить") { configureAndRunTool(tool) })
                })
            }
        }
        showBottomSheet(content, 0.94f)
    }

    private fun developerSessionHeader(): View {
        val account = store.activeAccount()
        val limit = AgentHubControlTruth.limitTruth(account, workspace.limitApproachingUsedPercent, workspace.prepareSwapUsedPercent)
        return card().apply {
            orientation = LinearLayout.VERTICAL
            addView(selectableRichText(listOf(
                "ACCOUNT=" + account.displayName,
                "MODEL_REQUESTED=" + account.model,
                "MODEL_ACTUAL=" + (account.actualModel ?: "UNKNOWN"),
                "REASONING_REQUESTED=" + account.reasoning,
                "REASONING_ACTUAL=" + (account.actualReasoning ?: "UNKNOWN"),
                "LIMIT_USED=" + (limit.usedPercent?.let { formatPercent(it) } ?: "UNKNOWN"),
                "LIMIT_REMAINING=" + (limit.remainingPercent?.let { formatPercent(it) } ?: "UNKNOWN"),
                "LIMIT_STATE=" + limit.state,
                "SESSION_HEALTH=" + account.sessionHealth,
                "ERROR=" + (account.selectionError ?: "NONE"),
            ).joinToString("\n")))
        }
    }

    private fun configureAndRunTool(tool: AgentHubToolDefinition) {
        val needsQuery = JSONObject(tool.argumentsSchema).optJSONObject("properties")?.has("query") == true
        if (needsQuery) {
            val input = EditText(this).apply { hint = "Идея или технология"; setSingleLine() }
            dialog(tool.title, input, "Запустить") {
                runTool(tool, JSONObject().put("query", input.text.toString().trim()))
            }
        } else runTool(tool, JSONObject())
    }

    private fun runTool(tool: AgentHubToolDefinition, arguments: JSONObject) {
        val launch = {
            val job = newJob()
            val started = AgentHubTermuxBridge.start(this, "run-tool", listOf(job, tool.id, arguments.toString()))
            if (!started.started) toast(bridgeFailureText(started.reason)) else {
                val pending = AgentHubPendingJob(job, "tool", "", store.activeProjectId, "", "READ_ONLY", System.currentTimeMillis())
                jobs.put(pending)
                workspace.record(store.activeProjectId, "TOOLS", "Инструмент запущен", tool.id, "RUNNING")
                pollJob(pending)
            }
        }
        if (tool.confirmationRequired) {
            AlertDialog.Builder(this).setTitle("Подтвердить действие")
                .setMessage(tool.title + "\n" + tool.description + "\nУровень: " + tool.safetyLevel)
                .setNegativeButton("Отмена", null).setPositiveButton("Продолжить") { _, _ -> launch() }.show()
        } else launch()
    }

    private fun askDuplicateIdea() {
        val tool = toolRegistry?.tools?.firstOrNull { it.id == "duplicate-idea-search" }
        if (tool == null) {
            refreshToolRegistry(false)
            toast("Сначала обновляю реестр инструментов")
        } else configureAndRunTool(tool)
    }

    private fun humanToolResult(value: String): String = runCatching {
        val root = JSONObject(value)
        val result = root.optJSONObject("result") ?: root
        "Инструмент «" + root.optString("toolId", "tool") + "» завершён.\n" + result.toString(2)
    }.getOrDefault(value)

    private fun showAccountDetails(account: AgentHubAccount) {
        val limit = AgentHubControlTruth.limitTruth(account, workspace.limitApproachingUsedPercent, workspace.prepareSwapUsedPercent)
        val text = listOf(
            "ACCOUNT=" + account.displayName,
            "AUTH=" + account.status,
            "AVAILABLE_MODELS=" + account.availableModels.keys.joinToString(", ").ifBlank { "UNKNOWN" },
            "AVAILABLE_REASONING=" + account.availableModels[account.model].orEmpty().joinToString(", ").ifBlank { "UNKNOWN" },
            "REQUESTED_MODEL=" + account.model,
            "ACTUAL_MODEL=" + (account.actualModel ?: "UNKNOWN"),
            "REQUESTED_REASONING=" + account.reasoning,
            "ACTUAL_REASONING=" + (account.actualReasoning ?: "UNKNOWN"),
            "LIMIT_USED_PERCENT=" + (limit.usedPercent?.let { formatPercent(it) } ?: "UNKNOWN"),
            "LIMIT_REMAINING_PERCENT=" + (limit.remainingPercent?.let { formatPercent(it) } ?: "UNKNOWN"),
            "LIMIT_STATE=" + limit.state,
            "SESSION_HEALTH=" + account.sessionHealth,
            "ERROR=" + (account.selectionError ?: account.capabilitiesError ?: "NONE"),
        ).joinToString("\n")
        AlertDialog.Builder(this).setTitle(account.displayName).setView(ScrollView(this).apply {
            addView(selectableRichText(text))
            setPadding(dp(18), dp(8), dp(18), dp(8))
        }).setNegativeButton("Закрыть", null).setPositiveButton("Копировать") { _, _ -> copyText(text, "Данные скопированы") }.show()
    }

    private fun showSettings() {
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(sectionHeader("Настройки", "Инфраструктура, проект и безопасные действия"))
            addView(card().apply {
                orientation = LinearLayout.VERTICAL
                addView(label("SOLUMCreative", 16f, true))
                addView(label(if (treeUri() == null) "Папка не подключена" else "Папка подключена", 12f).apply { setTextColor(MUTED) })
                addView(actionButton("Выбрать папку") { chooseOutputFolder() })
                addView(actionButton("Создать резервную копию") { backupState(true) })
            })
            addView(card().apply {
                orientation = LinearLayout.VERTICAL
                addView(label("Инфраструктура", 16f, true))
                addView(actionButton("Проверить Termux / cx / tools", true) { refreshInfrastructure(false) })
                addView(actionButton("Режим разработчика") { showDeveloperMode() })
                addView(actionButton("Порог лимита") { editLimitThresholds() })
                addView(actionButton("Диагностика SOLUM") { startActivity(Intent(this@AgentHubActivity, MainActivity::class.java)) })
            })
            addView(card().apply {
                orientation = LinearLayout.VERTICAL
                addView(label("Дополнительно", 16f, true))
                addView(actionButton("Архивные аккаунты") { showArchivedAccounts() })
                addView(actionButton("Опасные действия") { showDangerousActions() })
            })
        }
        showBottomSheet(content, 0.82f)
    }

    private fun editLimitThresholds() {
        val approach = EditText(this).apply {
            inputType = android.text.InputType.TYPE_CLASS_NUMBER
            setText(workspace.limitApproachingUsedPercent.toString())
            hint = "80"
        }
        val swap = EditText(this).apply {
            inputType = android.text.InputType.TYPE_CLASS_NUMBER
            setText(workspace.prepareSwapUsedPercent.toString())
            hint = "90"
        }
        dialog("Порог использованного лимита", dialogColumn(
            label("Предупреждение, %", 12f), approach,
            label("Подготовить смену, %", 12f), swap,
        ), "Сохранить") {
            val first = approach.text.toString().toIntOrNull()
            val second = swap.text.toString().toIntOrNull()
            if (first == null || second == null || first !in 50..98 || second !in (first + 1)..99) {
                toast("Нужны корректные пороги, например 80 и 90")
            } else {
                workspace.limitApproachingUsedPercent = first
                workspace.prepareSwapUsedPercent = second
                workspace.save()
                refreshHeader()
            }
        }
    }

    private fun showArchivedAccounts() {
        val text = store.archivedAccounts().joinToString("\n") {
            it.displayName + " (" + it.profileKey + ") — не участвует в автоматической работе"
        }.ifBlank { "Архивных аккаунтов нет." }
        AlertDialog.Builder(this).setTitle("Архивные аккаунты").setMessage(text)
            .setNegativeButton("Закрыть", null).show()
    }

    private fun showDangerousActions() {
        val actions = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(8), dp(18), dp(12))
            addView(label("Эти действия не нужны для нового чата или смены аккаунта.", 13f).apply { setTextColor(WARN) })
            addView(actionButton("Удалить только историю проекта") { firstConfirmDeleteHistory() })
            addView(actionButton("Удалить проект из Hub") { firstConfirmDeleteProject() })
        }
        AlertDialog.Builder(this).setTitle("Опасные действия").setView(actions).setNegativeButton("Закрыть", null).show()
    }

    private fun firstConfirmDeleteHistory() {
        val project = store.activeProject()
        AlertDialog.Builder(this).setTitle("Удалить историю чатов?")
            .setMessage("Будут удалены только локальные сообщения проекта «" + project.name + "». Код, Git и знания workspace не удаляются. Действие необратимо без backup.")
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Продолжить") { _, _ ->
                AlertDialog.Builder(this).setTitle("Последнее подтверждение")
                    .setMessage("Удалить только историю чата проекта «" + project.name + "»?")
                    .setNegativeButton("Отмена", null)
                    .setPositiveButton("Удалить только историю чата") { _, _ ->
                        val count = store.deleteProjectMessages(project.id)
                        workspace.record(project.id, "WORK", "История удалена", "messages=" + count, "WARN")
                        workspace.startNewChat(project)
                        showTab(Tab.CHAT)
                    }.show()
            }.show()
    }

    private fun firstConfirmDeleteProject() {
        val project = store.activeProject()
        if (store.projects.size <= 1) {
            toast("Нельзя удалить единственный проект")
            return
        }
        AlertDialog.Builder(this).setTitle("Удалить проект из Hub?")
            .setMessage("Локальная регистрация и чаты «" + project.name + "» будут удалены. Файлы Git/workspace не удаляются.")
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Продолжить") { _, _ ->
                AlertDialog.Builder(this).setTitle("Последнее подтверждение")
                    .setMessage("Удалить проект и локальные данные Hub? Это не удалит repository.")
                    .setNegativeButton("Отмена", null)
                    .setPositiveButton("Удалить проект и локальные данные") { _, _ ->
                        if (store.deleteProject(project.id)) {
                            workspace.ensureProject(store.activeProject())
                            showTab(Tab.WORK)
                        }
                    }.show()
            }.show()
    }

    private fun showProjectManager() {
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(sectionHeader("Проекты", "Переключение не удаляет прогресс"))
            store.projects.forEach { project ->
                addView(card().apply {
                    orientation = LinearLayout.VERTICAL
                    addView(label((if (project.id == store.activeProjectId) "● " else "") + project.name, 16f, true))
                    addView(label(project.runtimePath, 11f).apply { setTextColor(MUTED); setTextIsSelectable(true) })
                    addView(rowButtons(
                        "Открыть" to {
                            store.activeProjectId = project.id
                            store.save()
                            workspace.ensureProject(project)
                            showTab(Tab.WORK)
                        },
                        "Изменить" to { editProject(project) },
                    ))
                })
            }
            addView(actionButton("＋ Новый проект", true) { addProject() })
        }
        showBottomSheet(content, 0.82f)
    }

    private fun addProject() {
        val name = EditText(this).apply { hint = "Название проекта" }
        val path = EditText(this).apply { hint = "/mnt/termux-home/PROJECT" }
        dialog("Новый проект", dialogColumn(name, path), "Создать") {
            runCatching { store.addProject(name.text.toString(), path.text.toString()) }.onSuccess {
                workspace.ensureProject(it)
                backupState()
                showTab(Tab.WORK)
            }.onFailure { toast("Нужен абсолютный путь рабочего проекта") }
        }
    }

    private fun editProject(project: AgentHubProject) {
        val name = EditText(this).apply { setText(project.name); hint = "Название" }
        val path = EditText(this).apply { setText(project.runtimePath); hint = "Путь" }
        val cross = CheckBox(this).apply {
            text = "Читать другие проекты только по явному запросу"
            isChecked = project.allowCrossProjectRead
            setTextColor(TEXT)
        }
        dialog("Проект", dialogColumn(name, path, cross), "Сохранить") {
            val value = path.text.toString().trim()
            if (!value.startsWith("/")) toast("Нужен абсолютный путь") else {
                project.name = name.text.toString().trim().ifBlank { project.name }
                project.runtimePath = value
                project.allowCrossProjectRead = cross.isChecked
                store.save()
                workspace.ensureProject(project)
                backupState()
                showTab(Tab.WORK)
            }
        }
    }

    private fun editLiveState() {
        val project = store.activeProject()
        val state = workspace.ensureProject(project)
        val goal = EditText(this).apply { setText(state.goal); hint = "Цель" }
        val task = EditText(this).apply { setText(state.currentTask); hint = "Текущая работа" }
        val hypothesis = EditText(this).apply { setText(state.currentHypothesis); hint = "Почему это может помочь" }
        val next = EditText(this).apply { setText(state.nextExactAction); hint = "Следующее действие" }
        dialog("Рабочее состояние", dialogColumn(goal, task, hypothesis, next), "Сохранить") {
            workspace.updateResume(project) {
                this.goal = goal.text.toString().trim()
                currentTask = task.text.toString().trim()
                currentHypothesis = hypothesis.text.toString().trim()
                nextExactAction = next.text.toString().trim()
                lastConfirmedState = "USER_EDITED_LIVE_STATE"
            }
            showTab(Tab.WORK)
        }
    }

    private fun chooseOutputFolder() {
        runCatching {
            startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).apply {
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION or Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION or Intent.FLAG_GRANT_PREFIX_URI_PERMISSION)
            }, folderRequest)
        }.onFailure { toast("Выбор папки недоступен") }
    }

    private fun backupState(showToast: Boolean = false) {
        val tree = treeUri() ?: run { if (showToast) toast("Сначала выберите SOLUMCreative"); return }
        val value = JSONObject().apply {
            put("schema", "solum.agent_hub.backup")
            put("schemaVersion", 3)
            put("store", JSONObject(store.exportJson()))
            put("workspace", JSONObject(workspace.exportJson()))
        }
        val result = SolumDeviceAgentState.writeBytesViaSaf(this, tree, backupPath, value.toString(2).toByteArray(), "application/json")
        if (showToast) toast(if (result.success) "Резервная копия создана" else "Ошибка backup: " + result.reason)
    }

    private fun failPendingJob(pending: AgentHubPendingJob, reason: String) {
        finishJob(pending.jobId)
        val code = normalizeError(reason)
        when (pending.kind) {
            "limits" -> AgentHubControlTruth.markLimitsFailure(store.productionAccounts(), store.productionAccounts().map { it.profileKey }.toSet(), code)
            "capabilities" -> store.productionAccounts().forEach {
                it.capabilitiesStatus = "ERROR"
                it.capabilitiesError = code
            }
            "chat" -> {
                val project = store.projects.firstOrNull { it.id == pending.projectId } ?: store.activeProject()
                val account = store.accounts.firstOrNull { it.id == pending.accountId }
                account?.sessionHealth = "ERROR"
                account?.selectionStatus = "ERROR"
                account?.selectionError = code
                workspace.markTaskFailed(project, "CX_TERMUX_SESSION", code)
                val old = store.activeProjectId
                store.activeProjectId = project.id
                store.addMessage("assistant", humanError(code), pending.accountId)
                store.activeProjectId = old
            }
            else -> workspace.record(store.activeProjectId, "ERROR", "Операция не выполнена", "kind=" + pending.kind + " reason=" + code, "ERROR")
        }
        store.save()
        backupState()
        toast(humanError(code))
        refreshHeader()
        showTab(currentTab)
    }

    private fun normalizeError(value: String): String = when {
        value.contains("account_not_linked", true) -> "ACCOUNT_AUTH_FAILED"
        value.contains("rate_limit", true) || value.contains("limit_reached", true) -> "ACCOUNT_LIMIT_REACHED"
        value.contains("model_not_available", true) -> "MODEL_NOT_AVAILABLE"
        value.contains("reasoning_level_unavailable", true) -> "REASONING_LEVEL_UNAVAILABLE"
        value.contains("network", true) -> "NETWORK_ERROR"
        value.contains("cxi", true) || value.contains("capabilities", true) -> "CXI_READ_FAILED"
        value.contains("user_cancelled", true) -> "USER_CANCELLED"
        value.contains("timeout", true) -> "SESSION_START_FAILED"
        else -> value.take(160).ifBlank { "UNKNOWN_ACCOUNT_STATE" }
    }

    private fun humanError(code: String): String = when (code) {
        "ACCOUNT_AUTH_FAILED" -> "Не удалось войти в аккаунт."
        "ACCOUNT_LIMIT_REACHED" -> "Лимит аккаунта исчерпан."
        "MODEL_NOT_AVAILABLE" -> "Sol или выбранная модель недоступны на этом аккаунте."
        "REASONING_LEVEL_UNAVAILABLE" -> "Выбранный режим рассуждения недоступен."
        "SESSION_START_FAILED" -> "Не удалось запустить сессию."
        "CXI_READ_FAILED" -> "Не удалось получить состояние аккаунта."
        "NETWORK_ERROR" -> "Нет доступного сетевого соединения."
        "USER_CANCELLED" -> "Работа остановлена пользователем."
        else -> "Ошибка: " + code
    }

    private fun finishJob(jobId: String) {
        activePolls.remove(jobId)?.let(handler::removeCallbacks)
        jobs.remove(jobId)
    }

    private fun resumePendingJobs() {
        jobs.all().forEach(::pollJob)
    }

    private fun requestTermuxPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= 23 && checkSelfPermission(AgentHubTermuxBridge.TERMUX_PERMISSION) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(AgentHubTermuxBridge.TERMUX_PERMISSION), termuxPermissionRequest)
        }
    }

    private fun bridgeFailureText(reason: String?): String = when (reason) {
        "termux_not_installed" -> "Termux не установлен."
        "termux_run_command_permission_required" -> "Разрешите Agent Hub запускать команды Termux."
        else -> "Termux: " + (reason ?: "неизвестная ошибка")
    }

    private fun treeUri(): Uri? = getSharedPreferences(prefsName, MODE_PRIVATE).getString(treeKey, null)?.let(Uri::parse)

    private fun requireTree(silent: Boolean = false): Uri? = treeUri() ?: run {
        if (!silent) {
            toast("Сначала подключите папку SOLUMCreative")
            showSettings()
        }
        null
    }

    private fun showBottomSheet(content: View, initialHeight: Float, scrollContent: Boolean = true) {
        val dialog = Dialog(this)
        val body = if (scrollContent) ScrollView(this).apply {
            setBackgroundColor(PANEL)
            addView(content)
        } else content.apply { setBackgroundColor(PANEL) }
        dialog.setContentView(body)
        dialog.window?.apply {
            setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
            setGravity(Gravity.BOTTOM)
            attributes = attributes.apply {
                width = WindowManager.LayoutParams.MATCH_PARENT
                height = (resources.displayMetrics.heightPixels * initialHeight).toInt()
                windowAnimations = android.R.style.Animation_Dialog
            }
        }
        bottomSheetHeightFraction = initialHeight
        activeBottomSheet = dialog
        dialog.setOnDismissListener { if (activeBottomSheet === dialog) activeBottomSheet = null }
        dialog.show()
    }

    private inner class DragHeightTouchListener(private val handle: View) : View.OnTouchListener {
        private var startY = 0f
        override fun onTouch(view: View, event: MotionEvent): Boolean {
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> startY = event.rawY
                MotionEvent.ACTION_UP -> {
                    val delta = startY - event.rawY
                    if (delta > dp(40)) {
                        bottomSheetHeightFraction = 0.94f
                        activeBottomSheet?.window?.attributes = activeBottomSheet?.window?.attributes?.apply {
                            height = (resources.displayMetrics.heightPixels * bottomSheetHeightFraction).toInt()
                        }
                    } else if (delta < -dp(40)) {
                        if (bottomSheetHeightFraction > 0.65f) {
                            bottomSheetHeightFraction = 0.58f
                            activeBottomSheet?.window?.attributes = activeBottomSheet?.window?.attributes?.apply {
                                height = (resources.displayMetrics.heightPixels * bottomSheetHeightFraction).toInt()
                            }
                        } else activeBottomSheet?.dismiss()
                    }
                }
            }
            return true
        }
    }

    private fun compactButton(textValue: String, action: () -> Unit): Button = actionButton(textValue, false, action).apply {
        minHeight = dp(34)
        textSize = 11f
        setPadding(dp(9), 0, dp(9), 0)
    }

    private fun sectionHeader(title: String, subtitle: String): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(3), dp(10), dp(3), dp(9))
        addView(label(title, 21f, true))
        addView(label(subtitle, 12f).apply { setTextColor(MUTED) })
    }

    private fun scrollScreen(content: LinearLayout.() -> Unit): View = ScrollView(this).apply {
        isFillViewport = true
        addView(LinearLayout(this@AgentHubActivity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(2), dp(12), dp(28))
            content()
        }, ViewGroup.LayoutParams(-1, -2))
    }

    private fun card(): LinearLayout = LinearLayout(this).apply {
        setPadding(dp(14), dp(12), dp(14), dp(12))
        background = rounded(PANEL, 15f, STROKE)
        layoutParams = LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(9) }
    }

    private fun emptyHint(value: String): View = label(value, 13f).apply {
        setTextColor(MUTED)
        setPadding(dp(8), dp(18), dp(8), dp(18))
        gravity = Gravity.CENTER
    }

    private fun rowButtons(vararg actions: Pair<String, () -> Unit>): View = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        setPadding(0, dp(8), 0, 0)
        actions.forEachIndexed { index, pair ->
            addView(actionButton(pair.first, index == 0, pair.second), LinearLayout.LayoutParams(0, dp(46), 1f).apply {
                if (index > 0) marginStart = dp(5)
            })
        }
    }

    private fun actionButton(textValue: String, primary: Boolean = false, action: () -> Unit): Button = Button(this).apply {
        text = textValue
        textSize = 12.5f
        isAllCaps = false
        setTextColor(TEXT)
        minHeight = dp(44)
        background = rounded(if (primary) ACCENT_DARK else PANEL_2, 12f, if (primary) ACCENT else STROKE)
        setOnClickListener { action() }
    }

    private fun navButton(value: String, action: () -> Unit): Button = actionButton(value, false, action).apply { textSize = 11.5f }

    private fun navButton(icon: Int, value: String, tab: Tab, action: () -> Unit): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER
        background = rounded(if (currentTab == tab) ACCENT_DARK else Color.TRANSPARENT, 12f, null)
        addView(iconView(icon, if (currentTab == tab) ACCENT else MUTED), LinearLayout.LayoutParams(dp(24), dp(24)))
        addView(label(value, 10.5f, currentTab == tab).apply {
            gravity = Gravity.CENTER
            setTextColor(if (currentTab == tab) TEXT else MUTED)
        })
        setOnClickListener { action() }
        contentDescription = value
    }

    private fun iconView(icon: Int, tint: Int): ImageView = ImageView(this).apply {
        setImageResource(icon)
        setColorFilter(tint)
        scaleType = ImageView.ScaleType.CENTER_INSIDE
        setPadding(dp(2), dp(2), dp(2), dp(2))
    }

    private fun iconButton(icon: Int, primary: Boolean, description: String, action: () -> Unit): ImageButton =
        ImageButton(this).apply {
            setImageResource(icon)
            setColorFilter(if (primary) ACCENT else TEXT)
            background = rounded(if (primary) ACCENT_DARK else PANEL_2, 12f, null)
            scaleType = ImageView.ScaleType.CENTER_INSIDE
            setPadding(dp(11), dp(11), dp(11), dp(11))
            contentDescription = description
            setOnClickListener { action() }
        }

    private fun label(value: String, size: Float, bold: Boolean = false): TextView = TextView(this).apply {
        text = value
        textSize = size
        setTextColor(TEXT)
        if (bold) typeface = Typeface.DEFAULT_BOLD
    }

    private fun dialogColumn(vararg views: View): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(20), dp(4), dp(20), 0)
        views.forEach { addView(it, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) }) }
    }

    private fun dialog(titleValue: String, body: View, positive: String, action: () -> Unit) {
        AlertDialog.Builder(this).setTitle(titleValue).setView(body).setNegativeButton("Отмена", null)
            .setPositiveButton(positive) { _, _ -> action() }.show()
    }

    private fun rounded(color: Int, radius: Float, stroke: Int?): GradientDrawable = GradientDrawable().apply {
        setColor(color)
        cornerRadius = dp(radius.toInt()).toFloat()
        if (stroke != null) setStroke(dp(1), stroke)
    }

    private fun toast(value: String) = Toast.makeText(this, value, Toast.LENGTH_LONG).show()
    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()
    private fun newJob() = "job-" + UUID.randomUUID()
    private fun modelShort(value: String) = when (value) {
        "gpt-5.6-sol" -> "Sol"
        "gpt-5.6-terra" -> "Terra"
        "gpt-5.6-luna" -> "Luna"
        else -> value
    }
    private fun formatPercent(value: Double): String =
        if (kotlin.math.abs(value - value.toInt()) < 0.05) value.toInt().toString() + "%" else String.format("%.1f%%", value)

    private fun statusColorForPhase(value: String): Int = when (value) {
        "RUNNING", "READY" -> SUCCESS
        "BLOCKED", "FINISH_ATOMIC_OPERATION", "READY_TO_CONTINUE_ON_ANOTHER_ACCOUNT" -> WARN
        else -> MUTED
    }

    private fun String.humanPhase(): String = when (this) {
        "READY" -> "Готово к работе"
        "RUNNING" -> "Агент работает"
        "BLOCKED" -> "Нужна проверка ошибки"
        "FINISH_ATOMIC_OPERATION" -> "Завершается атомарная операция"
        "READY_TO_CONTINUE_ON_ANOTHER_ACCOUNT" -> "Можно продолжить на другом аккаунте"
        else -> this
    }

    private class SimpleItemSelectedListener(private val action: (Int) -> Unit) : android.widget.AdapterView.OnItemSelectedListener {
        override fun onItemSelected(parent: android.widget.AdapterView<*>?, view: View?, position: Int, id: Long) = action(position)
        override fun onNothingSelected(parent: android.widget.AdapterView<*>?) = Unit
    }

    private data class AgentPresence(val title: String, val detail: String, val color: Int)
    private enum class Tab { CHAT, WORK, KNOWLEDGE }
    private enum class AttachmentTab { PHOTOS, RECENT, FILES }

    companion object {
        private const val BG = 0xFF080B11.toInt()
        private const val PANEL = 0xFF111722.toInt()
        private const val PANEL_2 = 0xFF182131.toInt()
        private const val USER_PANEL = 0xFF142A43.toInt()
        private const val CODE_BG = 0xFF090D14.toInt()
        private const val ACCENT = 0xFF79A7FF.toInt()
        private const val ACCENT_DARK = 0xFF263F78.toInt()
        private const val TEXT = 0xFFF2F5FA.toInt()
        private const val MUTED = 0xFF96A1B2.toInt()
        private const val STROKE = 0xFF293448.toInt()
        private const val WARN = 0xFFFFB45E.toInt()
        private const val SUCCESS = 0xFF55C48A.toInt()
        private const val MAX_ATTACHMENT = 20 * 1024 * 1024L
        private const val INFRA_REFRESH_MS = 12 * 60_000L
        private val WEB_URL = Regex("https?://[^\\s)>,]+")
        private val LOCAL_PATH = Regex("/(?:storage/emulated/0|sdcard|mnt/shared|mnt/termux-home)/[A-Za-zА-Яа-я0-9_ .+/@=-]+(?:/[A-Za-zА-Яа-я0-9_ .+/@=-]+)*")
        private val timeFormat = DateTimeFormatter.ofPattern("HH:mm").withZone(ZoneId.systemDefault())
    }
}
