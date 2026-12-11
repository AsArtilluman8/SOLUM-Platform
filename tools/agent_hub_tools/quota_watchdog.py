#!/usr/bin/env python3
"""Bounded, privacy-preserving Codex profile quota monitor.

The monitor only calls the local Codex app-server account/read and
account/rateLimits/read methods.  It never opens a Codex turn, prompts a model,
switches profiles, reads auth.json, or controls workers.
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Protocol


OWNER = "agent_quota_monitor"
SCHEMA = "solum.agent_hub.quota_watchdog.v1"
LOCK_FILENAME = "watch.lock"
CURRENT_FILENAME = "current.json"
EVENTS_FILENAME = "events.jsonl"
NOTIFICATION_ID = 61314
PROFILE_RE = re.compile(r"(?:old|plus|plus[1-9][0-9]*)\Z")
SHARED_ROOTS = (Path("/storage"), Path("/sdcard"), Path("/mnt/shared"))


class ProviderError(RuntimeError):
    """A deliberately sanitized provider failure."""


class MonitorBusy(RuntimeError):
    pass


class Provider(Protocol):
    def read_rate_limits(self, profile: str, timeout_seconds: float) -> list[dict[str, Any]]:
        """Return only safe rate-limit bucket fields; never account fields."""


class Notifier(Protocol):
    def notify(self, profile: str, state: str, remaining: float | None, elevate: bool) -> dict[str, Any]:
        """Deliver a bounded status update without changing file truth."""


@dataclasses.dataclass(frozen=True)
class Config:
    profile: str = "plus14"
    interval_seconds: int = 120
    freshness_seconds: int = 360
    timeout_seconds: float = 20.0
    exhausted_threshold: float = 0.0
    prepare_threshold: float = 25.0
    handoff_threshold: float = 15.0
    stop_threshold: float = 10.0
    event_limit: int = 128
    state_dir: Path | None = None

    def validate(self) -> "Config":
        if not PROFILE_RE.fullmatch(self.profile):
            raise ValueError("PROFILE_INVALID")
        if not 1 <= int(self.interval_seconds) <= 86_400:
            raise ValueError("INTERVAL_INVALID")
        if not 1 <= int(self.freshness_seconds) <= 604_800:
            raise ValueError("FRESHNESS_INVALID")
        if not 1.0 <= float(self.timeout_seconds) <= 120.0:
            raise ValueError("TIMEOUT_INVALID")
        if not 1 <= int(self.event_limit) <= 1024:
            raise ValueError("EVENT_LIMIT_INVALID")
        values = (self.exhausted_threshold, self.stop_threshold, self.handoff_threshold, self.prepare_threshold)
        if any(isinstance(value, bool) or not 0 <= float(value) <= 100 for value in values):
            raise ValueError("THRESHOLD_INVALID")
        if not float(self.exhausted_threshold) <= float(self.stop_threshold) <= float(self.handoff_threshold) <= float(self.prepare_threshold):
            raise ValueError("THRESHOLD_ORDER_INVALID")
        return self


def _default_state_dir(profile: str) -> Path:
    repo = Path(__file__).resolve().parents[2]
    key = hashlib.sha256(str(repo).encode()).hexdigest()[:16]
    return Path.home() / ".local/state/solum-agent-hub/quota-watchdog" / key / profile


def state_dir_for(config: Config) -> Path:
    target = (config.state_dir or _default_state_dir(config.profile)).expanduser().resolve()
    if any(target == root or root in target.parents for root in SHARED_ROOTS):
        raise ValueError("STATE_REQUIRES_LINUX_FILESYSTEM")
    return target


def _utc_iso(epoch: float) -> str:
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def process_start_ticks(pid: int) -> str | None:
    """Linux PID identity; it prevents signalling a recycled PID."""
    try:
        raw = Path(f"/proc/{int(pid)}/stat").read_text()
        fields = raw[raw.rindex(")") + 2:].split()
        return None if fields[0] == "Z" else fields[19]
    except (OSError, ValueError, IndexError):
        return None


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    encoded = (json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


class MonitorLock:
    """A private Linux flock plus PID/start-ticks truth for one watcher."""

    def __init__(self, state_dir: Path, profile: str):
        self.path = state_dir / LOCK_FILENAME
        self.profile = profile
        self.fd: int | None = None

    def acquire(self) -> None:
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            os.close(self.fd)
            self.fd = None
            raise MonitorBusy("WATCH_ALREADY_ACTIVE") from error

    def publish(self) -> dict[str, Any]:
        if self.fd is None:
            raise RuntimeError("LOCK_NOT_HELD")
        record = {
            "owner": OWNER,
            "profile": self.profile,
            "pid": os.getpid(),
            "startTicks": process_start_ticks(os.getpid()),
            "startedAt": _utc_iso(time.time()),
        }
        raw = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
        os.lseek(self.fd, 0, os.SEEK_SET)
        os.write(self.fd, raw)
        os.ftruncate(self.fd, len(raw))
        os.fsync(self.fd)
        return record

    def read_record(self) -> dict[str, Any] | None:
        try:
            return _read_json(self.path)
        except OSError:
            return None

    def release(self) -> None:
        if self.fd is None:
            return
        try:
            os.ftruncate(self.fd, 0)
            os.fsync(self.fd)
            fcntl.flock(self.fd, fcntl.LOCK_UN)
        finally:
            os.close(self.fd)
            self.fd = None

    def __enter__(self) -> "MonitorLock":
        self.acquire()
        return self

    def __exit__(self, *_unused: Any) -> None:
        self.release()


def _profile_home(profile: str) -> Path:
    if profile == "old":
        return Path.home() / ".codex"
    if profile == "plus":
        return Path.home() / ".codex-plus"
    return Path.home() / (".codex-" + profile)


class AppServerProvider:
    """Minimal JSON-RPC client.  account/read is checked then immediately discarded."""

    INIT_ID = 100
    ACCOUNT_ID = 101
    LIMITS_ID = 102

    @staticmethod
    def _send(process: subprocess.Popen[str], payload: dict[str, Any]) -> None:
        assert process.stdin is not None
        process.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
        process.stdin.flush()

    @staticmethod
    def _read_until(process: subprocess.Popen[str], ids: set[int], timeout_seconds: float) -> dict[int, dict[str, Any]]:
        assert process.stdout is not None
        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        found: dict[int, dict[str, Any]] = {}
        deadline = time.monotonic() + timeout_seconds
        try:
            while ids - found.keys():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ProviderError("APP_SERVER_TIMEOUT")
                if not selector.select(remaining):
                    raise ProviderError("APP_SERVER_TIMEOUT")
                line = process.stdout.readline()
                if not line:
                    raise ProviderError("APP_SERVER_EARLY_EXIT")
                try:
                    response = json.loads(line)
                except json.JSONDecodeError:
                    continue
                identifier = response.get("id")
                if isinstance(identifier, int) and identifier in ids:
                    found[identifier] = response
        finally:
            selector.close()
        return found

    @staticmethod
    def _stop(process: subprocess.Popen[str]) -> None:
        try:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            try:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
            except OSError:
                pass

    def read_rate_limits(self, profile: str, timeout_seconds: float) -> list[dict[str, Any]]:
        environment = os.environ.copy()
        environment["CODEX_HOME"] = str(_profile_home(profile))
        environment.setdefault("RUST_LOG", "error")
        try:
            process = subprocess.Popen(
                ["codex", "app-server", "--stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, bufsize=1, env=environment, start_new_session=True,
            )
        except OSError as error:
            raise ProviderError("APP_SERVER_START_FAILED") from error
        try:
            self._send(process, {"method": "initialize", "id": self.INIT_ID,
                                 "params": {"clientInfo": {"name": "solum_quota_watchdog", "version": "1"}}})
            init = self._read_until(process, {self.INIT_ID}, timeout_seconds)[self.INIT_ID]
            if "error" in init:
                raise ProviderError("APP_SERVER_INITIALIZE_FAILED")
            self._send(process, {"method": "initialized", "params": {}})
            self._send(process, {"method": "account/read", "id": self.ACCOUNT_ID,
                                 "params": {"refreshToken": False}})
            self._send(process, {"method": "account/rateLimits/read", "id": self.LIMITS_ID})
            responses = self._read_until(process, {self.ACCOUNT_ID, self.LIMITS_ID}, timeout_seconds)
            account = responses[self.ACCOUNT_ID]
            limits = responses[self.LIMITS_ID]
            # The account body is intentionally never copied, logged, or persisted.
            if "error" in account or not isinstance(account.get("result"), dict):
                raise ProviderError("ACCOUNT_UNAVAILABLE")
            if "error" in limits:
                raise ProviderError("RATE_LIMITS_UNAVAILABLE")
            rate_limits = (limits.get("result") or {}).get("rateLimits")
            if not isinstance(rate_limits, dict):
                raise ProviderError("RATE_LIMITS_MISSING")
            return extract_windows(rate_limits)
        except ProviderError:
            raise
        except (OSError, ValueError, TypeError, KeyError) as error:
            raise ProviderError("APP_SERVER_PROTOCOL_INVALID") from error
        finally:
            self._stop(process)


def extract_windows(rate_limits: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize only provider quota mechanics, retaining raw numeric reset epochs."""
    windows: list[dict[str, Any]] = []
    for name in ("primary", "secondary"):
        bucket = rate_limits.get(name)
        if not isinstance(bucket, dict):
            continue
        used = bucket.get("usedPercent")
        duration = bucket.get("windowDurationMins")
        reset = bucket.get("resetsAt")
        if (isinstance(used, bool) or not isinstance(used, (int, float)) or
                isinstance(duration, bool) or not isinstance(duration, (int, float)) or
                isinstance(reset, bool) or not isinstance(reset, (int, float))):
            continue
        windows.append({
            "window": name,
            "usedPercent": max(0.0, min(100.0, float(used))),
            "remainingPercent": max(0.0, min(100.0, 100.0 - float(used))),
            "resetsAtEpoch": reset,
            "windowDurationMins": duration,
        })
    if not windows:
        raise ProviderError("RATE_LIMIT_WINDOWS_MISSING")
    return windows


