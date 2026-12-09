#!/usr/bin/env bash
# gethnode.sh start|stop|restart : PQ-ported XDC geth (n6) on chain 20200.
# Seals (masternode, PQ key) once n6-geth/addr + pqkey.json exist (stake6.sh); follower otherwise.
ROOT=~/pq-devnet2; D=$ROOT/n6-geth; B=~/geth-pq/build/bin/geth
rpc() { curl -s -m 5 -H 'Content-Type: application/json' -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":${3:-[]}}" "http://127.0.0.1:$1"; }
case "$1" in
start)
  mkdir -p "$D"
  [ -d "$D/geth/chaindata" ] || $B init --datadir "$D" --state.scheme=hash "$ROOT/genesis.json" > "$D/init.log" 2>&1 || { tail -5 "$D/init.log"; exit 1; }
  grep -a -o 'hash=0x[0-9a-f]*\|hash=[0-9a-f.]*' "$D/init.log" | tail -1
  A=; [ -s "$D/addr" ] && [ -f "$D/pqkey.json" ] && A=$(cat "$D/addr")
  secret=$(sed -nE 's/^STATS_SECRET="([^"]+)".*/\1/p' ~/iwiml-20116/run.sh | head -1)
  e=$(rpc 38101 admin_nodeInfo | python3 -c "import json,sys,re;e=json.load(sys.stdin)['result']['enode'].split('?')[0];print(re.sub(r'@[^:]+:', '@127.0.0.1:', e))")
  setsid nohup $B --datadir "$D" --networkid 20200 --syncmode full --state.scheme=hash --gcmode archive \
    --port 38006 --nat extip:127.0.0.1 --nodiscover --maxpeers 12 --identity pqmix-n6-geth \
    --http --http.addr 127.0.0.1 --http.port 38106 --http.api eth,net,web3,admin,debug,XDPoS \
    --authrpc.port 38306 --bootnodes "$e" \
    ${secret:+--ethstats "pqmix-n6-geth:${secret}@stats.xdcindia.com:443"} \
    ${A:+--mine --miner.etherbase "$A" --unlock "$A" --password "$ROOT/password.txt" --pq.keyfile "$D/pqkey.json" --pq.password "$ROOT/password.txt"}     --verbosity 3 >> "$D/node.log" 2>&1 < /dev/null &
  echo $! > "$D/pid"; sleep 8
  for i in 1 2 3 4 5; do e=$(rpc $((38100+i)) admin_nodeInfo | python3 -c "import json,sys,re;e=json.load(sys.stdin)['result']['enode'].split('?')[0];print(re.sub(r'@[^:]+:', '@127.0.0.1:', e))"); rpc 38106 admin_addPeer "[\"$e\"]" >/dev/null; done
  sleep 3; echo "peers: $(rpc 38106 net_peerCount)";;
stop) kill "$(cat "$D/pid")" 2>/dev/null; echo stopped;;
restart) "$0" stop; while kill -0 "$(cat "$D/pid")" 2>/dev/null; do sleep 1; done; exec "$0" start;;
esac
