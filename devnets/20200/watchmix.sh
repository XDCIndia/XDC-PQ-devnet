#!/usr/bin/env bash
# watchmix.sh - register PQ keys at h>=1810, then log progress every 60 s until TARGET.
cd ~/pq-devnet2
TARGET=${TARGET:-4600}
rpc() { curl -s -m 5 -H 'Content-Type: application/json' -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":${3:-[]}}" "http://127.0.0.1:$((38100 + $1))"; }
h_of() { rpc "$1" eth_blockNumber | python3 -c "import json,sys;print(int(json.load(sys.stdin)['result'],16))" 2>/dev/null || echo -1; }
registered=0
while :; do
  hs=""; for i in 1 2 3 4 5; do hs="$hs n$i=$(h_of $i)"; done
  h=$(h_of 1)
  echo "$(date -u +%H:%M:%S)$hs"
  if [ "$registered" = 0 ] && [ "$h" -ge 1810 ] && [ "$h" -lt 3150 ]; then
    echo "== registering at $h"; ./pqmix.sh register | tee reg-out.txt; registered=1
  fi
  [ "$h" -ge "$TARGET" ] && { echo "== reached $TARGET"; break; }
  sleep 60
done
