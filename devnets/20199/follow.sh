# follow.sh <client> <slot>  - non-PQ follower on chain 20199
c=$1; s=$2
ROOT=~/pq-devnet
D=$ROOT/f-$c
mkdir -p "$D"
enode=$(curl -s -m5 -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"admin_nodeInfo","params":[]}' http://127.0.0.1:37101 | python3 -c "import json,sys,re;e=json.load(sys.stdin)['result']['enode'].split('?')[0];print(re.sub(r'@[^:]+:', '@127.0.0.1:', e))")
b=$((37200 + s*10))
nohup ~/iwiml-20116/join.sh --genesis $ROOT/genesis.json --client $c --datadir "$D" \
  --chainid 20199 --port $b --rpcport $((b+1)) --wsport $((b+2)) --authrpc-port $((b+3)) \
  --torrent-port $((b+4)) --mcp-port $((b+5)) --privapi 127.0.0.1:$((b+6)) \
  --bootnodes "$enode" --name pqtest-f-$c --no-ethstats --syncmode full \
  > "$D.log" 2>&1 < /dev/null &
echo $! > "$D.pid"
echo "$c rpc=$((b+1)) pid=$(cat $D.pid)"
