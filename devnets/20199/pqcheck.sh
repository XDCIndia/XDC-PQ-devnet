#!/usr/bin/env bash
# pqcheck.sh - what the PQ fork changed on chain 20199. Read-only.
cd ~/pq-devnet
rpc() { curl -s -m 5 -H 'Content-Type: application/json' -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":${3:-[]}}" "http://127.0.0.1:$((37100 + $1))"; }
blk() { rpc 1 eth_getBlockByNumber "[\"$(printf 0x%x $1)\",false]"; }
h=$(rpc 1 eth_blockNumber | python3 -c "import json,sys;print(int(json.load(sys.stdin)['result'],16))")
echo "head $h  ($(date -u +%T) UTC)"
echo "-- extraData bytes (QC) and block time"
for n in 2699 2702 3000 3149 3150 3151 3152 3160 3599 3600 3601 3602 3700 $((h-1)); do
  [ "$n" -le "$h" ] || continue
  blk $n | python3 -c "
import json,sys
r=json.load(sys.stdin)['result']
p=json.loads(sys.stdin.read() or 'null') if False else None
print('  #%-5d extra=%6dB ts=%d' % ($n,(len(r['extraData'])-2)//2,int(r['timestamp'],16)))"
done
echo "-- masternodes"
for n in 2700 3150 3600 $h; do
  [ "$n" -le "$h" ] || continue
  rpc 1 XDPoS_getMasternodesByNumber "[\"$(printf 0x%x $n)\"]" | python3 -c "
import json,sys
r=json.load(sys.stdin).get('result') or {}
print('  @%-5d masternodes=%s penalty=%s standby=%s' % ($n,len(r.get('Masternodes') or []),len(r.get('Penalty') or []),len(r.get('Standbynodes') or [])))" 2>/dev/null
done
echo "-- avg block time last 100"
if [ "$h" -gt 100 ]; then
  a=$(blk $((h-100)) | python3 -c "import json,sys;print(int(json.load(sys.stdin)['result']['timestamp'],16))")
  b=$(blk $h | python3 -c "import json,sys;print(int(json.load(sys.stdin)['result']['timestamp'],16))")
  echo "  $(python3 -c "print(round(($b-$a)/100,2))") s"
fi
echo "-- hash agreement at head-3"
n=$((h-3)); for i in 1 2 3 4 5 6 7 8 9; do echo -n "$(rpc $i eth_getBlockByNumber "[\"$(printf 0x%x $n)\",false]" | python3 -c "import json,sys;print(json.load(sys.stdin)['result']['hash'][:10])" 2>/dev/null) "; done | tr ' ' '\n' | sort | uniq -c
echo "-- PQ warnings / errors (all nodes)"
grep -hoE "\[(ReadPQKeys|buildPQCert|calcMasternodes|verifyPQMessage)\][^=]*|invalid merkle root|errPQ[A-Za-z]*|PQ signature[^=]*" n*/node.log | sort | uniq -c | sort -rn | head
