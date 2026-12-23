#!/usr/bin/env python3
"""Unit tests for SerialSyncWatchdog (no hardware)."""

from __future__ import annotations

import io
import time
import unittest
from contextlib import redirect_stderr

from serial_to_mqtt import SerialSyncWatchdog


class TestSerialSyncWatchdog(unittest.TestCase):
    def test_ack_miss_triggers_recovery(self) -> None:
        w = SerialSyncWatchdog(
            enabled=True,
            ack_fail_limit=3,
            resubscribe_cooldown_sec=0.0,
            reopen_cooldown_sec=0.0,
            hbloop_enabled=False,
        )
        w.note_turnout_ack(False)
        w.note_turnout_ack(False)
        self.assertIsNone(w.take_reopen_request())
        w.note_turnout_ack(False)
        self.assertEqual(w.take_reopen_request(), "ack-miss-3")
        self.assertEqual(w.take_resubscribe_request(), "ack-miss-3")

    def test_hbloop_lost_resub_after_1s_then_60s(self) -> None:
        w = SerialSyncWatchdog(
            enabled=True,
            hbloop_enabled=True,
            hbloop_interval_sec=0.0,
            hbloop_fail_limit=1,
            hbloop_first_resub_delay_sec=0.05,
            hbloop_retry_sec=0.08,
            resubscribe_cooldown_sec=0.0,
        )
        w.maybe_queue_hbloop_probe()
        w.note_hbloop_echo("echo")
        w.maybe_queue_hbloop_probe()
        buf = io.StringIO()
        with redirect_stderr(buf):
            w.maybe_queue_hbloop_probe()  # lost → 1s path
        self.assertIn("HBLOOP lost", buf.getvalue())
        self.assertIn("RESUBSCRIBE in", buf.getvalue())
        self.assertIsNone(w.take_resubscribe_request())
        time.sleep(0.06)
        with redirect_stderr(buf):
            w.maybe_queue_hbloop_recovery()
        text = buf.getvalue()
        self.assertIn("RESUBSCRIBE after", text)
        self.assertNotIn("retrying every", text)
        self.assertEqual(w.take_resubscribe_request(), "hbloop-first-1s")
        self.assertFalse(w.hbloop_quiet_retry_mode())
        # Still recovering — next shot after 60s window, not immediately.
        w.maybe_queue_hbloop_recovery()
        self.assertIsNone(w.take_resubscribe_request())
        time.sleep(0.09)
        buf2 = io.StringIO()
        with redirect_stderr(buf2):
            w.maybe_queue_hbloop_recovery()
        # Enter quiet 60s cadence once; still queues RESUBSCRIBE.
        self.assertEqual(w.take_resubscribe_request(), "hbloop-retry-60s")
        self.assertIn("retrying every", buf2.getvalue())
        self.assertNotIn("HBLOOP miss", buf2.getvalue())
        self.assertTrue(w.hbloop_quiet_retry_mode())
        time.sleep(0.09)
        buf3 = io.StringIO()
        with redirect_stderr(buf3):
            w.maybe_queue_hbloop_recovery()
        self.assertEqual(w.take_resubscribe_request(), "hbloop-retry-60s")
        self.assertEqual(buf3.getvalue(), "")
        w.mark_resubscribe_sent("hbloop-retry-60s")
        self.assertTrue(w.suppress_auto_resubscribe_echo())
        w.request_resubscribe(
            "mqtt-bridge-cmd", force=True, reset_hbloop_budget=True
        )
        w.mark_resubscribe_sent("mqtt-bridge-cmd")
        self.assertFalse(w.suppress_auto_resubscribe_echo())

    def test_hbloop_echo_after_lost_resets_for_next_time(self) -> None:
        w = SerialSyncWatchdog(
            enabled=True,
            hbloop_enabled=True,
            hbloop_interval_sec=0.0,
            hbloop_fail_limit=1,
            hbloop_first_resub_delay_sec=1.0,
            hbloop_retry_sec=60.0,
            resubscribe_cooldown_sec=0.0,
        )
        w.maybe_queue_hbloop_probe()
        w.note_hbloop_echo("echo")
        w.maybe_queue_hbloop_probe()
        w.maybe_queue_hbloop_probe()  # lost
        buf = io.StringIO()
        with redirect_stderr(buf):
            w.note_hbloop_echo("echo")
        self.assertIn("HBLOOP recovered", buf.getvalue())
        self.assertFalse(w._hbloop_recovering)
        self.assertTrue(w._hbloop_awaiting_first_resub is False)
        # Next loss should again use the 1s path.
        w.maybe_queue_hbloop_probe()
        with redirect_stderr(buf):
            w.maybe_queue_hbloop_probe()
        self.assertIn("RESUBSCRIBE in", buf.getvalue())
        self.assertTrue(w._hbloop_awaiting_first_resub)


if __name__ == "__main__":
    unittest.main()
