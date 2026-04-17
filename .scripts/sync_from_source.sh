#!/usr/bin/env bash
# Syncs files from scenario_async (source) into scenario_async_public (destination).
# Only files that already exist in scenario_async_public are updated.
# Files/directories present only in scenario_async are ignored entirely.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$(cd "$SCRIPT_DIR/.." && pwd)"
SRC="$(cd "$DEST/../scenario_async" && pwd)"

echo "Source : $SRC"
echo "Dest   : $DEST"
echo ""

# Build the file list from the destination so only existing files are synced.
rsync -av \
  --files-from=<(cd "$DEST" && find . -type f -not -path './.scripts/*' | sed 's|^\./||') \
  "$SRC/" "$DEST/"

echo ""
echo "Sync complete."
