#!/usr/bin/env bash
# erigonnode.sh start|stop|restart : XDC erigon (n7) on chain 20200. Follower.
ROOT=~/pq-devnet2; D=$ROOT/n7-erigon; B=${ERIGON_BIN:-~/erigon-pq/build/bin/erigon}
rpc() { curl -s -m 5 -H 'Content-Type: application/json' -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":${3:-[]}}" "http://127.0.0.1:$1"; }
enode() { rpc $1 admin_nodeInfo | python3 -c "import json,sys,re;e=json.load(sys.stdin)['result']['enode'].split('?')[0];print(re.sub(r'@[^:]+:', '@127.0.0.1:', e))"; }
case "$1" in
start)
  mkdir -p "$D"
  sp=$(for i in ${ERIGON_PEERS:-1 2 3 4 5 6}; do enode $((38100+i)); done | paste -sd,)
  secret=$(sed -nE 's/^STATS_SECRET="([^"]+)".*/\1/p' ~/iwiml-20116/run.sh | head -1)
  GOMEMLIMIT=${ERIGON_GOMEMLIMIT:-1500MiB} setsid nohup $B --datadir "$D" --chain "$ROOT/genesis.json" --networkid 20200 \
    --port 38007 --p2p.allowed-ports 38007,38008,38009,38010,38011 --nat extip:127.0.0.1 --nodiscover --maxpeers 12 \
    --staticpeers "$sp" --identity pqmix-n7-erigon \
    --http --http.addr 127.0.0.1 --http.port 38107 --http.api eth,net,web3,admin,debug,XDPoS,erigon \
    --authrpc.port 38307 --torrent.port 38407 --private.api.addr 127.0.0.1:38507 --mcp.disable \
    --no-downloader --prune.mode archive --batchSize ${ERIGON_BATCH:-128M} --miner.gaslimit 42000000 \
    ${secret:+--ethstats "pqmix-n7-erigon:${secret}@stats.xdcindia.com:443"} \
    ${ERIGON_EXTRA} --verbosity ${ERIGON_VERBOSITY:-3} >> "$D/node.log" 2>&1 < /dev/null &
  echo $! > "$D/pid"; sleep 15; echo "pid $(cat $D/pid) head=$(rpc 38107 eth_blockNumber)";;
stop) kill "$(cat "$D/pid")" 2>/dev/null; echo stopped;;
restart) "$0" stop; while kill -0 "$(cat "$D/pid")" 2>/dev/null; do sleep 1; done; exec "$0" start;;
esac
