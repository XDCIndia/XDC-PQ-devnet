#!/usr/bin/env bash
# watch.sh - drives and records the PQ devnet run: registers the PQ keys once the
# registry is deployed, logs milestones, and stops on stall / low disk / target.
# Output: ~/pq-devnet/watch.log
ROOT=~/pq-devnet
LOG=$ROOT/watch.log
TARGET=${TARGET:-4600}
REGISTRY=0x0000000000000000000000000000000000005051
rpc() { curl -s -m 5 -H 'Content-Type: application/json' -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":${3:-[]}}" "http://127.0.0.1:$((37100 + $1))"; }
height() { rpc "$1" eth_blockNumber | python3 -c "import json,sys;print(int(json.load(sys.stdin)['result'],16))" 2>/dev/null || echo -1; }
extra_len() { rpc 1 eth_getBlockByNumber "[\"$(printf '0x%x' "$1")\",false]" | python3 -c "import json,sys;print((len(json.load(sys.stdin)['result']['extraData'])-2)//2)" 2>/dev/null; }
say() { echo "$(date +%H:%M:%S) $*" | tee -a "$LOG"; }

registered=0; last_h=-1; stall=0; seen_reg=0; seen_v2=0; seen_pq=0
say "watcher start, target block $TARGET"
while true; do
  free_gb=$(df --output=avail -BG /mnt/c | tail -1 | tr -dc 0-9)
  if [ "${free_gb:-0}" -lt 3 ]; then say "C: below 3 GB (${free_gb} GB): stopping nodes"; "$ROOT/pqnet.sh" stop >>"$LOG"; exit 1; fi

  h=$(height 1)
  if [ "$h" = "$last_h" ]; then stall=$((stall + 1)); else stall=0; fi
  last_h=$h

  code=$(rpc 1 eth_getCode "[\"$REGISTRY\",\"latest\"]" | python3 -c "import json,sys;print((len(json.load(sys.stdin)['result'])-2)//2)" 2>/dev/null || echo 0)
  if [ "$seen_reg" = 0 ] && [ "${code:-0}" -gt 0 ]; then seen_reg=1; say "block $h: registry deployed at $REGISTRY ($code bytes)"; fi
  if [ "$seen_reg" = 1 ] && [ "$registered" = 0 ] && [ "$h" -ge 1810 ]; then
    say "registering 9 PQ keys"; "$ROOT/pqnet.sh" register >>"$LOG" 2>&1; registered=1
  fi
  if [ "$registered" = 1 ] && [ "$registered" != 2 ]; then
    n=0
    for i in $(seq 1 9); do
      a=$(python3 -c "import json;e=json.load(open('$HOME/pq-devnet/genesis.json'))['extraData'][66:-130];print(e[($i-1)*40:$i*40])")
      sel=f86420ec$(printf '%064s' "$a" | tr ' ' 0)
      len=$(rpc 1 eth_call "[{\"to\":\"$REGISTRY\",\"data\":\"0x$sel\"},\"latest\"]" | python3 -c "import json,sys;r=json.load(sys.stdin)['result'];print(int(r[66:130],16))" 2>/dev/null || echo 0)
      [ "${len:-0}" = 1312 ] && n=$((n + 1))
    done
    if [ "$n" = 9 ]; then say "block $h: all 9 PQ keys stored in the registry"; registered=2; fi
  fi
  if [ "$seen_v2" = 0 ] && [ "$h" -ge 2701 ]; then seen_v2=1; say "block $h: past V2 switch (2700); extraData at 2702 = $(extra_len 2702) B"; fi
  if [ "$h" -ge 3151 ] && [ "$seen_pq" = 0 ]; then
    seen_pq=1
    keys=$(grep -h "pqKeys" "$ROOT"/n1/XDC/*.log 2>/dev/null | head -1)
    say "block $h: past PQ gap block 3150"
  fi

  # Every ~5 min (and at the end): status line with QC size of the head block.
  if [ $((SECONDS % 300)) -lt 30 ] || [ "$h" -ge "$TARGET" ]; then
    hs=""; for i in $(seq 1 9); do hs="$hs $(height "$i")"; done
    say "heights:$hs  head extraData=$(extra_len "$h")B  C: ${free_gb}GB"
    grep -hE "ERROR|panic|PQ\]|post-quantum|dropping candidates" "$ROOT"/n*/node.log 2>/dev/null | grep -v "Looking for peers" | sort | uniq -c | sort -rn | head -5 | sed 's/^/    /' >>"$LOG"
  fi

  if [ "$stall" -ge 8 ]; then say "STALL: block $h unchanged for ~4 min"; exit 2; fi
  if [ "$h" -ge "$TARGET" ]; then say "reached target $TARGET"; exit 0; fi
  sleep 30
done
