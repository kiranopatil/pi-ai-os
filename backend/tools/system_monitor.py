"""System metric collection and health evaluation backed by psutil."""

from __future__ import annotations

import math
import socket
import time
from typing import Any

import psutil


class SystemMonitor:
    """Collect canonical system metrics and evaluate their health."""

    CPU_WARNING_PERCENT = 85.0
    CPU_CRITICAL_PERCENT = 95.0
    RAM_WARNING_PERCENT = 85.0
    RAM_CRITICAL_PERCENT = 95.0
    DISK_WARNING_PERCENT = 85.0
    DISK_CRITICAL_PERCENT = 95.0
    CPU_TEMP_WARNING_C = 75.0
    CPU_TEMP_CRITICAL_C = 85.0

    _CPU_TEMPERATURE_SENSOR_NAMES = ("coretemp", "k10temp", "cpu_thermal", "soc_thermal")

    def __init__(self, disk_path: str = "/") -> None:
        self.disk_path = disk_path

    @staticmethod
    def _finite_float(value: Any) -> float | None:
        """Convert a metric value to a finite float, or None if unavailable."""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    @staticmethod
    def _severity(value: float | None, warning_above: float, critical_above: float) -> str:
        """Classify a metric as ok, warning, critical, or unavailable."""
        if value is None:
            return "unavailable"
        if value > critical_above:
            return "critical"
        if value > warning_above:
            return "warning"
        return "ok"

    def _cpu_temperature_celsius(self) -> float | None:
        """Return the highest CPU temperature, or None when unavailable."""
        try:
            sensors = psutil.sensors_temperatures()
            if not sensors:
                return None

            readings: list[Any] = []
            for name in self._CPU_TEMPERATURE_SENSOR_NAMES:
                readings.extend(sensors.get(name, []))

            if not readings:
                # Fall back to any sensor whose name or label looks CPU-related.
                for name, sensor_readings in sensors.items():
                    label = " ".join(
                        [name, *(reading.label or "" for reading in sensor_readings)]
                    ).lower()
                    if any(term in label for term in ("cpu", "core", "package", "soc")):
                        readings.extend(sensor_readings)

            temperatures = [
                temperature
                for temperature in (self._finite_float(reading.current) for reading in readings)
                if temperature is not None
            ]
            return round(max(temperatures), 1) if temperatures else None
        except Exception:
            # Sensor availability varies by platform; temperatures are optional.
            return None

    def get_metrics(self) -> dict[str, Any]:
        """Return live metrics with exactly one canonical key per value."""
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage(self.disk_path)
        uptime = max(0.0, time.time() - psutil.boot_time())

        return {
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "cpu_cores": psutil.cpu_count(logical=True),
            "cpu_temperature": self._cpu_temperature_celsius(),
            "total_ram": memory.total,
            "available_ram": memory.available,
            "ram_percent": memory.percent,
            "total_disk": disk.total,
            "free_disk": disk.free,
            "disk_percent": disk.percent,
            "uptime": uptime,
            "hostname": socket.gethostname(),
        }

    def evaluate_health(self, metrics: dict[str, Any] | None = None) -> dict[str, Any]:
        """Evaluate current (or supplied) metrics and return an overall status."""
        if metrics is None:
            metrics = self.get_metrics()

        checks = {
            "cpu": self._severity(
                self._finite_float(metrics.get("cpu_percent")),
                self.CPU_WARNING_PERCENT,
                self.CPU_CRITICAL_PERCENT,
            ),
            "ram": self._severity(
                self._finite_float(metrics.get("ram_percent")),
                self.RAM_WARNING_PERCENT,
                self.RAM_CRITICAL_PERCENT,
            ),
            "cpu_temperature": self._severity(
                self._finite_float(metrics.get("cpu_temperature")),
                self.CPU_TEMP_WARNING_C,
                self.CPU_TEMP_CRITICAL_C,
            ),
            "disk": self._severity(
                self._finite_float(metrics.get("disk_percent")),
                self.DISK_WARNING_PERCENT,
                self.DISK_CRITICAL_PERCENT,
            ),
        }

        if "critical" in checks.values():
            status = "critical"
        elif "warning" in checks.values():
            status = "warning"
        else:
            status = "ok"

        return {"status": status, "checks": checks, "metrics": metrics}
