"""Offline checks that the Linux service files agree with each other and the bridge."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINUX = ROOT / "scripts" / "linux"


class LinuxServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.unit = (LINUX / "lcos-bridge.service").read_text(encoding="utf-8")
        self.rule = (LINUX / "99-lcos-nano.rules").read_text(encoding="utf-8")
        self.script = (LINUX / "bridge.sh").read_text(encoding="utf-8")

    def test_unit_runs_the_bridge_from_the_repo(self) -> None:
        self.assertIn("WorkingDirectory=@REPO@", self.unit)
        self.assertIn("User=@USER@", self.unit)
        self.assertIn("EnvironmentFile=-@REPO@/.bridgerc", self.unit)
        exec_line = next(l for l in self.unit.splitlines() if l.startswith("ExecStart="))
        self.assertIn("serial_to_mqtt.py", exec_line)
        self.assertTrue((ROOT / "serial_to_mqtt.py").is_file())
        for opt in ("--com", "--broker"):
            self.assertIn(opt, exec_line)


if __name__ == "__main__":
    unittest.main()
