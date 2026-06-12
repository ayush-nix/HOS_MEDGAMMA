# EKAM GPU Monitoring Plan — DCGM Exporter on Air-Gapped H200

> **Goal:** Add a Grafana dashboard that shows everything about your 6× H200 GPUs —
> utilization, VRAM, temperature, power, clocks, PCIe/NVLink throughput, ECC/XID errors,
> energy — fed by **NVIDIA DCGM Exporter** running on the GPU host and scraped by your
> existing Prometheus on the VDI. Fully air-gapped, no internet on either machine.

---

## 0. TL;DR — What we are building and why

```
┌──────────────────────────── VDI (air-gapped host) ─────────────────────────────┐
│  docker-compose.yml  (network: ai-network)                                      │
│                                                                                 │
│   ┌───────────┐   scrape 152.160.6.33:9400    ┌────────────┐   ┌────────────┐   │
│   │ Prometheus │ ─────────────────────────────▶│  (network) │   │  Grafana   │   │
│   │  v2.54.1   │ ◀──────── metrics ───────────  │            │   │  11.3.0    │   │
│   └─────┬──────┘                                └────────────┘   └─────┬──────┘   │
│         │ stores TSDB (30d)                                            │ reads    │
│         └──────────────────────── queried by ─────────────────────────┘          │
│   ┌────────────┐                                                                  │
│   │Alertmanager│  ◀── GPU alert rules fire here                                   │
│   └────────────┘                                                                  │
└─────────────────────────────────────────┬───────────────────────────────────────┘
                                           │  IP route (already used for Ollama :9000)
                                           ▼
┌──────────────────── GPU host  152.160.6.33  (6× H200) ──────────────────────────┐
│  NVIDIA driver + nvidia-container-toolkit + Docker                               │
│                                                                                  │
│   ┌──────────────────────────────────────────┐                                  │
│   │  dcgm-exporter container                  │  exposes :9400/metrics           │
│   │  (talks to GPUs via embedded nv-hostengine│                                  │
│   │   → NVML → driver → H200 hardware)        │                                  │
│   └──────────────────────────────────────────┘                                  │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Three things change:**

1. **On the GPU host** — run one new container (`dcgm-exporter`) that reads the GPUs and
   exposes Prometheus metrics on port `9400`. (Section 3 + 4)
2. **On the VDI** — add one scrape job to `prometheus.yml`, one alert-rules file, and one
   Grafana dashboard JSON. (Sections 5, 6, 7)
3. **Air-gap logistics** — pull the `dcgm-exporter` image on an internet box, `docker save`
   it, sneakernet the tarball to the GPU host, `docker load`. (Section 4)

**Nothing on the VDI needs new images.** Prometheus and Grafana are already running; we only
add config + a dashboard file, then hot-reload.

---

## 1. Why DCGM Exporter (and not `nvidia-smi` scraping)

| Option | What it gives | Why we reject / accept |
| --- | --- | --- |
| Parse `nvidia-smi` in a script | util, mem, temp, power | Fragile text parsing, no Prometheus format, no profiling metrics, no NVLink, no per-process telemetry. **Reject.** |
| `node-exporter` textfile + cron | whatever you script | Same fragility, you maintain it forever. **Reject.** |
| **DCGM Exporter** | util, **SM/Tensor/DRAM active**, FB mem, temp (GPU+mem), power, energy, SM/mem clocks, PCIe TX/RX, **NVLink TX/RX**, ECC SBE/DBE, **XID errors**, throttle reasons, per-GPU labels (UUID, model, PCI bus) | NVIDIA's official, supported, Prometheus-native exporter built on the **DCGM** library (the same telemetry layer NVIDIA uses in DGX/Base Command). H200/Hopper fully supported. **Accept.** |

DCGM = *Data Center GPU Manager*. The exporter embeds an `nv-hostengine`, samples the GPUs
through NVML, and renders Prometheus text. You get **profiling (DCP) metrics** —
`DCGM_FI_PROF_*` — which are the real signal for LLM workloads: tensor-core activity, memory
bandwidth utilization, NVLink saturation. `nvidia-smi`'s "GPU-Util" only tells you "a kernel
was running," not "the tensor cores were busy" — on H200 that distinction matters a lot.

---

## 2. Prerequisites — verify on the GPU host BEFORE anything

SSH into `152.160.6.33` and confirm each of these. **Do not skip — these are the four things
that make or break DCGM Exporter.**

```bash
# 2.1  Driver present and GPUs visible (must list all 6 H200s)
nvidia-smi
# Note the "Driver Version" — H200 needs a recent driver (>= 535, ideally >= 550).

# 2.2  Docker present
docker --version

# 2.3  NVIDIA Container Toolkit present (lets containers see GPUs).
#      Ollama already uses the GPUs from Docker, so this is almost certainly installed.
#      Confirm the runtime is registered:
docker info | grep -i runtime          # expect to see "nvidia" in Runtimes
nvidia-ctk --version 2>/dev/null || echo "nvidia-ctk not found (toolkit may still work via runtime)"

