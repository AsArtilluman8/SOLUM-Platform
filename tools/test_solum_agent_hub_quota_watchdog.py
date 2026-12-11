#!/usr/bin/env python3
"""Host-only tests for quota watchdog mechanics; no app-server/network calls."""
from __future__ import annotations

import importlib.util
import json
import signal
import sys
import tempfile
import unittest
from pathlib import Path


MODULE = Path(__file__).with_name("agent_hub_tools") / "quota_watchdog.py"
SPEC = importlib.util.spec_from_file_location("quota_watchdog", MODULE)
assert SPEC and SPEC.loader
watchdog_module = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = watchdog_module
SPEC.loader.exec_module(watchdog_module)


class FakeProvider:
    def __init__(self, windows=None, error=None):
        self.windows = windows or []
        self.error = error
        self.calls = []

    def read_rate_limits(self, profile, timeout_seconds):
        self.calls.append((profile, timeout_seconds))
        if self.error:
            raise self.error
        return self.windows


class FakeNotifier:
    def __init__(self):
        self.calls = []

    def notify(self, profile, state, remaining, elevate):
        self.calls.append((profile, state, remaining, elevate))
        return {"attempted": True, "sent": True, "reasonCode": "NOTIFICATION_SENT", "elevated": elevate}


def window(remaining, reset=1_750_000_123, duration=300, name="primary"):
    return {"window": name, "usedPercent": 100 - remaining, "remainingPercent": remaining,
            "resetsAtEpoch": reset, "windowDurationMins": duration}


class QuotaWatchdogTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.now = 1_750_000_000.25

    def tearDown(self):
        self.temporary.cleanup()

    def make(self, provider, notifier=None, **values):
        config = watchdog_module.Config(state_dir=self.root, profile="plus14", **values)
        return watchdog_module.Watchdog(config, provider=provider, notifier=notifier or FakeNotifier(), clock=lambda: self.now)

    def test_default_thresholds_and_minimum_window(self):
        cases = [(26, "WORK"), (25, "PREPARE_HANDOFF"), (15, "HANDOFF_NOW"),
                 (10, "STOP_NEW_WORK"), (0, "EXHAUSTED")]
        for remaining, expected in cases:
            with self.subTest(remaining=remaining):
                isolated = self.root / str(remaining)
                monitor = watchdog_module.Watchdog(
                    watchdog_module.Config(state_dir=isolated, profile="plus14"),
                    provider=FakeProvider([window(99), window(remaining, duration=10080, name="secondary")]),
                    notifier=FakeNotifier(), clock=lambda: self.now,
                )
                result = monitor.once()
                self.assertEqual(expected, result["state"])
                self.assertEqual(remaining, result["minimumRemainingPercent"])
        self.assertIn("Do not admit long new work", watchdog_module.state_for(25, watchdog_module.Config())[2])
        self.assertIn("automatic handoff is not performed", watchdog_module.state_for(15, watchdog_module.Config())[2])
        self.assertIn("reconcile", watchdog_module.state_for(10, watchdog_module.Config())[2])
        configured = watchdog_module.Config(exhausted_threshold=2, stop_threshold=11,
                                             handoff_threshold=16, prepare_threshold=26)
        self.assertEqual("EXHAUSTED", watchdog_module.state_for(2, configured)[0])
        self.assertEqual("STOP_NEW_WORK", watchdog_module.state_for(2.1, configured)[0])

    def test_unknown_sanitizes_provider_error_and_is_not_fresh(self):
        monitor = self.make(FakeProvider(error=watchdog_module.ProviderError("token=private@example.com")))
        result = monitor.once()
        saved = monitor.status()
        encoded = json.dumps(result)
        self.assertEqual("UNKNOWN", result["state"])
        self.assertEqual("PROVIDER_ERROR", result["reasonCode"])
        self.assertFalse(saved["freshness"]["isFresh"])
        self.assertNotIn("private", encoded)
        self.assertNotIn("@", encoded)

    def test_preserves_raw_epoch_without_timezone_conversion(self):
        raw_epoch = 1_752_345_678.125
        monitor = self.make(FakeProvider([window(47.5, reset=raw_epoch, duration=300)]))
        result = monitor.once()
        self.assertEqual(raw_epoch, result["windows"][0]["resetsAtEpoch"])
        self.assertEqual(300, result["windows"][0]["windowDurationMins"])
        self.assertEqual("2025-06-15T15:06:40Z", result["checkedAt"])
        self.assertNotIn("timezone", json.dumps(result).lower())

    def test_transition_is_deduplicated_and_handoff_elevates_once(self):
        notifier = FakeNotifier()
        monitor = self.make(FakeProvider([window(14)]), notifier)
        monitor.once()
        self.now += 120
        monitor.once()
        events = [json.loads(line) for line in monitor.events_path.read_text().splitlines()]
        transitions = [event for event in events if event["eventType"] == "TRANSITION"]
        self.assertEqual(1, len(transitions))
        self.assertEqual([True, False], [call[3] for call in notifier.calls])

    def test_lock_rejects_duplicate_and_stop_uses_pid_start_ticks(self):
        config = watchdog_module.Config(state_dir=self.root, profile="plus14")
        with watchdog_module.MonitorLock(self.root, "plus14") as lock:
            lock.publish()
            with self.assertRaises(watchdog_module.MonitorBusy):
                watchdog_module.MonitorLock(self.root, "plus14").acquire()
        lock_path = self.root / watchdog_module.LOCK_FILENAME
        lock_path.write_text(json.dumps({"owner": watchdog_module.OWNER, "profile": "plus14", "pid": 4242, "startTicks": "777"}))
        original = watchdog_module.process_start_ticks
        calls = []
        try:
            watchdog_module.process_start_ticks = lambda pid: "777" if pid == 4242 else None
            result = watchdog_module.stop_monitor(config, kill=lambda pid, sig: calls.append((pid, sig)))
        finally:
            watchdog_module.process_start_ticks = original
        self.assertTrue(result["stopped"])
        self.assertEqual([(4242, signal.SIGTERM)], calls)

    def test_json_registry_surface_is_limited_to_status_and_once(self):
        action, config = watchdog_module._parse_json_request('{"action":"status","profile":"plus14"}')
        self.assertEqual(("status", "plus14"), (action, config.profile))
        with self.assertRaises(ValueError):
            watchdog_module._parse_json_request('{"action":"watch"}')
        with self.assertRaises(ValueError):
            watchdog_module._parse_json_request('{"action":"once","extra":"x"}')


if __name__ == "__main__":
    unittest.main(verbosity=2)
