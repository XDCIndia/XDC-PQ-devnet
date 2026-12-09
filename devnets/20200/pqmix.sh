#!/usr/bin/env bash
# pqmix.sh - disposable 5-masternode MIXED-CLIENT XDPoS 2.0 network for testing
# post-quantum (ML-DSA-44) consensus signatures across clients:
#   n1-n4  XDPoSChain main + PQ   (~/XDPoSChain-pq, branch pq-design)  -> bin/XDC
#   n5     legacy oldxdc 2.7.1 + PQ port (~/OLDXDC-pq, branch pq-port)  -> OLD_BIN
# Quorum is 4 of 5, so n1-n4 alone keep the chain moving if n5 misbehaves.
# genesis.json is made once by gen-genesis.sh (puppeth, 5 signers) + the fork
# ladder both clients agree on (no fork past Cancun; see README in this dir).
#
#   ./pqmix.sh setup     node dirs + PQ keys from genesis.json  (wipes ~/pq-devnet2/n*)
#   ./pqmix.sh start     start the 9 nodes and mesh them
#   ./pqmix.sh register  register every PQ key in the registry (owner-signed txs)
#   ./pqmix.sh status    height, peers, QC size per node, registry state
#   ./pqmix.sh stop      stop all nodes
#
# Chain 20199. Derived from chain 20116's original genesis (same 9 signer keys)
# with a different chainId and timestamp, so it has a different genesis hash and
# never peers with 20116. Fork: V2 at 2700, PQConsensusBlock = 3150 (gap block),
# registry injected at 3150 - 2*900 = 1350, usable from Constantinople (1800):
# run register between 1800 and 3150. Block time 1 s.
set -uo pipefail

ROOT=~/pq-devnet2
BIN=~/pq-devnet/bin/XDC
OLD_BIN=~/OLDXDC-pq/build/bin/XDC
bin_of() { [ "$1" = 5 ] && echo "$OLD_BIN" || echo "$BIN"; }
SRC_GENESIS=$ROOT/genesis.json
SEATS=~/iwiml-20116/nodes/net20116
CHAIN_ID=20200
PQ_FORK=3150
N=5
P2P_BASE=38000
RPC_BASE=38100
PW=$ROOT/password.txt
REGISTRY=0x0000000000000000000000000000000000005051

