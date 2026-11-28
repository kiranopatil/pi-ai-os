"""Tests for APT security patch inspection and caching."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.tools.security_monitor import SecurityMonitor

APT_OUTPUT = """
NOTE: This is only a simulation!
Reading package lists...
Building dependency tree...
Reading state information...
Calculating upgrade...
The following packages will be upgraded:
  curl firefox openssl
3 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.
Inst firefox [160.0-1+rpt1] (161.0-1+rpt1 Raspberry Pi Foundation:stable [arm64])
Inst openssl [3.0.0-1] (3.0.1-1 Debian Security:13/trixie-security [arm64])
Inst curl [8.0.0-1] (8.0.1-1 Debian:13/trixie [arm64])
Conf firefox (161.0-1+rpt1 Raspberry Pi Foundation:stable [arm64])
"""


class SecurityMonitorTests(unittest.TestCase):
    """Unit tests for patch parsing, classification, caching, and failure handling."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.monitor = SecurityMonitor(
            cache_path=Path(self.temp_dir.name) / "security_status.json"
        )

    def test_scan_parses_packages_and_classifies_security_origin(self) -> None:
        with patch.object(
            self.monitor, "_run_apt_simulation", return_value=APT_OUTPUT
        ):
            status = self.monitor.get_status()

        self.assertEqual(status["status"], "warning")
        self.assertEqual(status["available_patches"], 3)
        self.assertEqual(status["security_patches"], 1)
        self.assertEqual(status["packages"][0]["name"], "openssl")
        self.assertTrue(status["packages"][0]["security"])
        self.assertEqual(
            status["packages"][0]["origin"], "Debian Security:13/trixie-security"
        )
        self.assertEqual(status["schedule"]["day"], "Sunday")
        self.assertEqual(status["schedule"]["time"], "03:00")
        self.assertIsNone(status["error"])

    def test_daily_cache_avoids_repeated_scans_until_forced(self) -> None:
        with patch.object(
            self.monitor, "_run_apt_simulation", return_value=APT_OUTPUT
        ) as run:
            first = self.monitor.get_status()
            second = self.monitor.get_status()
            self.assertEqual(run.call_count, 1)
            self.assertEqual(first, second)

            self.monitor.get_status(force_refresh=True)
            self.assertEqual(run.call_count, 2)

    def test_apt_failure_is_reported_without_crashing(self) -> None:
        with patch.object(
            self.monitor,
            "_run_apt_simulation",
            side_effect=RuntimeError("apt unavailable"),
        ):
            status = self.monitor.get_status()

        self.assertEqual(status["status"], "unavailable")
        self.assertIsNone(status["security_patches"])
        self.assertIn("apt unavailable", status["error"])
        self.assertEqual(status["schedule"]["day"], "Sunday")


if __name__ == "__main__":
    unittest.main()