# 2.4  A quick end-to-end GPU-in-container smoke test (uses an image you already have,
#      e.g. the Ollama one, OR skip if you don't want to pull anything):
docker run --rm --gpus all <some-image-you-already-have> nvidia-smi
```

**Decision points this surfaces:**

- If `nvidia-smi` doesn't show all 6 cards → fix the host driver first; monitoring is moot.
- If `docker info` shows no `nvidia` runtime → the toolkit isn't wired up. Since Ollama runs
  on GPU here, it is. If genuinely missing, that's a separate air-gapped install
  (`.deb`/`.rpm` for `nvidia-container-toolkit`) — out of scope for this plan, flag it to me.
- **Driver ↔ DCGM compatibility:** the DCGM version baked into the exporter image must
  support your driver/GPU. H200 (Hopper) needs **DCGM ≥ 3.3.x**. We pick an exporter tag
  accordingly in §3.

---

## 3. Choosing the DCGM Exporter image/tag (the one hard decision)

DCGM Exporter images live on NVIDIA NGC: `nvcr.io/nvidia/k8s/dcgm-exporter`.

Tag format is `<dcgm-exporter-version>-<dcgm-library-version>-ubuntu22.04`, e.g.
`3.3.9-3.6.1-ubuntu22.04` means *exporter 3.3.9, bundling DCGM 3.6.1*.

**Recommendation:** pick a recent **3.3.x / DCGM 3.6.x** (or newer 4.x) tag — both fully
support H200. Example concrete tag used throughout this doc:

```
nvcr.io/nvidia/k8s/dcgm-exporter:3.3.9-3.6.1-ubuntu22.04
```

> ⚠️ **Verify the exact tag exists** when you pull on the internet machine (NGC tag names
> drift). On the internet box: `docker pull nvcr.io/nvidia/k8s/dcgm-exporter:3.3.9-3.6.1-ubuntu22.04`.
> If that tag 404s, browse https://catalog.ngc.nvidia.com/orgs/nvidia/teams/k8s/containers/dcgm-exporter/tags
> and grab the newest `*-ubuntu22.04` tag whose DCGM library version is ≥ 3.6.x. Then update
> the tag everywhere in §4–§5. **Pin the digest** (`@sha256:...`) once chosen so the
> air-gapped host can never silently get a different image.

Why pin: air-gapped means no `latest` auto-resolution and no surprise. One tag, one digest,
documented here. Write the chosen tag into the table below so future-you knows what's running:

| Field | Value (fill in after pulling) |
| --- | --- |
| Image tag | `nvcr.io/nvidia/k8s/dcgm-exporter:3.3.9-3.6.1-ubuntu22.04` |
| Digest | `sha256:__________________` |
| Pulled on (date) | `__________` |
| DCGM lib version | `3.6.1` |

---

## 4. Air-gap logistics — getting the image onto the GPU host

This mirrors your existing `observability/scripts/pull-images.sh` / `load-images.sh` pattern,
but the destination is the **GPU host**, not the VDI.

### 4.1 New file: `observability/scripts/pull-gpu-images.sh` (run on INTERNET machine)

```bash
#!/usr/bin/env bash
# Run on an INTERNET-CONNECTED machine.
# Pulls the DCGM Exporter image and saves it as a tarball for the air-gapped GPU host.
set -euo pipefail

OUTDIR="${1:-./gpu-images}"
# --- Keep this tag in sync with GPU-MONITORING-PLAN.md §3 ---
DCGM_IMAGE="nvcr.io/nvidia/k8s/dcgm-exporter:3.3.9-3.6.1-ubuntu22.04"

mkdir -p "$OUTDIR"

echo "==> Pulling $DCGM_IMAGE ..."
docker pull "$DCGM_IMAGE"

echo "==> Recording digest (paste into the plan's §3 table):"
docker inspect --format='{{index .RepoDigests 0}}' "$DCGM_IMAGE"

echo "==> Saving to $OUTDIR/dcgm-exporter.tar.gz ..."
docker save "$DCGM_IMAGE" | gzip > "$OUTDIR/dcgm-exporter.tar.gz"

echo "==> Done. Transfer $OUTDIR/dcgm-exporter.tar.gz to the GPU host (152.160.6.33)."
echo "    Then run: ./load-gpu-images.sh dcgm-exporter.tar.gz"
```

**Line-by-line:**
- `set -euo pipefail` — abort on any error / undefined var / failed pipe stage. Non-negotiable
  in a transfer script; a half-saved tarball that "succeeds" is worse than a loud failure.
- `OUTDIR="${1:-./gpu-images}"` — first CLI arg or default dir. Same ergonomics as your
  existing scripts.
- `DCGM_IMAGE=...` — single source of truth for the tag. Comment ties it to §3 so the two
  never drift.
- `docker pull` — fetch from NGC (public, no NGC login needed for this image).
- `docker inspect --format='{{index .RepoDigests 0}}'` — prints the immutable digest so you
  can pin it in the plan. This is how you guarantee the air-gapped host runs *exactly* this.
- `docker save ... | gzip > ...` — serialize image layers to a gzipped tar. `gzip` because
  you're moving it over removable media; the exporter image is ~1 GB, compresses well.

### 4.2 New file: `observability/scripts/load-gpu-images.sh` (run on GPU host)

```bash
#!/usr/bin/env bash
# Run on the AIR-GAPPED GPU host (152.160.6.33) after transferring the tarball.
set -euo pipefail

TARBALL="${1:-./dcgm-exporter.tar.gz}"

