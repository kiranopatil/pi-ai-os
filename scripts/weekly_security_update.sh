#!/usr/bin/env bash
set -euo pipefail

LOG_FILE="${PI_AI_OS_SECURITY_LOG:-/var/log/pi-ai-os-security-update.log}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "pi-ai-os-security-update: must run as root" >&2
  exit 1
fi

if ! touch "${LOG_FILE}" 2>/dev/null; then
  LOG_FILE="/tmp/pi-ai-os-security-update.log"
  touch "${LOG_FILE}"
fi

exec >>"${LOG_FILE}" 2>&1

echo "=== PI-AI-OS weekly package update started: $(date -Is) ==="
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get -y upgrade
echo "=== PI-AI-OS weekly package update finished: $(date -Is) ==="
