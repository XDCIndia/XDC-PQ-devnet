#!/usr/bin/env bash
# Dora block explorer for an XDPoS (PQ) devnet.
#
#   ./explorer.sh install                       # fetch dora-explorer + xdpos-beacon
#   ./explorer.sh start --rpc http://127.0.0.1:38101,http://127.0.0.1:38102 \
#                       --genesis ../devnets/20200/genesis.json
#   ./explorer.sh status | logs | stop
#
# xdpos-beacon reads the XDC node's JSON-RPC (needs the XDPoS API, which every
# devnet script here enables) and serves the beacon-node API that dora reads.
#
#   XDC node(s) --RPC--> xdpos-beacon :5052 --beacon API--> dora :8090 (web UI)
#
# Env overrides: DORA_REPO (XDCIndia/dora), DORA_VERSION (latest release),
# DORA_REF (branch for --from-source, xdpos-pq-devnet), WORKDIR (./run),
# MIN_FREE_MB (2048).
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
DORA_REPO=${DORA_REPO:-XDCIndia/dora}
DORA_REF=${DORA_REF:-xdpos-pq-devnet}
WORKDIR=${WORKDIR:-$HERE/run}
BIN=$WORKDIR/bin
MIN_FREE_MB=${MIN_FREE_MB:-2048}

die() { echo "explorer: $*" >&2; exit 1; }
log() { echo "explorer: $*"; }

platform() {
  local os arch
  case "$(uname -s)" in Linux) os=linux ;; Darwin) os=darwin ;; *) die "unsupported OS $(uname -s)" ;; esac
  case "$(uname -m)" in x86_64|amd64) arch=amd64 ;; arm64|aarch64) arch=arm64 ;; *) die "unsupported arch $(uname -m)" ;; esac
  echo "${os}_${arch}"
}

# Refuse to start on a nearly full disk: dora's sqlite grows with the chain and
# a full disk has halted these devnets before.
guard_disk() {
  mkdir -p "$WORKDIR"
  local free_mb
  free_mb=$(df -Pm "$WORKDIR" | awk 'NR==2 {print $4}')
  [ "$free_mb" -ge "$MIN_FREE_MB" ] || die "only ${free_mb} MB free under $WORKDIR (need $MIN_FREE_MB; set MIN_FREE_MB to override)"
}

install_release() {
  local plat ver url tmp
  plat=$(platform)
  ver=${DORA_VERSION:-$(curl -fsSL "https://api.github.com/repos/$DORA_REPO/releases/latest" \
        | sed -n 's/.*"tag_name": *"v\{0,1\}\([^"]*\)".*/\1/p' | head -1)}
  [ -n "$ver" ] || die "no release found on $DORA_REPO (use: $0 install --from-source)"
  url="https://github.com/$DORA_REPO/releases/download/v$ver/dora_${ver}_${plat}.tar.gz"
  log "downloading $url"
  tmp=$(mktemp -d)
  curl -fL --progress-bar -o "$tmp/dora.tgz" "$url" || die "download failed: $url"
  mkdir -p "$BIN"
  tar -xzf "$tmp/dora.tgz" -C "$tmp"
  for b in dora-explorer xdpos-beacon; do
    f=$(find "$tmp" -type f -name "$b" | head -1)
    [ -n "$f" ] || die "release v$ver has no $b binary (it must be built from the $DORA_REF branch)"
    install -m 0755 "$f" "$BIN/$b"
  done
  rm -rf "$tmp"
  echo "$DORA_REPO v$ver $plat" > "$BIN/VERSION"
}

install_source() {
  command -v go >/dev/null || die "go not found (Go >= 1.25 needed)"
  command -v npm >/dev/null || die "npm not found (needed for dora's UI bundle)"
  local src=$WORKDIR/src/dora
  if [ -d "$src/.git" ]; then git -C "$src" fetch -q origin "$DORA_REF" && git -C "$src" checkout -q FETCH_HEAD
  else git clone -q --depth 1 -b "$DORA_REF" "https://github.com/$DORA_REPO.git" "$src"; fi
  (cd "$src" && make build-ui && make build)
  mkdir -p "$BIN"
  install -m 0755 "$src/bin/dora-explorer" "$src/bin/xdpos-beacon" "$BIN/"
  echo "$DORA_REPO $DORA_REF@$(git -C "$src" rev-parse --short HEAD) source" > "$BIN/VERSION"
  log "built from source; 'go clean -cache' frees the Go build cache (several GB)"
}

cmd_install() {
  guard_disk
  if [ "${1:-}" = "--from-source" ]; then install_source; else install_release; fi
  log "installed: $(cat "$BIN/VERSION")"
}

running() { [ -f "$WORKDIR/$1.pid" ] && kill -0 "$(cat "$WORKDIR/$1.pid")" 2>/dev/null; }

