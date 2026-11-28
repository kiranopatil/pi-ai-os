"""Read-only APT security patch inspection with a daily cache."""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

WEEKLY_UPDATE_SCHEDULE: dict[str, str] = {
    "frequency": "weekly",
    "day": "Sunday",
    "time": "03:00",
    "timezone": "system local time",
    "description": "Weekly package update window",
}


class SecurityMonitor:
    """Inspect available APT upgrades and identify security-origin packages."""

    _INSTALL_LINE = re.compile(
        r"^Inst\s+(?P<name>\S+)(?:\s+\[(?P<installed>[^\]]+)\])?"
        r"\s+\((?P<candidate>\S+)\s+(?P<origin>.+?)\s+\[[^\]]+\]\)$"
    )

    def __init__(
        self,
        cache_path: Path | None = None,
        cache_ttl_seconds: int = 86_400,
        error_cache_ttl_seconds: int = 900,
        command_timeout_seconds: float = 30.0,
    ) -> None:
        self.cache_path = cache_path or (
            Path.home() / ".cache" / "pi-ai-os" / "security_status.json"
        )
        self.cache_ttl_seconds = cache_ttl_seconds
        self.error_cache_ttl_seconds = error_cache_ttl_seconds
        self.command_timeout_seconds = command_timeout_seconds
        self._lock = threading.Lock()

    @staticmethod
    def _is_security_origin(origin: str) -> bool:
        """Return True when an APT origin points at a security repository."""
        return "security" in origin.casefold()

    @staticmethod
    def _apt_lists_updated() -> str | None:
        """Return the newest APT repository metadata timestamp, if available."""
        lists_dir = Path("/var/lib/apt/lists")
        try:
            paths = list(lists_dir.glob("*_InRelease"))
            if not paths:
                paths = list(lists_dir.glob("*_Packages"))
            if not paths:
                return None
            latest = max(path.stat().st_mtime for path in paths)
        except OSError:
            return None
        return datetime.fromtimestamp(latest).astimezone().isoformat(timespec="seconds")

    def _run_apt_simulation(self) -> str:
        """Run a read-only APT upgrade simulation."""
        environment = {
            **os.environ,
            "LC_ALL": "C",
            "LANG": "C",
            "DEBIAN_FRONTEND": "noninteractive",
        }
        completed = subprocess.run(
            [
                "apt-get",
                "-s",
                "-o",
                "APT::Get::Show-Versions=1",
                "upgrade",
            ],
            capture_output=True,
            text=True,
            timeout=self.command_timeout_seconds,
            check=False,
            env=environment,
        )
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            message = detail.splitlines()[-1] if detail else "apt-get simulation failed"
            raise RuntimeError(message)
        return completed.stdout

    @classmethod
    def _parse_apt_simulation(cls, output: str) -> list[dict[str, Any]]:
        """Extract upgradable packages from `apt-get -s upgrade` output."""
        packages: dict[str, dict[str, Any]] = {}

        for line in output.splitlines():
            match = cls._INSTALL_LINE.match(line.strip())
            if match is None:
                continue

            origin = match.group("origin").strip()
            name = match.group("name")
            packages[name] = {
                "name": name,
                "installed": match.group("installed"),
                "candidate": match.group("candidate"),
                "origin": origin,
                "security": cls._is_security_origin(origin),
            }

        return sorted(
            packages.values(),
            key=lambda package: (not package["security"], package["name"].casefold()),
        )

    def _scan(self) -> dict[str, Any]:
        packages = self._parse_apt_simulation(self._run_apt_simulation())
        security_packages = [package for package in packages if package["security"]]

        return {
            "status": "warning" if security_packages else "ok",
            "available_patches": len(packages),
            "security_patches": len(security_packages),
            "packages": packages,
            "schedule": dict(WEEKLY_UPDATE_SCHEDULE),
            "apt_lists_updated": self._apt_lists_updated(),
            "error": None,
        }

    def _unavailable(self, message: str) -> dict[str, Any]:
        return {
            "status": "unavailable",
            "available_patches": None,
            "security_patches": None,
            "packages": [],
            "schedule": dict(WEEKLY_UPDATE_SCHEDULE),
            "apt_lists_updated": self._apt_lists_updated(),
            "error": message,
        }

    def _read_cache(self) -> dict[str, Any] | None:
        try:
            cached = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return cached if isinstance(cached, dict) else None

    @staticmethod
    def _cache_is_fresh(cached: dict[str, Any], now: datetime) -> bool:
        next_check = cached.get("next_check")
        if not isinstance(next_check, str):
            return False
        try:
            expires_at = datetime.fromisoformat(next_check)
        except ValueError:
            return False
        if expires_at.tzinfo is None:
            expires_at = expires_at.astimezone()
        return now < expires_at

    def _write_cache(self, status: dict[str, Any]) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path = self.cache_path.with_suffix(".tmp")
            temporary_path.write_text(
                json.dumps(status, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            temporary_path.replace(self.cache_path)
        except OSError:
            # A read-only home directory should not break the API response.
            return

    def get_status(self, force_refresh: bool = False) -> dict[str, Any]:
        """Return cached patch status, refreshing at most once per day."""
        with self._lock:
            now = datetime.now().astimezone()
            if not force_refresh:
                cached = self._read_cache()
                if cached is not None and self._cache_is_fresh(cached, now):
                    return cached

            try:
                result = self._scan()
                ttl_seconds = self.cache_ttl_seconds
            except Exception as exc:  # APT availability varies by host.
                result = self._unavailable(str(exc))
                ttl_seconds = self.error_cache_ttl_seconds

            checked_at = datetime.now().astimezone()
            result.update(
                {
                    "last_checked": checked_at.isoformat(timespec="seconds"),
                    "next_check": (
                        checked_at + timedelta(seconds=ttl_seconds)
                    ).isoformat(timespec="seconds"),
                    "cache_ttl_hours": round(ttl_seconds / 3_600, 2),
                }
            )
            self._write_cache(result)
            return result