if [[ ! -f "$TARBALL" ]]; then
  echo "ERROR: Tarball not found at $TARBALL" >&2
  exit 1
fi

echo "==> Loading DCGM Exporter image from $TARBALL ..."
docker load < "$TARBALL"

echo "==> Loaded:"
docker images --format "table {{.Repository}}\t{{.Tag}}\t{{.Size}}" | grep -i dcgm
echo "==> Done. Now start it with the compose file in §4.3."
```

Identical philosophy to your `load-images.sh`: validate the tarball exists, `docker load`,
confirm. `>&2` sends the error to stderr so a wrapping pipeline sees it correctly.

### 4.3 Transfer steps (operational runbook)

```bash
# On internet machine:
observability/scripts/pull-gpu-images.sh ./gpu-images
#   → produces ./gpu-images/dcgm-exporter.tar.gz  (record the printed digest in §3)

# Move ./gpu-images/dcgm-exporter.tar.gz to removable media → carry to VDI → scp to GPU host,
# OR if the VDI can already reach the GPU host (it can, it talks to Ollama):
scp ./dcgm-exporter.tar.gz user@152.160.6.33:/opt/gpu-monitoring/

# On GPU host (152.160.6.33):
cd /opt/gpu-monitoring
./load-gpu-images.sh dcgm-exporter.tar.gz
```

---

## 5. Running DCGM Exporter on the GPU host

We run it as its own tiny `docker compose` project **on the GPU host** (not in your VDI
compose). Keeping it separate means: GPU-host lifecycle is independent of the VDI app, and
you never accidentally try to start a GPU container on the CPU-only VDI.

### 5.1 New file (on GPU host): `/opt/gpu-monitoring/docker-compose.yml`

```yaml
services:
  dcgm-exporter:
    image: nvcr.io/nvidia/k8s/dcgm-exporter:3.3.9-3.6.1-ubuntu22.04   # = plan §3
    container_name: dcgm-exporter
    restart: unless-stopped

    # --- GPU access -----------------------------------------------------------
    # Expose ALL GPUs to the exporter. Equivalent to `--gpus all`.
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu, utility]

    # --- Capabilities ---------------------------------------------------------
    # SYS_ADMIN is REQUIRED for the DCGM profiling (DCP) metrics — DCGM_FI_PROF_*
    # (tensor-core active, DRAM active, NVLink/PCIe bytes). Without it those metrics
    # silently go missing. This is the single most-forgotten line in DCGM setups.
    cap_add:
      - SYS_ADMIN

    # --- Custom metrics set ---------------------------------------------------
    # -f points at the counters CSV (mounted below). This is how we turn ON the
    # profiling metrics that the default image config omits.
    command: ["-f", "/etc/dcgm-exporter/custom-counters.csv"]

    volumes:
      - ./custom-counters.csv:/etc/dcgm-exporter/custom-counters.csv:ro

    # --- Network --------------------------------------------------------------
    # Publish 9400 on the host so Prometheus on the VDI can scrape 152.160.6.33:9400.
    ports:
      - "9400:9400"

    # Optional hardening: bind only to the NIC the VDI reaches, e.g.
    #   - "152.160.6.33:9400:9400"
    # so the exporter isn't exposed on every interface.
```

**Why these choices, line by line:**
- `image:` — the pinned tag from §3; keep the trailing comment so the link to the plan is
  visible at the point of use.
- `restart: unless-stopped` — same policy as your observability containers; survives reboots
  of the GPU host but respects a manual `docker stop`.
- `deploy.resources.reservations.devices … count: all` — the modern Compose way to request
  GPUs. `capabilities: [gpu, utility]` gives NVML/`nvidia-smi`-level access, which is what
  DCGM needs. (If your Docker is old and ignores `deploy` outside Swarm, use the `docker run`
  form in §5.3 instead — it has `--gpus all`.)
- `cap_add: [SYS_ADMIN]` — **mandatory for profiling metrics.** Read the comment twice. If
  your tensor/DRAM/NVLink panels are empty later, this is the first thing to check.
- `command: ["-f", ".../custom-counters.csv"]` — overrides the image's default counter list
  with ours (§5.2), enabling the full H200 metric set.
- `ports: "9400:9400"` — exposes the scrape endpoint to the network. The commented
  IP-bound form is the security-hardened variant; prefer it if the host has multiple NICs.

### 5.2 New file (on GPU host): `/opt/gpu-monitoring/custom-counters.csv`

This file tells DCGM Exporter *exactly* which fields to collect. Format is
`DCGM_FIELD, prometheus_type, help_text`. Lines starting with `#` are comments.