cmd_start() {
  local rpc="" genesis="" port=8090 beacon=127.0.0.1:5052 name="" names="" replay="" host=127.0.0.1
  while [ $# -gt 0 ]; do
    case "$1" in
      --rpc) rpc=$2; shift 2 ;;
      --genesis) genesis=$2; shift 2 ;;
      --port) port=$2; shift 2 ;;
      --host) host=$2; shift 2 ;;          # 0.0.0.0 to serve the UI on the LAN
      --beacon) beacon=$2; shift 2 ;;
      --name) name=$2; shift 2 ;;
      --names) names=$2; shift 2 ;;        # validator-names.yaml (index: "label")
      --replay-from) replay=$2; shift 2 ;;
      *) die "unknown option $1" ;;
    esac
  done
  [ -n "$rpc" ] || die "--rpc is required (comma separated for failover)"
  [ -x "$BIN/dora-explorer" ] && [ -x "$BIN/xdpos-beacon" ] || die "not installed: run '$0 install' first"
  running xdpos-beacon || running dora && die "already running ('$0 stop' first)"
  guard_disk

  local el=${rpc%%,*} chain
  chain=$(curl -fsS -m 5 -H 'content-type: application/json' \
      -d '{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}' "$el" \
      | sed -n 's/.*"result":"\(0x[0-9a-fA-F]*\)".*/\1/p') || true
  [ -n "$chain" ] || die "cannot reach $el (eth_chainId)"
  chain=$((chain))
  curl -fsS -m 5 -H 'content-type: application/json' \
      -d '{"jsonrpc":"2.0","id":1,"method":"XDPoS_getMasternodesByNumber","params":["latest"]}' "$el" \
      | grep -q '"result"' || die "$el does not serve the XDPoS RPC API (add XDPoS to --http-api)"
  [ -n "$name" ] || name="XDPoS devnet (chain $chain)"
  [ -n "$genesis" ] && genesis=$(cd "$(dirname "$genesis")" && pwd)/$(basename "$genesis")

  local args=(--rpc "$rpc" --listen "$beacon" --datadir "$WORKDIR/beacon-data")
  [ -n "$genesis" ] && args+=(--genesis "$genesis")
  [ -n "$replay" ] && args+=(--replay-from "$replay")
  nohup "$BIN/xdpos-beacon" "${args[@]}" > "$WORKDIR/xdpos-beacon.log" 2>&1 &
  echo $! > "$WORKDIR/xdpos-beacon.pid"
  log "xdpos-beacon pid $! -> http://$beacon (chain $chain)"
  for _ in $(seq 1 120); do curl -sf "http://$beacon/eth/v1/node/syncing" >/dev/null && break; sleep 1; done
  curl -sf "http://$beacon/eth/v1/node/syncing" >/dev/null || die "xdpos-beacon did not come up, see $WORKDIR/xdpos-beacon.log"

  local names_line=""
  [ -n "$names" ] && names_line="  validatorNamesYaml: \"$(cd "$(dirname "$names")" && pwd)/$(basename "$names")\""
  cat > "$WORKDIR/dora.yml" <<EOF
# generated by explorer.sh $(date -u +%FT%TZ)
logging:
  outputLevel: "info"
chain:
  displayName: "$name"
server:
  host: "$host"
  port: "$port"
frontend:
  enabled: true
  siteName: "Dora · XDPoS"
  siteSubtitle: "$name"
  showValidatorSummary: true
$names_line
beaconapi:
  endpoints:
    - name: "xdpos-beacon"
      url: "http://$beacon"
  localCacheSize: 100
executionapi:
  endpoints:
    - name: "xdc"
      url: "$el"
  logBatchSize: 1000
indexer:
  inMemoryEpochs: 32
  activityHistoryLength: 32
  disableSynchronizer: false
  syncEpochCooldown: 0
  maxParallelValidatorSetRequests: 2
# Keep SSZ on: dora's JSON block decoder fails on the adapter's blocks.
database:
  engine: "sqlite"
  sqlite:
    file: "$WORKDIR/dora-$chain.sqlite"
blockDb:
  engine: "none"
EOF
  nohup "$BIN/dora-explorer" -config "$WORKDIR/dora.yml" > "$WORKDIR/dora.log" 2>&1 &
  echo $! > "$WORKDIR/dora.pid"
  log "dora pid $! -> http://$host:$port"
}

cmd_stop() {
  for p in dora xdpos-beacon; do
    if running "$p"; then kill "$(cat "$WORKDIR/$p.pid")" && log "stopped $p"; fi
    rm -f "$WORKDIR/$p.pid"
  done
}

cmd_status() {
  for p in xdpos-beacon dora; do
    if running "$p"; then echo "$p: running (pid $(cat "$WORKDIR/$p.pid"))"; else echo "$p: stopped"; fi
  done
  [ -f "$BIN/VERSION" ] && echo "version: $(cat "$BIN/VERSION")"
  if running xdpos-beacon; then
    local beacon
    beacon=$(sed -n 's/.*url: "\(http[^"]*\)".*/\1/p' "$WORKDIR/dora.yml" | head -1)
    curl -s -m 3 "$beacon/eth/v1/node/syncing" && echo
  fi
  du -sh "$WORKDIR" 2>/dev/null | awk '{print "disk used: " $1}'
}

case "${1:-}" in
  install) shift; cmd_install "$@" ;;
  start) shift; cmd_start "$@" ;;
  stop) cmd_stop ;;
  restart) shift; cmd_stop; cmd_start "$@" ;;
  status) cmd_status ;;
  logs) tail -n 50 -f "$WORKDIR/xdpos-beacon.log" "$WORKDIR/dora.log" ;;
  *) sed -n '2,16p' "$0"; exit 1 ;;
esac
