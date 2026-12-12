# XDC-PQ-devnet

Post-quantum consensus for XDPoS 2.0: set up your own PQ devnet from a menu (pick the signature
scheme, your chain id and the genesis masternodes), add any XDC client to it as a masternode,
full, archive or RPC node, join networks run by others, and browse it in a block explorer.

## Quick start

```bash
curl -fsSL https://raw.githubusercontent.com/XDCIndia/XDC-PQ-devnet/main/install.sh | bash -s -- --up
```

This downloads the repo to `~/xdc-pq-devnet`, fetches Go if needed, builds the PQ XDC client from
the public [XinFinOrg/XDPoSChain](https://github.com/XinFinOrg/XDPoSChain) source plus
`clients/xdposchain-pq.patch`, and opens the guided setup (`./xpq new`). Every network gets your
own chain id and freshly generated keys (1 s blocks).
Needs git, curl and python3 on Linux or macOS.

**Windows** (PowerShell; runs everything inside WSL and installs git/curl/python3 there if needed):

```powershell
irm https://raw.githubusercontent.com/XDCIndia/XDC-PQ-devnet/main/install.ps1 | iex
# with options:
$env:XPQ_ARGS = "--up"; irm https://raw.githubusercontent.com/XDCIndia/XDC-PQ-devnet/main/install.ps1 | iex
```

Do not paste the `curl … | bash` line into PowerShell: there `curl` is an alias of
`Invoke-WebRequest`. Then run commands as `wsl -d Ubuntu -- bash -lc 'cd ~/xdc-pq-devnet && ./xpq status'`,
or open a Linux shell with `wsl -d Ubuntu`. No WSL yet? In an administrator PowerShell:
`wsl --install -d Ubuntu`, restart, open Ubuntu once, then run the installer.

Leave out `--up` to only install. Explorer: `./xpq explorer start` (http://127.0.0.1:8090). Until
[XDCIndia/dora](https://github.com/XDCIndia/dora) publishes release binaries it builds dora from
source, which also needs npm and a few GB of disk.

## Join chain 20200 as a follower

```bash
curl -fsSL https://raw.githubusercontent.com/XDCIndia/XDC-PQ-devnet/main/install.sh | bash -s -- --join 20200
```

This installs `xpq`, builds the PQ XDC client from public source, and starts an archive node that
syncs chain 20200 from genesis, checking every block and ML-DSA QC itself. Already installed?
`./xpq join --network 20200` (add `--role full` to prune old state, `--role rpc` to serve RPC/WS on
0.0.0.0). `./xpq status` shows the height; `eth_syncing` turns false at the tip.

The 20200 bootnodes are reachable only over the operator's Tailscale network today. `xpq join` checks
that first and tells you to ask for access if none answers.

**Your own client.** Any client that follows the rules in `docs/` can join. In `./xpq new` pick
"Join an existing network", then "My own client", and give its binary and start arguments; or:

```bash
./xpq join --network 20200 --client custom --bin /path/to/myclient \
  --args '--datadir {datadir} --networkid {chainid} --port {p2p} --bootnodes {bootnodes} --http --http.port {rpc} --http.api eth,net,web3,admin' \
  --init 'init --datadir {datadir} {genesis}'
```

Placeholders: `{datadir} {chainid} {p2p} {rpc} {ws} {authrpc} {genesis} {bootnodes} {nat} {name}`
(one argument per word; a flag whose `{bootnodes}` is empty is dropped). The client's JSON-RPC must
answer `eth_blockNumber` on `{rpc}`; `admin_nodeInfo` / `admin_addPeer` are used when present. xpq
then starts, stops, restarts and reports it like the built-in clients. A custom client joins as a
full, archive or rpc node (xpq cannot stake or key an unknown client).

## Commands

```bash
cd ~/xdc-pq-devnet

./xpq new                                            # guided setup (arrow keys + Enter), see below
./xpq up --chain-id 7777 [--masternodes 4] [--scheme mldsa] [--explorer]   # the same without menus
./xpq status                                        # height, peers, head, QC type (V1 / ECDSA / PQ) per node
./xpq add --client geth   --role full               # add a node of any client, any role...
./xpq add --client oldxdc --role masternode         # ...a masternode is staked + its PQ key registered for you
./xpq add --client erigon --role archive --count 2
./xpq join --network 20200                          # follow a network that runs elsewhere (xdc archive node)
./xpq join --genesis g.json --bootnodes enode://...@host:port --client geth --role masternode
./xpq stake <node> --rpc URL --from ADDR            # fund a joined masternode from an unlocked account
./xpq explorer start | stop | status                # dora block explorer for the network
./xpq logs <node>     ./xpq stop|start|restart [node]
./xpq down                                          # stop everything, keep data (./xpq start resumes)
./xpq reset                                         # delete the network
./xpq build <xdc|oldxdc|geth|erigon>                # build a client from its patch
./xpq up --chain-id 7777 --pq-tx-block 1            # also turn on post-quantum accounts (see below)
./xpq pq new alice; ./xpq pq fund alice 100         # PQ account, funded from an ECDSA account
./xpq pq send alice --to 0x… --value 1              # PQ transaction (ML-DSA-44, type 0x50)
./xpq pq verify                                     # PQ verify precompile, valid and tampered input
./xpq tools spam [--tps 20 --count 600]             # load test with ethPandaOps spamoor
./xpq tools snoop start [node]                      # ethPandaOps rpc-snooper: logging RPC proxy on :41200
./xpq help <command>                                # flags of a command
```

### Guided setup (`./xpq new`)

```
     What do you want to do?   Create a new network | Join an existing network
                               (join: network -> client, incl. "My own client" -> role -> join)
1/5  Consensus signatures      ML-DSA-44 | FN-DSA-512 | SLH-DSA-128s | ECDSA only
2/5  Chain ID                  your own network id
3/5  Genesis masternodes       default 4 (tolerates one node down), max 18
4/5  Client for them           xdc | oldxdc | geth
5/5  Add more nodes?           client (xdc, oldxdc, geth, erigon, your own) + role + count, as often as you like
     Block explorer?           then a summary and Launch
```

Run it again on a running network to add nodes. The plan is saved as `.xpq/last-plan.sh`, the same
network as plain `xpq up` / `xpq add` commands. Without a terminal the menus become numbered prompts.

| Role | What it runs |
|---|---|
| `masternode` | new account (+ PQ key); n1 stakes it and registers the key in the background, it joins the committee at a coming epoch switch |
| `full` | verifies every block, prunes old state |
| `archive` | keeps all state (the old `follower`, still accepted) |
| `rpc` | archive with JSON-RPC and WebSocket on 0.0.0.0 (WS port 41800+k); devnets only |

| Scheme | `--scheme` | Clients |
|---|---|---|
| ML-DSA-44 (FIPS 204) | `mldsa` (default) | all |
| FN-DSA-512 (Falcon) | `fndsa` | xdc built with `-tags fndsa`, as `.xpq/bin/xdc-fndsa` or `XPQ_XDC_FNDSA_BIN` |
| SLH-DSA-128s (FIPS 205) | `slhdsa` | xdc built with `-tags slhdsa` (`xdc-slhdsa`); signing takes ~0.6 s native, too slow under emulation |
| ECDSA only | `ecdsa` | all; no PQ fork, no key registry |

The FN-DSA and SLH-DSA builds are not in `clients/xdposchain-pq.patch` yet, so the menu shows them
greyed out until such a binary is present.

| Client | `--client` | Roles | Built from |
|---|---|---|---|
| XDPoSChain (PQ) | `xdc` | masternode, full, archive, rpc | public: XinFinOrg/XDPoSChain + patch, `./xpq build xdc` |
| legacy XDC 2.x (PQ) | `oldxdc` | masternode, full, archive, rpc | XDCIndia/OLDXDC (private) + patch |
| XDC geth (PQ) | `geth` | masternode, full, archive, rpc | XDCIndia/go-ethereum (private) + patch |
| XDC erigon (PQ) | `erigon` | full, archive, rpc | XDCIndia/erigon-xdc (private) + patch |
| Your own client | `custom` | full, archive, rpc | any binary: `--bin` + `--args` template (see "Your own client") |

For a client you cannot build, pass a binary: `--bin /path/to/geth`, or set `XPQ_GETH_BIN`
(`XPQ_OLDXDC_BIN`, `XPQ_ERIGON_BIN`, `XPQ_XDC_BIN`).

### What happens on the local network

| Block | Event |
|---|---|
| 0 | N genesis masternodes with fresh keys (`.xpq/net/keys`, never committed); n1 owns them and funds later stakes |
| 1350 | PQ key registry contract injected at `0x…5051` |
| ~1810 | `xpq` registers every masternode's ML-DSA key (automatic) |
| 2700 | XDPoS V2 (HotStuff-style QCs, ECDSA) |
| 3150 | PQ fork: from the next epoch every vote, timeout, QC and TC is ML-DSA-44 (QCs ≈ n × 2,420 B + signer bitmap) |
| optional `XDPoS.pqTxBlock` | PQ accounts: PQ transactions (type 0x50) and verify precompiles (`xpq up --pq-tx-block N`) |
| optional `XDPoS.pqQCPruneBlock` | QC signature pruning: from here headers carry `SigRoot` and the block hash leaves out QC signatures (see below) |

A masternode added with `xpq add --role masternode` is proposed with the minimum stake by the
genesis owner (n1), registers its PQ key, restarts sealing, and enters the committee at a coming
epoch switch. Before ~block 1810 staking waits for the registry (in the background; log
`.xpq/net/nodes/<node>/stake.log`; `--wait` stakes in the foreground). On an ECDSA network it stakes
right away and no PQ key is registered.

### Post-quantum accounts (transactions and precompiles)

With `--pq-tx-block N` (genesis `XDPoS.pqTxBlock`) the chain also accepts **PQ transactions** (type
0x50, signed with ML-DSA-44) from **PQ addresses** (`keccak256("XDC-PQ-ADDRESS" ‖ pk)[12:]`, which no
ECDSA key controls), and offers **verify precompiles** to contracts: ML-DSA-44 at `0x…0120`, ML-DSA-65
at `0x…0113` and SLH-DSA-SHA2-128s at `0x…0115` (the last two in the Bor / xOne format). A PQ transfer
costs 93,000 gas. Spec: [docs/pq-accounts-spec.md](docs/pq-accounts-spec.md). Implemented in the xdc
client; other clients do not have it yet and split at the first PQ transaction.

### QC signature pruning (experimental)

ML-DSA QCs make headers big: with 4 signers each block carries ~9.7 KB of signatures (~8.4 KB per
block of chain data on 20250), and at 73 masternodes a QC would be ~177 KB. From the fork
`XDPoS.pqQCPruneBlock` on, every PQ QC also carries `SigRoot = rlpHash(signatures)`, and the block hash,
the V2 seal hash and the reward-file names are computed with the signature list emptied. A node run
with `--pq.qcprune` can then drop QC signatures older than `--pq.qcprune.retain` blocks (default
3 epochs, at least 2) without changing any hash; `verifyQC` checks `SigRoot` and refuses a QC whose
signatures were pruned (`ErrQCSigsPruned`). Blocks before the fork keep their signatures: their hash
covers them.

Turn it on for a running network (all nodes need the patched client before the fork block):

```bash
./xpq down
python3 - <<'EOF'
import json; p=".xpq/net/genesis.json"; g=json.load(open(p))
g["config"]["XDPoS"]["pqQCPruneBlock"] = 16200      # a block well above the current head
json.dump(g, open(p, "w"), indent=1)
EOF
for d in .xpq/net/nodes/*; do .xpq/bin/xdc --datadir $d init .xpq/net/genesis.json; done   # keeps the chain
echo 'EXTRA_ARGS="--pq.qcprune --pq.qcprune.retain 1800"' >> .xpq/net/nodes/n2/node.env   # per pruning node
./xpq start
```

Keep at least one node without `--pq.qcprune` (an archive): a pruned node cannot serve full headers
to a node syncing from block 0. Not audited yet: bad-block and fetcher caches keyed by hash (a block
with tampered signatures has a valid block's hash; the `SigRoot` check rejects it). Running on chain
20250 since 2026-12-10, fork at 16200; n1 archive, n2-n5 pruning.

### Joining a network

`xpq join --network <id>` reads `networks/<id>/network.json` (genesis + bootnodes). Network operators:
add a `network.json` with at least one reachable bootnode enode. Use `--public-ip` on a node that
others must dial, and open only its P2P port. Never expose RPC ports.

## How PQ consensus works

Votes, timeouts, QCs and TCs are signed with ML-DSA-44 (cloudflare/circl) from a PQ fork block onward.
ML-DSA has no public-key recovery, so QCs/TCs carry a signer bitmap and each masternode registers its
PQ public key (with proof of possession) in an on-chain registry at `0x…5051`, injected at the gap
block two epochs before the fork. Full design: [docs/pq-consensus-design.md](docs/pq-consensus-design.md).

## Layout

| Path | What |
|---|---|
| `install.sh`, `xpq`, `lib/` | Installer and the devnet tool |
| `networks/template/` | Fork ladder for new networks; `xpq` writes the chain id, signers and validator contract storage |
| `networks/<id>/network.json` | Networks you can `xpq join` |
| `explorer/` | dora explorer for XDPoS via [XDCIndia/dora](https://github.com/XDCIndia/dora) (`xpq explorer`) |
| `docs/ethpandaops-tools.md` | Which ethPandaOps tools work on XDPoS, `xpq tools`, first load-test numbers |
| `docs/pq-consensus-design.md` | Design doc (§14 lists where the code departs from it) |
| `clients/xdposchain-pq.patch` | XinFinOrg/XDPoSChain, base 03a7b9fcc. Includes the miner coinbase fix, PQ accounts and QC signature pruning |
| `clients/oldxdc-pq.patch` | Legacy XDC 2.x (base 0648a96). Reads genesis `tip*` fork fields; needs `godebug randseednop=0` |
| `clients/geth-pq.patch` | XDCIndia/go-ethereum 58b2b042b (1.17.10-xdc.21) |
| `clients/erigon-pq.patch` | XDCIndia/erigon-xdc 81fd8a2 |
| `devnets/20199/`, `devnets/20200/` | Scripts of the original research devnets (machine-specific; use `xpq` instead) |

Each patch starts with its base commit; `xpq build` applies it for you.

## Notes and known traps

Fixed (2026-12-12):
- Genesis masternodes start peered. The old "start unpeered, wait for staking, then mesh" step is gone:
  xdc and oldxdc start staking on a peered start, on a restart while behind, and with `--bootnodes` (tested).
- oldxdc keeps the parent block's gas limit unless `--miner-gaslimit` is given (`clients/oldxdc-pq.patch`).
  Its old 50M default made every one of its turns fail on a 42M chain. Rebuild oldxdc to get it.
- Ports: each node takes the first free port slot (P2P `XPQ_PORT_BASE`+k, RPC +100+k, WS +800+k, k < 40)
  and `xpq` names the port when something else holds it. oldxdc's default WebSocket on 0.0.0.0:8546 no
  longer stops a second oldxdc node from starting.
- Logs: a log keeper trims any `node.log` over 200 MB to its last 20 MB (`node.log.1`) every 5 minutes
  (`XPQ_LOG_MAX_MB`, `XPQ_LOG_KEEP_MB`). Full disks from logs halted our devnets twice.

Still open:
- erigon runs with `--snap.stop` (recsplit collision loop on XDC transaction segments) and cannot be a masternode.
- Restart nodes one at a time; a whole-committee cold restart can halt a geth-majority network (geth #2111).
- `xpq` refuses to start below 3 GB free disk (`XPQ_MIN_FREE_MB`): a full disk halts the chain.
- Data lives in `.xpq/` (`XPQ_HOME`).
