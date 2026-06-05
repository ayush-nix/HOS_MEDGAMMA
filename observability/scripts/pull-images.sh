#!/usr/bin/env bash
# Run this script on an INTERNET-CONNECTED machine.
# It pulls all observability images and saves them as tarballs
# ready to transfer to the air-gapped host.
set -euo pipefail

OUTDIR="${1:-./observability-images}"
mkdir -p "$OUTDIR"

IMAGES=(
  "grafana/grafana:11.3.0"
  "prom/prometheus:v2.54.1"
  "prom/node-exporter:v1.8.2"
  "gcr.io/cadvisor/cadvisor:v0.49.1"
  "grafana/loki:3.2.0"
  "grafana/promtail:3.2.0"
)

echo "==> Pulling observability images..."
for img in "${IMAGES[@]}"; do
  echo "    Pulling $img"
  docker pull "$img"
done

echo ""
echo "==> Saving images to $OUTDIR/ ..."
docker save \
  "grafana/grafana:11.3.0" \
  "prom/prometheus:v2.54.1" \
  "prom/node-exporter:v1.8.2" \
  "gcr.io/cadvisor/cadvisor:v0.49.1" \
  "grafana/loki:3.2.0" \
  "grafana/promtail:3.2.0" \
  | gzip > "$OUTDIR/observability-stack.tar.gz"

echo ""
echo "==> Done. Transfer $OUTDIR/observability-stack.tar.gz to the air-gapped host."
echo "    Then run: observability/scripts/load-images.sh $OUTDIR/observability-stack.tar.gz"