class TermuxNotifier:
    def notify(self, profile: str, state: str, remaining: float | None, elevate: bool) -> dict[str, Any]:
        percent = "?" if remaining is None else f"{remaining:g}"
        command = [
            "termux-notification", "--id", str(NOTIFICATION_ID), "--ongoing",
            "--title", "SOLUM quota watchdog", "--content", f"{profile}: {state} ({percent}%)",
        ]
        if elevate:
            command += ["--priority", "high", "--sound"]
        else:
            command.append("--alert-once")
        try:
            result = subprocess.run(command, text=True, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=10, check=False)
            return {"attempted": True, "sent": result.returncode == 0,
                    "reasonCode": "NOTIFICATION_SENT" if result.returncode == 0 else "NOTIFICATION_FAILED",
                    "elevated": elevate}
        except (OSError, subprocess.TimeoutExpired):
            return {"attempted": True, "sent": False, "reasonCode": "NOTIFICATION_UNAVAILABLE", "elevated": elevate}


def state_for(remaining: float | None, config: Config) -> tuple[str, str, str]:
    if remaining is None:
        return ("UNKNOWN", "QUOTA_UNKNOWN", "Do not treat quota as availability evidence; inspect file truth and retry via an external supervisor.")
    if remaining <= config.exhausted_threshold:
        return ("EXHAUSTED", "MINIMUM_REMAINING_AT_OR_BELOW_EXHAUSTED", "Do not start new work; wait for a provider reset or user direction.")
    if remaining <= config.stop_threshold:
        return ("STOP_NEW_WORK", "MINIMUM_REMAINING_AT_OR_BELOW_STOP", "Stop admitting new operations and reconcile active work; this monitor does not perform a handoff.")
    if remaining <= config.handoff_threshold:
        return ("HANDOFF_NOW", "MINIMUM_REMAINING_AT_OR_BELOW_HANDOFF", "Create and complete an external handoff before further long work; automatic handoff is not performed.")
    if remaining <= config.prepare_threshold:
        return ("PREPARE_HANDOFF", "MINIMUM_REMAINING_AT_OR_BELOW_PREPARE", "Do not admit long new work; prepare a handoff.")
    return ("WORK", "MINIMUM_REMAINING_ABOVE_PREPARE", "Work may continue; monitor normally.")