```csv
# Format: DCGM FIELD, Prometheus metric type, help string
# ---- Core utilization ------------------------------------------------------
DCGM_FI_DEV_GPU_UTIL,                 gauge, GPU utilization (%).
DCGM_FI_DEV_MEM_COPY_UTIL,            gauge, Memory-copy engine utilization (%).
DCGM_FI_DEV_ENC_UTIL,                 gauge, Encoder utilization (%).
DCGM_FI_DEV_DEC_UTIL,                 gauge, Decoder utilization (%).

# ---- Framebuffer (VRAM) memory ---------------------------------------------
DCGM_FI_DEV_FB_FREE,                  gauge, Framebuffer memory free (MiB).
DCGM_FI_DEV_FB_USED,                  gauge, Framebuffer memory used (MiB).
DCGM_FI_DEV_FB_TOTAL,                 gauge, Framebuffer memory total (MiB).

# ---- Temperature -----------------------------------------------------------
DCGM_FI_DEV_GPU_TEMP,                 gauge, GPU core temperature (C).
DCGM_FI_DEV_MEMORY_TEMP,              gauge, HBM memory temperature (C).

# ---- Power & energy --------------------------------------------------------
DCGM_FI_DEV_POWER_USAGE,              gauge, Power draw (W).
DCGM_FI_DEV_POWER_MGMT_LIMIT,         gauge, Power management limit (W).
DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION, counter, Lifetime energy consumed (mJ).

# ---- Clocks ----------------------------------------------------------------
DCGM_FI_DEV_SM_CLOCK,                 gauge, SM (compute) clock (MHz).
DCGM_FI_DEV_MEM_CLOCK,                gauge, Memory clock (MHz).

# ---- Throttling / health ---------------------------------------------------
DCGM_FI_DEV_CLOCK_THROTTLE_REASONS,   gauge, Clock-throttle reason bitmask.
DCGM_FI_DEV_XID_ERRORS,               gauge, Last XID error code (0 = none).

# ---- ECC errors (HBM reliability) ------------------------------------------
DCGM_FI_DEV_ECC_SBE_VOL_TOTAL,        counter, Single-bit ECC errors (volatile).
DCGM_FI_DEV_ECC_DBE_VOL_TOTAL,        counter, Double-bit ECC errors (volatile).

# ---- PCIe throughput -------------------------------------------------------
DCGM_FI_PROF_PCIE_TX_BYTES,           counter, PCIe bytes transmitted.
DCGM_FI_PROF_PCIE_RX_BYTES,           counter, PCIe bytes received.

# ---- NVLink (critical for multi-GPU H200) ----------------------------------
DCGM_FI_PROF_NVLINK_TX_BYTES,         counter, NVLink bytes transmitted.
DCGM_FI_PROF_NVLINK_RX_BYTES,         counter, NVLink bytes received.

# ---- Profiling / real compute signal (NEEDS SYS_ADMIN) ---------------------
DCGM_FI_PROF_GR_ENGINE_ACTIVE,        gauge, Graphics/compute engine active ratio (0-1).
DCGM_FI_PROF_SM_ACTIVE,               gauge, Fraction of SMs active (0-1).
DCGM_FI_PROF_SM_OCCUPANCY,            gauge, SM warp occupancy (0-1).
DCGM_FI_PROF_PIPE_TENSOR_ACTIVE,      gauge, Tensor-core pipe active ratio (0-1).
DCGM_FI_PROF_DRAM_ACTIVE,             gauge, HBM memory-bandwidth active ratio (0-1).
```

**What you are learning here:**
- `gauge` vs `counter`: a **gauge** goes up and down (temperature, % util) — query it raw. A
  **counter** only increases (bytes, energy, error totals) — query it with `rate(...)` in
  PromQL to get per-second values. The dashboard queries in §7 respect this.
- The `DCGM_FI_PROF_*` block is the LLM-relevant gold: `PIPE_TENSOR_ACTIVE` tells you the
  tensor cores (where transformer FLOPs happen) are actually busy; `DRAM_ACTIVE` tells you
  you're HBM-bandwidth-bound; `NVLINK_*` tells you tensor/pipeline-parallel traffic between
  the 6 cards. These only populate **because** `SYS_ADMIN` is set in §5.1.
- If you ever see *too many* metrics / high overhead, trim this CSV — it's the single dial
  for cardinality on the GPU side.

> Note: a few profiling fields are mutually exclusive on some architectures (the GPU has a
> limited number of profiling slots). On H200 the set above is fine, but if the exporter logs
> "field not supported / could not watch field," drop the offending line and restart.

### 5.3 Start it (on GPU host)

```bash
cd /opt/gpu-monitoring
docker compose up -d
docker compose logs -f dcgm-exporter      # watch for "Starting webserver" and no field errors

# Verify the endpoint locally on the GPU host:
curl -s localhost:9400/metrics | grep -E 'DCGM_FI_DEV_GPU_UTIL|DCGM_FI_PROF_PIPE_TENSOR_ACTIVE' | head
#   You should see 6 lines per metric (one per GPU), each with gpu="0".."5",
#   modelName="NVIDIA H200", UUID=..., pci_bus_id=... labels.
```

**`docker run` fallback** (if your Compose is too old for the `deploy.devices` syntax):

```bash
docker run -d --restart unless-stopped \
  --name dcgm-exporter \
  --gpus all \
  --cap-add SYS_ADMIN \
  -p 9400:9400 \
  -v /opt/gpu-monitoring/custom-counters.csv:/etc/dcgm-exporter/custom-counters.csv:ro \
  nvcr.io/nvidia/k8s/dcgm-exporter:3.3.9-3.6.1-ubuntu22.04 \
  -f /etc/dcgm-exporter/custom-counters.csv
```

### 5.4 Open the firewall (GPU host → allow VDI)

Prometheus on the VDI must reach `9400`. Allow **only the VDI's IP**, nothing wider.