rpc() { # rpc <node> <method> <params-json>
  curl -s -m 5 -H 'Content-Type: application/json' \
    -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":${3:-[]}}" \
    "http://127.0.0.1:$((RPC_BASE + $1))"
}
# Masternode i = i-th signer in the genesis extraData.
addr_of() { python3 -c "import json;e=json.load(open('$SRC_GENESIS'))['extraData'][66:-130];print('0x'+e[($1-1)*40:$1*40])"; }
# The 20116 seat whose keystore holds that address has its key in signer.key.
keyfile_of() {
  local a; a=$(addr_of "$1" | cut -c3- | tr 'A-F' 'a-f')
  for ks in "$SEATS"/*/keystore/UTC--*; do
    case "$(echo "$ks" | tr 'A-F' 'a-f')" in *"$a") echo "$(dirname "$(dirname "$ks")")/signer.key"; return;; esac
  done
}

guard_disk() {
  local free_gb
  free_gb=$(df --output=avail -BG /mnt/c | tail -1 | tr -dc 0-9)
  if [ "${free_gb:-0}" -lt 3 ]; then
    echo "C: has only ${free_gb} GB free (< 3 GB); refusing to continue" >&2
    exit 1
  fi
}

cmd_setup() {
  guard_disk
  pgrep -f "pq-devnet2/n" >/dev/null && { echo "nodes are running; ./pqmix.sh stop first" >&2; exit 1; }
  [ -f "$ROOT/genesis.json" ] || { echo "no $ROOT/genesis.json" >&2; exit 1; }
  rm -rf "$ROOT"/n[0-9]
  echo "pq-devnet" > "$PW"; chmod 600 "$PW"


  for i in $(seq 1 $N); do
    d=$ROOT/n$i; mkdir -p "$d"
    addr=$(addr_of $i)
    # Import the signer key (written briefly, mode 600, then removed).
    kf=$(keyfile_of "$i")
    [ -f "$kf" ] || { echo "no key file for $addr"; exit 1; }
    $(bin_of $i) account import --datadir "$d" --password "$PW" "$kf" >/dev/null 2>&1 || { echo "import failed for $addr"; exit 1; }
    $(bin_of $i) --datadir "$d" init "$ROOT/genesis.json" >"$d/init.log" 2>&1 || { echo "init n$i failed"; tail -5 "$d/init.log"; exit 1; }
    $BIN pqkey new --address "$addr" --out "$d/pqkey.json" --password "$PW" --lightkdf >/dev/null
    echo "n$i  $addr  ready"
  done
  grep -m1 -i "hash" "$ROOT/n1/init.log" || true
}

start_node() {
  local i=$1 bootnodes=${2:-}
  local d=$ROOT/n$i addr
  addr=$(addr_of $i)
  local args=(--datadir "$d" --networkid "$CHAIN_ID" --port $((P2P_BASE + i))
    --http --http-addr 127.0.0.1 --http-port $((RPC_BASE + i)) --http-api eth,net,web3,admin,XDPoS,debug,txpool
    --syncmode full --gcmode archive --nat extip:127.0.0.1 --nodiscover --maxpeers 12 --cache 64
    --unlock "$addr" --password "$PW" --mine --miner-etherbase "$addr"
    --pq.keyfile "$d/pqkey.json" --pq.password "$PW" --verbosity 3)
  [ -n "$bootnodes" ] && args+=(--bootnodes "$bootnodes")
  # oldxdc's miner targets 50,000,000 gas by default; the chain (and the PQ
  # build) runs at 42,000,000, and a V2 header that jumps straight to the
  # target is rejected ("invalid gas limit"), so n5 lost every V2 turn.
  [ "$i" = 5 ] && args+=(--miner-gaslimit 42000000)
  # SkyNet: https://skynet.xdcindia.com/stats?net=20199 (ETHSTATS=off to disable).
  if [ "${ETHSTATS:-on}" != off ]; then
    local secret
    secret=$(sed -nE 's/^STATS_SECRET="([^"]+)".*/\1/p' ~/iwiml-20116/run.sh | head -1)
    [ -n "$secret" ] && args+=(--ethstats "pqmix-n$i:${secret}@stats.xdcindia.com:443")
  fi
  nohup "$(bin_of $i)" "${args[@]}" >>"$d/node.log" 2>&1 &
  echo $! > "$d/pid"
}

cmd_start() {
  guard_disk
  # Start every node unpeered: XDC only enables staking at startup when the
  # node is not syncing. A node that sees a peer's block first counts as
  # syncing and stays off until block 900, which deadlocks a fresh chain.
  # Wait for a NEW "staking enabled" line: old ones from an earlier run of the
  # same datadir must not count (that let a restart mesh nodes that were still
  # deciding, so none of them staked and the chain stalled).
  local before=()
  for i in $(seq 1 $N); do before[$i]=$(grep -c "Enabled staking node" "$ROOT/n$i/node.log" 2>/dev/null; true); done
  for i in $(seq 1 $N); do start_node "$i"; done
  for i in $(seq 1 $N); do
    local ok=0
    for _ in $(seq 1 900); do
      [ "$(grep -c "Enabled staking node" "$ROOT/n$i/node.log" 2>/dev/null; true)" -gt "${before[$i]:-0}" ] && { ok=1; break; }
      sleep 1
    done
    [ "$ok" = 1 ] || { echo "n$i did not enable staking"; tail -5 "$ROOT/n$i/node.log"; }
  done
  # Full mesh.
  local enodes=()
  for i in $(seq 1 $N); do
    # The advertised host is the public IP, unreachable locally: dial loopback.
    enodes+=("$(rpc "$i" admin_nodeInfo | python3 -c "import json,sys,re;e=json.load(sys.stdin)['result']['enode'].split('?')[0];print(re.sub(r'@[^:]+:', '@127.0.0.1:', e))" 2>/dev/null)")
  done
  for i in $(seq 1 $N); do
    for e in "${enodes[@]}"; do [ -n "$e" ] && rpc "$i" admin_addPeer "[\"$e\"]" >/dev/null; done
  done
  cmd_status
}

