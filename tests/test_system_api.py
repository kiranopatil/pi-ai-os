"""Tests for system metrics, health evaluation, and API route wiring."""

from __future__ import annotations

import asyncio
import json
import unittest
from typing import Any
from unittest.mock import patch

from fastapi import FastAPI

from backend.main import app
from backend.tools.system_monitor import SystemMonitor

BASE_METRICS: dict[str, Any] = {
    "cpu_percent": 10.0,
    "cpu_cores": 4,
    "cpu_temperature": 40.0,
    "total_ram": 8_000_000_000,
    "available_ram": 6_000_000_000,
    "ram_percent": 20.0,
    "total_disk": 100_000_000_000,
    "free_disk": 90_000_000_000,
    "disk_percent": 10.0,
    "uptime": 1000.0,
    "hostname": "test-host",
}


def request_response(
    application: FastAPI, method: str, path: str
) -> tuple[int, dict[str, str], bytes]:
    """Drive an ASGI app directly so tests do not need an HTTP test client."""

    async def call() -> tuple[int, dict[str, str], bytes]:
        scope: dict[str, Any] = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "root_path": "",
            "headers": [(b"host", b"testserver")],
            "client": ("testclient", 50000),
            "server": ("testserver", 80),
        }
        messages: list[dict[str, Any]] = []
        request_sent = False

        async def receive() -> dict[str, Any]:
            nonlocal request_sent
            if not request_sent:
                request_sent = True
                return {"type": "http.request", "body": b"", "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message: dict[str, Any]) -> None:
            messages.append(message)

        await application(scope, receive, send)

        response_start = next(
            message for message in messages if message["type"] == "http.response.start"
        )
        status = response_start["status"]
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in response_start.get("headers", [])
        }
        body = b"".join(
            message.get("body", b"")
            for message in messages
            if message["type"] == "http.response.body"
        )
        return status, headers, body

    return asyncio.run(call())


def request_json(application: FastAPI, method: str, path: str) -> tuple[int, Any]:
    """Request an endpoint and decode its JSON response."""
    status, _, body = request_response(application, method, path)
    return status, json.loads(body)


def registered_routes(application: FastAPI) -> list[tuple[str, set[str]]]:
    """List (path, methods) pairs, including routes behind included routers."""
    routes: list[tuple[str, set[str]]] = []
    for route in application.routes:
        path = getattr(route, "path", None)
        if path is not None:
            routes.append((path, set(getattr(route, "methods", set()))))
            continue

        # Newer FastAPI versions keep included routers wrapped instead of
        # flattening their routes into the application's route list.
        original_router = getattr(route, "original_router", None)
        if original_router is None:
            continue
        prefix = getattr(getattr(route, "include_context", None), "prefix", "") or ""
        for nested in getattr(original_router, "routes", []):
            nested_path = getattr(nested, "path", None)
            if nested_path is not None:
                routes.append(
                    (f"{prefix.rstrip('/')}{nested_path}", set(getattr(nested, "methods", set())))
                )
    return routes


class SystemMonitorTests(unittest.TestCase):
    """Unit tests for metric collection and threshold evaluation."""

    def setUp(self) -> None:
        self.monitor = SystemMonitor()

    def test_metrics_are_canonical_without_duplicate_aliases(self) -> None:
        metrics = self.monitor.get_metrics()

        self.assertEqual(
            set(metrics),
            {
                "cpu_percent",
                "cpu_cores",
                "cpu_temperature",
                "total_ram",
                "available_ram",
                "ram_percent",
                "total_disk",
                "free_disk",
                "disk_percent",
                "uptime",
                "hostname",
            },
        )
        for alias in (
            "cpu_usage",
            "cpu_count",
            "cpu_temperature_celsius",
            "cpu_temp",
            "ram_total",
            "ram_available",
            "ram_usage_percent",
            "disk_total",
            "total_disk_space",
            "disk_free",
            "free_disk_space",
            "disk_usage_percent",
            "uptime_seconds",
            "system_uptime",
        ):
            with self.subTest(alias=alias):
                self.assertNotIn(alias, metrics)

    def test_warning_thresholds(self) -> None:
        cases = (
            ("cpu_percent", 86.0, "cpu"),
            ("ram_percent", 86.0, "ram"),
            ("disk_percent", 86.0, "disk"),
            ("cpu_temperature", 76.0, "cpu_temperature"),
        )
        for key, value, check_name in cases:
            with self.subTest(key=key):
                metrics = {**BASE_METRICS, key: value}
                result = self.monitor.evaluate_health(metrics)
                self.assertEqual(result["status"], "warning")
                self.assertEqual(result["checks"][check_name], "warning")

        # Values exactly at the documented limits are not "above" the limit.
        boundary = {**BASE_METRICS, "cpu_percent": 85.0, "ram_percent": 85.0, "disk_percent": 85.0, "cpu_temperature": 75.0}
        self.assertEqual(self.monitor.evaluate_health(boundary)["status"], "ok")

    def test_critical_thresholds(self) -> None:
        cases = (
            ("cpu_percent", 96.0, "cpu"),
            ("ram_percent", 96.0, "ram"),
            ("disk_percent", 96.0, "disk"),
            ("cpu_temperature", 86.0, "cpu_temperature"),
        )
        for key, value, check_name in cases:
            with self.subTest(key=key):
                metrics = {**BASE_METRICS, key: value}
                result = self.monitor.evaluate_health(metrics)
                self.assertEqual(result["status"], "critical")
                self.assertEqual(result["checks"][check_name], "critical")

    def test_missing_temperature_is_unavailable_and_not_a_warning(self) -> None:
        metrics = {**BASE_METRICS, "cpu_temperature": None}
        result = self.monitor.evaluate_health(metrics)

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["checks"]["cpu_temperature"], "unavailable")

    def test_unavailable_temperature_sensor_is_graceful(self) -> None:
        with patch(
            "backend.tools.system_monitor.psutil.sensors_temperatures",
            side_effect=NotImplementedError,
        ):
            self.assertIsNone(self.monitor._cpu_temperature_celsius())