```bash
# Find the VDI's IP first (run on the VDI):  ip route get 152.160.6.33
# Then on the GPU host, e.g. with ufw:
sudo ufw allow from <VDI_IP> to any port 9400 proto tcp
# or firewalld:
sudo firewall-cmd --permanent --add-rich-rule='rule family=ipv4 source address=<VDI_IP> port port=9400 protocol=tcp accept'
sudo firewall-cmd --reload
```

Air-gapped ≠ no internal segmentation — scope the rule to the VDI so the metrics port isn't
open to the whole subnet.

---

## 6. VDI side — wire it into Prometheus

### 6.1 EDIT `observability/prometheus/prometheus.yml` — add a scrape job

Append this block under `scrape_configs:` (put it right after the `cadvisor` job, near your
other infra jobs). **This is the only Prometheus change.**

```yaml
  # ─── GPU METRICS (DCGM Exporter on the H200 host) ─────────────
  - job_name: dcgm
    scrape_interval: 10s          # GPU state changes fast under LLM load; 10s ≈ good signal
    scrape_timeout: 8s
    static_configs:
      - targets: ['152.160.6.33:9400']
        labels:
          gpu_host: h200-node-1   # friendly name; lets you add more GPU hosts later
    relabel_configs:
      - source_labels: [__address__]
        target_label: instance
        replacement: h200-node-1
```

**Line by line:**
- `job_name: dcgm` — the `job="dcgm"` label on every GPU metric; the dashboard and alerts
  filter on it.
- `scrape_interval: 10s` — overrides the global `15s`. GPU utilization for inference spikes
  and drops in seconds; 10s is a sensible balance of resolution vs. TSDB volume. Don't go
  below the DCGM sampling rate or you'll just re-read the same value.
- `static_configs.targets` — the GPU host IP and the exporter port. This is the line that
  points Prometheus at the box. **If your GPU host IP ever changes, this is the one place to
  edit.**
- `labels.gpu_host` — a static label so that when you add a second GPU box you can tell them
  apart in queries (`sum by (gpu_host) (...)`).
- `relabel_configs` → `instance: h200-node-1` — replaces the default `instance="152.160.6.33:9400"`
  with a readable name, matching the style your `node-exporter` job already uses
  (`instance: ekam-host`). Keeps dashboards and the alert list clean.

> **No networking change needed.** Prometheus runs on the `ai-network` bridge; outbound
> traffic to `152.160.6.33` is NATed through the VDI host, the same path your app already
> uses to reach Ollama on that IP. If a scrape fails, it's a firewall (§5.4) or routing
> issue, not a Docker-network issue.

### 6.2 Reload Prometheus (no restart, no downtime)

Your Prometheus runs with `--web.enable-lifecycle`, so config is hot-reloadable:

```bash
# On the VDI:
docker exec prometheus kill -HUP 1
# or:
curl -s -X POST http://localhost:9090/-/reload     # if you can reach 9090 locally
```

Then confirm the target is UP:
- Prometheus UI → **Status → Targets** → look for job `dcgm`, state `UP`.
- Or PromQL: `up{job="dcgm"}` should be `1`.
- Or: `count(DCGM_FI_DEV_GPU_UTIL{job="dcgm"})` should equal **6** (your six H200s).

---

## 7. VDI side — alert rules

### 7.1 NEW file: `observability/prometheus/rules/gpu-alerts.yml`

Your `prometheus.yml` already loads `/etc/prometheus/rules/*.yml`, and the compose mounts the
whole `rules/` dir — so **dropping a new file here is auto-discovered**; no compose edit
needed, just the Prometheus reload from §6.2.

```yaml
groups:
  - name: gpu_alerts
    interval: 30s
    rules:
      # Exporter / GPU host unreachable
      - alert: GPUExporterDown
        expr: up{job="dcgm"} == 0
        for: 3m
        labels:
          severity: critical
        annotations:
          summary: "DCGM exporter on {{ $labels.instance }} is down"
          description: "Prometheus cannot scrape GPU metrics from {{ $labels.instance }} for 3m. GPU host down, exporter crashed, or firewall."

      # A GPU disappeared from the inventory (driver fell off the bus / XID 79, etc.)
      - alert: GPUCountUnexpected
        expr: count(DCGM_FI_DEV_GPU_UTIL{job="dcgm"}) < 6
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "Fewer than 6 H200 GPUs visible"
          description: "Only {{ $value }} GPUs reporting (expected 6). A card may have fallen off the PCIe bus."

      # Thermal
      - alert: GPUTempHigh
        expr: DCGM_FI_DEV_GPU_TEMP{job="dcgm"} > 85
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "GPU {{ $labels.gpu }} hot ({{ $value }}C)"
          description: "GPU {{ $labels.gpu }} core temp is {{ $value }}C (>85C) for 5m. Check cooling/airflow."

      - alert: GPUTempCritical
        expr: DCGM_FI_DEV_GPU_TEMP{job="dcgm"} > 90
        for: 2m
        labels:
          severity: critical
        annotations:
          summary: "GPU {{ $labels.gpu }} critically hot ({{ $value }}C)"
          description: "GPU {{ $labels.gpu }} is {{ $value }}C (>90C). Thermal throttling / shutdown risk."

      # Memory pressure (VRAM almost full → OOM risk for model loads)
      - alert: GPUMemoryHigh
        expr: |
          (DCGM_FI_DEV_FB_USED{job="dcgm"}
           / (DCGM_FI_DEV_FB_USED{job="dcgm"} + DCGM_FI_DEV_FB_FREE{job="dcgm"})) * 100 > 95
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "GPU {{ $labels.gpu }} VRAM >95%"
          description: "GPU {{ $labels.gpu }} framebuffer is {{ $value | printf \"%.1f\" }}% full. Risk of CUDA OOM on next model load."

      # Hardware reliability
      - alert: GPUXidError
        expr: DCGM_FI_DEV_XID_ERRORS{job="dcgm"} != 0
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "GPU {{ $labels.gpu }} XID error {{ $value }}"
          description: "GPU {{ $labels.gpu }} reported XID {{ $value }}. XID = hardware/driver fault; cross-reference NVIDIA's XID table."

      - alert: GPUEccDoubleBit
        expr: increase(DCGM_FI_DEV_ECC_DBE_VOL_TOTAL{job="dcgm"}[10m]) > 0
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "GPU {{ $labels.gpu }} double-bit ECC error"
          description: "GPU {{ $labels.gpu }} had an uncorrectable (DBE) memory error. The card likely needs row-remap/RMA."

      # Throttling (perf problem, not a failure)
      - alert: GPUThrottling
        expr: DCGM_FI_DEV_CLOCK_THROTTLE_REASONS{job="dcgm"} > 0
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "GPU {{ $labels.gpu }} throttling"
          description: "GPU {{ $labels.gpu }} clocks throttled for 10m (thermal/power cap). Inference latency may be degraded."
```

