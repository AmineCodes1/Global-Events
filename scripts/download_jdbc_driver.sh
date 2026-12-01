#!/usr/bin/env bash
set -euo pipefail
VERSION=42.7.7
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$ROOT/docker/nifi/drivers"
mkdir -p "$DEST"
curl --fail --location --output "$DEST/postgresql-$VERSION.jar" \
  "https://jdbc.postgresql.org/download/postgresql-$VERSION.jar"
echo "Downloaded $DEST/postgresql-$VERSION.jar"
