package com.solum.companion

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager

object AgentHubTermuxBridge {
    const val TERMUX_PACKAGE = "com.termux"
    const val RESULT_ROOT = "agent_hub/runtime"
    private const val SERVICE = "com.termux.app.RunCommandService"
    private const val ACTION = "com.termux.RUN_COMMAND"
    private const val COMMAND_PATH = "com.termux.RUN_COMMAND_PATH"
    private const val ARGUMENTS = "com.termux.RUN_COMMAND_ARGUMENTS"
    private const val WORKDIR = "com.termux.RUN_COMMAND_WORKDIR"
    private const val BACKGROUND = "com.termux.RUN_COMMAND_BACKGROUND"
    private const val LABEL = "com.termux.RUN_COMMAND_COMMAND_LABEL"
    private const val DESCRIPTION = "com.termux.RUN_COMMAND_COMMAND_DESCRIPTION"
    private const val TERMUX_BASH = "/data/data/com.termux/files/usr/bin/bash"
    private const val REPO = "/data/data/com.termux/files/home/SOLUM-P63-INTENSITY-TEST"
    private const val BRIDGE = "$REPO/tools/solum_agent_hub_bridge.sh"

    data class StartResult(val started: Boolean, val reason: String? = null)
    data class LocalPreflight(val ready: Boolean, val reason: String)

    fun localPreflight(context: Context): LocalPreflight {
        val termuxInstalled = runCatching {
            @Suppress("DEPRECATION")
            context.packageManager.getPackageInfo(TERMUX_PACKAGE, 0)
        }.isSuccess
        if (!termuxInstalled) return LocalPreflight(false, "termux_not_installed")
        if (context.checkSelfPermission(TERMUX_PERMISSION) != PackageManager.PERMISSION_GRANTED) {
            return LocalPreflight(false, "termux_run_command_permission_required")
        }
        return LocalPreflight(true, "android_permission_ready_external_setting_not_yet_proven")
    }

    fun start(context: Context, command: String, arguments: List<String>): StartResult {
        val preflight = localPreflight(context)
        if (!preflight.ready) return StartResult(false, preflight.reason)
        if (!Regex("[a-z-]{2,32}").matches(command)) {
            return StartResult(false, "invalid_bridge_command")
        }
        if (arguments.any { it.length > 4096 || it.indexOf('\u0000') >= 0 }) {
            return StartResult(false, "invalid_bridge_argument")
        }
        val intent = Intent(ACTION).apply {
            component = ComponentName(TERMUX_PACKAGE, SERVICE)
            putExtra(COMMAND_PATH, TERMUX_BASH)
            putExtra(ARGUMENTS, arrayOf(BRIDGE, command, *arguments.toTypedArray()))
            putExtra(WORKDIR, REPO)
            putExtra(BACKGROUND, true)
            putExtra(LABEL, "SOLUM Agent Hub")
            putExtra(DESCRIPTION, "Allowlisted local SOLUM agent command: $command")
        }
        return try {
            context.startService(intent)
            StartResult(true)
        } catch (error: SecurityException) {
            StartResult(false, "termux_run_command_permission_required")
        } catch (error: Exception) {
            StartResult(false, "termux_bridge_unavailable:${error.javaClass.simpleName}")
        }
    }

    fun resultPath(jobId: String) = "$RESULT_ROOT/results/$jobId.txt"
    fun statusPath(jobId: String) = "$RESULT_ROOT/status/$jobId.txt"
    fun logPath(jobId: String) = "$RESULT_ROOT/logs/$jobId.txt"
    fun requestPath(jobId: String) = "$RESULT_ROOT/requests/$jobId.txt"
    fun sessionTruthPath(jobId: String) = "$RESULT_ROOT/session/$jobId.json"
    fun workspaceSnapshotPath(projectId: String) = "$RESULT_ROOT/workspace/$projectId.json"

    const val TERMUX_PERMISSION = "com.termux.permission.RUN_COMMAND"
}
