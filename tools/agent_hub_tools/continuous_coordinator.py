#!/usr/bin/env python3
"""Single-owner continuous task ledger and bounded, trusted-process supervisor.

No source-writing LLM adapter is supported. Commands are exact owner-configured
mechanical adapters (no detached children); their implementation is a trust boundary.
The legacy chat bridge is not fenced by this module and must not be adopted as a
writer. SQLite lives on a Linux filesystem, never Android shared storage.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid

OWNER = "continuous_coordinator"
TERMINAL = {"ACCEPTED", "BLOCKED", "CANCELLED", "FAILED", "STALE"}
ACTIVE_OPS = {"INTENT", "STARTING", "RUNNING", "RECOVERING"}
CONTINUABLE_ITEMS = {"READY", "RUNNING", "VERIFYING", "RECOVERING",
                     "WAIT_QUOTA", "WAIT_AUTH", "WAIT_NETWORK"}
LOCK_WAIT_SECONDS = 2.0
PENDING_LOCK_GRACE_SECONDS = 5.0

LLM_EXECUTABLES = {"codex", "codex.exe"}
SHELL_EXECUTABLES = {"sh", "bash", "dash", "zsh", "ksh", "fish", "csh",
                     "tcsh", "cmd", "cmd.exe", "powershell", "powershell.exe",
                     "pwsh", "pwsh.exe"}
INLINE_CODE_SWITCHES = {
    "python": {"-c"}, "python3": {"-c"}, "python.exe": {"-c"},
    "python3.exe": {"-c"}, "perl": {"-e"}, "ruby": {"-e"},
    "php": {"-r"}, "node": {"-e", "--eval"}, "node.exe": {"-e", "--eval"},
}
UNPROVEN_PROCESS_WRAPPERS = {"nohup", "setsid", "nice", "timeout", "stdbuf",
                             "xargs", "command", "exec", "busybox"}


def ident(prefix):
    return prefix + "-" + uuid.uuid4().hex


def process_identity(pid):
    try:
        raw = Path(f"/proc/{int(pid)}/stat").read_text()
        fields = raw[raw.rindex(")") + 2:].split()
        if fields[0] == "Z":
            return None
        return fields[19]
    except (OSError, TypeError, ValueError, IndexError):
        return None


def group_children(group):
    """Only process identities in our owned group; never inspect argv/environ."""
    members = []
    for path in Path("/proc").iterdir():
        if not path.name.isdigit() or int(path.name) == group:
            continue
        try:
            raw = (path / "stat").read_text()
            fields = raw[raw.rindex(")") + 2:].split()
            if int(fields[2]) == group and fields[0] != "Z":
                members.append(int(path.name))
        except (OSError, ValueError, IndexError):
            continue
    return members


def kill_owned_children(group):
    for pid in group_children(group):
        try:
            if os.getpgid(pid) == group:
                os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def diagnostic(reason, actual=None, expected="validated current authority", action="NO_SIDE_EFFECT"):
    return {"ok": False, "owner": OWNER, "reasonCode": reason,
            "inputState": actual, "expected": expected, "actual": actual,
            "actionTaken": action}


def normalize_reset(raw, timezone=None):
    """Retain raw provider value; ambiguous local-only timestamps are UNKNOWN."""
    result = {"raw": raw, "epoch": None, "local": "UNKNOWN", "reasonCode": None}
    try:
        if isinstance(raw, bool):
            raise ValueError("boolean timestamp")
        if isinstance(raw, (int, float)):
            stamp = dt.datetime.fromtimestamp(raw, dt.timezone.utc)
        else:
            stamp = dt.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError("offset missing")
        if timezone:
            from zoneinfo import ZoneInfo
            local = stamp.astimezone(ZoneInfo(timezone))
        else:
            local = stamp.astimezone()
        result.update(epoch=stamp.timestamp(), local=local.isoformat())
    except (ValueError, TypeError, OverflowError, OSError, KeyError):
        result["reasonCode"] = "RESET_TIME_UNKNOWN"
    return result


class Rejected(Exception):
    def __init__(self, reason, actual=None):
        self.reason, self.actual = reason, actual


class Coordinator:
    def __init__(self, state_dir, *, read_only=False):
        self.root = Path(state_dir).resolve()
        if any(self.root == Path(p) or Path(p) in self.root.parents
               for p in ("/storage", "/sdcard", "/mnt/shared")):
            raise ValueError("ledger_requires_linux_filesystem")
        self.read_only = read_only
        if not read_only:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.database = self.root / "ledger.sqlite3"
        repo = Path(__file__).resolve().parents[2]
        repo_key = hashlib.sha256(str(repo).encode()).hexdigest()[:16]
        self.lock_root = (Path.home().resolve() / ".local/state/solum-agent-hub/domain-locks" / repo_key)
        if any(self.lock_root == Path(p) or Path(p) in self.lock_root.parents
               for p in ("/storage", "/sdcard", "/mnt/shared")):
            raise ValueError("domain_locks_require_linux_filesystem")
        if not read_only:
            self.lock_root.mkdir(parents=True, exist_ok=True, mode=0o700)
            with self.connection() as con:
                con.execute("CREATE TABLE IF NOT EXISTS authority (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)")
                empty = {"mission": None, "items": {}, "attempts": {}, "operations": {},
                         "events": [], "outcomes": [], "runners": {}, "rootInvocations": 0,
                         "control": {"paused": True, "mode": "WORK", "network": True}}
                con.execute("INSERT OR IGNORE INTO authority VALUES(1,?)", (json.dumps(empty),))

    @contextlib.contextmanager
    def _domain_record(self, domain):
        if not isinstance(domain, str) or not domain.strip():
            raise Rejected("INVALID_OWNERSHIP_DOMAIN")
        path = self.lock_root / (hashlib.sha256(domain.encode()).hexdigest() + ".lock")
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        try:
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise Rejected("OWNERSHIP_LOCK_TIMEOUT", domain)
                    time.sleep(0.01)
            os.lseek(fd, 0, os.SEEK_SET)
            raw = os.read(fd, 16385)
            if len(raw) > 16384:
                raise Rejected("OWNERSHIP_LOCK_CORRUPT", domain)
            try:
                record = json.loads(raw.decode()) if raw else None
            except (UnicodeDecodeError, ValueError):
                raise Rejected("OWNERSHIP_LOCK_CORRUPT", domain)
            yield fd, record
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)

    @staticmethod
    def _write_domain_record(fd, record):
        encoded = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, encoded)
        os.ftruncate(fd, len(encoded))
        os.fsync(fd)

    @contextlib.contextmanager
    def _transaction_fence(self):
        """Serialize cross-ledger authority commits on one private Linux inode."""
        path = self.lock_root / "transactions.lock"
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        try:
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise Rejected("AUTHORITY_LOCK_TIMEOUT")
                    time.sleep(0.01)
            yield
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)

    def _durable_holder(self, record):
        """Return ACTIVE, STALE, MISSING or UNKNOWN from ledger authority."""
        try:
            database = Path(record["database"])
            if not database.is_absolute() or not database.is_file():
                return "STALE"
            uri = database.resolve().as_uri() + "?mode=ro"
            con = sqlite3.connect(uri, uri=True, timeout=0.1)
            try:
                row = con.execute("SELECT body FROM authority WHERE id=1").fetchone()
            finally:
                con.close()
            if not row:
                return "STALE"
            state = json.loads(row[0])
            item = state.get("items", {}).get(record.get("workItemId"))
            attempt = state.get("attempts", {}).get(record.get("attemptId"))
            if not item or not attempt:
                return "MISSING"
            matches = (item.get("ownershipDomain") == record.get("ownershipDomain")
                       and item.get("ownerAttemptId") == record.get("attemptId")
                       and item.get("writerLease") == record.get("lease")
                       and attempt.get("lease") == record.get("lease")
                       and attempt.get("status") == "RUNNING"
                       and item.get("state") not in TERMINAL)
            return "ACTIVE" if matches else "STALE"
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
            return "UNKNOWN"

    def _record_has_live_process(self, record):
        if process_identity(record.get("pid")) == record.get("startTicks"):
            return True
        try:
            database = Path(record["database"])
            if not database.is_file():
                return False
            con = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.1)
            try:
                row = con.execute("SELECT body FROM authority WHERE id=1").fetchone()
            finally:
                con.close()
            state = json.loads(row[0]) if row else {}
            for operation in state.get("operations", {}).values():
                if (operation.get("attemptId") == record.get("attemptId")
                        and operation.get("lease") == record.get("lease")
                        and operation.get("state") in ACTIVE_OPS
                        and process_identity(operation.get("pid")) == operation.get("startTicks")):
                    return True
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
            pass
        return False

    def _record_is_active(self, record):
        durable = self._durable_holder(record)
        live = self._record_has_live_process(record)
        now = time.time()
        if durable == "ACTIVE":
            return live or record.get("leaseExpiresAt", 0) > now
        if durable == "UNKNOWN":
            return live or record.get("leaseExpiresAt", 0) > now
        # Protect the short acquisition-before-ledger-commit window.
        if durable == "MISSING":
            return live and now - record.get("acquiredAt", 0) <= PENDING_LOCK_GRACE_SECONDS
        return False

    @staticmethod
    def _lease_seconds(state):
        value = state["mission"].get("policy", {}).get("writerLeaseSeconds", 300)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return 300
        return min(max(int(value), 5), 3600)

    def _claim_domain(self, state, item, attempt):
        domain = item["ownershipDomain"]
        now = time.time()
        identity = {
            "ownershipDomain": domain,
            "database": str(self.database),
            "workItemId": item["workItemId"],
            "attemptId": attempt["attemptId"],
            "lease": attempt["lease"],
        }
        with self._domain_record(domain) as (fd, current):
            same = current and all(current.get(key) == value for key, value in identity.items())
            if current and not same and self._record_is_active(current):
                raise Rejected("OWNERSHIP_DOMAIN_BUSY", {
                    "ownershipDomain": domain,
                    "holderAttemptId": current.get("attemptId"),
                })
            record = dict(identity, pid=os.getpid(), startTicks=process_identity(os.getpid()),
                          acquiredAt=current.get("acquiredAt", now) if same else now,
                          refreshedAt=now, leaseExpiresAt=now + self._lease_seconds(state))
            self._write_domain_record(fd, record)

    def _release_domain(self, item, lease):
        if not lease:
            return
        with self._domain_record(item["ownershipDomain"]) as (fd, current):
            if (current and current.get("database") == str(self.database)
                    and current.get("workItemId") == item["workItemId"]
                    and current.get("lease") == lease):
                # Ledger commit is the release authority. Keeping this record avoids
                # an unsafe clear-before-commit window; the next claimant proves it stale.
                current["releaseRequestedAt"] = time.time()
                self._write_domain_record(fd, current)

    @contextlib.contextmanager
    def connection(self):
        if self.read_only:
            raise Rejected("READ_ONLY_BOARD_INSTANCE")
        with self._transaction_fence():
            con = sqlite3.connect(str(self.database), timeout=15, isolation_level=None)
            con.execute("PRAGMA synchronous=FULL")
            con.execute("BEGIN IMMEDIATE")
            try:
                yield con
                con.commit()
            except BaseException:
                con.rollback()
                raise
            finally:
                con.close()

    @contextlib.contextmanager
    def transaction(self):
        with self.connection() as con:
            state = json.loads(con.execute("SELECT body FROM authority WHERE id=1").fetchone()[0])
            yield state
            con.execute("UPDATE authority SET body=? WHERE id=1", (json.dumps(state),))

    def board(self):
        """AO-inspired operational view, derived from ledger truth without mutation.

        This is deliberately not another task/status authority.  A read-only SQLite
        connection means opening the board cannot publish events, advance a mission,
        or claim a writer lease.  Source-writing workers remain unsupported.
        """
        try:
            uri = self.database.resolve().as_uri() + "?mode=ro"
            with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=2)) as con:
                con.execute("PRAGMA query_only=ON")
                row = con.execute("SELECT body FROM authority WHERE id=1").fetchone()
            if not row:
                return diagnostic("LEDGER_AUTHORITY_MISSING", expected="one authority row",
                                  action="READ_ONLY_NO_CHANGE")
            state = json.loads(row[0])
        except (OSError, sqlite3.Error, ValueError, TypeError):
            return diagnostic("LEDGER_READ_UNAVAILABLE", expected="readable durable authority",
                              action="READ_ONLY_NO_CHANGE")
        mission = state.get("mission") or {}
        items = state.get("items") or {}
        attempts = state.get("attempts") or {}
        operations = state.get("operations") or {}
        approved = set(mission.get("approvedSuccessors") or [])
        latest = {}
        for op in operations.values():
            attempt = attempts.get(op.get("attemptId")) or {}
            work_id = attempt.get("workItemId")
            if work_id not in items or op.get("kind") not in {"worker", "root"}:
                continue
            kind = op["kind"]
            key = (work_id, kind)
            if key not in latest or op.get("createdAt", 0) >= latest[key].get("createdAt", 0):
                latest[key] = op
        lanes = {name: 0 for name in ("QUEUED", "WORKING", "IN_REVIEW", "NEEDS_ATTENTION", "DONE")}
        cards = []
        for work_id, item in items.items():
            status = item.get("state", "UNKNOWN")
            dependencies_ready = all((items.get(dep) or {}).get("state") == "ACCEPTED"
                                     for dep in item.get("dependencies", []))
            if status == "ACCEPTED":
                lane, next_action = "DONE", "NONE"
            elif status == "VERIFYING":
                lane, next_action = "IN_REVIEW", "REVIEW_RECEIPT"
            elif status in {"RUNNING", "RECOVERING"}:
                lane = "WORKING" if status == "RUNNING" else "NEEDS_ATTENTION"
                next_action = "WAIT_FOR_RECEIPT" if status == "RUNNING" else "RECONCILE_IN_FLIGHT"
            elif status == "READY":
                lane, next_action = "QUEUED", "ASSIGN_APPROVED_WORK"
            elif status in {"DRAFT", "WAIT_DEPENDENCY"}:
                lane, next_action = "QUEUED", "WAIT_DEPENDENCY"
            else:
                lane, next_action = "NEEDS_ATTENTION", status
            if state.get("control", {}).get("paused") and status not in TERMINAL:
                next_action = "RESUME_OR_REVIEW_PAUSE"
            lanes[lane] += 1
            worker = latest.get((work_id, "worker")) or {}
            root = latest.get((work_id, "root")) or {}
            cards.append({
                "workItemId": work_id,
                "itemState": status,
                "lane": lane,
                "nextAction": next_action,
                "plan": {"approved": work_id in approved,
                         "dependenciesReady": dependencies_ready,
                         "ownershipDomain": item.get("ownershipDomain"),
                         "baseRevision": item.get("baseRevision")},
                "execution": {"workerOperationId": worker.get("operationId"),
                              "workerState": worker.get("state", "NOT_STARTED"),
                              "workerExitCode": worker.get("exitCode"),
                              "workerReasonCode": worker.get("reasonCode"),
                              "workerReceiptSubmitted": worker.get("resultSubmitted") is True,
                              "rootOperationId": root.get("operationId"),
                              "rootState": root.get("state", "NOT_STARTED"),
                              "rootExitCode": root.get("exitCode")},
                "review": {"state": item.get("rootReviewState", "NOT_STARTED"),
                           "resultRevision": item.get("resultRevision"),
                           "failureCount": len(item.get("failures") or [])},
            })
        return {"ok": True, "owner": OWNER, "schema": "solum.agent_hub.operational_board.v1",
                "sourceOfTruth": "coordinator_ledger_read_only",
                "missionId": mission.get("missionId"),
                "paused": state.get("control", {}).get("paused", True),
                "mode": state.get("control", {}).get("mode", "UNKNOWN"),
                "networkAvailable": state.get("control", {}).get("network"),
                "sourceWritersSupported": False,
                "summary": {"total": len(items), "lanes": lanes,
                            "shown": min(len(cards), 128), "truncated": len(cards) > 128},
                "cards": cards[:128]}

    def event(self, state, kind, **values):
        event = dict(eventId=ident("event"), type=kind, at=time.time(), **values)
        state["events"].append(event)
        # Diagnostic history bounded; operations retain authoritative idempotency.
        state["events"] = state["events"][-512:]
        return event

    def _guard(self, state, request):
        attempt = state["attempts"].get(request.get("attemptId"))
        if not attempt:
            raise Rejected("ATTEMPT_NOT_FOUND")
        item = state["items"][attempt["workItemId"]]
        if (item["state"] in TERMINAL or item.get("ownerAttemptId") != attempt["attemptId"]
                or item["version"] != request.get("version")
                or item.get("writerLease") != request.get("lease")
                or item["baseRevision"] != request.get("baseRevision")
                or attempt["status"] == "STALE"):
            attempt["status"] = "STALE"
            raise Rejected("STALE_ATTEMPT", {"state": item["state"], "version": item["version"]})
        return attempt, item

    @staticmethod
    def _executable_names(value):
        """Canonical executable identities without treating arbitrary text as code."""
        names = {Path(value).name.casefold()}
        candidates = []
        located = shutil.which(value)
        if located:
            candidates.append(Path(located))
        if os.sep in value:
            candidates.append(Path(value))
        for candidate in candidates:
            try:
                resolved = candidate.resolve(strict=True)
                names.add(resolved.name.casefold())
                codex = shutil.which("codex")
                if codex and os.path.samefile(resolved, Path(codex).resolve(strict=True)):
                    names.add("codex")
            except (OSError, ValueError):
                continue
        return names

    @classmethod
    def _env_command(cls, arguments):
        """Return env's argv command or reject an ambiguous/string expansion."""
        index = 0
        while index < len(arguments):
            value = arguments[index]
            if value == "--":
                index += 1
                break
            if value in {"-S", "--split-string"} or value.startswith("--split-string="):
                raise Rejected("COMMAND_STRING_UNSUPPORTED", "env split-string")
            if value in {"-u", "--unset", "-C", "--chdir"}:
                index += 2
                continue
            if (value in {"-i", "--ignore-environment", "-0", "--null", "-v", "--debug"}
                    or value.startswith("--unset=") or value.startswith("--chdir=")):
                index += 1
                continue
            key, separator, _ = value.partition("=")
            if separator and key and all(char == "_" or char.isalnum() for char in key) and not key[0].isdigit():
                index += 1
                continue
            if value.startswith("-"):
                raise Rejected("COMMAND_WRAPPER_UNPROVEN", "env option")
            break
        if index >= len(arguments):
            raise Rejected("COMMAND_WRAPPER_UNPROVEN", "env command missing")
        return arguments[index:]

    @classmethod
    def _command(cls, command):
        if not isinstance(command, list) or not command or not all(isinstance(v, str) and v and "\0" not in v for v in command):
            raise Rejected("INVALID_COMMAND")
        # Arbitrary code writers are not made safe by an instruction in a prompt.
        # Inspect executable identity and launcher grammar, never prompt substrings.
        names = cls._executable_names(command[0])
        if names & LLM_EXECUTABLES or any(value == "--dangerously-bypass-approvals-and-sandbox" for value in command[1:]):
            raise Rejected("LLM_SANDBOX_UNPROVEN")
        if names & {"env", "env.exe"}:
            cls._command(cls._env_command(command[1:]))
            return command
        if names & UNPROVEN_PROCESS_WRAPPERS:
            raise Rejected("COMMAND_WRAPPER_UNPROVEN", sorted(names & UNPROVEN_PROCESS_WRAPPERS))
        shell = names & SHELL_EXECUTABLES
        if shell:
            for value in command[1:]:
                short_command = (value.startswith("-") and not value.startswith("--")
                                 and "c" in value[1:] and value[1:].isalpha())
                if value in {"--command", "/c"} or short_command:
                    raise Rejected("COMMAND_STRING_UNSUPPORTED", sorted(shell))
        for executable, switches in INLINE_CODE_SWITCHES.items():
            if executable in names and any(value in switches for value in command[1:]):
                raise Rejected("COMMAND_STRING_UNSUPPORTED", executable)
        return command

    def _ready(self, state):
        approved = state["mission"].get("approvedSuccessors", [])
        for item in state["items"].values():
            if item["state"] in {"DRAFT", "READY", "WAIT_DEPENDENCY"}:
                item["state"] = "READY" if item["workItemId"] in approved and all(
                    state["items"][dep]["state"] == "ACCEPTED" for dep in item["dependencies"]
                ) else "WAIT_DEPENDENCY"

    @staticmethod
    def _continuable(state, item):
        return (not state["control"]["paused"]
                and item["state"] in CONTINUABLE_ITEMS
                and item["workItemId"] in state["mission"].get("approvedSuccessors", [])
                and all(state["items"][dep]["state"] == "ACCEPTED" for dep in item["dependencies"]))

    @staticmethod
    def _runner_wait(state, runner):
        availability = runner.get("availability")
        if availability == "AUTH_REQUIRED":
            return "WAIT_AUTH", "authentication_required"
        if (runner.get("networkRequired", True) and not state["control"]["network"]
                or availability in {"NETWORK_UNAVAILABLE", "OFFLINE"}):
            return "WAIT_NETWORK", "network_unavailable"
        checked = runner.get("checkedAt")
        freshness = state["mission"].get("policy", {}).get("freshnessSeconds", 900)
        fresh = (isinstance(checked, (int, float)) and not isinstance(checked, bool)
                 and 0 <= time.time() - checked <= freshness)
        if not fresh:
            return "WAIT_QUOTA", "runner_status_stale"
        quota = runner.get("quotaRemaining")
        if not isinstance(quota, (int, float)) or isinstance(quota, bool) or quota <= 0:
            return "WAIT_QUOTA", "quota_unavailable"
        if availability != "AVAILABLE":
            return "WAIT_QUOTA", "availability_" + str(availability).lower()
        return None

    def request(self, payload):
        try:
            action = payload.get("action", "snapshot")
            if action == "board":
                return self.board()
            if self.read_only:
                raise Rejected("READ_ONLY_BOARD_INSTANCE")
            if action == "run":
                return self.run(payload["operationId"])
            if action == "supervise":
                return self.supervise()
            with self.transaction() as state:
                try:
                    result = self._request(state, action, payload)
                except Rejected as error:
                    # Persist stale status/recovery diagnosis, not partial admissions.
                    self.event(state, "REJECTED", reasonCode=error.reason)
                    return diagnostic(error.reason, error.actual)
                return result
        except Rejected as error:
            return diagnostic(error.reason, error.actual)
        except (KeyError, TypeError, ValueError) as error:
            return diagnostic("INVALID_REQUEST", str(error)[:200])

    def _request(self, state, action, p):
        if action == "snapshot":
            return dict(ok=True, **state)
        if action == "init":
            if state["mission"]:
                raise Rejected("MISSION_ALREADY_EXISTS")
            mission = p["mission"]
            if mission.get("policy", {}).get("sourceWritersAllowed"):
                raise Rejected("SOURCE_WRITER_UNSUPPORTED")
            items = {}
            for value in p["items"]:
                item = dict(value)
                key = item["workItemId"]
                if key in items:
                    raise Rejected("DUPLICATE_WORK_ITEM")
                for field in ("version", "dependencies", "filesAllowed", "filesReadOnly", "ownershipDomain", "baseRevision", "requiredEvidence", "exitGates", "retryBudget"):
                    if field not in item:
                        raise Rejected("ITEM_CONTRACT_MISSING", field)
                # This slice produces evidence, not arbitrary source edits.
                if item["filesAllowed"]:
                    raise Rejected("SOURCE_WRITER_UNSUPPORTED", key)
                if not item["requiredEvidence"] or not item["exitGates"]:
                    raise Rejected("EMPTY_EXIT_CONTRACT", key)
                item.update(state="DRAFT", ownerAttemptId=None, writerLease=None, resultRevision=None, failures=[])
                items[key] = item
            if any(dep not in items for item in items.values() for dep in item["dependencies"]):
                raise Rejected("DEPENDENCY_NOT_FOUND")
            if any(key not in items for key in mission["approvedSuccessors"]):
                raise Rejected("SUCCESSOR_NOT_FOUND")
            runners = {}
            for row in p.get("runners", []):
                self._command(row["command"])
                approved_commands = [row["command"]] + row.get("allowedOperations", [])
                for command in approved_commands[1:]:
                    self._command(command)
                for command in row.get("idempotentOperations", []):
                    self._command(command)
                    if command not in approved_commands:
                        raise Rejected("IDEMPOTENT_COMMAND_NOT_APPROVED", row.get("alias"))
                if row["alias"] in runners:
                    raise Rejected("DUPLICATE_RUNNER")
                runners[row["alias"]] = dict(row)
            root_command = mission.get("rootCommand")
            if root_command:
                self._command(root_command)
            state.update(mission=mission, items=items, runners=runners)
            self._ready(state)
            self.event(state, "MISSION_CREATED")
            return {"ok": True}
        if not state["mission"]:
            raise Rejected("MISSION_MISSING")
        if action in {"pause", "continue", "stop", "mode", "network"}:
            if action == "mode":
                if p["mode"] not in {"WORK", "NIGHT"}:
                    raise Rejected("INVALID_MODE")
                state["control"]["mode"] = p["mode"]
            elif action == "network":
                state["control"]["network"] = bool(p["available"])
                if p["available"]:
                    self._reconcile(state)
                    self._restore_network_waiters(state)
                else:
                    self._network_lost(state)
                    self._reconcile(state)
            else:
                state["control"]["paused"] = action != "continue"
                if action == "stop":
                    # Do not invent cancellation while an admitted process lives.
                    for operation in state["operations"].values():
                        if operation["state"] == "RUNNING" and process_identity(operation.get("pid")) == operation.get("startTicks"):
                            # Stop adapter children, preserving the receipt writer.
                            kill_owned_children(operation["pid"])
                            operation["cancelRequested"] = True
                            operation["state"] = "RECOVERING"
                    for item in state["items"].values():
                        if item["state"] not in TERMINAL:
                            if self._active(state, item):
                                item["state"] = "RECOVERING"
                            else:
                                lease = item.get("writerLease")
                                item.update(state="CANCELLED", writerLease=None)
                                self._release_domain(item, lease)
            self.event(state, "CONTROL", action=action)
            return {"ok": True, "control": state["control"]}
        if action == "runner-status":
            row = state["runners"].get(p["alias"])
            if not row:
                raise Rejected("RUNNER_NOT_CONFIGURED")
            for key in ("availability", "checkedAt", "quotaRemaining"):
                row[key] = p[key]
            return {"ok": True}
        if action == "assign":
            if state["control"]["paused"]:
                raise Rejected("PAUSED")
            self._ready(state)
            item = state["items"][p["workItemId"]]
            if item["state"] not in {"READY", "WAIT_AUTH", "WAIT_QUOTA", "WAIT_NETWORK", "WAIT_APPROVAL", "RECOVERING"}:
                raise Rejected("ITEM_NOT_READY", item["state"])
            if item["workItemId"] not in state["mission"]["approvedSuccessors"] or not all(state["items"][key]["state"] == "ACCEPTED" for key in item["dependencies"]):
                raise Rejected("WAIT_DEPENDENCY")
            if self._active(state, item):
                raise Rejected("OPERATION_UNRECONCILED")
            if p["baseRevision"] != item["baseRevision"]:
                raise Rejected("BASE_REVISION_MISMATCH")
            if any(other["ownerAttemptId"] and other["workItemId"] != item["workItemId"] and other["state"] not in TERMINAL for other in state["items"].values()):
                raise Rejected("WAIT_DEPENDENCY", "one_active_worker")
            runner = state["runners"].get(p.get("runner"))
            if not runner or p.get("model") not in runner.get("models", []):
                item["state"] = "WAIT_APPROVAL"
                raise Rejected("RUNNER_MODEL_NOT_APPROVED")
            waiting = self._runner_wait(state, runner)
            if waiting:
                item["state"] = waiting[0]
                raise Rejected(*waiting)
            old = item.get("ownerAttemptId")
            if old:
                state["attempts"][old]["status"] = "STALE"
            attempt = {"attemptId": ident("attempt"), "workItemId": item["workItemId"], "version": item["version"],
                       "lease": ident("lease"), "baseRevision": item["baseRevision"], "runner": p["runner"], "model": p["model"],
                       "startedAt": time.time(), "status": "RUNNING", "usage": "UNKNOWN", "usageSource": "UNKNOWN", "sessionId": "UNKNOWN"}
            self._claim_domain(state, item, attempt)
            state["attempts"][attempt["attemptId"]] = attempt
            item.update(ownerAttemptId=attempt["attemptId"], writerLease=attempt["lease"], state="RUNNING")
            self.event(state, "ASSIGNED", attemptId=attempt["attemptId"])
            return dict(ok=True, **attempt)
        if action == "begin":
            attempt, item = self._guard(state, p)
            self._claim_domain(state, item, attempt)
            operation_id = p["operationId"]
            command = self._command(p["command"])
            prior = state["operations"].get(operation_id)
            intent = {"attemptId": attempt["attemptId"], "command": command, "kind": p.get("kind", "worker")}
            if prior:
                if any(prior[key] != value for key, value in intent.items()):
                    raise Rejected("IDEMPOTENCY_CONFLICT")
                return dict(ok=True, duplicate=True, **prior)
            if state["control"]["paused"]:
                raise Rejected("PAUSED")
            runner = state["runners"][attempt["runner"]]
            if command not in [runner["command"]] + runner.get("allowedOperations", []):
                raise Rejected("COMMAND_NOT_APPROVED")
            if runner.get("networkRequired", True) and not state["control"]["network"]:
                item["state"] = "WAIT_NETWORK"
                raise Rejected("WAIT_NETWORK")
            if self._active(state, item):
                raise Rejected("OPERATION_ALREADY_ACTIVE")
            operation = dict(intent, operationId=operation_id, state="INTENT", idempotencyKey=operation_id,
                             createdAt=time.time(), version=item["version"], lease=attempt["lease"], baseRevision=item["baseRevision"],
                             pid=None, startTicks=None, output=None, exitCode=None, resultSubmitted=False,
                             retrySafe=command in runner.get("idempotentOperations", []),
                             timeoutSeconds=min(max(int(runner.get("timeoutSeconds", 120)), 1), 3600))
            state["operations"][operation_id] = operation
            self.event(state, "OPERATION_INTENT", operationId=operation_id)
            return dict(ok=True, **operation)
        if action == "reconcile":
            self._reconcile(state)
            return {"ok": True, "operations": state["operations"]}
        if action == "result":
            attempt, item = self._guard(state, p)
            operation = state["operations"][p["operationId"]]
            if operation["attemptId"] != attempt["attemptId"] or operation["state"] != "COMPLETED" or operation["exitCode"] != 0:
                raise Rejected("OPERATION_NOT_SUCCESSFUL")
            if operation["resultSubmitted"]:
                if operation.get("packet") != p["packet"]:
                    raise Rejected("DUPLICATE_RESULT_CONFLICT")
                return {"ok": True, "duplicate": True}
            operation.update(resultSubmitted=True, packet=p["packet"])
            item.update(state="VERIFYING", packet=p["packet"])
            event = self.event(state, "RESULT_READY", workItemId=item["workItemId"], operationId=operation["operationId"])
            item["reviewEventId"] = event["eventId"]
            return {"ok": True, "eventId": event["eventId"]}
        if action == "review":
            return self._review(state, p)
        if action == "reset":
            policy = state["mission"].get("policy", {})
            self._ready(state)
            allowed = (policy.get("allowBankedReset", False) and p.get("fiveHourRemaining") == 0
                       and isinstance(p.get("weeklyRemaining"), (float, int))
                       and 0 <= p["weeklyRemaining"] <= policy.get("weeklyResetThreshold", 12)
                       and p.get("bankedCount", 0) > 0 and not state["control"]["paused"]
                       and any(self._continuable(state, item) for item in state["items"].values()))
            return {"ok": True, "state": "NEEDS_USER_RESET" if allowed else "RESET_NOT_ALLOWED", "redeemed": False,
                    "reasonCode": "SUPPORTED_REDEMPTION_UNAVAILABLE" if allowed else "RESET_POLICY_NOT_SATISFIED"}
        if action == "reset-time":
            return dict(ok=True, **normalize_reset(p["raw"], p.get("timezone")))
        raise Rejected("ACTION_NOT_SUPPORTED", action)

    @staticmethod
    def _active(state, item):
        return any(op["state"] in ACTIVE_OPS and state["attempts"][op["attemptId"]]["workItemId"] == item["workItemId"] for op in state["operations"].values())

    def _operation_failure(self, state, op, reason, actual):
        """Resolve a dead/failed operation once; retry only an explicit idempotent argv."""
        attempt = state["attempts"][op["attemptId"]]
        item = state["items"][attempt["workItemId"]]
        if op.get("recoveryFinalizedAt") or op["state"] in {"CANCELLED", "COMPLETED"}:
            return
        lease = item.get("writerLease")
        item["failures"].append(reason)
        retry_allowed = (op.get("kind") == "worker" and op.get("retrySafe") is True
                         and len(item["failures"]) <= item["retryBudget"]
                         and item["failures"].count(reason) < 2
                         and item["workItemId"] in state["mission"].get("approvedSuccessors", [])
                         and all(state["items"][dep]["state"] == "ACCEPTED" for dep in item["dependencies"])
                         and not state["control"]["paused"])
        action = "SAFE_IDEMPOTENT_REASSIGN" if retry_allowed else "TERMINAL_BLOCKED_NO_REPLAY"
        op.update(state="FAILED", reasonCode=reason, owner=OWNER,
                  inputState={"pid": op.get("pid"), "startTicks": op.get("startTicks"),
                              "receipt": op.get("exitCode"), "retrySafe": op.get("retrySafe", False)},
                  expected="live owned process or durable final receipt",
                  actual=actual, actionTaken=action, recoveryFinalizedAt=time.time())
        self._release_domain(item, lease)
        attempt["status"] = "STALE" if retry_allowed else "BLOCKED"
        if retry_allowed:
            item.update(state="READY", version=item["version"] + 1,
                        ownerAttemptId=None, writerLease=None)
        else:
            item.update(state="BLOCKED", writerLease=None)
        self.event(state, "OPERATION_RECOVERY_RESOLVED", operationId=op["operationId"],
                   reasonCode=reason, actionTaken=action, workItemId=item["workItemId"])

    def _network_lost(self, state):
        """Fence network-required work without killing or replaying in-flight truth."""
        now = time.time()
        for op in state["operations"].values():
            if op["state"] not in ACTIVE_OPS:
                continue
            attempt = state["attempts"].get(op["attemptId"])
            runner = state["runners"].get(attempt.get("runner")) if attempt else None
            if not runner or not runner.get("networkRequired", True):
                continue
            item = state["items"][attempt["workItemId"]]
            op["networkLostAt"] = now
            if op["state"] == "INTENT" or (op["state"] == "STARTING" and op.get("pid") is None):
                op.update(state="INTENT", networkBlockedBeforeStart=True,
                          reasonCode="WAIT_NETWORK_BEFORE_START")
                item["state"] = "WAIT_NETWORK"
                action = "PRESERVE_INTENT_NO_START"
            else:
                op.update(state="RECOVERING", reasonCode="NETWORK_LOST_IN_FLIGHT")
                item["state"] = "RECOVERING"
                action = "FENCE_AND_RECONCILE_NO_KILL_NO_REPLAY"
            self.event(state, "NETWORK_OPERATION_FENCED", operationId=op["operationId"],
                       workItemId=item["workItemId"], actionTaken=action)

    def _reconcile(self, state):
        for op in state["operations"].values():
            if op["state"] not in {"STARTING", "RUNNING", "RECOVERING"}:
                continue
            attempt = state["attempts"][op["attemptId"]]
            item = state["items"][attempt["workItemId"]]
            live = (op.get("pid") is not None
                    and process_identity(op["pid"]) == op.get("startTicks"))
            if live:
                if op.get("reasonCode") == "NETWORK_LOST_IN_FLIGHT":
                    op["state"] = "RECOVERING"
                    item["state"] = "RECOVERING"
                else:
                    op["state"] = "RUNNING"
                continue
            starting_at = op.get("startingAt", op.get("createdAt", 0))
            if op.get("pid") is None and op["state"] == "STARTING" and time.time() - starting_at < PENDING_LOCK_GRACE_SECONDS:
                op["reasonCode"] = "PROCESS_REGISTRATION_PENDING"
                continue
            descendants = group_children(op["pid"]) if isinstance(op.get("pid"), int) else []
            if descendants:
                deadline = op.get("startedAt", starting_at) + op.get("timeoutSeconds", 120) + PENDING_LOCK_GRACE_SECONDS
                if time.time() >= deadline:
                    kill_owned_children(op["pid"])
                    descendants = group_children(op["pid"])
                if descendants:
                    op.update(state="RECOVERING", reasonCode="PROCESS_GROUP_STILL_LIVE_NO_REPLAY",
                              actionTaken="ADOPT_WAIT_OWNED_PROCESS_GROUP")
                    item["state"] = "RECOVERING"
                    continue
            if op.get("networkLostAt"):
                reason = "NETWORK_OPERATION_DIED_WITHOUT_RECEIPT"
            elif op.get("pid") is None:
                reason = "PROCESS_NEVER_REGISTERED"
            else:
                reason = "PROCESS_IDENTITY_DEAD_NO_RECEIPT"
            self._operation_failure(state, op, reason, {
                "processIdentity": "DEAD", "ownedDescendants": descendants,
                "finalReceipt": "ABSENT", "sideEffect": "IDEMPOTENT" if op.get("retrySafe") else "UNKNOWN",
            })

    def _restore_network_waiters(self, state):
        if state["control"]["paused"] or not state["control"]["network"]:
            return
        approved = state["mission"].get("approvedSuccessors", [])
        for item in state["items"].values():
            if (item["state"] != "WAIT_NETWORK" or item["workItemId"] not in approved
                    or not all(state["items"][dep]["state"] == "ACCEPTED" for dep in item["dependencies"])):
                continue
            pending = next((op for op in state["operations"].values()
                            if op["attemptId"] == item.get("ownerAttemptId")
                            and op["state"] == "INTENT" and op.get("networkBlockedBeforeStart")), None)
            if pending:
                pending.update(networkBlockedBeforeStart=False, networkRestoredAt=time.time(),
                               reasonCode="NETWORK_RESTORED_EXISTING_INTENT")
                item["state"] = "RUNNING"
                self.event(state, "NETWORK_READY_EXISTING_INTENT", workItemId=item["workItemId"],
                           operationId=pending["operationId"])
                continue
            if self._active(state, item):
                continue
            old_attempt = item.get("ownerAttemptId")
            old_lease = item.get("writerLease")
            if old_attempt:
                state["attempts"][old_attempt]["status"] = "STALE"
            item.update(state="READY", ownerAttemptId=None, writerLease=None)
            self._release_domain(item, old_lease)
            self.event(state, "NETWORK_READY", workItemId=item["workItemId"])

    def _review(self, state, p):
        item = state["items"][p["workItemId"]]
        if item["state"] == "ACCEPTED":
            return {"ok": True, "duplicate": True}
        if item["state"] != "VERIFYING":
            raise Rejected("REVIEW_NOT_READY", item["state"])
        packet = item["packet"]
        complete = (all(packet.get("evidence", {}).get(key) not in (None, "", False, "UNKNOWN") for key in item["requiredEvidence"])
                    and all(packet.get("gates", {}).get(key) is True for key in item["exitGates"])
                    and bool(packet.get("resultRevision")))
        decision = p["decision"]
        if decision not in {"ACCEPT", "REPAIR", "HUMAN"}:
            raise Rejected("INVALID_REVIEW_DECISION")
        old_lease = item.get("writerLease")
        if decision == "HUMAN" or item.get("humanGate"):
            item["state"] = "NEEDS_USER_REVIEW"
            item["writerLease"] = None
        elif decision == "ACCEPT" and complete:
            item.update(state="ACCEPTED", resultRevision=packet["resultRevision"], writerLease=None)
            state["attempts"][item["ownerAttemptId"]]["status"] = "ACCEPTED"
        else:
            reason = p.get("reason") or "INCOMPLETE_EVIDENCE"
            item["failures"].append(reason)
            if len(item["failures"]) > item["retryBudget"] or item["failures"].count(reason) >= 2:
                item["state"] = "BLOCKED"
                item["writerLease"] = None
            else:
                item.update(state="READY", version=item["version"] + 1, writerLease=None, ownerAttemptId=None)
        self._release_domain(item, old_lease)
        state["outcomes"].append({"workItemId": item["workItemId"], "outcome": item["state"],
                                  "reason": p.get("reason"), "at": time.time(), "usage": state["attempts"].get(item.get("ownerAttemptId"), {}).get("usage", "UNKNOWN")})
        state["outcomes"] = state["outcomes"][-512:]
        self._ready(state)
        self.event(state, "REVIEWED", workItemId=item["workItemId"], reviewState=item["state"])
        return {"ok": True, "state": item["state"]}

    def run(self, operation_id):
        with self.transaction() as state:
            op = state["operations"][operation_id]
            if op["state"] != "INTENT":
                return dict(ok=True, duplicate=True, **op)
            if state["control"]["paused"]:
                return diagnostic("PAUSED")
            try:
                attempt, item = self._guard(state, op)
                self._claim_domain(state, item, attempt)
            except Rejected as error:
                return diagnostic(error.reason)
            runner = state["runners"].get(attempt.get("runner"))
            if runner and runner.get("networkRequired", True) and not state["control"]["network"]:
                op.update(networkBlockedBeforeStart=True, reasonCode="WAIT_NETWORK_BEFORE_START")
                item["state"] = "WAIT_NETWORK"
                return diagnostic("WAIT_NETWORK", action="PRESERVE_INTENT_NO_START")
            op.update(state="STARTING", startingAt=time.time())
        # The child durably registers itself BEFORE spawning the configured adapter.
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--execute", str(self.root), operation_id], start_new_session=True)
        process.wait()  # OS wait; no root LLM invocation while worker runs.
        with self.transaction() as state:
            self._reconcile(state)
            return dict(ok=True, **state["operations"][operation_id])

    def execute(self, operation_id):
        with self.transaction() as state:
            op = state["operations"][operation_id]
            if op["state"] != "STARTING" or state["control"]["paused"]:
                return 2
            try:
                attempt, item = self._guard(state, op)
                self._claim_domain(state, item, attempt)
            except Rejected:
                return 3
            runner = state["runners"].get(attempt.get("runner"))
            if runner and runner.get("networkRequired", True) and not state["control"]["network"]:
                op.update(state="INTENT", networkBlockedBeforeStart=True,
                          reasonCode="WAIT_NETWORK_BEFORE_START")
                item["state"] = "WAIT_NETWORK"
                return 4
            op.update(state="RUNNING", pid=os.getpid(), startTicks=process_identity(os.getpid()), startedAt=time.time())
            command, timeout = op["command"], op["timeoutSeconds"]
            context = json.dumps({"mission": state["mission"], "item": item, "attempt": attempt, "operationId": operation_id,
                                  "packet": item.get("packet"), "eventId": item.get("reviewEventId")})
        started = time.monotonic()
        try:
            child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if op["kind"] == "root":
                with self.transaction() as state:
                    state["rootInvocations"] += 1
            try:
                stdout, stderr = child.communicate(context, timeout=timeout)
                code = child.returncode
            except subprocess.TimeoutExpired:
                kill_owned_children(os.getpid())
                stdout, stderr = child.communicate()
                code = 124
        except OSError as error:
            stdout, stderr, code = "", str(error), 127
        usage = "UNKNOWN"
        packet = None
        for line in stdout.splitlines():
            try:
                event = json.loads(line)
                if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
                    usage = {key: value for key, value in event["usage"].items() if key in {"input_tokens", "cached_input_tokens", "output_tokens"} and isinstance(value, int) and not isinstance(value, bool) and value >= 0}
                if isinstance(event.get("packet"), dict):
                    packet = event["packet"]
                if op["kind"] == "root" and "decision" in event:
                    packet = event
            except (ValueError, AttributeError):
                continue
        # Approved adapters must not detach. Even a normally exiting child may
        # leave group descendants; clean those before issuing a final receipt.
        leftovers = group_children(os.getpid())
        if leftovers:
            kill_owned_children(os.getpid())
            code = 125
        with self.transaction() as state:
            op = state["operations"][operation_id]
            op.update(state="COMPLETED" if code == 0 else "FAILED", exitCode=code, finishedAt=time.time(),
                      output=stdout[-32768:], stderr=stderr[-2000:], processPacket=packet, activeSeconds=time.monotonic() - started)
            attempt = state["attempts"][op["attemptId"]]
            if op["kind"] == "root":
                op.update(usage=usage, usageSource="provider_event" if usage != "UNKNOWN" else "UNKNOWN")
            else:
                attempt.update(usage=usage, usageSource="provider_event" if usage != "UNKNOWN" else "UNKNOWN")
            if op.get("cancelRequested"):
                op["state"] = "CANCELLED"
                item = state["items"][attempt["workItemId"]]
                lease = item.get("writerLease")
                item.update(state="CANCELLED", writerLease=None)
                attempt["status"] = "CANCELLED"
                self._release_domain(item, lease)
            elif code:
                self._operation_failure(state, op, "PROCESS_EXIT_NONZERO", {
                    "processIdentity": "EXITED", "exitCode": code,
                    "finalReceipt": "PRESENT", "sideEffect": "IDEMPOTENT" if op.get("retrySafe") else "UNKNOWN",
                })
            self.event(state, "PROCESS_FINISHED", operationId=operation_id, exitCode=code)
        return code

    def _root_review(self, work_id):
        with self.transaction() as state:
            item = state["items"][work_id]
            event_id = item["reviewEventId"]
            if item.get("rootEventClaimed") == event_id:
                prior = state["operations"].get("root-" + event_id, {})
                if prior.get("state") == "COMPLETED" and prior.get("exitCode") == 0 and isinstance(prior.get("processPacket"), dict):
                    return self._review(state, dict(prior["processPacket"], workItemId=work_id))
                return diagnostic("ROOT_EVENT_ALREADY_CLAIMED", action="RECONCILE_REVIEW_NO_REPLAY")
            command = state["mission"].get("rootCommand")
            if not command:
                return diagnostic("ROOT_RUNNER_NOT_CONFIGURED")
            item["rootEventClaimed"] = event_id
            item["rootReviewState"] = "INTENT"
            operation_id = "root-" + event_id
            state["operations"][operation_id] = dict(operationId=operation_id, idempotencyKey=operation_id,
                attemptId=item["ownerAttemptId"], command=command, kind="root", state="INTENT", createdAt=time.time(),
                version=item["version"], lease=item["writerLease"], baseRevision=item["baseRevision"],
                pid=None, startTicks=None, output=None, exitCode=None, resultSubmitted=False, timeoutSeconds=120)
            self.event(state, "ROOT_OPERATION_INTENT", operationId=operation_id)
        result = self.run(operation_id)
        if result.get("exitCode") != 0:
            return diagnostic("ROOT_PROCESS_FAILED", result.get("exitCode"))
        review = result.get("processPacket")
        if not isinstance(review, dict) or "decision" not in review:
            return diagnostic("ROOT_RESULT_INVALID")
        answer = self.request(dict(review, action="review", workItemId=work_id))
        with self.transaction() as state:
            state["items"][work_id]["rootReviewState"] = "COMPLETED"
        return answer

    def _consume_worker_receipt(self, operation_id):
        snapshot = self.request({"action": "snapshot"})
        op = snapshot["operations"][operation_id]
        attempt = snapshot["attempts"][op["attemptId"]]
        packet = op.get("processPacket")
        if not isinstance(packet, dict):
            packet = {"evidence": {}, "gates": {}, "resultRevision": None}
        submitted = self.request(dict(attempt, action="result", operationId=operation_id, packet=packet))
        if not submitted["ok"]:
            return submitted
        return self._root_review(attempt["workItemId"])

    def supervise(self):
        # Bounded by approved task count and retry budgets, never an endless polish loop.
        snapshot = self.request({"action": "snapshot"})
        if not snapshot["mission"]:
            return diagnostic("MISSION_MISSING")
        limit = sum(1 + max(0, item["retryBudget"]) for item in snapshot["items"].values())
        for _ in range(limit):
            self.request({"action": "reconcile"})
            snapshot = self.request({"action": "snapshot"})
            if snapshot["control"]["paused"]:
                return diagnostic("PAUSED")
            receipt = next((op for op in snapshot["operations"].values()
                            if op.get("kind") == "worker" and op["state"] == "COMPLETED"
                            and op.get("exitCode") == 0 and not op.get("resultSubmitted")), None)
            if receipt:
                consumed = self._consume_worker_receipt(receipt["operationId"])
                if not consumed["ok"]:
                    return consumed
                continue
            verifying = next((item for item in snapshot["items"].values() if item["state"] == "VERIFYING"), None)
            if verifying:
                result = self._root_review(verifying["workItemId"])
                if not result["ok"]:
                    return result
                continue
            pending = next((op for op in snapshot["operations"].values()
                            if op.get("kind") == "worker" and op["state"] == "INTENT"
                            and not op.get("networkBlockedBeforeStart")
                            and snapshot["items"][snapshot["attempts"][op["attemptId"]]["workItemId"]]["state"] == "RUNNING"), None)
            if pending:
                result = self.run(pending["operationId"])
                if result.get("exitCode") != 0:
                    current = self.request({"action": "snapshot"})
                    current_item = current["items"][snapshot["attempts"][pending["attemptId"]]["workItemId"]]
                    if current_item["state"] == "READY":
                        continue
                    return diagnostic(result.get("reasonCode", "WORKER_PROCESS_FAILED"),
                                      result.get("exitCode"), action=current_item["state"])
                consumed = self._consume_worker_receipt(pending["operationId"])
                if not consumed["ok"]:
                    return consumed
                continue
            item = next((item for item in snapshot["items"].values() if item["state"] == "READY"), None)
            if not item:
                return dict(ok=True, state="IDLE", items=snapshot["items"])
            policy = snapshot["mission"].get("policy", {})
            runner_alias = item.get("runner") or policy.get("runner")
            model = item.get("model") or policy.get("model")
            if policy.get("autoSelect") and not runner_alias:
                candidates = [(alias, row) for alias, row in snapshot["runners"].items()
                              if model in row.get("models", [])]
                runner_alias = next((alias for alias, row in candidates
                                     if self._runner_wait(snapshot, row) is None),
                                    candidates[0][0] if candidates else None)
            assigned = self.request({"action": "assign", "workItemId": item["workItemId"], "runner": runner_alias, "model": model, "baseRevision": item["baseRevision"]})
            if not assigned["ok"]:
                return assigned
            operation_id = ident("operation")
            begin = self.request(dict(assigned, action="begin", operationId=operation_id, command=snapshot["runners"][runner_alias]["command"]))
            if not begin["ok"]:
                return begin
            result = self.run(operation_id)
            if result.get("exitCode") != 0:
                current_item = self.request({"action": "snapshot"})["items"][item["workItemId"]]
                if current_item["state"] == "READY":
                    continue
                return diagnostic(result.get("reasonCode", "WORKER_PROCESS_FAILED"),
                                  result.get("exitCode"), action=current_item["state"])
            consumed = self._consume_worker_receipt(operation_id)
            if not consumed["ok"]:
                return consumed
        return self.request({"action": "snapshot"})


def default_state_dir():
    repo = Path(__file__).resolve().parents[2]
    key = hashlib.sha256(str(repo).encode()).hexdigest()[:16]
    return Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state"))) / "solum-agent-hub" / key


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--execute":
        return Coordinator(sys.argv[2]).execute(sys.argv[3])
    if len(sys.argv) == 3 and sys.argv[1] == "--json":
        payload = json.loads(sys.argv[2])
        # Hot-registry UX supplies a single query, not arbitrary init authority.
        if "query" in payload:
            query = payload["query"].strip().lower()
            if query in {"work", "night"}:
                payload = {"action": "mode", "mode": query.upper()}
            elif query in {"board", "snapshot", "continue", "pause", "stop", "supervise"}:
                payload = {"action": query}
            else:
                print(json.dumps(diagnostic("CONTROL_NOT_ALLOWLISTED")))
                return 0
        result = Coordinator(default_state_dir(), read_only=payload.get("action") == "board").request(payload)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    print(json.dumps(diagnostic("USAGE", "--json REQUEST")))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
