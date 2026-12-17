#!/bin/sh
set -eu
# Windows 和 Linux 的 pytest 直接复用同一份 Python 构造逻辑。
if [ -z "${PYTHON:-}" ]; then
    PYTHON=$(command -v python || command -v python3)
fi
exec "$PYTHON" "$(dirname "$0")/make_small_repo.py" "$@"