**What you're learning:**
- These reuse the exact shape of your existing `alerts.yml` (group → interval → rules,
  `for:` debounce, `severity` label, templated `summary`/`description`) so Alertmanager
  routing/grouping treats them identically — no Alertmanager change needed.
- `for: 3m`/`5m` debounces transient blips (a model reload, a scrape miss) so you don't get
  paged for noise — same discipline as your `ContainerDown` `for: 5m`.
- `GPUCountUnexpected` is the air-gapped operator's best friend: a silently dropped card
  (XID 79 "GPU has fallen off the bus") is otherwise invisible until a job fails.
- `increase(...[10m]) > 0` on the DBE **counter** detects *new* uncorrectable errors in a
  window — correct counter semantics, vs. raw value which only ever grows.

Your existing generic `PrometheusTargetDown` (`up == 0`) would *also* fire for the GPU job —
`GPUExporterDown` is the GPU-specific, more actionable version. Keep both; they don't
conflict.

---

## 8. VDI side — the Grafana dashboard

### 8.1 NEW file: `observability/grafana/dashboards/gpu-metrics.json`

Drop the JSON into the dashboards dir. Your provisioning (`provider.yml`,
`updateIntervalSeconds: 30`) **auto-loads any `*.json` here within 30s** — no Grafana
restart, no manual import. It uses datasource `uid: ekam-prometheus` (your provisioned
Prometheus), exactly like `host-metrics.json`.

> The full, ready-to-paste JSON is large. Below is the **panel plan** (what each panel shows
> and the exact PromQL), followed by the JSON skeleton you fill with these targets. I can
> generate the complete JSON file on request — but understanding each query is the point of
> this section, because these are the queries you'll reuse in alerts and ad-hoc debugging.

### 8.2 Panel plan — every panel, every query, why

Top row — **stat** panels (fleet at a glance):

| Panel | Type | PromQL | Unit | Notes |
| --- | --- | --- | --- | --- |
| GPUs Online | stat | `count(DCGM_FI_DEV_GPU_UTIL{job="dcgm"})` | none | Should read 6. Red if < 6. |
| Avg GPU Util | stat | `avg(DCGM_FI_DEV_GPU_UTIL{job="dcgm"})` | percent | Fleet-wide compute busy-ness. |
| Total Power Draw | stat | `sum(DCGM_FI_DEV_POWER_USAGE{job="dcgm"})` | watt | Sum across 6 cards. |
| Total VRAM Used | stat | `sum(DCGM_FI_DEV_FB_USED{job="dcgm"}) / 1024` | gbytes (GiB) | `/1024` converts MiB→GiB. |
| Max GPU Temp | stat | `max(DCGM_FI_DEV_GPU_TEMP{job="dcgm"})` | celsius | Hottest card. Threshold 85/90. |
| Total Energy (24h) | stat | `sum(increase(DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION{job="dcgm"}[24h])) / 3.6e9` | kwh | mJ→kWh: `/3.6e12`×1000; here `/3.6e9` gives kWh from mJ. |

Middle rows — **timeseries**, one line per GPU (`legendFormat: "GPU {{gpu}}"`):

