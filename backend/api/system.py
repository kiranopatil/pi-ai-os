"""System information and health endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from backend.tools.security_monitor import SecurityMonitor
from backend.tools.system_monitor import SystemMonitor

router = APIRouter()
_monitor = SystemMonitor()
_security_monitor = SecurityMonitor()


@router.get("/system")
def get_system_info() -> dict[str, Any]:
    """Return live CPU, memory, disk, uptime, and host information."""
    return _monitor.get_metrics()


@router.get("/system/health")
def get_system_health() -> dict[str, Any]:
    """Return an evaluated health status based on current system metrics."""
    return _monitor.evaluate_health()


@router.get("/system/security")
def get_security_status() -> dict[str, Any]:
    """Return cached security patch availability and the weekly update window."""
    return _security_monitor.get_status()
