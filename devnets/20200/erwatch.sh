#!/usr/bin/env bash
# erwatch.sh: follow erigon n7 sync on 20200; restart on 3-min stall; compare hashes at the end.
cd ~/pq-devnet2
LOG=~/pq-devnet2/erwatch.log
q(){ curl -s -m5 -H 'Content-Type: application/json' -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":${3:-[]}}" 127.0.0.1:$1; }
bn(){ v=$(q $1 eth_blockNumber | grep -o '0x[0-9a-f]*'); echo $(( ${v:-0} )); }
last=0; since=$(date +%s); restarts=0
for i in $(seq 1 600); do
  e=$(bn 38107); n=$(bn 38101)
  echo "$(date +%T) erigon=$e n1=$n gap=$((n-e)) restarts=$restarts" >> $LOG
  if [ $e -gt 0 ] && [ $((n-e)) -le 3 ]; then echo "CAUGHT-UP $(date +%T)" >> $LOG; break; fi
  if [ "$e" != "$last" ]; then last=$e; since=$(date +%s); fi
  if [ $(( $(date +%s) - since )) -ge 180 ]; then
    echo "$(date +%T) STALL at $e -> restart" >> $LOG
    ./erigonnode.sh stop >/dev/null; while kill -0 $(cat n7-erigon/pid) 2>/dev/null; do sleep 1; done
    ERIGON_PEERS="1 2 3 4" ./erigonnode.sh start >/dev/null 2>&1
    restarts=$((restarts+1)); since=$(date +%s)
  fi
  sleep 30
done
e=$(bn 38107)
for b in 1351 2701 4470 5000 9000 10770 12000 15000 $((e-2)); do hx=$(printf 0x%x $b); a=$(q 38107 eth_getBlockByNumber "[\"$hx\",false]" | grep -o '"hash":"0x[0-9a-f]*' | cut -c9-26); c=$(q 38101 eth_getBlockByNumber "[\"$hx\",false]" | grep -o '"hash":"0x[0-9a-f]*' | cut -c9-26); [ -n "$a" ] && [ "$a" = "$c" ] && s=SAME || s=DIFF; echo "HASH $b $s erigon=$a n1=$c" >> $LOG; done
echo "PQ-deferrals=$(grep -c 'keys not seeded yet' n7-erigon/node.log) PQ-rejects=$(grep -c 'post-quantum QC rejected\|ECDSA QC in a post' n7-erigon/node.log) badblocks=$(grep -ci 'invalid block' n7-erigon/node.log)" >> $LOG
echo DONE >> $LOG
