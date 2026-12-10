# XDC-PQ-devnet

Post-quantum (ML-DSA) consensus for XDPoS 2.0: run a PQ devnet on your machine in one command,
add any XDC client to it as a follower or masternode, join networks run by others, and browse it
in a block explorer.

## Quick start

```bash
curl -fsSL https://raw.githubusercontent.com/XDCIndia/XDC-PQ-devnet/main/install.sh | bash -s -- --up
```

This downloads the repo to `~/xdc-pq-devnet`, fetches Go if needed, builds the PQ XDC client from
the public [XinFinOrg/XDPoSChain](https://github.com/XinFinOrg/XDPoSChain) source plus
`clients/xdposchain-pq.patch`, and starts a 5-masternode network (chain 20250, 1 s blocks).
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

## Commands

```bash
cd ~/xdc-pq-devnet

./xpq up [--masternodes 3..5] [--explorer]          # start a fresh local PQ network
./xpq status                                        # height, peers, head, QC type (V1 / ECDSA / ML-DSA) per node
./xpq add --client geth   --role follower           # add a node of any client...
./xpq add --client oldxdc --role masternode         # ...a masternode is staked + its PQ key registered for you
./xpq add --client erigon --role follower --count 2
./xpq join --network 20200 --client xdc             # join a network that runs elsewhere
./xpq join --genesis g.json --bootnodes enode://...@host:port --client geth --role masternode
./xpq stake <node> --rpc URL --from ADDR            # fund a joined masternode from an unlocked account
./xpq explorer start | stop | status                # dora block explorer for the network
./xpq logs <node>     ./xpq stop|start|restart [node]
./xpq down                                          # stop everything, keep data (./xpq start resumes)
./xpq reset                                         # delete the network
./xpq build <xdc|oldxdc|geth|erigon>                # build a client from its patch
./xpq up --pq-tx-block 1                            # also turn on post-quantum accounts (see below)
./xpq pq new alice; ./xpq pq fund alice 100         # PQ account, funded from an ECDSA account
./xpq pq send alice --to 0x… --value 1              # PQ transaction (ML-DSA-44, type 0x50)
./xpq pq verify                                     # PQ verify precompile, valid and tampered input
./xpq tools spam [--tps 20 --count 600]             # load test with ethPandaOps spamoor
./xpq tools snoop start [node]                      # ethPandaOps rpc-snooper: logging RPC proxy on :41200
./xpq help <command>                                # flags of a command
```

| Client | `--client` | Roles | Built from |
|---|---|---|---|
| XDPoSChain (PQ) | `xdc` | masternode, follower | public: XinFinOrg/XDPoSChain + patch, `./xpq build xdc` |
| legacy XDC 2.x (PQ) | `oldxdc` | masternode, follower | XDCIndia/OLDXDC (private) + patch |
| XDC geth (PQ) | `geth` | masternode, follower | XDCIndia/go-ethereum (private) + patch |
| XDC erigon (PQ) | `erigon` | follower | XDCIndia/erigon-xdc (private) + patch |

For a client you cannot build, pass a binary: `--bin /path/to/geth`, or set `XPQ_GETH_BIN`
(`XPQ_OLDXDC_BIN`, `XPQ_ERIGON_BIN`, `XPQ_XDC_BIN`).

### What happens on the local network

| Block | Event |
|---|---|
| 0 | 5 genesis masternodes (devnet-only keys in `networks/local/keys`, public on purpose) |
| 1350 | PQ key registry contract injected at `0x…5051` |
| ~1810 | `xpq` registers every masternode's ML-DSA key (automatic) |
| 2700 | XDPoS V2 (HotStuff-style QCs, ECDSA) |
| 3150 | PQ fork: from the next epoch every vote, timeout, QC and TC is ML-DSA-44 (QCs ≈ n × 2,420 B + signer bitmap) |

A masternode added with `xpq add --role masternode` is proposed with the minimum stake by the
genesis owner (n1), registers its PQ key, restarts sealing, and enters the committee at a coming
epoch switch. Before ~block 1810 the command waits for the registry.

### Post-quantum accounts (transactions and precompiles)

With `--pq-tx-block N` (genesis `XDPoS.pqTxBlock`) the chain also accepts **PQ transactions** (type
0x50, signed with ML-DSA-44) from **PQ addresses** (`keccak256("XDC-PQ-ADDRESS" ‖ pk)[12:]`, which no
ECDSA key controls), and offers **verify precompiles** to contracts: ML-DSA-44 at `0x…0120`, ML-DSA-65
at `0x…0113` and SLH-DSA-SHA2-128s at `0x…0115` (the last two in the Bor / xOne format). A PQ transfer
costs 93,000 gas. Spec: [docs/pq-accounts-spec.md](docs/pq-accounts-spec.md). Implemented in the xdc
client; other clients do not have it yet and split at the first PQ transaction.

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
| `networks/local/` | Quickstart network: genesis (chain 20250) + devnet-only keys |
| `networks/<id>/network.json` | Networks you can `xpq join` |
| `explorer/` | dora explorer for XDPoS via [XDCIndia/dora](https://github.com/XDCIndia/dora) (`xpq explorer`) |
| `docs/ethpandaops-tools.md` | Which ethPandaOps tools work on XDPoS, `xpq tools`, first load-test numbers |
| `docs/pq-consensus-design.md` | Design doc (§14 lists where the code departs from it) |
| `clients/xdposchain-pq.patch` | XinFinOrg/XDPoSChain, base 03a7b9fcc. Includes the miner coinbase fix |
| `clients/oldxdc-pq.patch` | Legacy XDC 2.x (base 0648a96). Reads genesis `tip*` fork fields; needs `godebug randseednop=0` |
| `clients/geth-pq.patch` | XDCIndia/go-ethereum 58b2b042b (1.17.10-xdc.21) |
| `clients/erigon-pq.patch` | XDCIndia/erigon-xdc 81fd8a2 |
| `devnets/20199/`, `devnets/20200/` | Scripts of the original research devnets (machine-specific; use `xpq` instead) |

Each patch starts with its base commit; `xpq build` applies it for you.

## Notes and known traps (handled by xpq)

- Genesis masternodes start unpeered until staking is enabled, then mesh (XDC enables staking only when not syncing).
- oldxdc gets `--miner-gaslimit 42000000` (its 50M default makes every one of its turns fail).
- erigon runs with `--snap.stop` (recsplit collision loop on XDC transaction segments) and as follower only.
- Restart nodes one at a time; a whole-committee cold restart can halt a geth-majority network.
- `xpq` refuses to start below 3 GB free disk (`XPQ_MIN_FREE_MB`): a full disk halts the chain.
- Ports: node k uses P2P 41000+k and RPC 41100+k (`XPQ_PORT_BASE`). Data lives in `.xpq/` (`XPQ_HOME`).
