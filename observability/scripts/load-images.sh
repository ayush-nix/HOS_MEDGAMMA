#!/usr/bin/env bash
# Run this script on the AIR-GAPPED host after transferring the tarball.
# Usage: ./load-images.sh [path/to/observability-stack.tar.gz]
set -euo pipefail

TARBALL="${1:-./observability-images/observability-stack.tar.gz}"

if [[ ! -f "$TARBALL" ]]; then
  echo "ERROR: Tarball not found at $TARBALL"
  echo "Usage: $0 [path/to/observability-stack.tar.gz]"
  exit 1
fi

echo "==> Loading observability images from $TARBALL ..."
docker load < "$TARBALL"

echo ""
echo "==> Loaded images:"
docker images --format "table {{.Repository}}\t{{.Tag}}\t{{.Size}}" | grep -E "grafana|prometheus|cadvisor|loki|promtail|node-exporter"

echo ""
echo "==> Done. You can now run: docker compose up -d"
