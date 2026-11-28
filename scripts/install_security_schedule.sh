#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run this installer with sudo." >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

install -m 0755 "${SCRIPT_DIR}/weekly_security_update.sh" \
  /usr/local/sbin/pi-ai-os-security-update
install -m 0644 "${SCRIPT_DIR}/pi-ai-os-security-update.service" \
  /etc/systemd/system/pi-ai-os-security-update.service
install -m 0644 "${SCRIPT_DIR}/pi-ai-os-security-update.timer" \
  /etc/systemd/system/pi-ai-os-security-update.timer

systemctl daemon-reload
systemctl enable --now pi-ai-os-security-update.timer

echo "Installed. Upcoming run:"
systemctl list-timers pi-ai-os-security-update.timer --all --no-pager
