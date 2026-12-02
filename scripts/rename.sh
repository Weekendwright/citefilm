#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Rename the whole project: scripts/rename.sh NEWNAME. The work is done by scripts/rename.py (tested).
set -euo pipefail
python="$(command -v python3 || command -v python)"
exec "$python" "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/rename.py" "$@"
