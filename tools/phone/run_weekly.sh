#!/data/data/com.termux/files/usr/bin/bash
set -u

REPO_DIR="${HOME}/recap-channel"
if [ ! -d "${REPO_DIR}" ]; then
    echo "repo not found: ${REPO_DIR}" >> "${HOME}/recap-weekly.log"
    exit 1
fi

cd "${REPO_DIR}" || exit 1
{
    echo "===== $(date) ====="
    git pull
    python tools/phone/recap_fetch.py
    echo
} >> "${HOME}/recap-weekly.log" 2>&1