| Panel | PromQL | Unit | Why it matters on H200 |
| --- | --- | --- | --- |
| GPU Utilization | `DCGM_FI_DEV_GPU_UTIL{job="dcgm"}` | percent | "A kernel was running." Coarse. |
| Tensor Core Active | `DCGM_FI_PROF_PIPE_TENSOR_ACTIVE{job="dcgm"} * 100` | percent | **Real** transformer FLOP utilization. Low here + high GPU-Util = you're bottlenecked elsewhere. |
| SM Active / Occupancy | `DCGM_FI_PROF_SM_ACTIVE{job="dcgm"} * 100` & `..._SM_OCCUPANCY..` | percent | How much of the chip is doing work. |
| HBM Bandwidth Active | `DCGM_FI_PROF_DRAM_ACTIVE{job="dcgm"} * 100` | percent | Memory-bound vs compute-bound diagnosis. |
| VRAM Used per GPU | `DCGM_FI_DEV_FB_USED{job="dcgm"} / 1024` | gbytes | Per-card model footprint. |
| VRAM % per GPU | `DCGM_FI_DEV_FB_USED / (FB_USED+FB_FREE) * 100` | percent | OOM headroom. |
| GPU Temp | `DCGM_FI_DEV_GPU_TEMP{job="dcgm"}` | celsius | Core temp. |
| HBM Temp | `DCGM_FI_DEV_MEMORY_TEMP{job="dcgm"}` | celsius | HBM3e runs hot; watch it. |
| Power Draw | `DCGM_FI_DEV_POWER_USAGE{job="dcgm"}` | watt | vs `DCGM_FI_DEV_POWER_MGMT_LIMIT` (overlay a line). |
| SM / Mem Clocks | `DCGM_FI_DEV_SM_CLOCK` & `DCGM_FI_DEV_MEM_CLOCK` | hertz (set `*1e6`) or `none` MHz | Drops = throttling. |
| PCIe Throughput | `rate(DCGM_FI_PROF_PCIE_TX_BYTES[1m])` & `..._RX_..` | Bps | Host↔GPU transfer; **counter → `rate()`**. |
| NVLink Throughput | `rate(DCGM_FI_PROF_NVLINK_TX_BYTES[1m])` & `..._RX_..` | Bps | Inter-GPU traffic for multi-GPU serving. |
| XID Errors | `DCGM_FI_DEV_XID_ERRORS{job="dcgm"}` | none | Should be flat 0. Any spike = investigate. |
| ECC SBE/DBE rate | `rate(DCGM_FI_DEV_ECC_SBE_VOL_TOTAL[5m])` etc. | none | Counter → `rate()`. |

**The two queries to internalize:**
- **Gauges** (util, temp, power, %): plot raw — `DCGM_FI_DEV_GPU_TEMP{job="dcgm"}`.
- **Counters** (bytes, energy, error totals): always wrap in `rate(...[window])` (per-second)
  or `increase(...[window])` (total over window). Plotting a raw counter gives a meaningless
  ever-rising line.

### 8.3 JSON skeleton (fill panels from §8.2)

Match `host-metrics.json` conventions exactly so it feels native:

```jsonc
{
  "id": null,
  "uid": "ekam-gpu-metrics",
  "title": "EKAM - GPU Metrics (H200)",
  "description": "DCGM Exporter: utilization, VRAM, temp, power, NVLink, ECC/XID for 6x H200",
  "tags": ["ekam", "gpu", "dcgm", "h200"],
  "timezone": "browser",
  "refresh": "10s",
  "schemaVersion": 38,
  "version": 1,
  "time": { "from": "now-1h", "to": "now" },
  "templating": {
    "list": [
      {
        "name": "gpu",
        "label": "GPU",
        "type": "query",
        "datasource": { "type": "prometheus", "uid": "ekam-prometheus" },
        "query": "label_values(DCGM_FI_DEV_GPU_UTIL{job=\"dcgm\"}, gpu)",
        "includeAll": true,
        "multi": true,
        "current": { "text": "All", "value": "$__all" }
      }
    ]
  },
  "panels": [
    {
      "id": 1,
      "title": "GPUs Online",
      "type": "stat",
      "gridPos": { "h": 4, "w": 4, "x": 0, "y": 0 },
      "datasource": { "type": "prometheus", "uid": "ekam-prometheus" },
      "fieldConfig": { "defaults": {
        "unit": "none",
        "thresholds": { "mode": "absolute", "steps": [
          { "color": "red", "value": null }, { "color": "green", "value": 6 } ] } } },
      "targets": [ { "datasource": { "type": "prometheus", "uid": "ekam-prometheus" },
        "expr": "count(DCGM_FI_DEV_GPU_UTIL{job=\"dcgm\"})", "refId": "A" } ]
    }
    // ... remaining panels from §8.2, incrementing id and gridPos.x/y ...
  ]
}
```

**Skeleton notes:**
- `uid: ekam-gpu-metrics` — stable UID; deep-links from alerts/runbooks won't break.
- `refresh: "10s"` — matches the 10s scrape; faster refresh than that just re-renders the
  same points.
- `templating.list[0]` — a `$gpu` dashboard variable populated by
  `label_values(... , gpu)`. Add `gpu=~"$gpu"` to each panel's selector (e.g.
  `DCGM_FI_DEV_GPU_TEMP{job="dcgm", gpu=~"$gpu"}`) so the dropdown filters to one card or
  "All". This is the one ergonomic upgrade over `host-metrics.json`, worth having with 6
  cards.
- Every panel repeats `datasource uid: ekam-prometheus` at both panel and target level —
  same as your existing dashboards; provisioning resolves it without manual datasource
  picking.

### 8.4 Make it appear

```bash
# On the VDI, after writing the JSON file:
docker exec grafana ls /var/lib/grafana/dashboards   # confirm gpu-metrics.json is mounted
# Wait up to 30s (provider.yml updateIntervalSeconds), then:
#   Grafana → Dashboards → "EKAM - GPU Metrics (H200)"
```

