# PI-AI-OS

A lightweight system command center for a Raspberry Pi (or any Linux host). It combines a FastAPI backend that collects live host metrics and APT security status with a small single-page dashboard.

## What it does

- **Live system metrics** — CPU usage and core count, RAM, disk, uptime, hostname and CPU temperature (via `psutil`, with Raspberry Pi / x86 sensor-name fallbacks).
- **Health evaluation** — classifies each metric as `ok`, `warning`, `critical` or `unavailable` using configurable thresholds (CPU/RAM/disk 85% warning, 95% critical; CPU temperature 75 °C warning, 85 °C critical).
- **Security posture** — read-only APT upgrade simulation (`apt-get -s upgrade`) that reports total upgrades, upgrades from security repositories, package versions and origins. Results are cached for 24 hours so the dashboard stays fast; failures degrade to `Scan unavailable` rather than breaking the page.
- **Scheduled maintenance banner** — shows the daily patch scan and the weekly update window on the dashboard.
- **Weekly update tooling** — a systemd service/timer pair and installer that runs `apt-get update && apt-get -y upgrade` every Sunday at 03:00 local time.

## API

| Endpoint | Description |
| --- | --- |
| `GET /api/health` | Liveness check (`{"status": "ok"}`) |
| `GET /api/system` | Raw system metrics |
| `GET /api/system/health` | Metrics with evaluated health states |
| `GET /api/system/security` | Cached security patch availability and update schedule |
| `GET /dashboard` | Web dashboard |
| `GET /` | Redirects to `/dashboard` |

OpenAPI docs are available at `/docs`.

## Project layout

```text
backend/
  main.py                 FastAPI app, static mount, dashboard routes
  api/system.py           /api/system, /health, /security routes
  core/config.py          Configuration helpers
  tools/system_monitor.py psutil metrics + health thresholds
  tools/security_monitor.py Read-only APT scan + 24 h cache
frontend/
  index.html              Single-page dashboard
  dashboard.js            Fetches and renders API data
  styles.css              Dashboard styling
scripts/
  weekly_security_update.sh        Root-only update job
  pi-ai-os-security-update.service systemd service
  pi-ai-os-security-update.timer   Sunday 03:00 timer
  install_security_schedule.sh     Installs/enables the timer
tests/                    unittest suites for API and monitors
docs/security-updates.md  Security panel and scheduling details
```

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Then open `http://<host-ip>:8000/dashboard`.

## Tests

The tests use only the Python standard library (`unittest`) and drive the ASGI app directly, so no HTTP client dependency is needed:

```bash
python -m unittest discover -s tests -v
```

## Weekly security updates

The application only **reports** patch availability; it never installs packages. To enable automatic weekly updates:

```bash
sudo ./scripts/install_security_schedule.sh
systemctl list-timers pi-ai-os-security-update.timer --all
sudo tail -n 100 /var/log/pi-ai-os-security-update.log
```

See [docs/security-updates.md](docs/security-updates.md) for full details.
