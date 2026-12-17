#!/bin/sh
set -eu
# Windows 和 Linux 的 pytest 直接复用同一份 Python 构造逻辑。
exec "${PYTHON:-python}" "$(dirname "$0")/make_small_repo.py" "$@"