# restart one node without touching the others (never restart the whole
# committee at once). It starts unpeered so staking can enable, then re-meshes.
cmd_restart() {
  local i=${1:?usage: restart <node>} before
  [ -f "$ROOT/n$i/pid" ] && kill "$(cat "$ROOT/n$i/pid")" 2>/dev/null
  for _ in $(seq 1 30); do kill -0 "$(cat "$ROOT/n$i/pid")" 2>/dev/null || break; sleep 1; done
  before=$(grep -c "Enabled staking node" "$ROOT/n$i/node.log" 2>/dev/null; true)
  start_node "$i"
  for _ in $(seq 1 300); do
    [ "$(grep -c "Enabled staking node" "$ROOT/n$i/node.log" 2>/dev/null; true)" -gt "${before:-0}" ] && break
    sleep 1
  done
  local e j
  for j in $(seq 1 $N); do
    [ "$j" = "$i" ] && continue
    e=$(rpc "$j" admin_nodeInfo | python3 -c "import json,sys,re;e=json.load(sys.stdin)['result']['enode'].split('?')[0];print(re.sub(r'@[^:]+:', '@127.0.0.1:', e))" 2>/dev/null)
    [ -n "$e" ] && rpc "$i" admin_addPeer "[\"$e\"]" >/dev/null
  done
  cmd_status
}

cmd_register() {
  guard_disk
  local owner gasprice
  owner=$(addr_of 1)
  gasprice=$(rpc 1 eth_gasPrice | python3 -c "import json,sys;print(json.load(sys.stdin)['result'])")
  for i in $(seq 1 $N); do
    local data
    data=$($BIN pqkey register-calldata --password "$PW" "$ROOT/n$i/pqkey.json" | awk '/^data:/{print $2}')
    rpc 1 eth_sendTransaction "[{\"from\":\"$owner\",\"to\":\"$REGISTRY\",\"gas\":\"0x3d0900\",\"gasPrice\":\"$gasprice\",\"data\":\"$data\"}]" \
      | python3 -c "import json,sys;r=json.load(sys.stdin);print('n$i register tx', r.get('result') or r.get('error'))"
  done
}

cmd_status() {
  printf '%-4s %-8s %-6s %-10s %s\n' node height peers extraData note
  for i in $(seq 1 $N); do
    local h p ex
    h=$(rpc "$i" eth_blockNumber | python3 -c "import json,sys;print(int(json.load(sys.stdin)['result'],16))" 2>/dev/null || echo down)
    p=$(rpc "$i" net_peerCount | python3 -c "import json,sys;print(int(json.load(sys.stdin)['result'],16))" 2>/dev/null || echo -)
    ex=$(rpc "$i" eth_getBlockByNumber '["latest",false]' | python3 -c "import json,sys;print((len(json.load(sys.stdin)['result']['extraData'])-2)//2)" 2>/dev/null || echo -)
    printf '%-4s %-8s %-6s %-10s\n' "n$i" "$h" "$p" "${ex}B"
  done
  local code
  code=$(rpc 1 eth_getCode "[\"$REGISTRY\",\"latest\"]" | python3 -c "import json,sys;print((len(json.load(sys.stdin)['result'])-2)//2)" 2>/dev/null)
  echo "registry code: ${code:-?} bytes   (PQ fork at gap block $PQ_FORK)"
  df -h /mnt/c | tail -1 | awk '{print "C: free " $4}'
}

cmd_stop() {
  for i in $(seq 1 $N); do
    [ -f "$ROOT/n$i/pid" ] && kill "$(cat "$ROOT/n$i/pid")" 2>/dev/null
  done
  sleep 3
  pgrep -f "pq-devnet2/n" >/dev/null && echo "some nodes still stopping" || echo "all stopped"
}

case "${1:-}" in
  setup) cmd_setup ;;
  start) cmd_start ;;
  register) cmd_register ;;
  status) cmd_status ;;
  stop) cmd_stop ;;
  restart) cmd_restart "${2:-}" ;;
  *) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
