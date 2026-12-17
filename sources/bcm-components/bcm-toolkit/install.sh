#!/usr/bin/env bash
# Optional CLI entrypoint. System Features are always included.
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if (( $# == 0 )); then
  echo "System Features only: bash install.sh --components '' [--dry-run]"
  echo 'Optional example: bash install.sh --components ssh,keyboard [--dry-run]'
  echo 'The graphical Manager also manages Remote, controllers and Decky.'
  exit 0
fi
exec python3 "$HERE/install-components.py" "$@"
