# ethPandaOps tools on the PQ devnet

[ethPandaOps](https://ethpandaops.io/docs/tooling/overview/) maintains the test tooling for Ethereum
devnets. Most of it reads the **beacon-chain API**, which XDPoS does not have. Only the tools that use
plain execution-layer JSON-RPC run on an XDC PQ devnet unchanged. This page lists which tools fit and how
`xpq` runs them.

## Available through `xpq tools`

| Tool | Command | What it gives us |
|---|---|---|
| [spamoor](https://github.com/ethpandaops/spamoor) v1.2.5 | `./xpq tools spam` | Transaction load: transfers, ERC20/721, deploys, gas burners, EVM and tx fuzzers |
| [rpc-snooper](https://github.com/ethpandaops/rpc-snooper) v0.0.21 | `./xpq tools snoop start [node]` | Logging RPC proxy on `127.0.0.1:41200`, for debugging clients and tools |

```bash
./xpq tools install                          # release binaries into .xpq/tools (linux/darwin, amd64/arm64)
./xpq tools spam                             # 600 transfers at 20 tx/s across every running node
./xpq tools spam --tps 100 --count 6000 --wallets 100
./xpq tools spam --scenario erc20tx          # any spamoor scenario; list: --scenario help
./xpq tools spam -- --random-target          # anything after -- goes to spamoor as is
./xpq tools snoop start n2                   # point a tool at http://127.0.0.1:41200 instead of n2
./xpq tools snoop stop
```

On XDC, spamoor needs `--slot-duration 1s` (1 s blocks) and `--pre-amsterdam-fee-model` (XDC has no
EIP-8037). `xpq` passes both. EIP-1559 transactions need `eip1559Block`, which is block 3150 on the
local network.
spamoor funds its child wallets from the genesis owner key (`networks/local/keys/n1.key`, a public
devnet-only key). Outside the local network, pass `--privkey`.
spamoor cannot sign PQ transactions (type 0x50). Send those with `./xpq pq send`.

### First measurements (chain 20250, 5 xdc masternodes, laptop WSL with 3 cores and 5 GB)

| Run | Result |
|---|---|
| 600 transfers, 20 tx/s | All confirmed, 20 tx per block, all nodes on the same head |
| 200 tx/s requested, 66 s | 2,428 tx, average 37 per block, peak 45; 3M of 42M gas used; 2 of 65 blocks took 2 s |

The ~40 tx/block ceiling is not the gas limit. The likely cause is spamoor and five nodes sharing three
cores, and some child wallets were not funded in time. This is not yet confirmed.

## Not usable yet: they need beacon-API endpoints

These tools would work against an extended version of the `xdpos-beacon` adapter that already serves
dora ([XDCIndia/dora](https://github.com/XDCIndia/dora)):

| Tool | Missing endpoints | Use for us |
|---|---|---|
| Forky | `/eth/v1/debug/fork_choice` | See forks and split rounds |
| Tracoor | blocks + invalid-block reporting | Record of rejected blocks and why |
| Checkpointz | finalized checkpoint + state | Start new nodes from a checkpoint (needed with QC pruning) |
| Assertoor | node / peer / sync endpoints | Automated test sequences |
| Dugtrio | node / sync endpoints | Load-balanced access |

## Other tools

- **Syncoor** runs only through Kurtosis + Docker + ethereum-package (EL+CL pairs). Measuring sync time
  will be an `xpq` command instead.
- **Xatu, Contributoor and The Lab** form a data pipeline for a hosted network, too heavy for a laptop.
- **We already have equivalents for these:** Dora (XDCIndia/dora fork), Ethereum Package / Genesis
  Generator (`xpq up/add/join`), Ethereum Metrics Exporter (SkyNet, Grafana), Funding Vault
  (`xpq pq fund`).
- **Specific to Ethereum, so they do not apply:** Checkpointz without the adapter, Bootnodoor, zkboost,
  Proofessoor, Splitoor, Dispatchoor, Mempool Bridge, Node Key Tools, Hive helpers.
