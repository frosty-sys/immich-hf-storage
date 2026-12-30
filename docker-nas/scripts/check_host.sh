#!/usr/bin/env sh
set -eu

# 1. Detect Docker Desktop for macOS or Windows / WSL2 where rshared FUSE bind mounts fail
UNAME_S="$(uname -s 2>/dev/null || echo unknown)"
OS_REL="$(cat /proc/sys/kernel/osrelease 2>/dev/null || echo unknown)"

case "$OS_REL" in
  *[Mm]icrosoft*|*WSL*|*wsl*)
    echo "[HF-NAS WARN] WSL2 / Docker Desktop detected: rshared FUSE bind propagation is not supported."
    echo "[HF-NAS WARN] Automatically falling back to WebDAV server on port ${HFNAS_WEBDAV_PORT:-8080}."
    export HFNAS_MODE="webdav"
    ;;
esac

if [ "$UNAME_S" = "Darwin" ] || [ ! -e /dev/fuse ]; then
  echo "[HF-NAS WARN] /dev/fuse unavailable (macOS/container without SYS_ADMIN)."
  echo "[HF-NAS WARN] Automatically falling back to WebDAV server on port ${HFNAS_WEBDAV_PORT:-8080}."
  export HFNAS_MODE="webdav"
fi

# 2. Check Linux inotify watch limit (critical for Immich External Library watching)
if [ -r /proc/sys/fs/inotify/max_user_watches ]; then
  WATCHES="$(cat /proc/sys/fs/inotify/max_user_watches)"
  if [ "$WATCHES" -le 8192 ]; then
    echo "======================================================================"
    echo "[HF-NAS WARN] Host fs.inotify.max_user_watches is very low ($WATCHES)."
    echo "  Immich External Library scans can stall or miss changes at 8192."
    echo "  Run on your Linux host to raise it persistently:"
    echo "    echo 'fs.inotify.max_user_watches=524288' | sudo tee -a /etc/sysctl.d/99-hfnas.conf"
    echo "    sudo sysctl --system"
    echo "======================================================================"
  else
    echo "[HF-NAS OK] fs.inotify.max_user_watches=$WATCHES"
  fi
fi

exec "$@"