def _freshness(checked_epoch: float | None, now: float, max_age: int, success: bool) -> dict[str, Any]:
    age = None if checked_epoch is None else max(0.0, round(now - checked_epoch, 3))
    return {"isFresh": bool(success and age is not None and age <= max_age), "ageSeconds": age, "maxAgeSeconds": max_age}


def _append_events(path: Path, events: list[dict[str, Any]], limit: int) -> None:
    previous: list[str] = []
    try:
        previous = [line for line in path.read_text().splitlines() if line.strip()][-max(0, limit - len(events)):]
    except OSError:
        pass
    lines = previous + [json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":")) for event in events]
    temporary = path.with_suffix(".tmp")
    with temporary.open("w") as handle:
        handle.write("\n".join(lines[-limit:]) + ("\n" if lines else ""))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


class Watchdog:
    def __init__(self, config: Config, provider: Provider | None = None, notifier: Notifier | None = None,
                 clock: Callable[[], float] = time.time):
        self.config = config.validate()
        self.root = state_dir_for(config)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.provider = provider or AppServerProvider()
        self.notifier = notifier or TermuxNotifier()
        self.clock = clock

    @property
    def current_path(self) -> Path:
        return self.root / CURRENT_FILENAME

    @property
    def events_path(self) -> Path:
        return self.root / EVENTS_FILENAME

    def status(self) -> dict[str, Any]:
        now = self.clock()
        current = _read_json(self.current_path)
        if not current or current.get("profile") != self.config.profile:
            state, reason, action = state_for(None, self.config)
            return {"schema": SCHEMA, "owner": OWNER, "profile": self.config.profile, "state": state,
                    "reasonCode": "STATE_MISSING", "recommendedAction": action,
                    "freshness": _freshness(None, now, self.config.freshness_seconds, False)}
        checked = current.get("lastSuccessfulCheckedAtEpoch")
        is_success = current.get("state") != "UNKNOWN"
        current = dict(current)
        current["freshness"] = _freshness(checked if isinstance(checked, (int, float)) else None,
                                           now, self.config.freshness_seconds, is_success)
        if not current["freshness"]["isFresh"]:
            state, _reason, action = state_for(None, self.config)
            current.update(state=state, reasonCode="STATE_STALE", recommendedAction=action)
        return current

    def poll_once(self) -> dict[str, Any]:
        """One serialized check; all persisted provider failures become UNKNOWN."""
        prior = _read_json(self.current_path)
        now = self.clock()
        checked_at = _utc_iso(now)
        prior_state = prior.get("state") if isinstance(prior, dict) else None
        last_success = prior.get("lastSuccessfulCheckedAtEpoch") if isinstance(prior, dict) else None
        windows: list[dict[str, Any]] = []
        error_code: str | None = None
        try:
            windows = self.provider.read_rate_limits(self.config.profile, self.config.timeout_seconds)
            minimum = min(window["remainingPercent"] for window in windows)
            state, reason, action = state_for(minimum, self.config)
            last_success = now
        except ProviderError as error:
            state, reason, action = state_for(None, self.config)
            minimum = None
            error_code = str(error) if str(error) in {
                "APP_SERVER_TIMEOUT", "APP_SERVER_EARLY_EXIT", "APP_SERVER_START_FAILED",
                "APP_SERVER_INITIALIZE_FAILED", "ACCOUNT_UNAVAILABLE", "RATE_LIMITS_UNAVAILABLE",
                "RATE_LIMITS_MISSING", "RATE_LIMIT_WINDOWS_MISSING", "APP_SERVER_PROTOCOL_INVALID",
            } else "PROVIDER_ERROR"
            reason = error_code
        except Exception:
            state, reason, action, minimum, error_code = (*state_for(None, self.config), None, "PROVIDER_ERROR")
        record: dict[str, Any] = {
            "schema": SCHEMA, "owner": OWNER, "profile": self.config.profile,
            "checkedAt": checked_at, "checkedAtEpoch": now,
            "lastSuccessfulCheckedAtEpoch": last_success if isinstance(last_success, (int, float)) else None,
            "windows": windows, "minimumRemainingPercent": minimum,
            "state": state, "reasonCode": reason, "recommendedAction": action,
            "freshness": _freshness(now if error_code is None else last_success if isinstance(last_success, (int, float)) else None,
                                    now, self.config.freshness_seconds, error_code is None),
        }
        if error_code:
            record["error"] = {"owner": OWNER, "reasonCode": error_code, "inputState": "app_server_read",
                               "expected": "account_and_rate_limits_available", "actual": "unavailable_or_invalid",
                               "actionTaken": "PERSIST_UNKNOWN"}
        transition = prior_state != state
        events = [{"eventType": "CHECK", "at": checked_at, "profile": self.config.profile,
                   "state": state, "reasonCode": reason, "minimumRemainingPercent": minimum}]
        if transition:
            events.append({"eventType": "TRANSITION", "at": checked_at, "profile": self.config.profile,
                           "fromState": prior_state or "NONE", "toState": state, "reasonCode": reason})
        # File truth comes first. Notification failure may only add diagnostics to it.
        _atomic_json(self.current_path, record)
        _append_events(self.events_path, events, self.config.event_limit)
        elevate = state == "HANDOFF_NOW" and prior_state != "HANDOFF_NOW"
        notification = self.notifier.notify(self.config.profile, state, minimum, elevate)
        record["notification"] = notification
        _atomic_json(self.current_path, record)
        return record

    def once(self) -> dict[str, Any]:
        try:
            with MonitorLock(self.root, self.config.profile):
                return self.poll_once()
        except MonitorBusy:
            return {"schema": SCHEMA, "owner": OWNER, "profile": self.config.profile, "state": "UNKNOWN",
                    "reasonCode": "WATCH_ALREADY_ACTIVE", "recommendedAction": "Read status; do not create a duplicate monitor.",
                    "freshness": self.status().get("freshness")}

    def watch(self, stop_event: threading.Event | None = None) -> int:
        stop_event = stop_event or threading.Event()
        try:
            with MonitorLock(self.root, self.config.profile) as lock:
                lock.publish()
                while not stop_event.is_set():
                    self.poll_once()
                    stop_event.wait(self.config.interval_seconds)
                _append_events(self.events_path, [{"eventType": "WATCH_STOPPED", "at": _utc_iso(self.clock()),
                                                   "profile": self.config.profile, "reasonCode": "SIGTERM_OR_STOP"}], self.config.event_limit)
                return 0
        except MonitorBusy:
            print(json.dumps({"status": "ERROR", "owner": OWNER, "reasonCode": "WATCH_ALREADY_ACTIVE"}, ensure_ascii=False))
            return 75


