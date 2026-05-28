#!/usr/bin/env bash
# Install a daily cron job that runs the price tracker.
# Usage: scripts/install_cron.sh [HOUR]   (HOUR is 0-23 local time, default 8)
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOUR="${1:-8}"

if [ -x "${PROJECT_DIR}/.venv/bin/python" ]; then
    PYTHON="${PROJECT_DIR}/.venv/bin/python"
else
    PYTHON="${PYTHON:-python3}"
fi

CRON_LINE="0 ${HOUR} * * * cd ${PROJECT_DIR} && ${PYTHON} -m pricetracker >> ${PROJECT_DIR}/data/cron.log 2>&1"

# Replace any existing pricetracker entry, then add the new one.
( crontab -l 2>/dev/null | grep -v -F 'pricetracker' || true; echo "${CRON_LINE}" ) | crontab -

echo "Installed daily cron (runs at ${HOUR}:00 local time):"
echo "  ${CRON_LINE}"
echo
echo "View:    crontab -l"
echo "Remove:  crontab -l | grep -v pricetracker | crontab -"
echo "Logs:    ${PROJECT_DIR}/data/cron.log"
