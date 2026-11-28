# Security patch visibility and weekly updates

## Dashboard

The dashboard shows a **Security posture** panel backed by:

```text
GET /api/system/security
```

A **Scheduled maintenance** banner at the top of the dashboard shows the daily patch scan time and the weekly update window to every viewer.

The endpoint runs a read-only `apt-get -s upgrade` simulation and caches the result for 24 hours. It reports:

- total available package upgrades
- upgrades whose APT origin is a security repository
- package names, installed versions, candidate versions, and origins
- the last scan, next daily scan, and the weekly update window

If APT or the cache is unavailable, the panel shows `Scan unavailable` instead of failing the whole dashboard.

## Weekly update schedule

The planned window is **Sunday at 03:00 local time**.

The repository includes:

- `scripts/weekly_security_update.sh` — runs `apt-get update` and `apt-get -y upgrade`
- `scripts/pi-ai-os-security-update.service`
- `scripts/pi-ai-os-security-update.timer`
- `scripts/install_security_schedule.sh` — installs and enables the systemd timer

Install it once with:

```bash
cd /home/admin/pi-ai-os
sudo ./scripts/install_security_schedule.sh
```

Check the schedule:

```bash
systemctl list-timers pi-ai-os-security-update.timer --all
```

Run the update immediately:

```bash
sudo systemctl start pi-ai-os-security-update.service
```

View the update log:

```bash
sudo tail -n 100 /var/log/pi-ai-os-security-update.log
```

> The weekly job upgrades all available packages from the configured APT repositories. It is not enabled automatically by the application because installing packages requires root privileges.