def stop_monitor(config: Config, kill: Callable[[int, int], None] = os.kill) -> dict[str, Any]:
    root = state_dir_for(config)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = MonitorLock(root, config.profile)
    record = lock.read_record()
    if not record or record.get("owner") != OWNER or record.get("profile") != config.profile:
        return {"schema": SCHEMA, "owner": OWNER, "profile": config.profile, "stopped": False, "reasonCode": "WATCH_NOT_RUNNING"}
    pid, ticks = record.get("pid"), record.get("startTicks")
    if not isinstance(pid, int) or not isinstance(ticks, str) or process_start_ticks(pid) != ticks:
        return {"schema": SCHEMA, "owner": OWNER, "profile": config.profile, "stopped": False, "reasonCode": "WATCH_IDENTITY_STALE"}
    try:
        kill(pid, signal.SIGTERM)
    except OSError:
        return {"schema": SCHEMA, "owner": OWNER, "profile": config.profile, "stopped": False, "reasonCode": "WATCH_SIGNAL_FAILED"}
    return {"schema": SCHEMA, "owner": OWNER, "profile": config.profile, "stopped": True,
            "reasonCode": "SIGTERM_SENT", "pid": pid, "startTicks": ticks}


def _config_from_args(args: argparse.Namespace) -> Config:
    return Config(profile=args.profile, interval_seconds=args.interval_seconds, freshness_seconds=args.freshness_seconds,
                  timeout_seconds=args.timeout_seconds, exhausted_threshold=args.exhausted_threshold, prepare_threshold=args.prepare_threshold,
                  handoff_threshold=args.handoff_threshold, stop_threshold=args.stop_threshold,
                  event_limit=args.event_limit, state_dir=Path(args.state_dir) if args.state_dir else None)