Because the dashboards dir is bind-mounted read-only and provisioned, the file you commit to
the repo *is* the dashboard — no clicking, no export/import drift. Edit JSON → it reloads.

---

## 9. (Optional) GPU host system metrics + log shipping

Two nice-to-haves once the core is working:

1. **Node-exporter on the GPU host** — to see the *host's* CPU/RAM/disk/network (not just the
   GPUs). Same air-gap pattern: save `prom/node-exporter:v1.8.2` (you already have it), load
   on GPU host, `docker run -p 9101:9100 ...`, add a `job_name: node-exporter-gpu` scrape in
   `prometheus.yml` pointing at `152.160.6.33:9101`. Tells you if the *box* is the bottleneck
   (e.g. CPU-bound tokenization starving the GPUs).

2. **GPU host logs → Loki** — run `promtail` on the GPU host tailing `journalctl`/`dmesg`
   (where XID errors and `Xid` kernel messages land) and push to your VDI Loki at
   `<VDI_IP>:3100`. Then you can correlate a Grafana XID-error spike with the exact dmesg
   line. Requires exposing Loki's `3100` to the GPU host (currently `expose`-only; you'd add
   a port mapping + firewall rule). **Flag if you want this — it's the only change that
   touches your VDI Loki exposure.**

Both are additive and don't disturb the §5–§8 core. Start without them.

---

## 10. Rollout checklist (do in this order)

- [ ] **§2** SSH GPU host: `nvidia-smi` shows 6 H200; `docker info` shows `nvidia` runtime.
- [ ] **§3** Pick + verify the exporter tag; record digest in the §3 table.
- [ ] **§4** Internet box: `pull-gpu-images.sh` → transfer tarball → GPU host: `load-gpu-images.sh`.
- [ ] **§5** GPU host: create `/opt/gpu-monitoring/{docker-compose.yml,custom-counters.csv}`;
      `docker compose up -d`; `curl localhost:9400/metrics` shows 6× per metric (incl. PROF_*).
- [ ] **§5.4** GPU host firewall: allow `9400` from the VDI IP only.
- [ ] **§6** VDI: add `dcgm` scrape job to `prometheus.yml`; `kill -HUP 1`; Targets → `dcgm` UP;
      `count(DCGM_FI_DEV_GPU_UTIL)` = 6.
- [ ] **§7** VDI: add `rules/gpu-alerts.yml`; reload; check Prometheus → Alerts lists them.
- [ ] **§8** VDI: add `grafana/dashboards/gpu-metrics.json`; wait 30s; open dashboard.
- [ ] **§9** (optional) node-exporter + log shipping.
- [ ] Run a real LLM job and watch `DCGM_FI_PROF_PIPE_TENSOR_ACTIVE` climb — proves the
      profiling path (and `SYS_ADMIN`) works end-to-end.

---

## 11. Troubleshooting cheat-sheet

| Symptom | Cause | Fix |
| --- | --- | --- |
| Target `dcgm` DOWN in Prometheus | Firewall / wrong IP / exporter not running | `curl 152.160.6.33:9400/metrics` from VDI host shell; check §5.4 firewall; `docker ps` on GPU host. |
| Metrics present but **all `DCGM_FI_PROF_*` missing** | `SYS_ADMIN` not granted | Add `cap_add: [SYS_ADMIN]` (§5.1) and recreate the container. |
| Exporter log: "Could not watch field X" | Field unsupported on this GPU/driver | Remove that line from `custom-counters.csv`, restart. |
| Only some GPUs show / count < 6 | A card fell off bus (XID 79) or driver issue | `nvidia-smi` on host; check dmesg for `Xid`; reseat/reboot. |
| Exporter won't start: "Failed to initialize NVML" | Toolkit/driver mismatch in container | Confirm `docker run --gpus all <img> nvidia-smi` works; check driver ≥ DCGM requirement (§2/§3). |
| Dashboard empty but target UP | Datasource UID mismatch | Panels must use `uid: ekam-prometheus` (your provisioned DS). |
| Counter panels rise forever as a ramp | Plotted a counter raw | Wrap in `rate(...[1m])` / `increase(...)` (§8.2). |

---

## 12. Files this plan creates / edits (summary)

**On the GPU host `152.160.6.33`:**
- `NEW /opt/gpu-monitoring/docker-compose.yml` — runs dcgm-exporter (§5.1)
- `NEW /opt/gpu-monitoring/custom-counters.csv` — metric selection (§5.2)
- firewall rule for port 9400 from VDI (§5.4)

**In this repo (VDI):**
- `NEW observability/scripts/pull-gpu-images.sh` (§4.1)
- `NEW observability/scripts/load-gpu-images.sh` (§4.2)
- `EDIT observability/prometheus/prometheus.yml` — add `dcgm` scrape job (§6.1)
- `NEW observability/prometheus/rules/gpu-alerts.yml` — GPU alerts (§7.1)
- `NEW observability/grafana/dashboards/gpu-metrics.json` — dashboard (§8)

**Untouched:** `docker-compose.yml` (VDI), Grafana provisioning, Alertmanager, Loki,
datasources — the design deliberately rides your existing rails so the blast radius is tiny.