class SystemApiTests(unittest.TestCase):
    """Integration tests for route registration and responses."""

    def test_routes_are_registered_exactly_once(self) -> None:
        routes = registered_routes(app)
        for path in (
            "/api/health",
            "/api/system",
            "/api/system/health",
            "/api/system/security",
        ):
            with self.subTest(path=path):
                matches = [methods for route_path, methods in routes if route_path == path]
                self.assertEqual(len(matches), 1)
                self.assertIn("GET", matches[0])

    def test_existing_endpoints_still_work(self) -> None:
        status, body = request_json(app, "GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"status": "ok"})

        status, body = request_json(app, "GET", "/api/system")
        self.assertEqual(status, 200)
        self.assertIn("cpu_percent", body)
        self.assertNotIn("cpu_usage", body)

    def test_health_endpoint_uses_monitor(self) -> None:
        metrics = {**BASE_METRICS, "ram_percent": 90.0}
        with patch("backend.api.system._monitor.get_metrics", return_value=metrics):
            status, body = request_json(app, "GET", "/api/system/health")

        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "warning")
        self.assertEqual(body["checks"]["ram"], "warning")
        self.assertEqual(body["metrics"]["ram_percent"], 90.0)

    def test_security_endpoint_uses_monitor(self) -> None:
        payload = {
            "status": "warning",
            "available_patches": 2,
            "security_patches": 1,
            "packages": [
                {
                    "name": "openssl",
                    "installed": "3.0.0",
                    "candidate": "3.0.1",
                    "origin": "Debian Security:13/trixie-security",
                    "security": True,
                }
            ],
            "schedule": {
                "frequency": "weekly",
                "day": "Sunday",
                "time": "03:00",
                "timezone": "system local time",
            },
            "last_checked": "2026-11-27T12:00:00+00:00",
            "next_check": "2026-11-28T12:00:00+00:00",
            "apt_lists_updated": None,
            "error": None,
        }
        with patch(
            "backend.api.system._security_monitor.get_status", return_value=payload
        ):
            status, body = request_json(app, "GET", "/api/system/security")

        self.assertEqual(status, 200)
        self.assertEqual(body["security_patches"], 1)
        self.assertEqual(body["schedule"]["day"], "Sunday")
        self.assertEqual(body["packages"][0]["name"], "openssl")

    def test_dashboard_is_served(self) -> None:
        status, headers, body = request_response(app, "GET", "/dashboard")

        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("content-type", ""))
        self.assertIn(b'id="overall-status"', body)
        self.assertIn(b'id="security-card"', body)
        self.assertIn(b'id="schedule-banner"', body)
        self.assertIn(b'id="schedule-weekly-window"', body)
        self.assertIn(b"/dashboard-assets/dashboard.js", body)

    def test_root_redirects_to_dashboard(self) -> None:
        status, headers, _ = request_response(app, "GET", "/")

        self.assertIn(status, (302, 307))
        self.assertEqual(headers.get("location"), "/dashboard")

    def test_dashboard_assets_are_served(self) -> None:
        for path, content_type in (
            ("/dashboard-assets/styles.css", "text/css"),
            ("/dashboard-assets/dashboard.js", "javascript"),
        ):
            with self.subTest(path=path):
                status, headers, body = request_response(app, "GET", path)
                self.assertEqual(status, 200)
                self.assertIn(content_type, headers.get("content-type", ""))
                self.assertTrue(body)


if __name__ == "__main__":
    unittest.main()