def _parse_json_request(raw: str) -> tuple[str, Config]:
    try:
        payload = json.loads(raw)
    except ValueError as error:
        raise ValueError("JSON_REQUEST_INVALID") from error
    if not isinstance(payload, dict) or set(payload) - {"action", "profile"}:
        raise ValueError("JSON_REQUEST_INVALID")
    action = payload.get("action")
    if action not in {"status", "once"}:
        raise ValueError("JSON_ACTION_NOT_ALLOWED")
    profile = payload.get("profile", "plus14")
    if not isinstance(profile, str):
        raise ValueError("PROFILE_INVALID")
    return action, Config(profile=profile).validate()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SOLUM bounded Codex quota watchdog; no model prompts.")
    parser.add_argument("action", choices=("once", "watch", "status", "stop"), nargs="?")
    parser.add_argument("--json", dest="json_request", help="Registry-only JSON: action=status|once and optional profile.")
    parser.add_argument("--profile", default="plus14")
    parser.add_argument("--interval-seconds", type=int, default=120)
    parser.add_argument("--freshness-seconds", type=int, default=360)
    parser.add_argument("--timeout-seconds", type=float, default=20.0)
    parser.add_argument("--exhausted-threshold", type=float, default=0.0)
    parser.add_argument("--prepare-threshold", type=float, default=25.0)
    parser.add_argument("--handoff-threshold", type=float, default=15.0)
    parser.add_argument("--stop-threshold", type=float, default=10.0)
    parser.add_argument("--event-limit", type=int, default=128)
    parser.add_argument("--state-dir", help="Direct CLI/testing only; Android shared storage is rejected.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.json_request is not None:
            if args.action is not None:
                raise ValueError("JSON_ACTION_CONFLICT")
            action, config = _parse_json_request(args.json_request)
        else:
            if args.action is None:
                raise ValueError("ACTION_REQUIRED")
            action, config = args.action, _config_from_args(args).validate()
        watchdog = Watchdog(config)
        if action == "status":
            result = watchdog.status()
        elif action == "once":
            result = watchdog.once()
        elif action == "stop":
            result = stop_monitor(config)
        else:
            stopped = threading.Event()
            old_handler = signal.getsignal(signal.SIGTERM)
            signal.signal(signal.SIGTERM, lambda _signum, _frame: stopped.set())
            try:
                return watchdog.watch(stopped)
            finally:
                signal.signal(signal.SIGTERM, old_handler)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except ValueError as error:
        print(json.dumps({"status": "ERROR", "owner": OWNER, "reasonCode": str(error)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
